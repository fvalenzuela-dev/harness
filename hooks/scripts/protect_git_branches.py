#!/usr/bin/env python3
"""Shell command reader and git state queries for the S-04 hook.

The reader works on two levels and prefers a false positive to a miss:

* A precise pass understands only *simple* commands: plain words, quotes with
  no expansion, literal redirections, ``cd``, ``git`` with ``-C`` / harmless
  ``-c`` and the separators ``&&``, ``||``, ``;`` and ``|``. It reports each git
  call with its real folder. When an argument mentions git, every segment must
  be ``cd``, ``git`` or an inert command, so that the text cannot reach a
  command that runs it.
* A wide sweep reads the raw text, ignoring quotes and shell syntax, and
  reports every place where the word ``git`` shows up. Those calls always come
  with ``unresolved`` set to True and no folder.

When a command is not simple for any reason, only the wide sweep is used. The
functions never raise on malformed input.

The module also holds the list of protected branches and the queries that ask
git for the current branch, the remotes and the upstream. Those queries never
raise: every failure is reported as a state.

It also holds the pure decisions (``check_push``, ``check_merge``,
``check_pull``, ``check_history_change``, ``check_pointer_move`` and
``check_pull_request_merge``): they never call git, they only read an
invocation and a ``GitContext``.

Finally ``main`` joins everything. It reads the hook payload from stdin, decides
which rule applies to each git call, asks git only for the state that rule needs
(inside one time budget) and exits with code 2 and a message on stderr when the
call must be blocked, or with code 0 otherwise.
"""

import collections
import fnmatch
import functools
import json
import os
import re
import subprocess
import sys
import time

DEFAULT_PROTECTED_BRANCHES = ("main", "master", "develop", "qa")
PROTECTED_BRANCHES_ENV = "HARNESS_PROTECTED_BRANCHES"
GIT_TIMEOUT_SECONDS = 3
BRANCH_LIST_SEPARATOR = ","
BRANCH_REF_PREFIX = "refs/heads/"
DETACHED = "detached HEAD"
NOT_A_REPOSITORY = "not a repository"
GIT_UNAVAILABLE = "git unavailable"
UNKNOWN = "unknown branch"
NO_PROMPT_VARIABLE = "GIT_TERMINAL_PROMPT"
NO_PROMPT_VALUE = "0"
LOCALE_VARIABLE = "LC_ALL"
LOCALE_VALUE = "C"
NOT_A_REPOSITORY_MARKER = "not a git repository"
DETACHED_RETURN_CODE = 1
REPOSITORY_CHECK_ARGS = ["rev-parse", "--git-dir"]
CURRENT_BRANCH_ARGS = ["symbolic-ref", "-q", "--short", "HEAD"]
REMOTES_ARGS = ["remote"]
UPSTREAM_ARGS = ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"]
GIT_COMMAND = "git"
CD_COMMAND = "cd"
RIPGREP_COMMAND = "rg"
AND_SEPARATOR = "&&"
OR_SEPARATOR = "||"
DOUBLE_SEPARATORS = (AND_SEPARATOR, OR_SEPARATOR)
SINGLE_SEPARATORS = ";|"
SEPARATOR_CHARS = ";&|"
CD_RELIABLE_SEPARATORS = (None, AND_SEPARATOR, ";")
OPTION_PREFIX = "-"
HOME_PREFIX = "~"
HASH = "#"
BACKSLASH = "\\"
NEWLINE = "\n"
SINGLE_QUOTE = "'"
DOUBLE_QUOTE = '"'
DOUBLE_QUOTE_ESCAPABLE = '"\\'
BLANKS = " \t"
REDIRECT = ">"
FD_DUPLICATE = "&"
MESSAGE_OPTIONS = ("-m", "--message")
MIN_MESSAGE_WORDS = 2
GH_BODY_OPTIONS = ("-b", "--body")
GH_BODY_PREFIXES = (("pr", "create"), ("pr", "comment"), ("pr", "edit"))
GLAB_MESSAGE_OPTIONS = ("-m", "--message", "-d", "--description")
GLAB_MESSAGE_PREFIXES = (
    ("mr", "create"),
    ("mr", "note"),
    ("merge-request", "create"),
    ("merge-request", "note"),
)
CHANGE_DIRECTORY_OPTION = "-C"
CONFIG_OPTION = "-c"
INFO_GLOBAL_OPTIONS = frozenset({"--version", "--help", "-h"})
TITLE_OPTIONS = ("-t", "--title")
LINE_CONTINUATION = "\\\n"
EMPTY = ""
NOT_FOUND = -1
CD_WORD_COUNT = 2

PUSH_VALUE_OPTIONS = frozenset({"-o", "--push-option", "--repo", "--receive-pack", "--exec"})
PUSH_OPTION_SHORT = "-o"
PUSH_OPTION_LONG = "--push-option"
PUSH_OPTION_ASSIGNMENT = "="
PUSH_ALL_OPTIONS = frozenset({"--all", "--mirror"})
PUSH_TAGS_OPTION = "--tags"
OPTIONS_END = "--"
AUTO_MERGE_PUSH_OPTIONS = frozenset(
    {"merge_request.merge_when_pipeline_succeeds", "merge_request.auto_merge"}
)
REFSPEC_FORCE_PREFIX = "+"
REFSPEC_SEPARATOR = ":"
HEAD_REFERENCES = frozenset({"HEAD", "@"})
UPSTREAM_SEPARATOR = "/"
SHELL_EXPANSION_CHARS = ("$", "`")
NO_BRANCH_STATES = frozenset({DETACHED, NOT_A_REPOSITORY, GIT_UNAVAILABLE})
PUSH_GUIDANCE = (
    " Se permite hacer push a ramas de trabajo y abrir un pull request (o merge"
    " request); el merge hacia una rama protegida lo realiza una persona."
)
PUSH_PROTECTED_MESSAGE = (
    "S-04: este push actualizaría la rama protegida '{branch}'."
)
PUSH_ALL_MESSAGE = (
    "S-04: 'git push --all' y 'git push --mirror' están bloqueados porque"
    " actualizan todas las ramas, incluidas las protegidas."
)
PUSH_AUTO_MERGE_MESSAGE = (
    "S-04: la opción de push '{option}' pide al servidor que active el"
    " auto-merge del merge request."
)
PUSH_UNKNOWN_BRANCH_MESSAGE = (
    "S-04: este push no indica una rama y no se pudo determinar la rama actual."
    " Indique una rama de trabajo explícita, por ejemplo"
    " 'git push origin <rama-de-trabajo>'."
)
PUSH_UNRESOLVED_MESSAGE = (
    "S-04: no se puede determinar la carpeta ni la rama de este push a partir"
    " del comando. Use una ruta literal y un nombre de rama literal."
)
PUSH_UPSTREAM_MESSAGE = (
    "S-04: este push no indica una rama y el upstream de la rama actual es"
    " la rama protegida '{branch}'."
)

MERGE_VALUE_OPTIONS = frozenset(
    {"-m", "--message", "-F", "--file", "-s", "--strategy", "-X", "--strategy-option", "--into-name"}
)
PULL_VALUE_OPTIONS = frozenset(
    {
        "-s",
        "--strategy",
        "-X",
        "--strategy-option",
        "--upload-pack",
        "--depth",
        "--deepen",
        "--shallow-since",
        "--shallow-exclude",
        "-j",
        "--jobs",
        "--negotiation-tip",
        "-o",
        "--server-option",
    }
)
MERGE_CONTROL_OPTIONS = frozenset({"--abort", "--quit", "--continue"})
UPSTREAM_ALIASES = frozenset({"@{u}", "@{upstream}"})
MERGE_COMMAND = "merge"
PULL_COMMAND = "pull"
BRANCH_UNKNOWN = "unknown"
BRANCH_UNPROTECTED = "unprotected"
BRANCH_PROTECTED = "protected"
NO_UPSTREAM_TEXT = "ninguno"
MERGE_GUIDANCE = (
    " Se permite actualizar una rama de trabajo con una rama protegida (por"
    " ejemplo 'git merge main' en una rama de trabajo) y también actualizar una"
    " rama protegida desde su propio remoto; el merge hacia una rama protegida"
    " lo realiza una persona."
)
MERGE_PROTECTED_MESSAGE = (
    "S-04: este git {command} traería a la rama protegida '{branch}' cambios"
    " distintos de la copia remota de '{branch}'."
)
MERGE_UNKNOWN_BRANCH_MESSAGE = (
    "S-04: no se pudo determinar la rama actual, por lo que este git {command}"
    " no se puede verificar. Cambie primero a una rama de trabajo."
)
MERGE_UNRESOLVED_MESSAGE = (
    "S-04: no se puede determinar la carpeta de este git {command} a partir"
    " del comando. Use una ruta literal."
)
MERGE_UPSTREAM_MESSAGE = (
    "S-04: este git {command} no indica una rama y el upstream de '{branch}' es"
    " {upstream}, no la copia remota de '{branch}'."
)

