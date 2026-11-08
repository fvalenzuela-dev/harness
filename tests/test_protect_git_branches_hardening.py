"""Characterization tests for the shell command reader (revision 1).

These cases already pass: they pin behavior that the stricter rules must keep.
"""

import pytest

from protect_git_branches import find_git_invocations

WORKDIR = "/w"
HEREDOC_BODY = "feat: merge to main\n\nsecond line with git merge feature"
HEREDOC_COMMAND = "git commit -m \"$(cat <<'EOF'\n" + HEREDOC_BODY + "\nEOF\n)\""


def summarize(command, cwd=WORKDIR):
    """Return (subcommand, args, directory, unresolved) tuples for a command."""
    return [
        (item.subcommand, item.args, item.directory, item.unresolved)
        for item in find_git_invocations(command, cwd)
    ]


def swept(subcommand, args=()):
    """Return the tuple the wide sweep produces for one git mention."""
    return (subcommand, list(args), None, True)


def subcommands(command):
    """Return the subcommands reported for a command, asserting all are unresolved."""
    result = summarize(command)
    assert all(item[2] is None and item[3] for item in result)
    return [item[0] for item in result]


@pytest.mark.parametrize(
    "command, expected",
    [
        ("echo 'git merge x' | cat | wc -l", []),
        ("git commit -m 'fix git merge' && git push origin main",
         [("commit", ["-m", "fix git merge"], "/w", False), ("push", ["origin", "main"], "/w", False)]),
        ("cd /a && echo 'git x' | grep git", []),
    ],
)
def test_data_that_mentions_git_stays_simple_when_every_segment_is_cd_git_or_inert(command, expected):
    assert summarize(command) == expected



@pytest.mark.parametrize(
    "command, expected",
    [
        ("git fetch origin feature", [("fetch", ["origin", "feature"], "/w", False)]),
        ("git push origin my-branch", [("push", ["origin", "my-branch"], "/w", False)]),
    ],
)
def test_a_subcommand_outside_the_data_list_without_git_in_arguments_stays_simple(command, expected):
    assert summarize(command) == expected



@pytest.mark.parametrize(
    "command, expected",
    [
        ("git -c color.ui=always log", [("log", [], "/w", False)]),
        ("git -c COLOR.diff.new=red diff", [("diff", [], "/w", False)]),
        ("git -c user.email=a@b.c commit -m x", [("commit", ["-m", "x"], "/w", False)]),
        ("git -c user.name=n -c user.email=e status", [("status", [], "/w", False)]),
    ],
)
def test_harmless_config_keys_stay_simple(command, expected):
    assert summarize(command) == expected



@pytest.mark.parametrize(
    "command, expected",
    [
        ("git status > $F", [swept("status")]),
        ("git merge x > 'a b'", [swept("merge", ["x"])]),
        ("git merge x > ~/out", [swept("merge", ["x"])]),
        ("git merge x > a*", [swept("merge", ["x"])]),
        ("git merge x >(cat)", [swept("merge", ["x"])]),
        ("git merge x >", [swept("merge", ["x"])]),
        ("git merge x >&", [swept("merge", ["x"])]),
        ("git merge x >&$F", [swept("merge", ["x"])]),
        ("git merge x >|out", [swept("merge", ["x"])]),
        ("git merge x &>out", [swept("merge", ["x"])]),
    ],
)
def test_redirections_that_are_not_literal_use_the_wide_sweep(command, expected):
    assert summarize(command) == expected



@pytest.mark.parametrize(
    "command",
    [
        HEREDOC_COMMAND.replace("<<'EOF'", "<<EOF"),
        HEREDOC_COMMAND.replace("\nEOF\n)", "\nEOF\n; git merge y\n)"),
        HEREDOC_COMMAND.replace("\nEOF\n)", "\nEOF\nx)"),
        HEREDOC_COMMAND.replace("\nEOF\n)\"", "\nEOF"),
        HEREDOC_COMMAND.replace("-m", "--author"),
        HEREDOC_COMMAND.replace("cat <<", "cat -n <<"),
        HEREDOC_COMMAND.replace("commit", "merge"),
        "git commit -m \"x $(cat <<'EOF'\nbody\nEOF\n)\"",
    ],
)
def test_any_other_heredoc_shape_is_swept(command):
    assert "git merge y" not in command or "merge" in subcommands(command)
    assert all(item[3] for item in summarize(command))


# --- separators glued to quotes and escapes ---------------------------------


