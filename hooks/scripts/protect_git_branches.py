#!/usr/bin/env python3
"""Shell command parser for the S-04 hook that protects git branches.

This module only understands shell commands: it splits a command line into
segments (respecting quotes), strips wrappers such as ``sudo`` or ``env``,
follows ``cd`` and ``git -C`` and reports every git invocation together with
the directory where it would run. It does not decide whether an invocation is
allowed. Anything that cannot be known statically (variables, command
substitution, ``GIT_DIR`` overrides) is reported as unresolved so that callers
can fail closed. The functions never raise on malformed input.
"""

import collections
import os
import re
import shlex

GIT_BINARY = "git"
CD_COMMAND = "cd"
EXPORT_COMMAND = "export"
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
WRAPPERS = frozenset({"sudo", "env", "command", "time", "nohup", "exec", "nice"})
WRAPPER_VALUE_OPTIONS = frozenset({"-u", "-g", "-n"})
GIT_LOCATION_VARIABLES = frozenset({"GIT_DIR", "GIT_WORK_TREE"})

PUNCTUATION_CHARS = "();<>|&`\n"
INLINE_WHITESPACE = " \t\r"
REDIRECT_CHARS = "<>"
BACKTICK = "`"
EXPANSION_CHARS = "$`"
HOME_PREFIX = "~"
PREVIOUS_DIRECTORY = "-"
OPTION_PREFIX = "-"
CLOSING_QUOTES = ("", '"', "'")

ASSIGNMENT_PATTERN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")
SHELL_COMMAND_FLAG_PATTERN = re.compile(r"^-[A-Za-z]*c[A-Za-z]*$")

GIT_CHANGE_DIRECTORY_OPTION = "-C"
GIT_VALUE_OPTIONS = frozenset({"-c", "--namespace", "--super-prefix", "--config-env"})
GIT_LOCATION_OPTIONS = frozenset({"--git-dir", "--work-tree"})
GIT_LOCATION_OPTION_PREFIXES = ("--git-dir=", "--work-tree=")

GitInvocation = collections.namedtuple(
    "GitInvocation", ["subcommand", "args", "directory", "unresolved"]
)


class _ShellState:
    """Mutable view of the shell while walking a command: cwd and git env."""

    def __init__(self, directory, tainted):
        self.directory = directory
        self.tainted = tainted


