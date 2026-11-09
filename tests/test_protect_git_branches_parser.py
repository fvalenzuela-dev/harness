"""Unit tests for the two-level shell command reader of protect_git_branches.

A simple command is read precisely and every git call carries its folder.
Any other command goes through the wide sweep: every mention of git comes back
with ``unresolved`` set to True and no folder.
"""

import pytest

from protect_git_branches import GitInvocation, find_git_invocations

WORKDIR = "/w"


def summarize(command, cwd=WORKDIR):
    """Return (subcommand, args, directory, unresolved) tuples for a command."""
    return [
        (item.subcommand, item.args, item.directory, item.unresolved)
        for item in find_git_invocations(command, cwd)
    ]


def swept(subcommand, args=()):
    """Return the tuple the wide sweep produces for one git mention."""
    return (subcommand, list(args), None, True)


def test_git_invocation_exposes_named_fields():
    invocation = GitInvocation("merge", ["x"], "/w", False)

    assert (invocation.subcommand, invocation.args) == ("merge", ["x"])
    assert (invocation.directory, invocation.unresolved) == ("/w", False)


# --- simple commands: resolved folder ---------------------------------------


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git merge feature", [("merge", ["feature"], "/w", False)]),
        ("git merge --no-ff feature", [("merge", ["--no-ff", "feature"], "/w", False)]),
        ("git -C /repo merge x", [("merge", ["x"], "/repo", False)]),
        ("git -C a -C b merge x", [("merge", ["x"], "/w/a/b", False)]),
        ("git -C ../x merge y", [("merge", ["y"], "/x", False)]),
        ("git -C /repo", [(None, [], "/repo", False)]),
        ("git", [(None, [], "/w", False)]),
        ("git -c user.name=x merge y", [("merge", ["y"], "/w", False)]),
        ("cd /repo && git merge x", [("merge", ["x"], "/repo", False)]),
        ("cd sub && git merge x", [("merge", ["x"], "/w/sub", False)]),
        ("cd /a && cd b && git merge x", [("merge", ["x"], "/a/b", False)]),
        ("cd /a && git -C b merge x", [("merge", ["x"], "/a/b", False)]),
        ("cd /a && git one && git two", [("one", [], "/a", False), ("two", [], "/a", False)]),
        ("git push origin main | cat", [("push", ["origin", "main"], "/w", False)]),
        ("cat notes | git apply", [("apply", [], "/w", False)]),
        ("git status && git merge x", [("status", [], "/w", False), ("merge", ["x"], "/w", False)]),
        ("git status;", [("status", [], "/w", False)]),
        ("git status ;", [("status", [], "/w", False)]),
        ("git status &&", [("status", [], "/w", False)]),
        ("git\tmerge x", [("merge", ["x"], "/w", False)]),
        ("  git merge x  ", [("merge", ["x"], "/w", False)]),
        ('git "merge" x', [("merge", ["x"], "/w", False)]),
        ("git merge 'a b'", [("merge", ["a b"], "/w", False)]),
        ("g\"i\"t merge x", [("merge", ["x"], "/w", False)]),
        ("\\git merge x", [("merge", ["x"], "/w", False)]),
        ("echo issue#12 && git push origin main", [("push", ["origin", "main"], "/w", False)]),
        ("ls /home/git && git status", [("status", [], "/w", False)]),
        ("cd /home/git && git merge x", [("merge", ["x"], "/home/git", False)]),
        ("git commit -m 'a $x'", [("commit", ["-m", "a $x"], "/w", False)]),
        ('git commit -m "a\\"b"', [("commit", ["-m", 'a"b'], "/w", False)]),
        ('git commit -m "a\\xb"', [("commit", ["-m", "a\\xb"], "/w", False)]),
        ('git commit -m ""', [("commit", ["-m", ""], "/w", False)]),
        ('git commit -m "one\ntwo"', [("commit", ["-m", "one\ntwo"], "/w", False)]),
        ("cd /x ; ", []),
        ("git merge x; ls", [("merge", ["x"], "/w", False)]),
    ],
)
def test_simple_commands_are_read_with_their_real_folder(command, expected):
    assert summarize(command) == expected