PULL_NO_REMOTES_MESSAGE = (
    "S-04: no se pudieron listar los remotos de este repositorio (git falló o"
    " no hay ninguno), por lo que este git pull desde '{remote}' no se puede"
    " verificar mientras la rama protegida '{branch}' está activa."
)

REBASE_COMMAND = "rebase"
CHERRY_PICK_COMMAND = "cherry-pick"
RESET_COMMAND = "reset"
COMMIT_COMMAND = "commit"
REVERT_COMMAND = "revert"
AM_COMMAND = "am"
HISTORY_COMMANDS = frozenset(
    {
        REBASE_COMMAND,
        CHERRY_PICK_COMMAND,
        RESET_COMMAND,
        COMMIT_COMMAND,
        REVERT_COMMAND,
        AM_COMMAND,
    }
)
SEQUENCE_CONTROL_OPTIONS = frozenset({"--abort", "--quit", "--skip", "--continue"})
HISTORY_CONTROL_OPTIONS = {
    REBASE_COMMAND: SEQUENCE_CONTROL_OPTIONS | {"--edit-todo", "--show-current-patch"},
    CHERRY_PICK_COMMAND: SEQUENCE_CONTROL_OPTIONS,
    REVERT_COMMAND: SEQUENCE_CONTROL_OPTIONS,
    AM_COMMAND: SEQUENCE_CONTROL_OPTIONS | {"--resolved", "--show-current-patch", "--retry"},
}
REBASE_VALUE_OPTIONS = frozenset(
    {"-s", "--strategy", "-X", "--strategy-option", "-x", "--exec", "-C"}
)
REBASE_ONTO_OPTION = "--onto"
OPTION_ASSIGNMENT = "="
RESET_MODE_OPTIONS = frozenset({"--hard", "--soft", "--mixed", "--keep", "--merge"})
OWN_HISTORY_PATTERN = re.compile(r"^(HEAD|@)([~^][0-9]*)*$")
HISTORY_GUIDANCE = (
    " Trabaje en una rama de trabajo (por ejemplo 'git switch -c"
    " <rama-de-trabajo>') y abra un pull request; el merge hacia una rama"
    " protegida lo realiza una persona."
)
HISTORY_PROTECTED_MESSAGE = (
    "S-04: este git {command} cambiaría el historial de la rama protegida"
    " '{branch}' con commits que no son propios."
)
COMMIT_PROTECTED_MESSAGE = (
    "S-04: hacer commit directamente en la rama protegida '{branch}' está bloqueado."
)
HISTORY_UNKNOWN_BRANCH_MESSAGE = (
    "S-04: no se pudo determinar la rama actual, por lo que este git {command}"
    " no se puede verificar. Cambie primero a una rama de trabajo."
)
HISTORY_UNRESOLVED_MESSAGE = (
    "S-04: no se puede determinar la carpeta de este git {command} a partir"
    " del comando. Use una ruta literal."
)

BRANCH_COMMAND = "branch"
CHECKOUT_COMMAND = "checkout"
SWITCH_COMMAND = "switch"
UPDATE_REF_COMMAND = "update-ref"
FETCH_COMMAND = "fetch"
BRANCH_FORCE_OPTIONS = frozenset({"-f", "--force"})
BRANCH_MOVE_OPTIONS = frozenset({"-m", "-M", "--move"})
BRANCH_COPY_OPTIONS = frozenset({"-c", "-C", "--copy"})
BRANCH_VALUE_OPTIONS = frozenset({"-u", "--set-upstream-to"})
FORCE_CREATE_OPTIONS = {
    CHECKOUT_COMMAND: frozenset({"-B"}),
    SWITCH_COMMAND: frozenset({"-C", "--force-create"}),
}
UPDATE_REF_VALUE_OPTIONS = frozenset({"-m"})
FETCH_VALUE_OPTIONS = frozenset(
    {
        "--depth",
        "--deepen",
        "--shallow-since",
        "--shallow-exclude",
        "-j",
        "--jobs",
        "--upload-pack",
        "--negotiation-tip",
        "-o",
        "--server-option",
    }
)
POINTER_COMMANDS = frozenset(
    {BRANCH_COMMAND, CHECKOUT_COMMAND, SWITCH_COMMAND, UPDATE_REF_COMMAND, FETCH_COMMAND}
)
POINTER_MOVE_MESSAGE = (
    "S-04: este git {command} movería la rama protegida '{branch}' a otro commit"
    " sin un merge."
)
POINTER_UNRESOLVED_MESSAGE = (
    "S-04: no se puede determinar el destino de este git {command} a partir"
    " del comando. Use una ruta literal y nombres de rama literales."
)
POINTER_GUIDANCE = (
    " Trabaje en una rama de trabajo y abra un pull request; el merge hacia una"
    " rama protegida lo realiza una persona."
)

EVAL_COMMAND = "eval"
INERT_COMMANDS = frozenset(
    {
        "echo",
        "printf",
        "grep",
        "egrep",
        "fgrep",
        "rg",
        "cat",
        "head",
        "tail",
        "wc",
        "ls",
        "pwd",
        "true",
        "false",
    }
)
SHELL_STATE_COMMANDS = frozenset(
    {
        "if",
        "then",
        "elif",
        "else",
        "fi",
        "while",
        "until",
        "do",
        "done",
        "for",
        "select",
        "case",
        "esac",
        "function",
        "coproc",
        "time",
        "!",
        "pushd",
        "popd",
        EVAL_COMMAND,
        "source",
        ".",
        "builtin",
        "command",
        "exec",
        "trap",
        "alias",
        "shopt",
        "enable",
    }
)
RIPGREP_EXECUTING_OPTIONS = ("--pre", "--hostname-bin")
DATA_SUBCOMMANDS = frozenset(
    {
        "commit",
        "tag",
        "log",
        "show",
        "notes",
        "status",
        "diff",
        "add",
        "rm",
        "mv",
        "branch",
        "switch",
        "checkout",
        "restore",
        "reset",
        "stash",
        "blame",
        "shortlog",
        "describe",
        "rev-parse",
        "rev-list",
        "show-ref",
        "ls-files",
        "ls-tree",
        "cat-file",
    }
)
HARMLESS_CONFIG_KEYS = frozenset({"user.name", "user.email"})
HARMLESS_CONFIG_PREFIXES = ("color.",)
TEST_COMMANDS = ("[", "[[")
HEAD_EXPANSION_CHARS = frozenset("*?[$`")
REDIRECT_PATH_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_./-+@,:=%"
)
FORBIDDEN_OUTSIDE_QUOTES = frozenset("(){}<>$`\n\r")
FORBIDDEN_INSIDE_DOUBLE_QUOTES = frozenset("$`")
GLOB_CHARS = frozenset("*?[")
GLOBAL_VALUE_OPTIONS = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
)
QUOTE_REMOVAL_TABLE = str.maketrans("", "", "'\"\\")

ASSIGNMENT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
GIT_WORD_PATTERN = re.compile(r"(?<![\w.\-])git(?:-(\w[\w\-]*))?(?!\w)", re.IGNORECASE)
HEREDOC_OPENER_PATTERN = re.compile(r"\"\$\(cat <<(['\"])(\w+)\1\n")
SPLIT_STRING_SPACED = "-S "
HEREDOC_CLOSER = ')"'
SPLIT_STRING_PATTERN = re.compile(r"(?<!\S)-S(?=\S)")
NEXT_WORD_PATTERN = re.compile(r"[ \t]*([^\s;&|()<>`]+)")

