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

Finally it holds the pure decision for ``git push`` (``check_push``): it never
calls git, it only reads an invocation and a ``GitContext``.
"""

import collections
import fnmatch
import os
import re
import subprocess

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
CHANGE_DIRECTORY_OPTION = "-C"
CONFIG_OPTION = "-c"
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
    " Pushing to work branches and opening a pull request (or merge request) are"
    " allowed; the merge into a protected branch is done by a person."
)
PUSH_PROTECTED_MESSAGE = "S-04: this push would update the protected branch '{branch}'."
PUSH_ALL_MESSAGE = (
    "S-04: 'git push --all' and 'git push --mirror' are blocked because they update"
    " every branch, protected ones included."
)
PUSH_AUTO_MERGE_MESSAGE = (
    "S-04: the push option '{option}' asks the server to auto-merge the merge request."
)
PUSH_UNKNOWN_BRANCH_MESSAGE = (
    "S-04: this push does not name a branch and the current branch could not be"
    " determined. Name an explicit work branch, for example"
    " 'git push origin <work-branch>'."
)
PUSH_UNRESOLVED_MESSAGE = (
    "S-04: the folder or the branch of this push cannot be determined from the"
    " command. Use a literal path and a literal branch name."
)
PUSH_UPSTREAM_MESSAGE = (
    "S-04: this push has no branch name and the upstream of the current branch is"
    " the protected branch '{branch}'."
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
NO_UPSTREAM_TEXT = "not set"
MERGE_GUIDANCE = (
    " Updating a work branch with a protected branch (for example 'git merge main'"
    " on a work branch) is allowed, and so is updating a protected branch from its"
    " own remote; the merge into a protected branch is done by a person."
)
MERGE_PROTECTED_MESSAGE = (
    "S-04: this git {command} would bring changes other than the remote copy of"
    " '{branch}' into the protected branch '{branch}'."
)
MERGE_UNKNOWN_BRANCH_MESSAGE = (
    "S-04: the current branch could not be determined, so this git {command}"
    " cannot be checked. Switch to a work branch first."
)
MERGE_UNRESOLVED_MESSAGE = (
    "S-04: the folder of this git {command} cannot be determined from the"
    " command. Use a literal path."
)
MERGE_UPSTREAM_MESSAGE = (
    "S-04: this git {command} names no branch and the upstream of '{branch}' is"
    " {upstream}, not the remote copy of '{branch}'."
)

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


def _read_message_heredoc(words, command, start):
    """Return the heredoc read at ``start`` when it is the value of ``git -m``, or None."""
    if len(words) > 1 and words[0] == GIT_COMMAND and words[-1] in MESSAGE_OPTIONS:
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
        return _protected_reason(PULL_COMMAND, context)
    if not branches:
        return _upstream_reason(PULL_COMMAND, context)
    if all(branch == context.current_branch for branch in branches):
        return None
    return _protected_reason(PULL_COMMAND, context)