# --- simple commands: folder unresolved (decision 7 and unknown targets) ----


@pytest.mark.parametrize(
    "command, expected",
    [
        ("cd sub; git merge x", [("merge", ["x"], None, True)]),
        ("cd a || git merge x", [("merge", ["x"], None, True)]),
        ("cd /x | git merge y", [("merge", ["y"], None, True)]),
        ("cd /a && git one; git two", [("one", [], "/a", False), ("two", [], None, True)]),
        ("cd /a && git one || git two", [("one", [], "/a", False), ("two", [], None, True)]),
        ("cd /a && git one | cat; git two", [("one", [], "/a", False), ("two", [], None, True)]),
        ("cd /a || cd /b && git d", [("d", [], None, True)]),
        ("git a || cd /b && git d", [("a", [], "/w", False), ("d", [], None, True)]),
        ("cd /a; cd /b && git d", [("d", [], None, True)]),
        ("cd ~ && git merge x", [("merge", ["x"], None, True)]),
        ("cd ~/x && git merge y", [("merge", ["y"], None, True)]),
        ("cd /a* && git merge x", [("merge", ["x"], None, True)]),
        ("cd /a? && git merge x", [("merge", ["x"], None, True)]),
        ("cd /a[b] && git merge x", [("merge", ["x"], None, True)]),
        ("git -C ~/x merge y", [("merge", ["y"], None, True)]),
        ("git -C /a* merge y", [("merge", ["y"], None, True)]),
        ("echo a | cd /x && git merge y", [("merge", ["y"], None, True)]),
        ("echo a || cd /x && git merge y", [("merge", ["y"], None, True)]),
    ],
)
def test_conditional_or_unknown_folders_are_unresolved(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize("cwd", [None, "", "relative/path", 5])
def test_invalid_cwd_makes_a_simple_invocation_unresolved(cwd):
    assert summarize("git merge x", cwd) == [("merge", ["x"], None, True)]


def test_an_absolute_git_option_resolves_even_when_the_folder_is_unresolved():
    assert summarize("cd ~ && git -C /abs merge y") == [("merge", ["y"], "/abs", False)]


def test_invalid_cwd_does_not_hide_an_absolute_git_option():
    assert summarize("git -C /repo merge x", None) == [("merge", ["x"], "/repo", False)]


def test_cwd_is_normalized():
    assert summarize("git merge x", "/w/../v/") == [("merge", ["x"], "/v", False)]


# --- data: git words that are not invocations -------------------------------


@pytest.mark.parametrize(
    "command, expected",
    [
        (
            'git commit -m "texto; git merge x"',
            [("commit", ["-m", "texto; git merge x"], "/w", False)],
        ),
        ('git commit -m "fix git merge"', [("commit", ["-m", "fix git merge"], "/w", False)]),
        ('git log --grep="git merge"', [("log", ["--grep=git merge"], "/w", False)]),
        ("git log --grep 'git push'", [("log", ["--grep", "git push"], "/w", False)]),
        ('echo "git merge x"', []),
        ("echo git merge x", []),
        ("printf 'git merge x\\n'", []),
        ('grep -r "git push origin main" .', []),
        ("rg 'git push' .", []),
        ("cat git-notes.txt", []),
        ("ls -la", []),
        ("cd /tmp && ls", []),
        ("npm run github-pages", []),
        ("curl https://example.com/repo.git", []),
        ("cat .gitignore | wc -l", []),
        ("echo x ; echo git", []),
        ("echo a#b", []),
        ("true && false || true", []),
        ("", []),
        ("   ", []),
    ],
)
def test_git_words_used_as_data_are_not_invocations(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize("command", [None, 5, [], b"git merge x"])
def test_non_string_commands_yield_nothing(command):
    assert find_git_invocations(command, WORKDIR) == []


@pytest.mark.parametrize(
    "command",
    ['echo "unbalanced', "echo 'unbalanced", "ls -la \\", 'echo "a\\', "FOO=1 ls", "cd", "cd -- x"],
)
def test_commands_without_git_yield_nothing_and_never_raise(command):
    assert find_git_invocations(command, WORKDIR) == []


# --- not simple: the wide sweep ----------------------------------------------


@pytest.mark.parametrize(
    "command, expected",
    [
        (
            "git status # don't push yet\ngit push origin main",
            [swept("status", ["#", "dont", "push", "yet"]), swept("push", ["origin", "main"])],
        ),
        ("echo \"$(echo '(' ; git merge x)\"", [swept("merge", ["x"])]),
        (
            "git commit -m \"$(printf 'a (b')\" && git push origin main",
            [swept("commit", ["-m", "$"]), swept("push", ["origin", "main"])],
        ),
        ("env -S'git merge x'", [swept("merge", ["x"])]),
        ("X='cd /a'; eval \"$X\"; git push origin main", [swept("push", ["origin", "main"])]),
        ("(cd /tmp); git merge x", [swept("merge", ["x"])]),
        ("cd /x | git merge y", [swept("merge", ["y"])]),
        ("{ git merge x; }", [swept("merge", ["x"])]),
        ("timeout 60 git push origin main", [swept("push", ["origin", "main"])]),
    ],
)
def test_the_nine_evasion_vectors_of_the_previous_design_are_flagged(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize(
    "command, expected",
    [
        ("sudo git merge x", [swept("merge", ["x"])]),
        ('bash -c "git merge x"', [swept("merge", ["x"])]),
        ("A=1 git merge x", [swept("merge", ["x"])]),
        ("git --git-dir=/x merge y", [swept("merge", ["y"])]),
        ("git --git-dir /x merge y", [swept("merge", ["y"])]),
        ("git --work-tree /x merge y", [swept("merge", ["y"])]),
        ("git -c alias.m=merge m x", [swept("m", ["x"])]),
        ("git -c include.path=/x merge y", [swept("merge", ["y"])]),
        ("git -c includeIf.x.path=/x merge y", [swept("merge", ["y"])]),
        ("git -c core.pager='git merge x' log", [swept("merge", ["x", "log"])]),
        ("$'git' push origin main", [swept("push", ["origin", "main"])]),
        ("git-merge x", [swept("merge", ["x"])]),
        ("/usr/bin/git merge x", [swept("merge", ["x"])]),
        ("git -c core.editor=vim merge y", [swept("merge", ["y"])]),
        ("git --no-pager merge x", [swept("merge", ["x"])]),
        ("git --no-pager", [swept(None)]),
        ("GIT merge x", [swept("merge", ["x"])]),
        ("git -C", [swept(None)]),
        ("git -c", [swept(None)]),
        ("git -C /a -c k=v --namespace n merge z", [swept("merge", ["z"])]),
        ("git merge x &", [swept("merge", ["x"])]),
        ("git merge x & echo", [swept("merge", ["x"])]),
        ("git status\ngit merge x", [swept("status"), swept("merge", ["x"])]),
        ("git merge x\r", [swept("merge", ["x"])]),
        ("git merge x <in", [swept("merge", ["x"])]),
        ("echo $(git merge x)", [swept("merge", ["x"])]),
        ("echo `git merge x`", [swept("merge", ["x"])]),
        ("git merge $BRANCH", [swept("merge", ["$BRANCH"])]),
        ("git $SUB x", [swept("$SUB", ["x"])]),
        ("git ${IFS}merge x", [swept("${IFS}merge", ["x"])]),
        ("git merge x;;", [swept("merge", ["x"])]),
        ("git merge x || | git push", [swept("merge", ["x"]), swept("push")]),
        ("git status |& cat", [swept("status")]),
    ],
)
def test_commands_that_are_not_simple_use_the_wide_sweep(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize(
    "command, expected",
    [
        ("eval 'cd /a'; git push origin main", [swept("push", ["origin", "main"])]),
        ("pushd /a && git merge x", [swept("merge", ["x"])]),
        ("popd && git merge x", [swept("merge", ["x"])]),
        ("command cd /a && git merge x", [swept("merge", ["x"])]),
        ("builtin cd /a && git merge x", [swept("merge", ["x"])]),
        ("if true; then cd /a; fi; git merge x", [swept("merge", ["x"])]),
        ("while true; do cd /a; done; git merge x", [swept("merge", ["x"])]),
        ("time cd /a && git merge x", [swept("merge", ["x"])]),
        ("! cd /a && git merge x", [swept("merge", ["x"])]),
        (". ./env.sh; git merge x", [swept("merge", ["x"])]),
        ("source env.sh; git merge x", [swept("merge", ["x"])]),
        ("exec git merge x", [swept("merge", ["x"])]),
        ("trap 'cd /a' EXIT; git merge x", [swept("merge", ["x"])]),
        ("alias g=ls; git merge x", [swept("merge", ["x"])]),
        ("shopt -s expand_aliases; git merge x", [swept("merge", ["x"])]),
        ("enable -n cd; git merge x", [swept("merge", ["x"])]),
        ("case x in x) cd /a;; esac; git merge x", [swept("merge", ["x"])]),
        ("for i in 1; do cd /a; done; git merge x", [swept("merge", ["x"])]),
        ("select i in 1; do cd /a; done; git merge x", [swept("merge", ["x"])]),
        ("until false; do cd /a; done; git merge x", [swept("merge", ["x"])]),
        ("if true; then true; elif true; then true; else cd /a; fi; git merge x", [swept("merge", ["x"])]),
        ("function f; git merge x", [swept("merge", ["x"])]),
        ("coproc cd /a; git merge x", [swept("merge", ["x"])]),
    ],
)
def test_shell_builtins_and_keywords_that_may_change_the_folder_are_not_simple(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize(
    "command, expected",
    [
        ("export GIT_DIR=/x; git merge y", [swept("merge", ["y"])]),
        ("GIT_DIR=/x git merge y", [swept("merge", ["y"])]),
        ("export GIT_WORK_TREE=/x && git merge y", [swept("merge", ["y"])]),
        ("env GIT_DIR=/x git merge y", [swept("merge", ["y"])]),
        ("cd a b && git merge y", [swept("merge", ["y"])]),
        ("cd -P /a && git merge y", [swept("merge", ["y"])]),
        ("cd - && git merge y", [swept("merge", ["y"])]),
        ("cd && git merge y", [swept("merge", ["y"])]),
    ],
)
def test_environment_and_odd_cd_forms_are_not_simple(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize(
    "command, expected",
    [
        ('git rebase -x "git merge x" HEAD~1', [swept("rebase", ["-x", "git", "merge", "x", "HEAD~1"]), swept("merge", ["x", "HEAD~1"])]),
        ("git bisect run git merge x", [swept("bisect", ["run", "git", "merge", "x"]), swept("merge", ["x"])]),
        ("git submodule foreach 'git merge x'", [swept("submodule", ["foreach", "git", "merge", "x"]), swept("merge", ["x"])]),
        ("git filter-branch --tree-filter 'git merge x' HEAD", [swept("filter-branch", ["--tree-filter", "git", "merge", "x", "HEAD"]), swept("merge", ["x", "HEAD"])]),
        ("git difftool --extcmd 'git merge x'", [swept("difftool", ["--extcmd", "git", "merge", "x"]), swept("merge", ["x"])]),
        ("git mergetool --tool x 'git merge y'", [swept("mergetool", ["--tool", "x", "git", "merge", "y"]), swept("merge", ["y"])]),
        ("rg --pre 'git merge x' foo .", [swept("merge", ["x", "foo", "."])]),
        ("rg --hostname-bin 'git merge x' foo .", [swept("merge", ["x", "foo", "."])]),
    ],
)
def test_git_words_in_arguments_that_run_commands_are_not_data(command, expected):
    assert summarize(command) == expected


def test_a_harmless_git_argument_still_reads_as_data_for_a_non_running_subcommand():
    assert summarize("git rebase main") == [("rebase", ["main"], "/w", False)]


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git merge \"x", [swept("merge", ["x"])]),
        ("git merge 'x", [swept("merge", ["x"])]),
        ("git merge x\\", [swept("merge", ["x"])]),
        ("git merge \\\nx", [swept("merge", ["x"])]),
        ("git \\\nmerge x", [swept("merge", ["x"])]),
        ("git -C /a \\\n merge x", [swept("merge", ["x"])]),
        ("cd /a && \\\ngit merge y", [swept("merge", ["y"])]),
        ('git commit -m "a \\\nb"', [swept("commit", ["-m", "a", "b"])]),
        ('git commit -m "a "$x', [swept("commit", ["-m", "a", "$x"])]),
        ('git commit -m "a $x"', [swept("commit", ["-m", "a", "$x"])]),
        ('git commit -m "a `x`"', [swept("commit", ["-m", "a"])]),
    ],
)
def test_broken_quotes_and_line_continuations_use_the_wide_sweep(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize(
    "command",
    [
        "true $(true); g''it merge x",
        "true $(true); g\\it merge x",
        'true $(true); g""it merge x',
        "true $(true); \"g\"it merge x",
        "true $(true); 'g'\"i\"t merge x",
    ],
)
def test_quotes_inside_the_word_git_do_not_hide_it(command):
    assert summarize(command) == [swept("merge", ["x"])]


def test_wide_sweep_reports_each_mention_once():
    assert summarize("echo $X; $'git' push origin main") == [swept("push", ["origin", "main"])]


def test_wide_sweep_reads_arguments_up_to_the_next_separator():
    assert summarize("echo $X; git merge x; git push origin main") == [
        swept("merge", ["x"]),
        swept("push", ["origin", "main"]),
    ]


def test_wide_sweep_reads_a_dashed_command_after_a_path():
    result = summarize("/usr/lib/git-core/git-merge a")

    assert swept("merge", ["a"]) in result


@pytest.mark.parametrize(
    "command",
    ["echo $X; digit merge x", "echo $X; github merge x", "echo $X; mygit merge x", "echo $X; gitk", "echo $X; .git merge x", "echo $X; x.git merge y", "echo $X; GIT_DIR=/x"],
)
def test_words_that_only_contain_git_are_not_a_mention(command):
    assert summarize(command) == []


def test_wide_sweep_mixes_nothing_with_the_precise_pass():
    result = summarize("cd /a && git status && echo $(true) && git merge x")

    assert all(item[2] is None and item[3] for item in result)
    assert [item[0] for item in result] == ["status", "merge"]


def test_a_relative_git_option_stays_unresolved_when_the_folder_is_unresolved():
    assert summarize("cd ~ && git -C sub merge y") == [("merge", ["y"], None, True)]


@pytest.mark.parametrize(
    "command",
    [
        "bash -c 'g'\"'\"''\"'\"'it push origin main'",
        "sh -c \"g\\\\it push origin main\"",
        "env 'g\"\"it' push origin main",
    ],
)
def test_a_word_git_split_by_quotes_in_another_command_is_not_harmless(command):
    result = summarize(command)

    assert [item[0] for item in result] == ["push"]
    assert all(item[2] is None and item[3] for item in result)


# --- revision 1: data that reaches a command that executes ------------------


def subcommands(command):
    """Return the subcommands reported for a command, asserting all are unresolved."""
    result = summarize(command)
    assert all(item[2] is None and item[3] for item in result)
    return [item[0] for item in result]


@pytest.mark.parametrize(
    "command, expected",
    [
        ("echo 'git merge x' | sh", "merge"),
        ("echo git push origin main | bash", "push"),
        ("printf 'git merge x' | zsh", "merge"),
        ("grep -h 'git merge' notes.txt | sh", "merge"),
        ("echo 'git merge x' | perl -ne 'system $_'", "merge"),
        ("echo 'git merge x' | tee s.sh; sh s.sh", "merge"),
        ("git log -1 --format='git merge x' | sh", "merge"),
        ("git commit -m 'git merge x'; git log -1 --format=%s | sh", "merge"),
    ],
)
def test_data_that_mentions_git_and_reaches_an_unknown_command_is_swept(command, expected):
    assert expected in subcommands(command)


# --- revision 1: subcommands whose arguments may run commands ---------------


@pytest.mark.parametrize(
    "command",
    [
        "git fetch --upload-pack='git merge feature; git-upload-pack' .",
        "git ls-remote --upload-pack='git merge x' .",
        "git grep -O'git merge feature #' -e x",
        "git push --receive-pack='git merge x' origin feature",
        "git archive --exec='git merge x' --remote=o HEAD",
    ],
)
def test_a_subcommand_outside_the_data_list_with_git_in_an_argument_is_swept(command):
    assert "merge" in subcommands(command)


# --- revision 1: -c only with harmless keys ---------------------------------


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git -c core.pager='git merge x' log", "merge"),
        ("git -c diff.external=x diff", "diff"),
        ("git -c protocol.ext.allow=always fetch 'ext::sh -c git% merge% feature'", "fetch"),
        ("git -c core.sshCommand=x fetch", "fetch"),
        ("git -c core.fsmonitor=x status", "status"),
    ],
)
def test_a_config_key_outside_the_closed_list_is_swept(command, expected):
    assert expected in subcommands(command)


# --- revision 1: a first word that may expand into git ----------------------


@pytest.mark.parametrize(
    "command, words",
    [
        ("gi? merge x", ["gi?", "merge", "x"]),
        ("/usr/bin/gi[t] merge x", ["/usr/bin/gi[t]", "merge", "x"]),
        ("'$GIT' merge x", ["$GIT", "merge", "x"]),
        ("g* merge x", ["g*", "merge", "x"]),
    ],
)
def test_a_command_name_that_may_expand_into_git_is_a_sentinel(command, words):
    assert summarize(command) == [(None, words, None, True)]


# --- revision 1: frequent forms read precisely ------------------------------


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git push -u origin HEAD 2>&1", [("push", ["-u", "origin", "HEAD"], "/w", False)]),
        ("git status > out.txt", [("status", [], "/w", False)]),
        ("git status >out.txt", [("status", [], "/w", False)]),
        ("git status >> log/out.txt", [("status", [], "/w", False)]),
        ("git status 2>/dev/null", [("status", [], "/w", False)]),
        ("git status 2> err.txt", [("status", [], "/w", False)]),
        ("git merge x >out", [("merge", ["x"], "/w", False)]),
        ("git log 2>&1 | cat", [("log", [], "/w", False)]),
        ("git status >&2", [("status", [], "/w", False)]),
        ('echo "git merge x" > out.txt', []),
        ("echo a>b && git status", [("status", [], "/w", False)]),
        ("git commit -m a 2>&1 && git push origin main",
         [("commit", ["-m", "a"], "/w", False), ("push", ["origin", "main"], "/w", False)]),
        ("echo '2'>x", []),
    ],
)
def test_literal_redirections_are_read_precisely(command, expected):
    assert summarize(command) == expected