GH_PROGRAM = "gh"
GLAB_PROGRAM = "glab"
AZ_PROGRAM = "az"
HTTP_PROGRAMS = frozenset({"curl", "wget", "http", "xh"})
SHELL_PROGRAMS = frozenset({"bash", "sh", "zsh", "dash", "ksh", EVAL_COMMAND})
WRAPPER_COMMANDS = frozenset({"env", "sudo", "command", "nohup", "exec", "nice", "xargs"})
PREFIX_COMMANDS = WRAPPER_COMMANDS | (SHELL_STATE_COMMANDS - {EVAL_COMMAND})
GH_VALUE_OPTIONS = frozenset({"-R", "--repo", "--hostname"})
GLAB_VALUE_OPTIONS = frozenset({"-R", "--repo", "-g", "--group"})
AZ_VALUE_OPTIONS = frozenset({"-o", "--output", "--subscription", "--query"})
GH_MERGE_PREFIX = ("pr", "merge")
GLAB_MERGE_PREFIXES = (("mr", "merge"), ("merge-request", "merge"))
API_PREFIX = ("api",)
AZ_PULL_REQUEST_PREFIXES = (("repos", "pr", "update"), ("repos", "pr", "create"))
DISABLE_AUTO_MERGE_OPTION = "--disable-auto"
AZ_STATUS_OPTION = "--status"
AZ_AUTO_COMPLETE_OPTION = "--auto-complete"
AZ_COMPLETED_STATUS = "completed"
AZ_FALSE_VALUES = frozenset({"false", "f", "no", "n", "0"})
MCP_TOOL_PREFIX = "mcp__"
MERGE_WORD = "merge"
MERGE_ENDPOINT_PATTERN = re.compile(
    r"(?:pulls|merge_requests|pullrequests)/[^/\s?#]+/merge(?![\w-])"
    r"|repos/[^/\s?#]+/[^/\s?#]+/merges(?![\w-])"
)
MERGE_MUTATION_PATTERN = re.compile(
    r"\b(?:mergePullRequest|enablePullRequestAutoMerge)\b", re.IGNORECASE
)
SEGMENT_BOUNDARY_PATTERN = re.compile(r"[;&|\n(){}`]")
PULL_REQUEST_MERGE_MESSAGE = (
    "S-04: está bloqueado hacer merge de un pull request o merge request (o"
    " activar su merge automático) desde la terminal, una llamada a la API o una"
    " herramienta MCP. Aún se pueden crear y ver pull requests y merge requests;"
    " el merge lo realiza una persona."
)

GitInvocation = collections.namedtuple(
    "GitInvocation", ["subcommand", "args", "directory", "unresolved"]
)
GitInvocation.__doc__ = """One git call found in a shell command.

    ``subcommand`` is the first word after the global options (or None) and
    ``args`` the words that follow it. ``directory`` is the absolute folder
    where git runs, or None when it cannot be known. ``unresolved`` is True when
    the folder cannot be known statically; it is always True for the calls found
    by the wide sweep.

    A subcommand that is unknown or contains ``$`` or a backtick is not the
    real subcommand: callers must treat it as sensitive.
    """

GitContext = collections.namedtuple(
    "GitContext", ["current_branch", "protected", "remotes", "upstream"]
)
GitContext.__doc__ = """Git state needed to decide on a command, already queried.

    ``current_branch`` is a branch name or one of the state constants,
    ``protected`` the list of protected patterns, ``remotes`` the remote names
    and ``upstream`` the upstream of the current branch (``origin/main``) or
    None. An empty ``remotes`` or a None ``upstream`` can also mean that git
    failed, so neither is ever a reason to allow a sensitive operation.
    """


def _read_double_quoted(command, start):
    """Return (text, next_index) for the double quote that opens at ``start``.

    Returns None when the quote is never closed or holds an expansion, a
    backslash that continues a line or a dangling backslash.
    """
    text = []
    index = start + 1
    while index < len(command):
        char = command[index]
        if char == DOUBLE_QUOTE:
            return EMPTY.join(text), index + 1
        if char in FORBIDDEN_INSIDE_DOUBLE_QUOTES:
            return None
        if char == BACKSLASH:
            following = command[index + 1 : index + 2]
            if following in (NEWLINE, EMPTY):
                return None
            if following in DOUBLE_QUOTE_ESCAPABLE:
                char = following
                index += 1
        text.append(char)
        index += 1
    return None


def _read_commit_heredoc(command, start):
    """Return (body, next_index) for ``"$(cat <<'EOF' ... EOF\\n)"`` at ``start``.

    Only the exact form is accepted: the delimiter is quoted (so the body is
    literal, with no expansion), the first line equal to it ends the body and it
    is followed by ``)`` and the closing quote. Anything else returns None.
    """
    opener = HEREDOC_OPENER_PATTERN.match(command, start)
    if opener is None:
        return None
    lines = []
    position = opener.end()
    while True:
        line_end = command.find(NEWLINE, position)
        if line_end == NOT_FOUND:
            return None
        line = command[position:line_end]
        position = line_end + 1
        if line == opener.group(2):
            break
        lines.append(line)
    if not command.startswith(HEREDOC_CLOSER, position):
        return None
    return NEWLINE.join(lines).rstrip(NEWLINE), position + len(HEREDOC_CLOSER)


def _is_word_end(command, index):
    """Return True when ``index`` is the end of the text, a blank or a separator."""
    return index >= len(command) or command[index] in BLANKS or command[index] in SEPARATOR_CHARS


def _read_redirection(command, start):
    """Return the index after the literal redirection whose ``>`` is at ``start``.

    Accepted forms are ``>path``, ``>>path`` and ``>&N`` where the path is made
    of plain characters only. Returns None for anything else.
    """
    index = start + 1
    if command[index : index + 1] == REDIRECT:
        index += 1
    if command[index : index + 1] == FD_DUPLICATE:
        end = index + 1
        while command[end : end + 1].isdigit():
            end += 1
        return end if end > index + 1 and _is_word_end(command, end) else None
    while index < len(command) and command[index] in BLANKS:
        index += 1
    end = index
    while end < len(command) and command[end] in REDIRECT_PATH_CHARS:
        end += 1
    return end if end > index and _is_word_end(command, end) else None


def _takes_message_heredoc(words):
    """Return True when the last word of ``words`` is a text option that takes a message.

    That is ``git -m``, the body of ``gh pr create/comment/edit`` and the
    message or description of ``glab mr create/note``: text that the program
    stores and never runs.
    """
    if len(words) < MIN_MESSAGE_WORDS:
        return False
    program, option = words[0], words[-1]
    pairs = list(zip(words, words[1:]))
    if program == GIT_COMMAND:
        return option in MESSAGE_OPTIONS
    if program == GH_PROGRAM:
        return option in GH_BODY_OPTIONS and any(pair in GH_BODY_PREFIXES for pair in pairs)
    return (
        program == GLAB_PROGRAM
        and option in GLAB_MESSAGE_OPTIONS
        and any(pair in GLAB_MESSAGE_PREFIXES for pair in pairs)
    )


def _read_message_heredoc(words, command, start):
    """Return the heredoc read at ``start`` when it is the text of a message option, or None."""
    if _takes_message_heredoc(words):
        return _read_commit_heredoc(command, start)
    return None


