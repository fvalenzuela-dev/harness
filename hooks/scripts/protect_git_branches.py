#!/usr/bin/env python3
"""Shell command parser for the S-04 hook that protects git branches.

This module only understands shell commands: it splits a command line into
segments (respecting quotes), strips wrappers such as ``sudo`` or ``env``,
follows ``cd`` and ``git -C`` and reports every git invocation together with
the directory where it would run. It does not decide whether an invocation is
allowed. Anything that cannot be known statically (variables, command
substitution, ``GIT_DIR`` overrides, wrapper options it does not know) is
reported as unresolved so that callers can fail closed: an invocation is either
detected with the right directory or flagged as unresolved, never missed or
placed in a wrong directory. The functions never raise on malformed input.
"""

import collections
import os
import re

GIT_BINARY = "git"
GIT_COMMAND_PREFIX = "git-"
CD_COMMANDS = frozenset({"cd", "pushd"})
POPD_COMMAND = "popd"
EVAL_COMMAND = "eval"
ENVIRONMENT_SETTERS = frozenset({"export", "declare", "typeset", "local", "readonly"})
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh", "ash", "fish", "csh", "tcsh"})
SHELL_VALUE_OPTIONS = frozenset({"-o", "-O", "+o", "+O", "--rcfile", "--init-file"})
SHELL_VALUE_LETTERS = "oO"
GIT_ENVIRONMENT_VARIABLES = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_EXEC_PATH",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_PARAMETERS",
        "GIT_CONFIG_GLOBAL",
        "GIT_CONFIG_SYSTEM",
    }
)

NEGATION = "!"
OPEN_BRACE = "{"
DONE_WORD = "done"
LOOP_WORDS = frozenset({"for", "while", "until", "select"})
DIRECTORY_CHANGERS = CD_COMMANDS | frozenset({POPD_COMMAND})
CASE_WORD = "case"
ESAC_WORD = "esac"
FUNCTION_WORD = "function"
COPROC_WORD = "coproc"
LIST_NESTING_WORDS = frozenset({OPEN_BRACE, "if", "while", "until", "for", "select", CASE_WORD})
LIST_RESTARTING_WORDS = frozenset({"then", "elif", "else", "do"})
LIST_CLOSING_WORDS = frozenset({"}", "fi", DONE_WORD, ESAC_WORD})
RESERVED_WORDS = frozenset(
    {
        OPEN_BRACE,
        "}",
        NEGATION,
        "if",
        "then",
        "elif",
        "else",
        "fi",
        "do",
        DONE_WORD,
        "while",
        "until",
        "for",
        "select",
        CASE_WORD,
        ESAC_WORD,
        FUNCTION_WORD,
        COPROC_WORD,
    }
)

BACKSLASH = "\\"
SINGLE_QUOTE = "'"
DOUBLE_QUOTE = '"'
NEWLINE = "\n"
DOLLAR = "$"
BACKTICK = "`"
OPEN_PAREN = "("
CLOSE_PAREN = ")"
SUBSTITUTION_START = "$("
DOUBLE_QUOTE_ESCAPABLE = '$`"\\'
INLINE_WHITESPACE = " \t\r"
REDIRECT_CHARS = "<>"
EXPANSION_CHARS = "$`"
GLOB_CHARS = "*?[{"
NOT_FOUND = -1
OPERATORS = (
    "&>>",
    "<<<",
    ";;&",
    "|&",
    "&&",
    "||",
    ";;",
    ";&",
    ">>",
    "<<",
    ">&",
    "<&",
    "&>",
    "<>",
    ">|",
    ";",
    "&",
    "|",
    OPEN_PAREN,
    CLOSE_PAREN,
    "<",
    ">",
    NEWLINE,
    BACKTICK,
)
AND_OPERATOR = "&&"
OR_OPERATOR = "||"
BACKGROUND_OPERATOR = "&"
PIPE_OPERATORS = frozenset({"|", "|&"})
CONTINUING_OPERATORS = frozenset({AND_OPERATOR}) | PIPE_OPERATORS

HOME_PREFIX = "~"
UNKNOWN_PATH_PREFIXES = (HOME_PREFIX, "+")
PREVIOUS_DIRECTORY = "-"
OPTION_PREFIX = "-"
SHELL_OPTION_PREFIXES = ("-", "+")
LONG_OPTION_PREFIX = "--"
OPTIONS_END = "--"
ASSIGNMENT_SIGN = "="
ARGUMENT_SEPARATOR = " "
CLOSING_QUOTES = ("", '"', "'")

