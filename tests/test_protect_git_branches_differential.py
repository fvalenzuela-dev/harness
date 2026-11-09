"""Differential test of the shell command reader against a real bash.

Development tool, not part of the normal suite: it is marked ``differential``
and deselected by default (see ``pytest.ini``). Run it on demand with::

    .venv/bin/python -m pytest -m differential tests/test_protect_git_branches_differential.py

It builds random commands out of shell constructs, runs each one in bash with a
fake ``git`` executable that records the folder and the subcommand of every real
call, and checks that ``find_git_invocations`` reports each real call, either
with the real folder or flagged as unresolved. Random choices come from a fixed
seed, so a failure is reproducible: the message prints the seed and the command.
Set ``DIFFERENTIAL_SEED`` to explore another seed.
"""

import os
import random
import shlex
import subprocess

import pytest

from protect_git_branches import find_git_invocations

pytestmark = pytest.mark.differential

SEED_ENV = "DIFFERENTIAL_SEED"
DEFAULT_SEED = 20261108
SEED = int(os.environ.get(SEED_ENV, DEFAULT_SEED))
MIN_REAL_CALLS = 100
MIN_RESOLVED_CASES = 20
CASE_COUNT = 400
MAX_DEPTH = 3
FUNCTION_NAME_RANGE = 10**9
BASH_TIMEOUT_SECONDS = 10
LOG_SEPARATOR = "\t"
LOG_DIRECTORY_NAME = "logs"
FAKE_GIT_SCRIPT = """#!/bin/bash
while [ "$1" = "-C" ] || [ "$1" = "-c" ]; do
    if [ "$1" = "-C" ]; then cd "$2" || exit 0; fi
    shift 2
done
printf '%s\\t%s\\n' "$(pwd -P)" "$1" >> "$FAKE_GIT_LOG"
"""
SUBDIRECTORIES = ("a", "b")

GIT_FORMS = (
    "git",
    "git",
    "git",
    '"git"',
    "'git'",
    "g\\it",
    "g''it",
    '"g"it',
    "\\git",
    "command git",
    "$'git'",
    "FAKE_BIN/git",
)
GIT_CALLS = (
    "{git} merge x",
    "{git} push origin main",
    "{git} -C a merge y",
    "{git} -C b status",
    "{git} -C .. merge z",
    "{git} -c user.name=n merge w",
    "{git} status",
    "{git} status 2>&1",
    "{git} merge x > /dev/null",
    "{git} commit -m \"$(cat <<'EOF'\ngit merge data\nEOF\n)\"",
)
PLAIN_COMMANDS = (
    "true",
    "false",
    "echo hi",
    'echo "git merge data"',
    "echo 'git push data'",
    "cd a",
    "cd b",
    "cd ..",
    "cd /nonexistent",
    "cd BASE_DIR/a",
    "pwd",
    "X=1",
)
SEPARATORS = (" && ", " || ", "; ", " | ", "\n", " && ", "; ")
WRAPPERS = (
    "({inner})",
    "{{ {inner}; }}",
    "echo \"$({inner})\"",
    "echo `{inner}`",
    "timeout 5 {inner_simple}",
    "env {inner_simple}",
    "eval {inner_quoted}",
    "bash -c {inner_quoted}",
    "if true; then {inner}; fi",
    "if false; then true; else {inner}; fi",
    "for i in 1 2; do {inner}; done",
    "{inner} &\nwait",
    "! {inner}",
    "{inner} | cat",
    "cat | {inner}",
    "X=1 {inner_simple}",
    "$(true); {inner}",
    "case x in x) {inner};; esac",
    "{name}() {{ {inner}; }}; {name}",
    "{inner} # comment",
    "echo a # it's\n{inner}",
    "echo \"$(echo '(' ; {inner})\"",
    "env -S{inner_quoted_simple}",
    "X='cd /a'; eval \"$X\"; {inner}",
    "sudo -n {inner_simple}",
    "echo {inner_quoted_simple} | sh",
    "printf %s {inner_quoted_simple} | bash",
    "{inner_simple} | sh",
)