def _split_simple(command):
    """Split ``command`` into ``(separator, words)`` pairs, or None.

    None means the command is not simple: it has an expansion, a group, a
    redirection, a comment, a line break, a lone ``&``, a quote that never
    closes or any other construct the precise pass does not understand.
    """
    segments = []
    words = []
    word = []
    in_word = False
    quoted = False
    separator = None
    index = 0
    while index < len(command):
        char = command[index]
        if (char in BLANKS or char in SEPARATOR_CHARS) and in_word:
            words.append(EMPTY.join(word))
            word, in_word, quoted = [], False, False
        if char in BLANKS:
            index += 1
        elif char in SEPARATOR_CHARS:
            operator = command[index : index + 2]
            if operator not in DOUBLE_SEPARATORS:
                operator = char
            if operator not in DOUBLE_SEPARATORS and operator not in SINGLE_SEPARATORS:
                return None
            segments.append((separator, words))
            words, separator = [], operator
            index += len(operator)
        elif char == REDIRECT:
            if in_word and (quoted or not EMPTY.join(word).isdigit()):
                words.append(EMPTY.join(word))
            word, in_word, quoted = [], False, False
            index = _read_redirection(command, index)
            if index is None:
                return None
        elif char in FORBIDDEN_OUTSIDE_QUOTES or (char == HASH and not in_word):
            return None
        elif char == SINGLE_QUOTE:
            end = command.find(SINGLE_QUOTE, index + 1)
            if end == NOT_FOUND:
                return None
            word.append(command[index + 1 : end])
            in_word, quoted, index = True, True, end + 1
        elif char == DOUBLE_QUOTE:
            text = _read_message_heredoc(words, command, index) or _read_double_quoted(command, index)
            if text is None:
                return None
            word.append(text[0])
            in_word, quoted, index = True, True, text[1]
        elif char == BACKSLASH:
            following = command[index + 1 : index + 2]
            if following in (NEWLINE, EMPTY):
                return None
            word.append(following)
            in_word, quoted, index = True, True, index + 2
        else:
            word.append(char)
            in_word = True
            index += 1
    if in_word:
        words.append(EMPTY.join(word))
    segments.append((separator, words))
    if not words:
        segments.pop()
    if any(not segment_words for _, segment_words in segments):
        return None
    return segments


def _resolve(directory, target):
    """Return the folder reached from ``directory`` by ``cd target``, or None."""
    if target.startswith(HOME_PREFIX) or GLOB_CHARS & set(target):
        return None
    if directory is None and not os.path.isabs(target):
        return None
    return os.path.normpath(os.path.join(directory or EMPTY, target))


def _mentions_git(word):
    """Return True when ``word`` contains ``git`` once its quotes are removed.

    The quotes are removed because a nested shell (``bash -c 'g""it'``) reads
    the text again and joins the pieces.
    """
    return GIT_COMMAND in word.translate(QUOTE_REMOVAL_TABLE).lower()


def _is_harmless_config(setting):
    """Return True for a ``-c key=value`` setting that cannot run a command."""
    key, _, value = setting.partition("=")
    key = key.lower()
    known = key in HARMLESS_CONFIG_KEYS or key.startswith(HARMLESS_CONFIG_PREFIXES)
    return known and not _mentions_git(value)


def _may_expand_to_git(head):
    """Return True when a command name has a glob or a literal ``$`` or backtick."""
    return head not in TEST_COMMANDS and bool(HEAD_EXPANSION_CHARS & set(head))


def _read_git(words, directory):
    """Read the words after ``git``; return a ``GitInvocation`` or None."""
    index = 0
    while index < len(words) and words[index].startswith(OPTION_PREFIX):
        option = words[index]
        if option in INFO_GLOBAL_OPTIONS:
            return GitInvocation(None, [], directory, False)
        if option not in (CHANGE_DIRECTORY_OPTION, CONFIG_OPTION) or index + 1 >= len(words):
            return None
        value = words[index + 1]
        if option == CHANGE_DIRECTORY_OPTION:
            directory = _resolve(directory, value)
        elif not _is_harmless_config(value):
            return None
        index += 2
    subcommand = words[index] if index < len(words) else None
    args = words[index + 1 :]
    if subcommand not in DATA_SUBCOMMANDS and any(_mentions_git(arg) for arg in args):
        return None
    return GitInvocation(subcommand, args, directory, directory is None)


def _message_options(words):
    """Return the options of ``words`` whose value is stored text, or an empty tuple.

    Only ``gh pr create/comment/edit`` and ``glab mr|merge-request create/note``
    qualify: their body, message, description and title are text that the
    program stores and never runs.
    """
    program = words[0]
    pairs = set(zip(words, words[1:]))
    if program == GH_PROGRAM and pairs & set(GH_BODY_PREFIXES):
        return GH_BODY_OPTIONS + TITLE_OPTIONS
    if program == GLAB_PROGRAM and pairs & set(GLAB_MESSAGE_PREFIXES):
        return GLAB_MESSAGE_OPTIONS + TITLE_OPTIONS
    return ()


def _without_message_values(words):
    """Return ``words`` without the text values of the body and title options.

    The segmentation already rejected every expansion outside literal quotes,
    so the value that follows such an option (or is joined to it with ``=``) is
    plain data even when it mentions git.
    """
    options = _message_options(words)
    kept = []
    skip_next = False
    for word in words:
        if skip_next:
            skip_next = False
        elif word in options:
            skip_next = True
        elif word.partition(OPTION_ASSIGNMENT)[0] not in options:
            kept.append(word)
    return kept


def _is_harmless(words):
    """Return True when a segment that is neither ``cd`` nor ``git`` hides no git."""
    head = words[0]
    if head in INERT_COMMANDS:
        return head != RIPGREP_COMMAND or not any(
            arg.startswith(RIPGREP_EXECUTING_OPTIONS) for arg in words
        )
    if head in SHELL_STATE_COMMANDS or ASSIGNMENT_PATTERN.match(head):
        return False
    return not any(_mentions_git(word) for word in _without_message_values(words))


def _precise_pass(command, cwd):
    """Return the invocations of a simple command, or None if it is not simple."""
    segments = _split_simple(command)
    if segments is None:
        return None
    directory = os.path.normpath(cwd) if isinstance(cwd, str) and os.path.isabs(cwd) else None
    changed_directory = False
    tainted = False
    has_other = False
    found = []
    for separator, words in segments:
        if changed_directory and separator != AND_SEPARATOR:
            directory = None
        head = words[0]
        if head == CD_COMMAND:
            if len(words) != CD_WORD_COUNT or words[1].startswith(OPTION_PREFIX):
                return None
            if separator not in CD_RELIABLE_SEPARATORS:
                directory = None
            elif directory is not None:
                directory = _resolve(directory, words[1])
            changed_directory = True
        elif head == GIT_COMMAND:
            invocation = _read_git(words[1:], directory)
            if invocation is None:
                return None
            found.append(invocation)
            tainted = tainted or any(_mentions_git(arg) for arg in invocation.args)
        elif _may_expand_to_git(head):
            found.append(GitInvocation(None, words, None, True))
            has_other = True
        elif not _is_harmless(words):
            return None
        elif head in INERT_COMMANDS:
            tainted = tainted or any(_mentions_git(arg) for arg in words[1:])
        else:
            has_other = True
    return None if tainted and has_other else found


def _read_words(text, start):
    """Return the words that follow ``start`` up to the next separator."""
    words = []
    position = start
    match = NEXT_WORD_PATTERN.match(text, position)
    while match is not None:
        word = match.group(1).translate(QUOTE_REMOVAL_TABLE)
        if word:
            words.append(word)
        match = NEXT_WORD_PATTERN.match(text, match.end())
    return words


def _skip_global_options(words):
    """Return the index of the first word that is not a global git option."""
    index = 0
    while index < len(words) and words[index].startswith(OPTION_PREFIX):
        index += 2 if words[index] in GLOBAL_VALUE_OPTIONS else 1
    return index


def _sweep_text(text):
    """Return an invocation for every ``git`` word found in ``text``."""
    found = []
    for match in GIT_WORD_PATTERN.finditer(text):
        words = _read_words(text, match.end())
        if match.group(1) is not None:
            found.append(GitInvocation(match.group(1), words, None, True))
            continue
        index = _skip_global_options(words)
        subcommand = words[index] if index < len(words) else None
        found.append(GitInvocation(subcommand, words[index + 1 :], None, True))
    return found


def _wide_sweep(command):
    """Return every ``git`` mention in the raw text, without reading the syntax."""
    joined = command.replace(LINE_CONTINUATION, EMPTY)
    unique = {}
    for text in (joined, joined.translate(QUOTE_REMOVAL_TABLE)):
        for invocation in _sweep_text(SPLIT_STRING_PATTERN.sub(SPLIT_STRING_SPACED, text)):
            key = (invocation.subcommand, tuple(invocation.args))
            unique.setdefault(key, invocation)
    return list(unique.values())


def find_git_invocations(command, cwd):
    """Return every git invocation in a shell command as ``GitInvocation``.

    A simple command is read precisely and each call carries its folder
    (payload ``cwd``, earlier ``cd`` and ``git -C`` options). Any other command
    is read by the wide sweep: every mention of git comes back unresolved.
    Non-string input yields an empty list.
    """
    if not isinstance(command, str):
        return []
    precise = _precise_pass(command, cwd)
    return precise if precise is not None else _wide_sweep(command)