ASSIGNMENT_PATTERN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")
SHELL_COMMAND_FLAG_PATTERN = re.compile(r"^-[A-Za-z]*c[A-Za-z]*$")
DESCRIPTOR_PATTERN = re.compile(r"^[0-9]+$")
NUMERIC_OPTION_PATTERN = re.compile(r"^-[0-9]+$")

GIT_CHANGE_DIRECTORY_OPTION = "-C"
GIT_VALUE_OPTIONS = frozenset({"-c", "--namespace", "--super-prefix", "--config-env"})
GIT_LOCATION_OPTIONS = frozenset({"--git-dir", "--work-tree"})
GIT_LOCATION_OPTION_PREFIXES = ("--git-dir=", "--work-tree=")
GIT_CONFIG_ENV_PREFIX = "--config-env="
GIT_CONFIG_PREFIXES_THAT_HIDE_COMMANDS = ("alias.", "include.", "includeif.")

GitInvocation = collections.namedtuple(
    "GitInvocation", ["subcommand", "args", "directory", "unresolved"]
)
GitInvocation.__doc__ = """One git call found in a shell command.

    ``subcommand`` is the first word after the global options (or None) and
    ``args`` the words that follow it. ``directory`` is the absolute folder
    where git runs, or None when it cannot be known. ``unresolved`` is True when
    the folder, the arguments or the git environment cannot be known statically.

    A subcommand that contains ``$`` or a backtick (``git $(echo merge) x`` gives
    ``$``) is not the real subcommand: callers must treat it as sensitive, and
    such an invocation always comes with ``unresolved`` set to True.
    """

_Token = collections.namedtuple("_Token", ["text", "is_operator", "nested", "quoted"])
_Event = collections.namedtuple("_Event", ["operator", "words", "nested"])
_Saved = collections.namedtuple(
    "_Saved", ["directory", "pending_cd", "list_start", "case_depth", "is_backtick"]
)
_Prefix = collections.namedtuple(
    "_Prefix", ["index", "directory", "tainted", "forced", "opaque", "negated"]
)
_Position = collections.namedtuple("_Position", ["piped", "conditional"])
_WrapperSpec = collections.namedtuple(
    "_WrapperSpec", ["flags", "values", "chdir", "positionals", "adds_arguments"]
)


def _spec(flags="", values="", chdir="", positionals=0, adds_arguments=False):
    """Build a wrapper specification from space separated option lists."""
    return _WrapperSpec(
        frozenset(flags.split()),
        frozenset(values.split()),
        frozenset(chdir.split()),
        positionals,
        adds_arguments,
    )


WRAPPER_SPECS = {
    "sudo": _spec(
        flags="-A -B -b -E -e -H -i -K -k -l -n -P -S -V -v --background --login "
        "--non-interactive --preserve-env --set-home --stdin",
        values="-C -g -h -p -R -r -T -t -U -u --group --host --prompt --role --type --user",
        chdir="-D --chdir",
    ),
    "doas": _spec(flags="-L -n -s", values="-a -C -u"),
    "env": _spec(
        flags="- -i -0 -v --ignore-environment --null --debug",
        values="-u --unset",
        chdir="-C --chdir",
    ),
    "command": _spec(flags="-p"),
    "builtin": _spec(),
    "busybox": _spec(),
    "time": _spec(flags="-p -v -a", values="-f -o --format --output"),
    "nohup": _spec(),
    "exec": _spec(flags="-c -l", values="-a"),
    "nice": _spec(values="-n --adjustment"),
    "timeout": _spec(
        flags="-v --foreground --preserve-status --verbose",
        values="-s -k --signal --kill-after",
        positionals=1,
    ),
    "xargs": _spec(
        flags="-0 -r -t -p -x -o --null --no-run-if-empty --verbose --interactive --open-tty",
        values="-I -n -P -d -a -L -s -E --max-args --max-procs --delimiter --arg-file "
        "--max-lines --max-chars --eof",
        adds_arguments=True,
    ),
    "stdbuf": _spec(values="-i -o -e --input --output --error"),
    "setsid": _spec(flags="-c -f -w --ctty --fork --wait"),
    "ionice": _spec(
        flags="-t --ignore",
        values="-c -n -p -P -u --class --classdata --pid --pgid --uid",
    ),
}
TRANSPARENT_WRAPPERS = frozenset({"command", "builtin", "time"})
COMMAND_TARGETS = frozenset({GIT_BINARY, EVAL_COMMAND}) | SHELLS | frozenset(WRAPPER_SPECS)