@pytest.mark.parametrize(
    "command, expected",
    [
        ("echo 'x';git merge y", [("merge", ["y"], "/w", False)]),
        ("echo 'x'&&git push origin main", [("push", ["origin", "main"], "/w", False)]),
        ("echo 'x'|git push origin main", [("push", ["origin", "main"], "/w", False)]),
        ("echo 'x'||git merge y", [("merge", ["y"], "/w", False)]),
        ('echo "x";git merge y', [("merge", ["y"], "/w", False)]),
        (
            "git commit -m 'a'; git merge y",
            [("commit", ["-m", "a"], "/w", False), ("merge", ["y"], "/w", False)],
        ),
        (
            "git commit -m ''; git merge y",
            [("commit", ["-m", ""], "/w", False), ("merge", ["y"], "/w", False)],
        ),
        (
            'git commit -m ""; git merge y',
            [("commit", ["-m", ""], "/w", False), ("merge", ["y"], "/w", False)],
        ),
        ("echo a\\ ;git merge y", [("merge", ["y"], "/w", False)]),
        ("echo \\;git merge y", []),
    ],
)
def test_quotes_and_escapes_glued_to_a_separator_end_the_word(command, expected):
    assert summarize(command) == expected


# --- global options with a value are skipped by the wide sweep --------------


@pytest.mark.parametrize(
    "command",
    [
        "git --super-prefix x merge y",
        "git --config-env a=B merge y",
        "git --config-env=a=B merge y",
        "git --namespace n merge y",
        "git --git-dir /g merge y",
        "git --work-tree /t merge y",
    ],
)
def test_the_sweep_skips_the_value_of_a_global_option_to_find_the_subcommand(command):
    assert summarize(command) == [swept("merge", ["y"])]


# --- redirections: the word before ">" and the quoting flag -----------------


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git log a>out", [("log", ["a"], "/w", False)]),
        ("git log '2'>out", [("log", ["2"], "/w", False)]),
        ('git log "2">out', [("log", ["2"], "/w", False)]),
        ("git log \\2>out", [("log", ["2"], "/w", False)]),
        ("git log 2>out", [("log", [], "/w", False)]),
        ("git status >out 2>&1", [("status", [], "/w", False)]),
        ("2>/dev/null git status", [("status", [], "/w", False)]),
        ("git status > a", [("status", [], "/w", False)]),
        ("git status >>a", [("status", [], "/w", False)]),
        ("git status >   out.txt", [("status", [], "/w", False)]),
        (
            "git status >&2;git merge x",
            [("status", [], "/w", False), ("merge", ["x"], "/w", False)],
        ),
    ],
)
def test_redirections_drop_only_the_file_descriptor_word(command, expected):
    assert summarize(command) == expected


def test_a_sentinel_command_in_a_pipe_with_git_data_is_swept():
    assert "merge" in subcommands("echo 'git merge x' | gi? y")


# --- characters and names that must not be taken for syntax -----------------


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git merge XX", [("merge", ["XX"], "/w", False)]),
        ('git commit -m "X"', [("commit", ["-m", "X"], "/w", False)]),
        ('git commit -m "a\\Xb"', [("commit", ["-m", "a\\Xb"], "/w", False)]),
        ("cd /X && git merge y", [("merge", ["y"], "/X", False)]),
        ("ls; cd /x && git merge y", [("merge", ["y"], "/x", False)]),
        ("[ -d x ] && git merge y", [("merge", ["y"], "/w", False)]),
        ("[[ -d x ]] && git merge y", [("merge", ["y"], "/w", False)]),
        ("Xyz run && git merge y", [("merge", ["y"], "/w", False)]),
        ("git merge\tx", [("merge", ["x"], "/w", False)]),
    ],
)
def test_ordinary_characters_and_test_commands_stay_simple(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize(
    "command",
    ["git merge x #c", "FOO=1 true; git merge x"],
)
def test_comments_and_assignments_are_not_simple(command):
    assert "merge" in subcommands(command)


@pytest.mark.parametrize(
    "head", ["egrep", "fgrep", "head", "tail", "pwd", "true", "false"]
)
def test_each_inert_command_keeps_its_git_arguments_as_data(head):
    assert summarize(f"{head} 'git merge y'") == []


@pytest.mark.parametrize(
    "head",
    ["if", "then", "elif", "else", "fi", "while", "until", "do", "done", "for", "select", "case", "esac", "exec"],
)
def test_each_shell_keyword_makes_the_command_not_simple(head):
    assert "merge" in subcommands(f"{head} x; git merge y")


@pytest.mark.parametrize(
    "subcommand",
    [
        "commit", "tag", "log", "show", "notes", "status", "diff", "add", "rm", "mv",
        "branch", "switch", "checkout", "restore", "reset", "stash", "blame", "shortlog",
        "describe", "rev-parse", "rev-list", "show-ref", "ls-files", "ls-tree", "cat-file",
    ],
)
def test_each_data_subcommand_keeps_its_git_arguments_as_data(subcommand):
    assert summarize(f"git {subcommand} 'git merge y'") == [
        (subcommand, ["git merge y"], "/w", False)
    ]