def build_command(rng, depth):
    """Return a random shell command with at most ``depth`` levels of nesting."""
    if depth == 0 or rng.random() < 0.3:
        return build_atom(rng)
    parts = [build_command(rng, depth - 1) for _ in range(rng.randint(1, 3))]
    joined = rng.choice(SEPARATORS).join(parts)
    if rng.random() < 0.6:
        return wrap(rng, joined)
    return joined


def build_atom(rng):
    """Return one plain command or one git call."""
    if rng.random() < 0.5:
        return rng.choice(GIT_CALLS).format(git=rng.choice(GIT_FORMS))
    return rng.choice(PLAIN_COMMANDS)


def wrap(rng, inner):
    """Wrap ``inner`` in a random construct that may hide or move git calls."""
    template = rng.choice(WRAPPERS)
    simple = inner
    for separator in ("\n", ";", "&", "|"):
        simple = simple.split(separator)[0]
    return template.format(
        inner=inner,
        inner_simple=simple.strip(),
        inner_quoted_simple=shlex.quote(simple.strip()),
        inner_quoted=shlex.quote(inner),
        name=f"fn{rng.randint(0, FUNCTION_NAME_RANGE)}",
    )


def run_in_bash(command, base, bin_dir, log_path):
    """Run ``command`` in bash and return the real (folder, subcommand) calls.

    Each case has its own log file because a background job that nobody waits
    for may write after bash has exited; its late write must not leak into the
    next case.
    """
    environment = dict(os.environ)
    environment["PATH"] = bin_dir + os.pathsep + environment["PATH"]
    environment["FAKE_GIT_LOG"] = log_path
    open(log_path, "w").close()
    subprocess.run(
        ["bash", "-c", command],
        cwd=base,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=BASH_TIMEOUT_SECONDS,
        check=False,
    )
    with open(log_path) as handle:
        lines = [line.rstrip("\n") for line in handle if line.strip()]
    return [tuple(line.split(LOG_SEPARATOR, 1)) for line in lines]


def is_reported(call, invocations):
    """Return True when some invocation covers a real call."""
    directory, subcommand = call
    return any(
        item.subcommand == subcommand and (item.unresolved or item.directory == directory)
        for item in invocations
    )


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory):
    """Create a base folder with two subfolders and a fake ``git`` executable."""
    root = tmp_path_factory.mktemp("differential")
    base = os.path.realpath(str(root / "base"))
    os.makedirs(base)
    for name in SUBDIRECTORIES:
        os.makedirs(os.path.join(base, name))
    bin_dir = str(root / "bin")
    os.makedirs(bin_dir)
    fake_git = os.path.join(bin_dir, "git")
    with open(fake_git, "w") as handle:
        handle.write(FAKE_GIT_SCRIPT)
    os.chmod(fake_git, 0o755)
    log_dir = str(root / LOG_DIRECTORY_NAME)
    os.makedirs(log_dir)
    return {"base": base, "bin": bin_dir, "logs": log_dir}


def test_every_real_git_call_is_reported_with_its_folder_or_unresolved(sandbox):
    rng = random.Random(SEED)
    base, bin_dir = sandbox["base"], sandbox["bin"]
    executed = 0
    resolved_cases = 0
    for case_number in range(CASE_COUNT):
        command = build_command(rng, MAX_DEPTH)
        command = command.replace("FAKE_BIN", bin_dir).replace("BASE_DIR", base)
        log_path = os.path.join(sandbox["logs"], f"{case_number}.log")
        calls = run_in_bash(command, base, bin_dir, log_path)
        invocations = find_git_invocations(command, base)
        executed += len(calls)
        resolved_cases += any(not item.unresolved for item in invocations)
        for call in calls:
            assert is_reported(call, invocations), (
                f"seed={SEED} command={command!r} call={call} reported={invocations}"
            )
    assert executed >= MIN_REAL_CALLS, f"seed={SEED} only {executed} real calls"
    assert resolved_cases >= MIN_RESOLVED_CASES, f"seed={SEED} only {resolved_cases} resolved"