class _ShellState:
    """Mutable view of the shell while walking a command.

    Tracks the working directory, whether the git environment is tainted, the
    scopes opened by parentheses and backticks and whether the last ``cd`` is
    still waiting to be confirmed by an ``&&`` chain.
    """

    def __init__(self, directory, tainted):
        self.directory = directory
        self.tainted = tainted
        self.pending_cd = False
        self.list_start = directory
        self.case_depth = 0
        self.saved = []
        self.lists = []


class _Lexer:
    """Single pass shell lexer: words with quotes resolved, and operators.

    Unlike ``shlex`` it never treats ``#`` as a comment, keeps track of
    substitutions inside double quotes and drops the file descriptor digit that
    touches a redirection (``2>&1``).
    """

    def __init__(self, command):
        self.command = command
        self.tokens = []
        self.text = []
        self.nested = []
        self.in_word = False
        self.quoted = False
        self.word_end = NOT_FOUND

    def run(self):
        """Return the tokens of the command or raise ValueError if malformed."""
        index = 0
        while index < len(self.command):
            index = self._step(index)
        self._flush(len(self.command))
        return self.tokens

    def _step(self, index):
        """Consume the construct that starts at index and return the next index."""
        char = self.command[index]
        if char in INLINE_WHITESPACE:
            self._flush(index)
            return index + 1
        if char == BACKSLASH:
            return self._read_escape(index)
        if char == SINGLE_QUOTE:
            return self._read_single_quoted(index)
        if char == DOUBLE_QUOTE:
            return self._read_double_quoted(index)
        for operator in OPERATORS:
            if self.command.startswith(operator, index):
                self._flush(index)
                self._add_operator(operator, index)
                return index + len(operator)
        self._add(char)
        return index + 1

    def _add(self, text, quoted=False):
        """Append text to the word being built."""
        self.text.append(text)
        self.in_word = True
        self.quoted = self.quoted or quoted

    def _flush(self, end):
        """Close the word being built, if any, which ended at index end."""
        if not self.in_word:
            return
        word = _Token("".join(self.text), False, self.nested, self.quoted)
        self.tokens.append(word)
        self.text = []
        self.nested = []
        self.in_word = False
        self.quoted = False
        self.word_end = end

    def _add_operator(self, operator, index):
        """Append an operator, dropping the descriptor digit glued to a redirection."""
        is_redirect = any(char in operator for char in REDIRECT_CHARS)
        if is_redirect and self.tokens and self.word_end == index:
            previous = self.tokens[-1]
            if not previous.is_operator and not previous.quoted:
                if DESCRIPTOR_PATTERN.match(previous.text):
                    self.tokens.pop()
        self.tokens.append(_Token(operator, True, [], False))

    def _read_escape(self, index):
        """Read a backslash outside quotes; a line continuation is removed."""
        following = self.command[index + 1 : index + 2]
        if not following:
            raise ValueError(self.command)
        if following != NEWLINE:
            self._add(following, quoted=True)
        return index + 2

    def _read_single_quoted(self, index):
        """Read a single quoted string, which has no escapes."""
        end = self.command.find(SINGLE_QUOTE, index + 1)
        if end == NOT_FOUND:
            raise ValueError(self.command)
        self._add(self.command[index + 1 : end], quoted=True)
        return end + 1

    def _read_double_quoted(self, index):
        """Read a double quoted string, collecting the substitutions inside it."""
        self._add("", quoted=True)
        position = index + 1
        while position < len(self.command):
            char = self.command[position]
            if char == DOUBLE_QUOTE:
                return position + 1
            if char == BACKSLASH:
                position = self._read_double_escape(position)
            elif self.command.startswith(SUBSTITUTION_START, position):
                position = self._read_substitution(position)
            elif char == BACKTICK:
                position = self._read_backtick(position)
            else:
                self._add(char)
                position += 1
        raise ValueError(self.command)

    def _read_double_escape(self, position):
        """Read a backslash inside double quotes."""
        following = self.command[position + 1 : position + 2]
        if not following:
            raise ValueError(self.command)
        if following in DOUBLE_QUOTE_ESCAPABLE:
            self._add(following)
            return position + 2
        if following == NEWLINE:
            return position + 2
        self._add(BACKSLASH)
        return position + 1

    def _read_substitution(self, position):
        """Read ``$( ... )`` inside double quotes and keep its script."""
        start = position + len(SUBSTITUTION_START)
        depth = 1
        for cursor in range(start, len(self.command)):
            depth += self.command[cursor] == OPEN_PAREN
            depth -= self.command[cursor] == CLOSE_PAREN
            if not depth:
                self.nested.append(self.command[start:cursor])
                self._add(self.command[position : cursor + 1])
                return cursor + 1
        raise ValueError(self.command)

    def _read_backtick(self, position):
        """Read a backtick substitution inside double quotes and keep its script."""
        end = self.command.find(BACKTICK, position + 1)
        if end == NOT_FOUND:
            raise ValueError(self.command)
        self.nested.append(self.command[position + 1 : end])
        self._add(self.command[position : end + 1])
        return end + 1


