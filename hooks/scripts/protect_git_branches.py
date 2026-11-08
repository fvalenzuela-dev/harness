#!/usr/bin/env python3
"""Shell command reader for the S-04 hook that protects git branches.

The reader works on two levels and prefers a false positive to a miss:

* A precise pass understands only *simple* commands: plain words, quotes with
  no expansion, ``cd``, ``git`` with ``-C`` / ``-c`` and the separators ``&&``,
  ``||``, ``;`` and ``|``. It reports each git call with its real folder.
* A wide sweep reads the raw text, ignoring quotes and shell syntax, and
  reports every place where the word ``git`` shows up. Those calls always come
  with ``unresolved`` set to True and no folder.

When a command is not simple for any reason, only the wide sweep is used. The
functions never raise on malformed input.
"""

import collections
import os
import re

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
CHANGE_DIRECTORY_OPTION = "-C"
CONFIG_OPTION = "-c"
LINE_CONTINUATION = "\\\n"
EMPTY = ""
NOT_FOUND = -1
CD_WORD_COUNT = 2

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
        "eval",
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
COMMAND_RUNNING_SUBCOMMANDS = frozenset(
    {"rebase", "bisect", "submodule", "filter-branch", "difftool", "mergetool"}
)
RIPGREP_EXECUTING_OPTIONS = ("--pre", "--hostname-bin")
FORBIDDEN_OUTSIDE_QUOTES = frozenset("(){}<>$`\n\r")
FORBIDDEN_INSIDE_DOUBLE_QUOTES = frozenset("$`")
GLOB_CHARS = frozenset("*?[")
HIDDEN_COMMAND_CONFIG_PREFIXES = ("alias.", "include.", "includeif.")
GLOBAL_VALUE_OPTIONS = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
)
QUOTE_REMOVAL_TABLE = str.maketrans("", "", "'\"\\")

ASSIGNMENT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
GIT_WORD_PATTERN = re.compile(r"(?<![\w.\-])git(?:-(\w[\w\-]*))?(?!\w)", re.IGNORECASE)
NEXT_WORD_PATTERN = re.compile(r"[ \t]*([^\s;&|()<>`]+)")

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
    separator = None
    index = 0
    while index < len(command):
        char = command[index]
        if (char in BLANKS or char in SEPARATOR_CHARS) and in_word:
            words.append(EMPTY.join(word))
            word, in_word = [], False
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
        elif char in FORBIDDEN_OUTSIDE_QUOTES or (char == HASH and not in_word):
            return None
        elif char == SINGLE_QUOTE:
            end = command.find(SINGLE_QUOTE, index + 1)
            if end == NOT_FOUND:
                return None
            word.append(command[index + 1 : end])
            in_word, index = True, end + 1
        elif char == DOUBLE_QUOTE:
            quoted = _read_double_quoted(command, index)
            if quoted is None:
                return None
            word.append(quoted[0])
            in_word, index = True, quoted[1]
        elif char == BACKSLASH:
            following = command[index + 1 : index + 2]
            if following in (NEWLINE, EMPTY):
                return None
            word.append(following)
            in_word, index = True, index + 2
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


def _read_git(words, directory):
    """Read the words after ``git``; return a ``GitInvocation`` or None."""
    index = 0
    while index < len(words) and words[index].startswith(OPTION_PREFIX):
        option = words[index]
        if option not in (CHANGE_DIRECTORY_OPTION, CONFIG_OPTION) or index + 1 >= len(words):
            return None
        value = words[index + 1]
        if option == CHANGE_DIRECTORY_OPTION:
            directory = _resolve(directory, value)
        elif value.lower().startswith(HIDDEN_COMMAND_CONFIG_PREFIXES) or _mentions_git(value):
            return None
        index += 2
    subcommand = words[index] if index < len(words) else None
    args = words[index + 1 :]
    if subcommand in COMMAND_RUNNING_SUBCOMMANDS and any(_mentions_git(arg) for arg in args):
        return None
    return GitInvocation(subcommand, args, directory, directory is None)


def _is_harmless(words):
    """Return True when a segment that is neither ``cd`` nor ``git`` hides no git."""
    head = words[0]
    if head in INERT_COMMANDS:
        return head != RIPGREP_COMMAND or not any(
            arg.startswith(RIPGREP_EXECUTING_OPTIONS) for arg in words
        )
    if head in SHELL_STATE_COMMANDS or ASSIGNMENT_PATTERN.match(head):
        return False
    return not any(_mentions_git(word) for word in words)


def _precise_pass(command, cwd):
    """Return the invocations of a simple command, or None if it is not simple."""
    segments = _split_simple(command)
    if segments is None:
        return None
    directory = os.path.normpath(cwd) if isinstance(cwd, str) and os.path.isabs(cwd) else None
    changed_directory = False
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
        elif not _is_harmless(words):
            return None
    return found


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
        for invocation in _sweep_text(text):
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