def load_protected_branches(environ):
    """Return the protected branch patterns.

    The variable ``HARNESS_PROTECTED_BRANCHES`` (comma separated) replaces the
    default list. A missing variable, or one with no usable entry, keeps the
    default list so that an empty value can never switch the protection off.
    """
    raw = environ.get(PROTECTED_BRANCHES_ENV, EMPTY)
    patterns = [item.strip() for item in raw.split(BRANCH_LIST_SEPARATOR)]
    patterns = [item for item in patterns if item]
    return patterns if patterns else list(DEFAULT_PROTECTED_BRANCHES)


def is_protected(branch, patterns):
    """Return True when ``branch`` matches a pattern, ignoring case.

    A leading ``refs/heads/`` is removed first and patterns accept ``*`` globs.
    """
    name = branch.lower()
    if name.startswith(BRANCH_REF_PREFIX):
        name = name[len(BRANCH_REF_PREFIX) :]
    return any(fnmatch.fnmatchcase(name, pattern.lower()) for pattern in patterns)


def _run_git(directory, args, runner):
    """Run git in ``directory``; return ``(result, None)`` or ``(None, state)``.

    The state is ``GIT_UNAVAILABLE`` when git is not installed and ``UNKNOWN``
    on a timeout or any other failure to run it.
    """
    environment = dict(os.environ)
    environment[NO_PROMPT_VARIABLE] = NO_PROMPT_VALUE
    environment[LOCALE_VARIABLE] = LOCALE_VALUE
    try:
        result = runner(
            [GIT_COMMAND] + args,
            cwd=directory,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            env=environment,
        )
    except FileNotFoundError:
        return None, GIT_UNAVAILABLE
    except (subprocess.SubprocessError, OSError, ValueError):
        return None, UNKNOWN
    return result, None


def resolve_current_branch(directory, runner=subprocess.run):
    """Return the current branch name or one of the state constants.

    The states are ``DETACHED``, ``NOT_A_REPOSITORY``, ``GIT_UNAVAILABLE`` and
    ``UNKNOWN``. It never raises.
    """
    if not os.path.isdir(directory):
        return NOT_A_REPOSITORY
    check, state = _run_git(directory, REPOSITORY_CHECK_ARGS, runner)
    if state is not None:
        return state
    if check.returncode != 0:
        return NOT_A_REPOSITORY if NOT_A_REPOSITORY_MARKER in check.stderr else UNKNOWN
    result, state = _run_git(directory, CURRENT_BRANCH_ARGS, runner)
    if state is not None:
        return state
    if result.returncode == DETACHED_RETURN_CODE:
        return DETACHED
    name = result.stdout.strip()
    if result.returncode != 0 or not name:
        return UNKNOWN
    return name


def list_remotes(directory, runner=subprocess.run):
    """Return the remote names of the repository, or an empty list on any failure."""
    if not os.path.isdir(directory):
        return []
    result, state = _run_git(directory, REMOTES_ARGS, runner)
    if state is not None or result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def resolve_upstream(directory, runner=subprocess.run):
    """Return the upstream of the current branch (``origin/main``) or None."""
    if not os.path.isdir(directory):
        return None
    result, state = _run_git(directory, UPSTREAM_ARGS, runner)
    if state is not None or result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _push_with_guidance(reason):
    """Return ``reason`` followed by what is allowed and who merges."""
    return reason + PUSH_GUIDANCE


def _read_push_arguments(args):
    """Split push arguments into ``(positionals, push_options, flags)``.

    ``flags`` holds every option word that does not take a separate value.
    """
    positionals = []
    push_options = []
    flags = set()
    index = 0
    options_ended = False
    while index < len(args):
        word = args[index]
        index += 1
        if options_ended or not word.startswith(OPTION_PREFIX):
            positionals.append(word)
        elif word == OPTIONS_END:
            options_ended = True
        elif word in PUSH_VALUE_OPTIONS:
            value = args[index] if index < len(args) else EMPTY
            index += 1
            if word in (PUSH_OPTION_SHORT, PUSH_OPTION_LONG):
                push_options.append(value)
        elif word.startswith(PUSH_OPTION_LONG + PUSH_OPTION_ASSIGNMENT):
            push_options.append(word.split(PUSH_OPTION_ASSIGNMENT, 1)[1])
        else:
            flags.add(word)
    return positionals, push_options, flags


def _find_auto_merge_option(push_options):
    """Return the first push option that requests an auto-merge, or None."""
    for option in push_options:
        name = option.split(PUSH_OPTION_ASSIGNMENT, 1)[0].lower()
        if name in AUTO_MERGE_PUSH_OPTIONS:
            return option
    return None


def _check_current_branch(current, protected):
    """Return a block reason when pushing the current branch is not safe."""
    if current == UNKNOWN:
        return _push_with_guidance(PUSH_UNKNOWN_BRANCH_MESSAGE)
    if current in NO_BRANCH_STATES:
        return None
    if is_protected(current, protected):
        return _push_with_guidance(PUSH_PROTECTED_MESSAGE.format(branch=current))
    return None


def _check_implicit_upstream(context):
    """Return a block reason when the upstream of the current branch is protected."""
    upstream = context.upstream
    if not upstream or UPSTREAM_SEPARATOR not in upstream:
        return None
    branch = upstream.split(UPSTREAM_SEPARATOR, 1)[1]
    if is_protected(branch, context.protected):
        return _push_with_guidance(PUSH_UPSTREAM_MESSAGE.format(branch=branch))
    return None


def _refspec_destination(refspec):
    """Return the destination branch of a push refspec (``+src:dst`` -> ``dst``)."""
    refspec = refspec.lstrip(REFSPEC_FORCE_PREFIX)
    return refspec.rsplit(REFSPEC_SEPARATOR, 1)[-1]


def check_push(invocation, context):
    """Return the reason to block a ``git push``, or None to allow it.

    It is a pure decision: it never calls git. A push is blocked when it names
    a protected branch as destination (also as ``HEAD`` or by omission while the
    current branch is protected), updates every branch (``--all``, ``--mirror``),
    asks for an auto-merge through a push option, or cannot be understood
    (variables in the arguments, unknown folder or unknown current branch).
    """
    if invocation.unresolved:
        return _push_with_guidance(PUSH_UNRESOLVED_MESSAGE)
    positionals, push_options, flags = _read_push_arguments(invocation.args)
    auto_merge = _find_auto_merge_option(push_options)
    if auto_merge is not None:
        return _push_with_guidance(PUSH_AUTO_MERGE_MESSAGE.format(option=auto_merge))
    if flags & PUSH_ALL_OPTIONS:
        return _push_with_guidance(PUSH_ALL_MESSAGE)
    words = positionals + push_options
    if any(char in word for word in words for char in SHELL_EXPANSION_CHARS):
        return _push_with_guidance(PUSH_UNRESOLVED_MESSAGE)
    refspecs = positionals[1:]
    for refspec in refspecs:
        destination = _refspec_destination(refspec)
        if destination in HEAD_REFERENCES:
            reason = _check_current_branch(context.current_branch, context.protected)
        elif is_protected(destination, context.protected):
            reason = _push_with_guidance(PUSH_PROTECTED_MESSAGE.format(branch=destination))
        else:
            reason = None
        if reason is not None:
            return reason
    if refspecs or PUSH_TAGS_OPTION in flags:
        return None
    return _check_current_branch(
        context.current_branch, context.protected
    ) or _check_implicit_upstream(context)


def _split_words(args, value_options):
    """Split arguments into ``(positionals, flags)``, skipping option values."""
    positionals = []
    flags = set()
    index = 0
    options_ended = False
    while index < len(args):
        word = args[index]
        index += 1
        if options_ended or not word.startswith(OPTION_PREFIX):
            positionals.append(word)
        elif word == OPTIONS_END:
            options_ended = True
        elif word in value_options:
            index += 1
        else:
            flags.add(word)
    return positionals, flags