def _tokenize(command):
    """Tokenize tolerating unbalanced quotes by closing them, then by splitting."""
    for suffix in CLOSING_QUOTES:
        try:
            return _Lexer(command + suffix).run()
        except ValueError:
            continue
    return [_Token(word, False, [], False) for word in command.split()]


def _is_redirect(operator):
    """Return True when the operator is a redirection."""
    return any(char in operator for char in REDIRECT_CHARS)


def _split_events(command):
    """Split a command into segment events and operator events, in order.

    Redirections are dropped with their target. A backtick leaves a marker
    word in the segment it closes so that substitutions stay detectable.
    """
    events = []
    words = []
    nested = []
    after_redirect = False
    for token in _tokenize(command):
        was_redirect, after_redirect = after_redirect, False
        if not token.is_operator:
            nested.extend(token.nested)
            if not was_redirect:
                words.append(token.text)
            continue
        if _is_redirect(token.text):
            after_redirect = True
            continue
        if token.text == BACKTICK:
            words.append(BACKTICK)
        if words or nested:
            events.append(_Event(None, words, nested))
        words, nested = [], []
        events.append(_Event(token.text, [], []))
    if words or nested:
        events.append(_Event(None, words, nested))
    return events


def split_segments(command):
    """Split a shell command into segments of tokens.

    Separators (``&&``, ``||``, ``;``, ``|``, ``&``, newlines, parentheses,
    ``$(`` and backticks) end a segment; separators inside quotes do not.
    Redirections are dropped with their target and the file descriptor that
    touches them. A backtick leaves a marker token in the segment it closes so
    that substitutions stay detectable.
    """
    if not isinstance(command, str):
        return []
    return [event.words for event in _split_events(command) if event.words]


def _has_expansion(text):
    """Return True when the text contains a shell expansion marker."""
    return any(char in text for char in EXPANSION_CHARS)


def _resolve(directory, target):
    """Return the absolute directory for target, or None when it is unknown."""
    if target.startswith(UNKNOWN_PATH_PREFIXES) or target == PREVIOUS_DIRECTORY:
        return None
    if _has_expansion(target) or any(char in target for char in GLOB_CHARS):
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
    """Return the script passed to a shell with ``-c``, or None.

    The script is the first argument that is not an option, whatever the
    options that sit between ``-c`` and it.
    """
    has_command_flag = False
    index = 0
    while index < len(args) and args[index] != OPTIONS_END:
        arg = args[index]
        if not arg.startswith(SHELL_OPTION_PREFIXES):
            break
        index += 1
        if SHELL_COMMAND_FLAG_PATTERN.match(arg):
            has_command_flag = True
            index += sum(arg.count(letter) for letter in SHELL_VALUE_LETTERS)
        elif arg in SHELL_VALUE_OPTIONS:
            index += 1
    index += index < len(args) and args[index] == OPTIONS_END
    return args[index] if has_command_flag and index < len(args) else None


def _hides_a_command(value):
    """Return True when a git ``-c`` value can define an alias or include one."""
    return value is not None and value.lower().startswith(GIT_CONFIG_PREFIXES_THAT_HIDE_COMMANDS)


