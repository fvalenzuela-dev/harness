#!/usr/bin/env python3
"""Keep the durable state of the harness jobs in ``.harness/board.json``.

The orchestrator is the only writer and always goes through this script, which
validates every value, derives the phase of each job and writes the file
atomically (temporary file in the same folder plus ``os.replace``), so a reader
such as the dashboard never sees a half-written JSON. Any error exits with code
2, prints a Spanish message to ``stderr`` and leaves ``board.json`` untouched.
The first write adds ``.harness/`` to the git ``info/exclude`` file (never to
``.gitignore``) so the folder stays local.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict, List, NoReturn, Optional

SCHEMA_VERSION = 1
HARNESS_DIR_NAME = ".harness"
BOARD_FILE_NAME = "board.json"
BOARD_TEMP_PREFIX = "board-"
BOARD_FILE_MODE = 0o644
GIT_DIR_NAME = ".git"
GIT_INFO_DIR_NAME = "info"
GIT_EXCLUDE_FILE_NAME = "exclude"
GIT_EXCLUDE_GIT_PATH = GIT_INFO_DIR_NAME + "/" + GIT_EXCLUDE_FILE_NAME
EXCLUDE_ENTRY = HARNESS_DIR_NAME + "/"
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
STAGE_SEPARATOR = "|"
STAGE_FIELD_COUNT = 3
FIRST_STAGE_FIELD = 0
SECOND_STAGE_FIELD = 1
THIRD_STAGE_FIELD = 2
REQUIRED_JOB_KEYS = ("id", "stages", "result", "pause")
REQUIRED_STAGE_KEYS = ("number", "status", "rejections")

SUCCESS_EXIT_CODE = 0
USAGE_EXIT_CODE = 2

PATH_COMPLETE = "completo"
PATH_DIRECT = "directo"
JOB_PATHS = (PATH_COMPLETE, PATH_DIRECT)

STATUS_PENDING = "pending"
STATUS_IMPLEMENTING = "implementing"
STATUS_REVIEWING = "reviewing"
STATUS_RETURNED = "returned"
STATUS_WAITING_HUMAN = "waiting_human"
STATUS_APPROVED = "approved"
STAGE_STATUSES = (
    STATUS_PENDING,
    STATUS_IMPLEMENTING,
    STATUS_REVIEWING,
    STATUS_RETURNED,
    STATUS_WAITING_HUMAN,
    STATUS_APPROVED,
)

PHASE_PLANNING = "planning"
PHASE_IMPLEMENTING = "implementing"
PHASE_REVIEWING = "reviewing"
PHASE_WAITING_HUMAN = "waiting_human"
PHASE_DONE = "done"
PHASE_STOPPED = "stopped"

RESULT_APPROVED = "approved"
RESULT_STOPPED = "stopped"
RESULT_ESCALATED = "escalated"
CLOSE_RESULTS = (RESULT_APPROVED, RESULT_STOPPED, RESULT_ESCALATED)

COMMAND_JOB_START = "job-start"
COMMAND_STAGE_SET = "stage-set"
COMMAND_CLOSE = "close"

INVALID_PATH_MESSAGE = "El camino '{value}' no es válido; use uno de: {allowed}."
INVALID_STATUS_MESSAGE = "El estado '{value}' no es válido; use uno de: {allowed}."
INVALID_RESULT_MESSAGE = "El resultado '{value}' no es válido; use uno de: {allowed}."
INVALID_STAGE_MESSAGE = (
    "La etapa '{value}' no es válida; use el formato \"número|nombre|tanda\" con números enteros."
)
DUPLICATE_STAGE_MESSAGE = "Hay números de etapa repetidos en --stage; cada etapa debe tener un número distinto."
UNKNOWN_JOB_MESSAGE = "No existe el trabajo '{job_id}' en {path}."
UNKNOWN_STAGE_MESSAGE = "El trabajo '{job_id}' no tiene la etapa {number}."
UNREADABLE_BOARD_MESSAGE = (
    "No se pudo leer {path} como un tablero válido. No se modificó nada; "
    "corrija o elimine el archivo y vuelva a intentarlo."
)
USAGE_ERROR_MESSAGE = "Uso incorrecto: {detail}"
WRITE_ERROR_MESSAGE = "No se pudo escribir {path}: {detail}. No se modificó nada."

Job = Dict[str, Any]
Board = Dict[str, Any]


class BoardError(Exception):
    """Raised for any usage or data error; the message is shown to the user."""


class BoardArgumentParser(argparse.ArgumentParser):
    """Argument parser that raises ``BoardError`` instead of exiting on bad usage."""

    def error(self, message: str) -> NoReturn:
        """Raise a ``BoardError`` carrying the parser message.

        Args:
            message: Description of the usage problem found by ``argparse``.

        Raises:
            BoardError: Always, with the message in Spanish framing.
        """
        raise BoardError(USAGE_ERROR_MESSAGE.format(detail=message))


def now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string without fractions."""
    return datetime.now(timezone.utc).strftime(TIMESTAMP_FORMAT)