HEREDOC_BODY = "feat: merge to main\n\nsecond line with git merge feature"
HEREDOC_COMMAND = "git commit -m \"$(cat <<'EOF'\n" + HEREDOC_BODY + "\nEOF\n)\""


@pytest.mark.parametrize(
    "command",
    [
        HEREDOC_COMMAND,
        HEREDOC_COMMAND.replace("<<'EOF'", '<<"EOF"'),
        HEREDOC_COMMAND.replace("-m", "--message"),
        HEREDOC_COMMAND.replace("EOF", "END_OF_MSG"),
    ],
)
def test_a_commit_message_from_a_quoted_heredoc_is_data(command):
    flag = "--message" if "--message" in command else "-m"

    assert summarize(command) == [("commit", [flag, HEREDOC_BODY], "/w", False)]


def test_a_heredoc_commit_can_be_followed_by_another_git_call():
    result = summarize(HEREDOC_COMMAND + " && git push origin main")

    assert [item[:1] + item[2:] for item in result] == [
        ("commit", "/w", False),
        ("push", "/w", False),
    ]




@pytest.mark.parametrize(
    "command",
    [
        "env -S'\"g\"it merge x'",
        "env -S'g\"\"it merge x'",
        "env -S\"g\"it' merge x'",
    ],
)
def test_an_env_split_string_glued_to_a_quoted_git_is_swept(command):
    assert summarize(command) == [swept("merge", ["x"])]