def _classify_current_branch(context):
    """Return ``BRANCH_UNKNOWN``, ``BRANCH_UNPROTECTED`` or ``BRANCH_PROTECTED``.

    The states are compared before ``is_protected`` so that a ``*`` pattern can
    never turn them into a branch name.
    """
    current = context.current_branch
    if current == UNKNOWN:
        return BRANCH_UNKNOWN
    if current in NO_BRANCH_STATES:
        return BRANCH_UNPROTECTED
    return BRANCH_PROTECTED if is_protected(current, context.protected) else BRANCH_UNPROTECTED


def _is_remote_copy(reference, context):
    """Return True when ``reference`` is ``<remote>/<current branch>`` of a known remote."""
    remote, _, branch = reference.partition(UPSTREAM_SEPARATOR)
    return remote in context.remotes and branch == context.current_branch


def _upstream_reason(command, context):
    """Return a block reason unless the upstream is the remote copy of the current branch."""
    upstream = context.upstream
    if upstream and _is_remote_copy(upstream, context):
        return None
    reason = MERGE_UPSTREAM_MESSAGE.format(
        command=command, branch=context.current_branch, upstream=upstream or NO_UPSTREAM_TEXT
    )
    return reason + MERGE_GUIDANCE


def _protected_reason(command, context):
    """Return the block reason for bringing other changes into the protected branch."""
    reason = MERGE_PROTECTED_MESSAGE.format(command=command, branch=context.current_branch)
    return reason + MERGE_GUIDANCE


def _no_remotes_reason(remote, context):
    """Return the block reason for a pull when the list of remotes came back empty."""
    reason = PULL_NO_REMOTES_MESSAGE.format(remote=remote, branch=context.current_branch)
    return reason + MERGE_GUIDANCE


def _check_early(command, invocation, context):
    """Return ``(decided, reason)`` for the cases that need no argument reading."""
    if invocation.unresolved:
        return True, MERGE_UNRESOLVED_MESSAGE.format(command=command) + MERGE_GUIDANCE
    status = _classify_current_branch(context)
    if status == BRANCH_UNKNOWN:
        return True, MERGE_UNKNOWN_BRANCH_MESSAGE.format(command=command) + MERGE_GUIDANCE
    return status == BRANCH_UNPROTECTED, None


def check_merge(invocation, context):
    """Return the reason to block a ``git merge``, or None to allow it.

    It is a pure decision: it never calls git. While the current branch is
    protected only the remote copy of that same branch may be merged (as
    ``<remote>/<branch>`` or through the upstream); ``--abort``, ``--quit`` and
    ``--continue`` are always allowed. An unresolved invocation or an unknown
    current branch is blocked; with no branch to move it is allowed.
    """
    decided, reason = _check_early(MERGE_COMMAND, invocation, context)
    if decided:
        return reason
    positionals, flags = _split_words(invocation.args, MERGE_VALUE_OPTIONS)
    if flags & MERGE_CONTROL_OPTIONS:
        return None
    if not positionals:
        return _upstream_reason(MERGE_COMMAND, context)
    for reference in positionals:
        if reference in UPSTREAM_ALIASES:
            reason = _upstream_reason(MERGE_COMMAND, context)
        elif _is_remote_copy(reference, context):
            reason = None
        else:
            reason = _protected_reason(MERGE_COMMAND, context)
        if reason is not None:
            return reason
    return None


def check_pull(invocation, context):
    """Return the reason to block a ``git pull``, or None to allow it.

    It is a pure decision: it never calls git. While the current branch is
    protected, a pull is allowed only from a known remote and for that same
    branch. A pull that names no branch relies on the upstream, which must be
    the remote copy of the current branch; a missing or different upstream
    fails closed.
    """
    decided, reason = _check_early(PULL_COMMAND, invocation, context)
    if decided:
        return reason
    positionals, _ = _split_words(invocation.args, PULL_VALUE_OPTIONS)
    if not positionals[:1]:
        return _upstream_reason(PULL_COMMAND, context)
    remote, branches = positionals[0], positionals[1:]
    if remote not in context.remotes:
        if not context.remotes:
            return _no_remotes_reason(remote, context)
        return _protected_reason(PULL_COMMAND, context)
    if not branches:
        return _upstream_reason(PULL_COMMAND, context)
    if all(branch == context.current_branch for branch in branches):
        return None
    return _protected_reason(PULL_COMMAND, context)


def _own_history_reason(command, reference, context):
    """Return a block reason unless ``reference`` stays on the history of the current branch.

    Own history is ``HEAD`` (with ``~N`` / ``^``), ``@``, the current branch
    itself, its remote copy and the upstream when that is the remote copy.
    """
    if OWN_HISTORY_PATTERN.match(reference) or reference == context.current_branch:
        return None
    if reference in UPSTREAM_ALIASES:
        return None if _upstream_is_remote_copy(context) else _history_reason(command, context)
    return None if _is_remote_copy(reference, context) else _history_reason(command, context)


def _upstream_is_remote_copy(context):
    """Return True when the upstream is the remote copy of the current branch."""
    return bool(context.upstream) and _is_remote_copy(context.upstream, context)


def _history_reason(command, context):
    """Return the block reason for changing the history of the protected branch."""
    if command == COMMIT_COMMAND:
        message = COMMIT_PROTECTED_MESSAGE.format(branch=context.current_branch)
    else:
        message = HISTORY_PROTECTED_MESSAGE.format(
            command=command, branch=context.current_branch
        )
    return message + HISTORY_GUIDANCE


def _names_other_history(command, args, context):
    """Return a block reason when a rebase or reset reads history that is not its own."""
    positionals, flags = _split_words(args, REBASE_VALUE_OPTIONS)
    if command == REBASE_COMMAND and any(
        word.split(OPTION_ASSIGNMENT, 1)[0] == REBASE_ONTO_OPTION for word in args
    ):
        return _history_reason(command, context)
    if command == RESET_COMMAND and not flags & RESET_MODE_OPTIONS:
        return None
    for reference in positionals:
        reason = _own_history_reason(command, reference, context)
        if reason is not None:
            return reason
    return None


def _check_history_arguments(command, args, context):
    """Return the block reason for a history command on a protected branch."""
    if command == COMMIT_COMMAND:
        return _history_reason(command, context)
    if set(args) & HISTORY_CONTROL_OPTIONS.get(command, frozenset()):
        return None
    if command in (REBASE_COMMAND, RESET_COMMAND):
        return _names_other_history(command, args, context)
    return _history_reason(command, context)


def check_history_change(invocation, context):
    """Return the reason to block a command that rewrites history, or None.

    It is a pure decision: it never calls git. It covers ``rebase``,
    ``cherry-pick``, ``reset``, ``commit``, ``revert`` and ``am`` while the
    current branch is protected. Safe forms stay allowed: sequence controls
    (``--abort``, ``--continue``...), a rebase or a reset with a mode that only
    uses the history of the branch itself, and a ``reset`` with no explicit mode
    (a known limit: it is ambiguous between a commit and a path). An unresolved
    invocation or an unknown current branch is blocked; with no branch to
    change it is allowed.
    """
    command = invocation.subcommand
    if command not in HISTORY_COMMANDS:
        return None
    if invocation.unresolved:
        return HISTORY_UNRESOLVED_MESSAGE.format(command=command) + HISTORY_GUIDANCE
    status = _classify_current_branch(context)
    if status == BRANCH_UNKNOWN:
        return HISTORY_UNKNOWN_BRANCH_MESSAGE.format(command=command) + HISTORY_GUIDANCE
    if status == BRANCH_UNPROTECTED:
        return None
    return _check_history_arguments(command, invocation.args, context)


def _short_branch(name):
    """Return ``name`` without the force prefix and the ``refs/heads/`` prefix."""
    name = name.lstrip(REFSPEC_FORCE_PREFIX)
    return name[len(BRANCH_REF_PREFIX) :] if name.startswith(BRANCH_REF_PREFIX) else name


def _option_value(args, options):
    """Return the word that follows the first of ``options`` in ``args``, or None."""
    for index, word in enumerate(args[:-1]):
        if word in options:
            return args[index + 1]
    return None


def _branch_targets(args):
    """Return the branch names a ``git branch`` call overwrites, or None if it moves none."""
    positionals, flags = _split_words(args, BRANCH_VALUE_OPTIONS)
    if flags & BRANCH_MOVE_OPTIONS:
        return positionals
    if flags & BRANCH_COPY_OPTIONS:
        return positionals[-1:]
    if flags & BRANCH_FORCE_OPTIONS:
        return positionals[:1]
    return None