def _parse_git(args, directory, tainted):
    """Build the invocation for the arguments that follow ``git``."""
    unresolved = tainted
    index = 0
    while index < len(args) and args[index].startswith(OPTION_PREFIX):
        option = args[index]
        value = args[index + 1] if index + 1 < len(args) else None
        step = 1
        if option == GIT_CHANGE_DIRECTORY_OPTION:
            step = 2
            directory = None if value is None else _resolve(directory, value)
        elif option in GIT_VALUE_OPTIONS:
            step = 2
            unresolved = unresolved or _hides_a_command(value)
        elif option in GIT_LOCATION_OPTIONS:
            step = 2
            unresolved = True
        elif option.startswith(GIT_LOCATION_OPTION_PREFIXES):
            unresolved = True
        elif option.startswith(GIT_CONFIG_ENV_PREFIX):
            unresolved = unresolved or _hides_a_command(option[len(GIT_CONFIG_ENV_PREFIX) :])
        index += step
    remaining = args[index:]
    subcommand = remaining[0] if remaining else None
    rest = remaining[1:]
    unresolved = unresolved or directory is None or any(_has_expansion(arg) for arg in remaining)
    return GitInvocation(subcommand, rest, directory, unresolved)


def _apply_wrapper_option(spec, option, attached, words, index, directory):
    """Apply a wrapper option; return (next index, directory, understood)."""
    takes_value = option in spec.values or option in spec.chdir
    if not takes_value:
        return index + 1, directory, option in spec.flags
    if attached is not None:
        value, next_index = attached, index + 1
    elif index + 1 < len(words):
        value, next_index = words[index + 1], index + 2
    else:
        value, next_index = None, index + 1
    if option in spec.chdir:
        directory = None if value is None else _resolve(directory, value)
    return next_index, directory, True


def _read_wrapper_option(spec, words, index, directory):
    """Read the option at words[index]; return (next index, directory, understood)."""
    word = words[index]
    if NUMERIC_OPTION_PATTERN.match(word):
        return index + 1, directory, True
    if word.startswith(LONG_OPTION_PREFIX):
        name, equals, value = word.partition(ASSIGNMENT_SIGN)
        attached = value if equals else None
        return _apply_wrapper_option(spec, name, attached, words, index, directory)
    letters = word[1:]
    for position, letter in enumerate(letters):
        option = OPTION_PREFIX + letter
        if option in spec.values or option in spec.chdir:
            attached = letters[position + 1 :] or None
            return _apply_wrapper_option(spec, option, attached, words, index, directory)
        if option not in spec.flags:
            return index + 1, directory, False
    return index + 1, directory, True


def _find_command(words, index):
    """Return the index of the first word that may start a command, or the end.

    A word that contains spaces is the last resort: wrappers such as ``env -S``
    or ``sudo -s`` receive a whole command line in a single word.
    """
    positions = range(index, len(words))
    for position in positions:
        if os.path.basename(words[position]) in COMMAND_TARGETS:
            return position
    for position in positions:
        if ARGUMENT_SEPARATOR in words[position]:
            return position
    return len(words)


def _skip_wrapper(spec, words, index, directory):
    """Skip the options of a wrapper; return (next index, directory, understood).

    When an option is not known, whether it takes a value cannot be told, so the
    search resumes at the next word that may start a command and the caller
    flags the result as unresolved.
    """
    while index < len(words) and words[index].startswith(OPTION_PREFIX):
        if words[index] == OPTIONS_END:
            index += 1
            break
        index, directory, understood = _read_wrapper_option(spec, words, index, directory)
        if not understood:
            return _find_command(words, index), directory, False
    return min(index + spec.positionals, len(words)), directory, True


def _enter_list(state):
    """Start a nested command list that has its own ``&`` and pending ``cd``."""
    state.lists.append((state.list_start, state.pending_cd))
    state.list_start = state.directory
    state.pending_cd = False


def _leave_list(state):
    """Go back to the enclosing list, keeping a ``cd`` still pending in the nested one."""
    if state.lists:
        state.list_start, outer_pending = state.lists.pop()
        state.pending_cd = state.pending_cd or outer_pending


def _skip_reserved(words, index, state):
    """Skip a reserved word in command position and return the next index.

    Compound commands nest command lists: a ``&`` only sends to the background
    the list it ends, so the start of the outer list is kept on a stack.
    """
    word = words[index]
    if word in LIST_NESTING_WORDS:
        _enter_list(state)
    elif word in LIST_RESTARTING_WORDS:
        state.list_start = state.directory
    elif word in LIST_CLOSING_WORDS:
        _leave_list(state)
    if word == CASE_WORD:
        state.case_depth += 1
    elif word == ESAC_WORD:
        state.case_depth = max(state.case_depth - 1, 0)
    elif word == FUNCTION_WORD:
        state.tainted = True
        return index + 2
    elif word == COPROC_WORD and words[index + 2 : index + 3] == [OPEN_BRACE]:
        return index + 3
    return index + 1


