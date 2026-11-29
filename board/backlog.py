#!/usr/bin/env python3
"""Read and mark the work queue stored in ``.harness/backlog.md``.

``next`` prints the first pending item (``- [ ] text``) and ``mark`` changes the
checkbox of one item, so ``/harness:siguiente`` takes a single item per call. The
file is plain Markdown that a person edits: ``mark`` rewrites only the marked line
and leaves every other byte untouched. The file lives in ``.harness/``, which stays
out of git through ``info/exclude``, exactly like ``board.json``. Any usage or data
error exits with code 2 and a Spanish message; ``next`` exits with code 3 when no
item is pending.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from typing import List, Optional, Tuple

import board
from board import BoardError

BACKLOG_FILE_NAME = "backlog.md"
BACKLOG_TEMP_PREFIX = "backlog-"
LINE_SEPARATOR = "\n"
CARRIAGE_RETURN = "\r"
ITEM_PATTERN = re.compile(
    r"^(?P<prefix>[ \t]*[-*][ \t]+\[)(?P<box>[ ~x])(?P<close>\][ \t]+)(?P<text>\S.*?)[ \t]*$"
)
BOX_PENDING = " "
BOX_IN_PROGRESS = "~"
BOX_DONE = "x"
STATUS_IN_PROGRESS = "in_progress"
STATUS_DONE = "done"
MARK_TRANSITIONS = {
    STATUS_IN_PROGRESS: (BOX_PENDING, BOX_IN_PROGRESS),
    STATUS_DONE: (BOX_IN_PROGRESS, BOX_DONE),
}
ID_SUFFIX_TEMPLATE = " — {job_id}"
EMPTY_EXIT_CODE = 3
COMMAND_NEXT = "next"
COMMAND_MARK = "mark"

BACKLOG_HEADER = (
    "# Cola de trabajo\n"
    "\n"
    "Un ítem por línea con el formato `- [ ] texto`; `/harness:siguiente` toma el primero sin marcar.\n"
    "\n"
    "<!-- - [ ] Ejemplo: agregar la validación del correo en el formulario de registro -->\n"
)
NEXT_ITEM_TEMPLATE = "{line}: {text}"
NO_PENDING_MESSAGE = "En {path} no hay ítems pendientes."
CREATED_MESSAGE = "Se creó {path}: no hay ítems pendientes. Agregue líneas con el formato \"- [ ] texto\"."
MISSING_BACKLOG_MESSAGE = "No existe {path}; use next para crearlo."
UNREADABLE_BACKLOG_MESSAGE = "No se pudo leer {path} como texto UTF-8: {detail}. No se modificó nada."
LINE_OUT_OF_RANGE_MESSAGE = "La línea {line} no existe en {path}; tiene {total} líneas."
NOT_AN_ITEM_MESSAGE = "La línea {line} no es un ítem con casilla (\"- [ ] texto\")."
WRONG_BOX_MESSAGE = "La línea {line} tiene la casilla [{box}]; para pasar a {status} debe tener [{expected}]."


def backlog_file_path(root: str) -> str:
    """Return the path of ``backlog.md`` inside ``root``."""
    return os.path.join(root, board.HARNESS_DIR_NAME, BACKLOG_FILE_NAME)


def read_backlog(path: str) -> str:
    """Return the backlog text exactly as stored, without newline translation.

    Args:
        path: Path of ``backlog.md``.

    Raises:
        BoardError: If the file is missing or is not valid UTF-8.
    """
    try:
        with open(path, "rb") as backlog_file:
            return backlog_file.read().decode("utf-8")
    except FileNotFoundError:
        raise BoardError(MISSING_BACKLOG_MESSAGE.format(path=path))
    except (OSError, UnicodeDecodeError) as error:
        raise BoardError(UNREADABLE_BACKLOG_MESSAGE.format(path=path, detail=error))


def split_line(raw_line: str) -> Tuple[str, str]:
    """Split a line into its body and its trailing carriage return, if any."""
    if raw_line.endswith(CARRIAGE_RETURN):
        return raw_line[: -len(CARRIAGE_RETURN)], CARRIAGE_RETURN
    return raw_line, ""


def match_item(raw_line: str) -> Optional["re.Match[str]"]:
    """Return the checkbox match of ``raw_line``, or ``None`` when it is not an item."""
    body, _ = split_line(raw_line)
    return ITEM_PATTERN.match(body)


def next_item(root: str, args: argparse.Namespace) -> int:
    """Print the first pending item as ``<line>: <text>``, creating the file when missing.

    Args:
        root: Project root.
        args: Parsed options of ``next``.

    Returns:
        ``0`` when an item was printed and ``3`` when none is pending.

    Raises:
        BoardError: If the file cannot be read or created.
    """
    path = backlog_file_path(root)
    if not os.path.exists(path):
        board.write_file_atomically(root, path, BACKLOG_HEADER.encode("utf-8"), BACKLOG_TEMP_PREFIX)
        print(CREATED_MESSAGE.format(path=path))
        return EMPTY_EXIT_CODE
    board.ensure_git_exclude(root)
    for number, raw_line in enumerate(read_backlog(path).split(LINE_SEPARATOR), start=1):
        item = match_item(raw_line)
        if item and item.group("box") == BOX_PENDING:
            print(NEXT_ITEM_TEMPLATE.format(line=number, text=item.group("text")))
            return board.SUCCESS_EXIT_CODE
    print(NO_PENDING_MESSAGE.format(path=path))
    return EMPTY_EXIT_CODE


def mark_item(root: str, args: argparse.Namespace) -> int:
    """Move one item from ``[ ]`` to ``[~]`` or from ``[~]`` to ``[x]``, tagging it with the job id.

    The id suffix is appended after the item text unless the line already ends with it.
    Nothing else in the file changes.

    Args:
        root: Project root.
        args: Parsed options of ``mark``.

    Returns:
        ``0`` once the line is rewritten.

    Raises:
        BoardError: On an unknown status, a missing file, a line out of range or that is
            not an item, or an item whose current box does not allow the transition.
    """
    status = board.choice(args.status, tuple(MARK_TRANSITIONS), board.INVALID_STATUS_MESSAGE)
    path = backlog_file_path(root)
    lines = read_backlog(path).split(LINE_SEPARATOR)
    if not 1 <= args.line <= len(lines):
        raise BoardError(LINE_OUT_OF_RANGE_MESSAGE.format(line=args.line, path=path, total=len(lines)))
    raw_line = lines[args.line - 1]
    item = match_item(raw_line)
    if item is None:
        raise BoardError(NOT_AN_ITEM_MESSAGE.format(line=args.line))
    expected_box, new_box = MARK_TRANSITIONS[status]
    if item.group("box") != expected_box:
        raise BoardError(
            WRONG_BOX_MESSAGE.format(line=args.line, box=item.group("box"), status=status, expected=expected_box)
        )
    text_end = item.end("text")
    suffix = ID_SUFFIX_TEMPLATE.format(job_id=args.id)
    if not item.group("text").endswith(suffix):
        raw_line = raw_line[:text_end] + suffix + raw_line[text_end:]
    box_start = item.start("box")
    lines[args.line - 1] = raw_line[:box_start] + new_box + raw_line[box_start + len(expected_box) :]
    board.write_file_atomically(
        root, path, LINE_SEPARATOR.join(lines).encode("utf-8"), BACKLOG_TEMP_PREFIX
    )
    return board.SUCCESS_EXIT_CODE


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser with the ``next`` and ``mark`` subcommands."""
    parser = board.BoardArgumentParser(description="Cola de trabajo del harness (.harness/backlog.md).")
    parser.add_argument("--root", default=None, help="Raíz del proyecto.")
    subparsers = parser.add_subparsers(dest="command", required=True, parser_class=board.BoardArgumentParser)
    subparsers.add_parser(COMMAND_NEXT, help="Imprime el primer ítem pendiente.")
    mark = subparsers.add_parser(COMMAND_MARK, help="Cambia la casilla de un ítem.")
    mark.add_argument("--line", required=True, type=int)
    mark.add_argument("--status", required=True)
    mark.add_argument("--id", required=True)
    return parser


HANDLERS = {COMMAND_NEXT: next_item, COMMAND_MARK: mark_item}


def main(argv: Optional[List[str]] = None) -> int:
    """Run the command line interface.

    Args:
        argv: Arguments without the program name; defaults to ``sys.argv[1:]``.

    Returns:
        ``0`` on success, ``3`` when ``next`` finds no pending item and ``2`` on any
        usage or data error.
    """
    try:
        args = build_parser().parse_args(argv)
        return HANDLERS[args.command](board.resolve_root(args.root), args)
    except BoardError as error:
        print(error, file=sys.stderr)
        return board.USAGE_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main())