def _force_create_targets(command, args):
    """Return the branch a forced ``checkout -B`` / ``switch -C`` resets, or None."""
    value = _option_value(args, FORCE_CREATE_OPTIONS[command])
    return None if value is None else [value]


def _fetch_targets(args):
    """Return the local branches a fetch overwrites with another source, or None."""
    positionals, _ = _split_words(args, FETCH_VALUE_OPTIONS)
    targets = []
    for refspec in positionals[1:]:
        if REFSPEC_SEPARATOR not in refspec:
            continue
        source, destination = refspec.rsplit(REFSPEC_SEPARATOR, 1)
        if _short_branch(source) != _short_branch(destination):
            targets.append(destination)
    return targets or None


def _pointer_targets(command, args):
    """Return the refs a command points somewhere else, or None if it moves none."""
    if command == BRANCH_COMMAND:
        return _branch_targets(args)
    if command == UPDATE_REF_COMMAND:
        positionals, _ = _split_words(args, UPDATE_REF_VALUE_OPTIONS)
        return positionals[:1]
    if command == FETCH_COMMAND:
        return _fetch_targets(args)
    return _force_create_targets(command, args)


def _pointer_reason(command, branch):
    """Return the block reason for moving the protected ``branch``."""
    return POINTER_MOVE_MESSAGE.format(command=command, branch=branch) + POINTER_GUIDANCE


def _check_pointer_target(command, target, context):
    """Return a block reason when moving ``target`` would move a protected branch."""
    if any(char in target for char in SHELL_EXPANSION_CHARS):
        return POINTER_UNRESOLVED_MESSAGE.format(command=command) + POINTER_GUIDANCE
    if target in HEAD_REFERENCES:
        status = _classify_current_branch(context)
        if status == BRANCH_UNKNOWN:
            return HISTORY_UNKNOWN_BRANCH_MESSAGE.format(command=command) + POINTER_GUIDANCE
        if status == BRANCH_PROTECTED:
            return _pointer_reason(command, context.current_branch)
        return None
    if is_protected(target, context.protected):
        return _pointer_reason(command, _short_branch(target))
    return None


def check_pointer_move(invocation, context):
    """Return the reason to block a shortcut that moves a protected branch, or None.

    It is a pure decision: it never calls git and it applies from any branch.
    It covers ``branch -f/-m/-c``, ``checkout -B``, ``switch -C``,
    ``update-ref`` and a ``fetch`` whose refspec writes another source into a
    protected branch. A call of those shapes that is unresolved, or whose
    target has a shell expansion, is blocked.
    """
    command = invocation.subcommand
    if command not in POINTER_COMMANDS:
        return None
    targets = _pointer_targets(command, invocation.args)
    if targets is None:
        return None
    if invocation.unresolved:
        return POINTER_UNRESOLVED_MESSAGE.format(command=command) + POINTER_GUIDANCE
    for target in targets:
        reason = _check_pointer_target(command, target, context)
        if reason is not None:
            return reason
    return None


def _starts_with(positionals, prefix):
    """Return True when the first positional words are exactly ``prefix``."""
    return tuple(positionals[: len(prefix)]) == prefix


def _skip_prefixes(words):
    """Return the index of the program: after assignments, wrappers and keywords."""
    index = 0
    skipping_options = False
    while index < len(words):
        word = words[index]
        if word in PREFIX_COMMANDS:
            skipping_options = True
        elif not (
            ASSIGNMENT_PATTERN.match(word)
            or (skipping_options and word.startswith(OPTION_PREFIX))
        ):
            break
        index += 1
    return index


def _names_merge_endpoint(text):
    """Return True when ``text`` names a merge endpoint or a merge mutation."""
    return bool(MERGE_ENDPOINT_PATTERN.search(text) or MERGE_MUTATION_PATTERN.search(text))


def _az_option_values(args, option):
    """Return the values given to ``option``; None stands for an option with no value."""
    values = []
    for index, word in enumerate(args):
        name, assigned, inline = word.partition(OPTION_ASSIGNMENT)
        if name != option:
            continue
        following = args[index + 1] if index + 1 < len(args) else None
        if assigned:
            values.append(inline)
        elif following is not None and not following.startswith(OPTION_PREFIX):
            values.append(following)
        else:
            values.append(None)
    return values


def _az_completes_pull_request(args):
    """Return True when ``az repos pr`` arguments complete or auto-complete the PR."""
    statuses = _az_option_values(args, AZ_STATUS_OPTION)
    if any(value is not None and value.lower() == AZ_COMPLETED_STATUS for value in statuses):
        return True
    flags = _az_option_values(args, AZ_AUTO_COMPLETE_OPTION)
    return any(value is None or value.lower() not in AZ_FALSE_VALUES for value in flags)


def _program_merges(program, args, text):
    """Return True when ``program args`` merges a pull request; ``text`` is the call text."""
    if program == GH_PROGRAM:
        positionals, flags = _split_words(args, GH_VALUE_OPTIONS)
        if _starts_with(positionals, GH_MERGE_PREFIX):
            return DISABLE_AUTO_MERGE_OPTION not in flags
        return _starts_with(positionals, API_PREFIX) and _names_merge_endpoint(text)
    if program == GLAB_PROGRAM:
        positionals, _ = _split_words(args, GLAB_VALUE_OPTIONS)
        if any(_starts_with(positionals, prefix) for prefix in GLAB_MERGE_PREFIXES):
            return True
        return _starts_with(positionals, API_PREFIX) and _names_merge_endpoint(text)
    if program == AZ_PROGRAM:
        positionals, _ = _split_words(args, AZ_VALUE_OPTIONS)
        if any(_starts_with(positionals, prefix) for prefix in AZ_PULL_REQUEST_PREFIXES):
            return _az_completes_pull_request(args)
        return False
    return program in HTTP_PROGRAMS and _names_merge_endpoint(text)


def _words_merge(words, tail=None):
    """Return True when one command (already split into words) merges a pull request.

    ``tail`` is the raw text from the start of the command; it lets the endpoint
    check see a query that the crude segmentation of a complex command cut.
    """
    index = _skip_prefixes(words)
    if index >= len(words):
        return False
    program = os.path.basename(words[index])
    args = words[index + 1 :]
    if program in SHELL_PROGRAMS:
        nested = " ".join(arg for arg in args if not arg.startswith(OPTION_PREFIX))
        return _text_merges(nested)
    text = " ".join(words[index:]) if tail is None else tail
    return _program_merges(program, args, text)


def _sweep_merges(text):
    """Return True when a complex command has a segment that merges a pull request.

    The text is cut at every separator, group or substitution without reading
    quotes, and each piece is checked as a command of its own. It prefers a
    false positive to a miss.
    """
    plain = text.replace(LINE_CONTINUATION, EMPTY).translate(QUOTE_REMOVAL_TABLE)
    start = 0
    for boundary in list(SEGMENT_BOUNDARY_PATTERN.finditer(plain)) + [None]:
        end = len(plain) if boundary is None else boundary.start()
        if _words_merge(plain[start:end].split(), plain[start:]):
            return True
        start = end if boundary is None else boundary.end()
    return False


def _text_merges(text):
    """Return True when the shell text merges a pull request."""
    segments = _split_simple(text)
    if segments is None:
        return _sweep_merges(text)
    return any(_words_merge(words) for _, words in segments)


def check_pull_request_merge(command):
    """Return the reason to block a pull request or merge request merge, or None.

    It looks for ``gh``, ``glab``, ``az``, ``curl``, ``wget``, ``http`` and
    ``xh`` in command position (after assignments, wrappers and ``bash -c``) and
    never reads the target branch. It blocks ``gh pr merge`` (except
    ``--disable-auto``), ``glab mr merge``, ``az repos pr`` calls that complete
    or auto-complete, and any call to a merge endpoint or GraphQL merge
    mutation. Text that is only an argument (``grep``, ``echo``, a commit
    message) is not a command and is allowed. A command that is not simple is
    swept in a wider way and may produce a false positive. Non-string input is
    allowed.
    """
    if not isinstance(command, str):
        return None
    return PULL_REQUEST_MERGE_MESSAGE if _text_merges(command) else None