def resolve_root(root_option: Optional[str]) -> str:
    """Return the project root: ``--root``, the git top level, or the current folder.

    Args:
        root_option: Value given with ``--root``, if any.

    Returns:
        Absolute or user-given path of the project root.
    """
    if root_option:
        return root_option
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return os.getcwd()
    return completed.stdout.strip() or os.getcwd()


def board_file_path(root: str) -> str:
    """Return the path of ``board.json`` inside ``root``."""
    return os.path.join(root, HARNESS_DIR_NAME, BOARD_FILE_NAME)


def is_valid_job(job: Any) -> bool:
    """Return whether ``job`` has the keys and list of stages the commands rely on."""
    if not isinstance(job, dict) or any(key not in job for key in REQUIRED_JOB_KEYS):
        return False
    if not isinstance(job["stages"], list):
        return False
    return all(
        isinstance(stage, dict) and all(key in stage for key in REQUIRED_STAGE_KEYS)
        for stage in job["stages"]
    )


def load_board(root: str) -> Board:
    """Read ``board.json``, or return an empty board when the file is missing.

    Args:
        root: Project root.

    Returns:
        The parsed board.

    Raises:
        BoardError: If the file exists but is not a JSON object with a ``jobs`` list
            of complete jobs.
    """
    path = board_file_path(root)
    if not os.path.exists(path):
        return {"schema_version": SCHEMA_VERSION, "updated_at": now_iso(), "jobs": []}
    try:
        with open(path, "r", encoding="utf-8") as board_file:
            board = json.load(board_file)
    except (OSError, ValueError, RecursionError):
        raise BoardError(UNREADABLE_BOARD_MESSAGE.format(path=path))
    if not isinstance(board, dict) or not isinstance(board.get("jobs"), list):
        raise BoardError(UNREADABLE_BOARD_MESSAGE.format(path=path))
    if not all(is_valid_job(job) for job in board["jobs"]):
        raise BoardError(UNREADABLE_BOARD_MESSAGE.format(path=path))
    return board