def _strip_prefixes(words, state):
    """Skip reserved words, assignments and wrappers in front of the command."""
    index = 0
    directory = state.directory
    tainted = forced = opaque = negated = False
    while index < len(words):
        word = words[index]
        base = os.path.basename(word)
        name = _assignment_name(word)
        if word in RESERVED_WORDS:
            negated = negated or word == NEGATION
            index = _skip_reserved(words, index, state)
        elif name is not None:
            tainted = tainted or name in GIT_ENVIRONMENT_VARIABLES
            index += 1
        elif base in WRAPPER_SPECS:
            spec = WRAPPER_SPECS[base]
            opaque = opaque or base not in TRANSPARENT_WRAPPERS
            index, directory, understood = _skip_wrapper(spec, words, index + 1, directory)
            forced = forced or spec.adds_arguments or not understood
        else:
            break
    return _Prefix(index, directory, tainted, forced, opaque, negated)


def _change_shell_directory(command, args, prefix, state, position):
    """Apply a ``cd``, ``pushd`` or ``popd`` to the shell state.

    A ``cd`` that runs in a pipeline is a subshell and changes nothing. One that
    may not have run (after ``||``, negated, behind an opaque wrapper, ``popd``)
    leaves the directory unknown. The change stays pending until an ``&&`` chain
    confirms it.
    """
    if position.piped:
        return
    unknown = command == POPD_COMMAND or prefix.negated or prefix.opaque or prefix.forced
    unknown = unknown or position.conditional
    state.directory = None if unknown else _change_directory(state.directory, args)
    state.pending_cd = True


def _nested_state(prefix, state):
    """Return a copy of the state for a script that runs in its own shell."""
    return _ShellState(prefix.directory, state.tainted or prefix.tainted)


def _run_command(tail, prefix, state, position):
    """Run one simple command against the state and return its git invocations.

    ``tail`` holds the command word and its arguments. When a wrapper option was
    not understood, a command word with spaces is read as a whole script.
    """
    command = os.path.basename(tail[0])
    args = tail[1:]
    if prefix.forced and ARGUMENT_SEPARATOR in tail[0]:
        return _scan(ARGUMENT_SEPARATOR.join(tail), _nested_state(prefix, state))
    if command in CD_COMMANDS or command == POPD_COMMAND:
        _change_shell_directory(command, args, prefix, state, position)
    elif command in ENVIRONMENT_SETTERS:
        names = (_assignment_name(arg) for arg in args)
        state.tainted = state.tainted or any(name in GIT_ENVIRONMENT_VARIABLES for name in names)
    elif command in SHELLS:
        script = _shell_script(args)
        if script is not None:
            return _scan(script, _nested_state(prefix, state))
    elif command == EVAL_COMMAND:
        same_shell = prefix.directory == state.directory and not prefix.tainted
        same_shell = same_shell and not position.piped
        nested = state if same_shell else _nested_state(prefix, state)
        return _scan(ARGUMENT_SEPARATOR.join(args), nested)
    elif command == GIT_BINARY:
        return [_parse_git(args, prefix.directory, state.tainted or prefix.tainted)]
    elif command.startswith(GIT_COMMAND_PREFIX):
        dashed = [command[len(GIT_COMMAND_PREFIX) :]] + args
        return [_parse_git(dashed, prefix.directory, state.tainted or prefix.tainted)]
    return []


def _force_unresolved(found):
    """Return the invocations flagged as unresolved."""
    return [item._replace(unresolved=True) for item in found]


def _walk_segment(words, state, position):
    """Process one segment, updating the shell state and returning git calls."""
    prefix = _strip_prefixes(words, state)
    if prefix.index >= len(words):
        state.tainted = state.tainted or prefix.tainted
        return []
    found = _run_command(words[prefix.index :], prefix, state, position)
    return _force_unresolved(found) if prefix.forced else found


def _open_scope(state, is_backtick):
    """Save the state when a subshell or substitution starts."""
    saved = _Saved(
        state.directory, state.pending_cd, state.list_start, state.case_depth, is_backtick
    )
    state.saved.append(saved)
    state.pending_cd = False
    state.list_start = state.directory