def _read_tokens(command):
    """Tokenize a command with shlex, keeping shell punctuation as tokens."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=PUNCTUATION_CHARS)
    lexer.whitespace = INLINE_WHITESPACE
    lexer.whitespace_split = True
    return list(lexer)


def _tokenize(command):
    """Tokenize tolerating unbalanced quotes by closing them, then by splitting."""
    for suffix in CLOSING_QUOTES:
        try:
            return _read_tokens(command + suffix)
        except ValueError:
            continue
    return command.split()


def _is_punctuation(token):
    """Return True when the token is made only of shell punctuation."""
    return all(char in PUNCTUATION_CHARS for char in token)


def split_segments(command):
    """Split a shell command into segments of tokens.

    Separators (``&&``, ``||``, ``;``, ``|``, ``&``, newlines, parentheses,
    ``$(`` and backticks) end a segment; separators inside quotes do not.
    Redirections are dropped with their target. A backtick leaves a marker
    token in the segment it closes so that substitutions stay detectable.
    """
    if not isinstance(command, str):
        return []
    segments = []
    current = []
    skip_next = False
    for token in _tokenize(command):
        if skip_next:
            skip_next = False
            continue
        if not _is_punctuation(token):
            current.append(token)
            continue
        if any(char in token for char in REDIRECT_CHARS):
            skip_next = True
            continue
        if BACKTICK in token:
            current.append(BACKTICK)
        segments.append(current)
        current = []
    segments.append(current)
    return [segment for segment in segments if segment]


def _has_expansion(text):
    """Return True when the text contains a shell expansion marker."""
    return any(char in text for char in EXPANSION_CHARS)


def _resolve(directory, target):
    """Return the absolute directory for target, or None when it is unknown."""
    if target.startswith(HOME_PREFIX) or target == PREVIOUS_DIRECTORY:
        return None
    if _has_expansion(target):
        return None
    if os.path.isabs(target):
        return os.path.normpath(target)
    if directory is None:
        return None
    return os.path.normpath(os.path.join(directory, target))


def _change_directory(directory, args):
    """Return the directory after a ``cd`` with the given arguments."""
    targets = [
        arg for arg in args if not arg.startswith(OPTION_PREFIX) or arg == PREVIOUS_DIRECTORY
    ]
    if not targets:
        return None
    return _resolve(directory, targets[0])


def _assignment_name(token):
    """Return the variable name of a ``NAME=value`` token, or None."""
    match = ASSIGNMENT_PATTERN.match(token)
    return match.group(1) if match else None


def _shell_script(args):
    """Return the script passed to a shell with ``-c``, or None."""
    for index, arg in enumerate(args):
        if SHELL_COMMAND_FLAG_PATTERN.match(arg):
            return args[index + 1] if index + 1 < len(args) else None
        if not arg.startswith(OPTION_PREFIX):
            return None
    return None


def _parse_git(args, state, tainted):
    """Build the invocation for the arguments that follow ``git``."""
    directory = state.directory
    unresolved = tainted
    index = 0
    while index < len(args) and args[index].startswith(OPTION_PREFIX):
        option = args[index]
        step = 1
        if option == GIT_CHANGE_DIRECTORY_OPTION:
            step = 2
            target = args[index + 1] if index + 1 < len(args) else None
            directory = None if target is None else _resolve(directory, target)
        elif option in GIT_VALUE_OPTIONS:
            step = 2
        elif option in GIT_LOCATION_OPTIONS:
            step = 2
            unresolved = True
        elif option.startswith(GIT_LOCATION_OPTION_PREFIXES):
            unresolved = True
        index += step
    remaining = args[index:]
    subcommand = remaining[0] if remaining else None
    rest = remaining[1:]
    unresolved = unresolved or directory is None or any(_has_expansion(arg) for arg in remaining)
    return GitInvocation(subcommand, rest, directory, unresolved)


def _skip_wrapper_options(tokens, index):
    """Return the index after the options of a wrapper such as ``sudo -u x``."""
    while index < len(tokens) and tokens[index].startswith(OPTION_PREFIX):
        takes_value = tokens[index] in WRAPPER_VALUE_OPTIONS
        index += 2 if takes_value else 1
    return index


def _walk_segment(tokens, state, results):
    """Process one segment, updating the shell state and collecting git calls."""
    index = 0
    local_taint = False
    while index < len(tokens):
        name = _assignment_name(tokens[index])
        if name is not None:
            local_taint = local_taint or name in GIT_LOCATION_VARIABLES
            index += 1
        elif os.path.basename(tokens[index]) in WRAPPERS:
            index = _skip_wrapper_options(tokens, index + 1)
        else:
            break
    if index >= len(tokens):
        state.tainted = state.tainted or local_taint
        return
    command = os.path.basename(tokens[index])
    args = tokens[index + 1 :]
    if command == CD_COMMAND:
        state.directory = _change_directory(state.directory, args)
    elif command == EXPORT_COMMAND:
        exported = (_assignment_name(arg) for arg in args)
        state.tainted = state.tainted or any(name in GIT_LOCATION_VARIABLES for name in exported)
    elif command in SHELLS:
        script = _shell_script(args)
        if script is not None:
            nested = _ShellState(state.directory, state.tainted)
            results.extend(_scan(script, nested))
    elif command == GIT_BINARY:
        results.append(_parse_git(args, state, state.tainted or local_taint))


def _scan(command, state):
    """Return the git invocations found in a command, in order of appearance."""
    results = []
    for segment in split_segments(command):
        _walk_segment(segment, state, results)
    return results


def find_git_invocations(command, cwd):
    """Return every git invocation in a shell command as ``GitInvocation``.

    ``directory`` is the effective folder (payload ``cwd``, earlier ``cd`` and
    ``git -C`` options); ``unresolved`` is True when the folder or an argument
    cannot be known statically. Non-string input yields an empty list.
    """
    if not isinstance(command, str):
        return []
    known = isinstance(cwd, str) and os.path.isabs(cwd)
    directory = os.path.normpath(cwd) if known else None
    return _scan(command, _ShellState(directory, False))