def git_exclude_path(root: str) -> Optional[str]:
    """Return the path of the git ``info/exclude`` file that applies to ``root``.

    Asks git first, so worktrees and submodules (where ``.git`` is a file) resolve
    to the shared ``info/exclude``; falls back to ``<root>/.git/info/exclude`` when
    git is unavailable and ``.git`` is a folder.

    Args:
        root: Project root.

    Returns:
        The path, or ``None`` when ``root`` is not a git checkout.
    """
    try:
        completed = subprocess.run(
            ["git", "-C", root, "rev-parse", "--git-path", GIT_EXCLUDE_GIT_PATH],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        completed = None
    reported = completed.stdout.strip() if completed else ""
    if reported:
        return os.path.join(root, reported)
    git_dir = os.path.join(root, GIT_DIR_NAME)
    if os.path.isdir(git_dir):
        return os.path.join(git_dir, GIT_INFO_DIR_NAME, GIT_EXCLUDE_FILE_NAME)
    return None


def ensure_git_exclude(root: str) -> None:
    """Add ``.harness/`` to the git ``info/exclude`` file once, when ``root`` is a git checkout.

    Args:
        root: Project root.
    """
    exclude_path = git_exclude_path(root)
    if exclude_path is None:
        return
    os.makedirs(os.path.dirname(exclude_path), exist_ok=True)
    content = ""
    if os.path.exists(exclude_path):
        with open(exclude_path, "r", encoding="utf-8") as exclude_file:
            content = exclude_file.read()
    if EXCLUDE_ENTRY in content.splitlines():
        return
    separator = "\n" if content and not content.endswith("\n") else ""
    with open(exclude_path, "a", encoding="utf-8") as exclude_file:
        exclude_file.write(separator + EXCLUDE_ENTRY + "\n")


def save_board(root: str, board: Board) -> None:
    """Write ``board`` atomically and make sure ``.harness/`` stays out of git.

    Args:
        root: Project root.
        board: Board to store; its ``updated_at`` is refreshed.

    Raises:
        BoardError: If the file cannot be written.
    """
    path = board_file_path(root)
    harness_dir = os.path.dirname(path)
    board["updated_at"] = now_iso()
    temp_path = None
    try:
        os.makedirs(harness_dir, exist_ok=True)
        descriptor, temp_path = tempfile.mkstemp(prefix=BOARD_TEMP_PREFIX, dir=harness_dir)
        with os.fdopen(descriptor, "w", encoding="utf-8") as temp_file:
            json.dump(board, temp_file, ensure_ascii=False, indent=2)
            temp_file.write("\n")
        os.chmod(temp_path, BOARD_FILE_MODE)
        ensure_git_exclude(root)
        os.replace(temp_path, path)
        temp_path = None
    except OSError as error:
        raise BoardError(WRITE_ERROR_MESSAGE.format(path=path, detail=error))
    finally:
        if temp_path is not None and os.path.exists(temp_path):
            os.remove(temp_path)


def derive_phase(job: Job) -> str:
    """Compute the phase of a job from its result, pause and stages.

    Args:
        job: Job dictionary.

    Returns:
        One of the ``PHASE_*`` values; the orchestrator never writes it.
    """
    if job["result"] == RESULT_APPROVED:
        return PHASE_DONE
    if job["result"] in (RESULT_STOPPED, RESULT_ESCALATED):
        return PHASE_STOPPED
    if job["pause"]:
        return PHASE_WAITING_HUMAN
    stages = job["stages"]
    if not stages:
        return PHASE_PLANNING
    statuses = [stage["status"] for stage in stages]
    if STATUS_REVIEWING in statuses or all(status == STATUS_APPROVED for status in statuses):
        return PHASE_REVIEWING
    return PHASE_IMPLEMENTING


def touch_job(job: Job) -> None:
    """Refresh the derived phase and the modification time of ``job``."""
    job["phase"] = derive_phase(job)
    job["updated_at"] = now_iso()


def choice(value: str, allowed: tuple, message: str) -> str:
    """Return ``value`` if it is one of ``allowed``.

    Args:
        value: Value given by the user.
        allowed: Accepted values.
        message: Error template with ``{value}`` and ``{allowed}``.

    Raises:
        BoardError: If ``value`` is not accepted.
    """
    if value not in allowed:
        raise BoardError(message.format(value=value, allowed=", ".join(allowed)))
    return value


def parse_stage(spec: str) -> Dict[str, Any]:
    """Build a pending stage from a ``"number|name|batch"`` option value.

    Args:
        spec: Text given with ``--stage``.

    Returns:
        The stage dictionary of the schema.

    Raises:
        BoardError: If the text does not have three fields or the numbers are not integers.
    """
    fields = spec.split(STAGE_SEPARATOR)
    if len(fields) != STAGE_FIELD_COUNT:
        raise BoardError(INVALID_STAGE_MESSAGE.format(value=spec))
    try:
        number = int(fields[FIRST_STAGE_FIELD])
        batch = int(fields[THIRD_STAGE_FIELD])
    except ValueError:
        raise BoardError(INVALID_STAGE_MESSAGE.format(value=spec))
    return {
        "number": number,
        "name": fields[SECOND_STAGE_FIELD],
        "batch": batch,
        "status": STATUS_PENDING,
        "rejections": 0,
        "rejection_base": 0,
        "approved_by": None,
    }


def find_job(board: Board, job_id: str, root: str) -> Job:
    """Return the job with ``job_id``.

    Args:
        board: Loaded board.
        job_id: Identifier of the job.
        root: Project root, used only in the error message.

    Raises:
        BoardError: If the board has no job with ``job_id``.
    """
    for job in board["jobs"]:
        if job.get("id") == job_id:
            return job
    raise BoardError(UNKNOWN_JOB_MESSAGE.format(job_id=job_id, path=board_file_path(root)))


def job_start(root: str, args: argparse.Namespace) -> None:
    """Create a job, or update ``path``, ``plan`` and ``stages`` of an existing one.

    Args:
        root: Project root.
        args: Parsed options of ``job-start``.

    Raises:
        BoardError: On invalid options, repeated stage numbers or an unreadable board.
    """
    job_path = choice(args.path, JOB_PATHS, INVALID_PATH_MESSAGE)
    stages = [parse_stage(spec) for spec in args.stage]
    numbers = [stage["number"] for stage in stages]
    if len(set(numbers)) != len(numbers):
        raise BoardError(DUPLICATE_STAGE_MESSAGE)
    board = load_board(root)
    existing = [job for job in board["jobs"] if job.get("id") == args.id]
    if existing:
        job = existing[0]
    else:
        job = {
            "id": args.id,
            "title": args.title,
            "branch": args.branch,
            "base_sha": None,
            "current_batch": None,
            "created_at": now_iso(),
            "result": None,
            "review": None,
            "pause": None,
            "notes": [],
        }
        board["jobs"].append(job)
    job.update({"path": job_path, "plan": args.plan, "stages": stages})
    touch_job(job)
    save_board(root, board)


def stage_set(root: str, args: argparse.Namespace) -> None:
    """Set the status of one stage, counting a rejection when it leaves review as returned.

    Args:
        root: Project root.
        args: Parsed options of ``stage-set``.

    Raises:
        BoardError: On an unknown job or stage, an invalid status or an unreadable board.
    """
    status = choice(args.status, STAGE_STATUSES, INVALID_STATUS_MESSAGE)
    board = load_board(root)
    job = find_job(board, args.id, root)
    matches = [stage for stage in job["stages"] if stage["number"] == args.stage]
    if not matches:
        raise BoardError(UNKNOWN_STAGE_MESSAGE.format(job_id=args.id, number=args.stage))
    stage = matches[0]
    if stage["status"] == STATUS_REVIEWING and status == STATUS_RETURNED:
        stage["rejections"] += 1
    stage["status"] = status
    touch_job(job)
    save_board(root, board)


def close_job(root: str, args: argparse.Namespace) -> None:
    """Record the final result of a job.

    Args:
        root: Project root.
        args: Parsed options of ``close``.

    Raises:
        BoardError: On an unknown job, an invalid result or an unreadable board.
    """
    result = choice(args.result, CLOSE_RESULTS, INVALID_RESULT_MESSAGE)
    board = load_board(root)
    job = find_job(board, args.id, root)
    job["result"] = result
    touch_job(job)
    save_board(root, board)


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser with the subcommands of this stage."""
    parser = BoardArgumentParser(description="Estado de trabajos del harness (.harness/board.json).")
    parser.add_argument("--root", default=None, help="Raíz del proyecto.")
    subparsers = parser.add_subparsers(dest="command", required=True, parser_class=BoardArgumentParser)

    start = subparsers.add_parser(COMMAND_JOB_START, help="Crea o actualiza un trabajo.")
    start.add_argument("--id", required=True)
    start.add_argument("--title", required=True)
    start.add_argument("--path", required=True)
    start.add_argument("--branch", required=True)
    start.add_argument("--plan", default=None)
    start.add_argument("--stage", action="append", default=[], help='"número|nombre|tanda"')

    stage = subparsers.add_parser(COMMAND_STAGE_SET, help="Cambia el estado de una etapa.")
    stage.add_argument("--id", required=True)
    stage.add_argument("--stage", required=True, type=int)
    stage.add_argument("--status", required=True)

    close = subparsers.add_parser(COMMAND_CLOSE, help="Cierra un trabajo.")
    close.add_argument("--id", required=True)
    close.add_argument("--result", required=True)
    return parser


HANDLERS = {
    COMMAND_JOB_START: job_start,
    COMMAND_STAGE_SET: stage_set,
    COMMAND_CLOSE: close_job,
}


def main(argv: Optional[List[str]] = None) -> int:
    """Run the command line interface.

    Args:
        argv: Arguments without the program name; defaults to ``sys.argv[1:]``.

    Returns:
        ``0`` on success and ``2`` on any usage or data error.
    """
    try:
        args = build_parser().parse_args(argv)
        HANDLERS[args.command](resolve_root(args.root), args)
    except BoardError as error:
        print(error, file=sys.stderr)
        return USAGE_EXIT_CODE
    return SUCCESS_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main())