def _close_scope(state):
    """Restore the saved state when the subshell or substitution ends."""
    saved = state.saved.pop()
    state.directory = saved.directory
    state.pending_cd = saved.pending_cd
    state.list_start = saved.list_start


def _close_parenthesis(state):
    """Close a subshell, ignoring the ``)`` that ends a case pattern."""
    if not state.saved:
        return
    top = state.saved[-1]
    if not top.is_backtick and top.case_depth == state.case_depth:
        _close_scope(state)


def _toggle_backtick(state):
    """Open a backtick substitution, or close the one that is open."""
    if state.saved and state.saved[-1].is_backtick:
        _close_scope(state)
    else:
        _open_scope(state, True)


def _drop_pending_cd(state):
    """Forget a directory change that no ``&&`` chain guarantees any more."""
    if state.pending_cd:
        state.directory = None
        state.pending_cd = False


def _is_function_definition(previous, following):
    """Return True for the ``name ( )`` that follows a function name."""
    if previous is None or previous.operator is not None or following is None:
        return False
    if following.operator != CLOSE_PAREN:
        return False
    return bool(previous.words) and not previous.words[-1].endswith(DOLLAR)


def _apply_operator(operator, previous, following, state):
    """Update the shell state for the operator between two segments."""
    if operator == OPEN_PAREN:
        if _is_function_definition(previous, following):
            state.tainted = True
        _open_scope(state, False)
    elif operator == CLOSE_PAREN:
        _close_parenthesis(state)
    elif operator == BACKTICK:
        _toggle_backtick(state)
    elif operator == BACKGROUND_OPERATOR:
        state.directory = state.list_start
        state.pending_cd = False
    elif operator == OR_OPERATOR:
        _drop_pending_cd(state)
    elif operator not in CONTINUING_OPERATORS:
        _drop_pending_cd(state)
        state.list_start = state.directory


def _leading_reserved(words):
    """Return the reserved words at the start of a segment."""
    leading = []
    for word in words:
        if word not in RESERVED_WORDS:
            break
        leading.append(word)
    return leading


def _mentions_directory_change(words):
    """Return True when a word of the segment can change the directory."""
    names = {os.path.basename(token) for word in words for token in word.split()}
    return bool(names & DIRECTORY_CHANGERS)


def _loop_spans(events):
    """Return the (start, end) positions of the loops whose body can change directory.

    Later iterations start in whatever folder an earlier iteration left, so
    nothing in such a loop can be resolved.
    """
    open_loops = []
    spans = []
    for position, event in enumerate(events):
        leading = _leading_reserved(event.words)
        open_loops.extend([position] * sum(word in LOOP_WORDS for word in leading))
        if DONE_WORD in leading and open_loops:
            start = open_loops.pop()
            body = events[start : position + 1]
            if any(_mentions_directory_change(item.words) for item in body):
                spans.append((start, position))
    return spans


def _position_of(words, previous, following):
    """Describe how the neighbouring operators affect a segment.

    ``piped`` is True for a pipeline member: the segment feeds a pipe, or it
    receives one without opening a group (``{``) whose later commands share the
    same subshell. ``conditional`` is True when the segment only runs if the
    previous command failed.
    """
    feeds_pipe = following is not None and following.operator in PIPE_OPERATORS
    reads_pipe = previous is not None and previous.operator in PIPE_OPERATORS
    after_or = previous is not None and previous.operator == OR_OPERATOR
    piped = feeds_pipe or (reads_pipe and not _leading_reserved(words))
    return _Position(piped, after_or)


def _scan(command, state):
    """Return the git invocations found in a command, in order of appearance."""
    results = []
    events = _split_events(command)
    spans = _loop_spans(events)
    _enter_list(state)
    for position, event in enumerate(events):
        previous = events[position - 1] if position else None
        following = events[position + 1] if position + 1 < len(events) else None
        if event.operator is not None:
            _apply_operator(event.operator, previous, following, state)
            continue
        found = []
        for script in event.nested:
            found.extend(_scan(script, _ShellState(state.directory, state.tainted)))
        found.extend(_walk_segment(event.words, state, _position_of(event.words, previous, following)))
        if any(start <= position <= end for start, end in spans):
            found = _force_unresolved(found)
        results.extend(found)
        if any(position == end for _, end in spans):
            state.directory = None
            state.pending_cd = False
    _leave_list(state)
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