def is_merge_tool(tool_name):
    """Return True for an MCP tool whose name contains ``merge``, in any case.

    A false positive such as ``mcp__pdf__merge_files`` is accepted on purpose.
    """
    return (
        isinstance(tool_name, str)
        and tool_name.startswith(MCP_TOOL_PREFIX)
        and MERGE_WORD in tool_name.lower()
    )


PUSH_COMMAND = "push"
PAYLOAD_TOOL_NAME = "tool_name"
PAYLOAD_TOOL_INPUT = "tool_input"
PAYLOAD_COMMAND = "command"
PAYLOAD_CWD = "cwd"
ALLOW_EXIT_CODE = 0
BLOCK_EXIT_CODE = 2
GIT_BUDGET_SECONDS = 6
TIMEOUT_KEYWORD = "timeout"
BLOCKED_PREFIX = "Bloqueado por el harness: "
MCP_MERGE_MESSAGE = (
    "S-04: la herramienta '{tool}' hace merge de un pull request o merge request"
    " y está bloqueada. Aún se pueden crear y ver; el merge lo realiza una persona."
)
UNEXPECTED_ERROR_MESSAGE = (
    "S-04: este comando menciona git, una herramienta de pull request o un"
    " merge y no se pudo analizar, por lo que se bloquea. Divídalo en comandos"
    " simples (una llamada a git por comando) e inténtelo de nuevo."
)
UNRESOLVED_SUBCOMMAND_MESSAGE = (
    "S-04: no se puede leer esta llamada a git a partir del comando: falta el"
    " subcomando, contiene una variable o el comando es demasiado complejo para"
    " analizarlo."
)
UNRESOLVED_ADVICE = (
    " Para que el comando sea legible: ejecute una llamada a git por"
    " comando; use '&&' en lugar de un salto de línea; escriba '@{u}' entre"
    " comillas ('@{u}'); abra un heredoc con un delimitador entre comillas"
    " (<<'EOF'); no ponga asignaciones de variables antes de git (por ejemplo"
    " GIT_EDITOR=true git rebase --continue); y en una llamada a 'gh pr' guarde"
    " el texto en un archivo y use '--body-file <archivo>'."
)
SENSITIVE_MENTION_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])(?:git|gh|glab|az|curl|wget)(?![A-Za-z0-9_])|merge", re.IGNORECASE
)


class _BudgetedRunner:
    """Runner wrapper that keeps every git call inside one shared time budget.

    The timeout of each call is cut to what is left of the budget. Once the
    budget is spent the call is not made and a ``TimeoutExpired`` is raised,
    which the state queries report as a failure (the rules then fail closed).
    """

    def __init__(self, runner, clock, budget=GIT_BUDGET_SECONDS):
        self._runner = runner
        self._clock = clock
        self._deadline = clock() + budget

    def __call__(self, command, **kwargs):
        remaining = self._deadline - self._clock()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(command, 0)
        kwargs[TIMEOUT_KEYWORD] = min(kwargs.get(TIMEOUT_KEYWORD, remaining), remaining)
        return self._runner(command, **kwargs)


class _LazyContext:
    """Git state of one folder that is queried only when a rule reads it.

    It has the same attributes as ``GitContext``. Each query runs at most once.
    """

    def __init__(self, directory, protected, runner):
        self._directory = directory
        self._runner = runner
        self.protected = protected

    @functools.cached_property
    def current_branch(self):
        """Return the current branch or a state constant."""
        return resolve_current_branch(self._directory, self._runner)

    @functools.cached_property
    def remotes(self):
        """Return the remote names, empty when git failed."""
        return list_remotes(self._directory, self._runner)

    @functools.cached_property
    def upstream(self):
        """Return the upstream of the current branch or None."""
        return resolve_upstream(self._directory, self._runner)


def _is_sensitive_subcommand(subcommand):
    """Return True when the subcommand is missing or has a ``$`` or a backtick."""
    return subcommand is None or any(char in subcommand for char in SHELL_EXPANSION_CHARS)


def _check_named_rule(invocation, context):
    """Return the reason given by the rule of the invocation's own subcommand, or None."""
    command = invocation.subcommand
    if command == PUSH_COMMAND:
        return check_push(invocation, context)
    if command == MERGE_COMMAND:
        return check_merge(invocation, context)
    if command == PULL_COMMAND:
        return check_pull(invocation, context)
    if command in HISTORY_COMMANDS:
        return check_history_change(invocation, context)
    if command in POINTER_COMMANDS:
        return check_pointer_move(invocation, context)
    return None


def _check_every_rule(invocation, context):
    """Return the first reason from any rule, as if every sensitive subcommand were meant."""
    for command in (PUSH_COMMAND, MERGE_COMMAND, PULL_COMMAND) + tuple(
        sorted(HISTORY_COMMANDS | POINTER_COMMANDS)
    ):
        reason = _check_named_rule(invocation._replace(subcommand=command), context)
        if reason is not None:
            return reason
    return None


def _check_unresolved(invocation, protected):
    """Return the reason for a call whose folder is unknown, without asking git."""
    if _is_sensitive_subcommand(invocation.subcommand):
        reason = UNRESOLVED_SUBCOMMAND_MESSAGE
    else:
        reason = _check_named_rule(invocation, GitContext(UNKNOWN, protected, [], None))
    return None if reason is None else reason + UNRESOLVED_ADVICE


def _check_invocation(invocation, contexts, protected, runner):
    """Return the reason to block one git call, or None.

    ``contexts`` caches the lazy git state of each folder for the whole command.
    """
    if invocation.unresolved:
        return _check_unresolved(invocation, protected)
    if invocation.subcommand is None:
        return None
    if invocation.directory not in contexts:
        contexts[invocation.directory] = _LazyContext(invocation.directory, protected, runner)
    context = contexts[invocation.directory]
    if _is_sensitive_subcommand(invocation.subcommand):
        return _check_every_rule(invocation, context)
    return _check_named_rule(invocation, context)


def _decide(payload, environ, runner):
    """Return the reason to block the tool call described by ``payload``, or None."""
    tool_name = payload.get(PAYLOAD_TOOL_NAME)
    if is_merge_tool(tool_name):
        return MCP_MERGE_MESSAGE.format(tool=tool_name)
    command = _payload_command(payload)
    if command is None:
        return None
    reason = check_pull_request_merge(command)
    if reason is not None:
        return reason
    cwd = payload.get(PAYLOAD_CWD)
    folder = cwd if isinstance(cwd, str) and cwd else os.getcwd()
    protected = load_protected_branches(environ)
    contexts = {}
    for invocation in find_git_invocations(command, folder):
        reason = _check_invocation(invocation, contexts, protected, runner)
        if reason is not None:
            return reason
    return None


def _payload_command(payload):
    """Return the shell command of the payload, or None when it has none."""
    tool_input = payload.get(PAYLOAD_TOOL_INPUT)
    command = tool_input.get(PAYLOAD_COMMAND) if isinstance(tool_input, dict) else None
    return command if isinstance(command, str) else None


def _read_payload(stdin):
    """Return the payload read from ``stdin`` as a dict, or None when it is not one."""
    try:
        payload = json.load(stdin)
    except (ValueError, OSError):
        return None
    return payload if isinstance(payload, dict) else None


def main(stdin=None, environ=None, runner=subprocess.run, clock=time.monotonic):
    """Decide on one PreToolUse call and return the exit code of the hook.

    The payload comes from ``stdin``: anything that is not a JSON object is
    allowed. Code 2 plus a message on stderr blocks the call; code 0 allows it.
    An unexpected error blocks only a command that mentions git, a pull request
    tool or a merge; any other call is allowed.
    """
    stdin = sys.stdin if stdin is None else stdin
    environ = os.environ if environ is None else environ
    payload = _read_payload(stdin)
    if payload is None:
        return ALLOW_EXIT_CODE
    try:
        reason = _decide(payload, environ, _BudgetedRunner(runner, clock))
    except Exception:
        command = _payload_command(payload)
        sensitive = command is not None and SENSITIVE_MENTION_PATTERN.search(command)
        reason = UNEXPECTED_ERROR_MESSAGE if sensitive else None
    if reason is None:
        return ALLOW_EXIT_CODE
    print(BLOCKED_PREFIX + reason, file=sys.stderr)
    return BLOCK_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main())
