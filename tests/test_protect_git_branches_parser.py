"""Unit tests for the shell command parser of protect_git_branches."""

import pytest

from protect_git_branches import GitInvocation, find_git_invocations, split_segments

WORKDIR = "/w"


def summarize(command, cwd=WORKDIR):
    """Return (subcommand, args, directory, unresolved) tuples for a command."""
    return [
        (item.subcommand, item.args, item.directory, item.unresolved)
        for item in find_git_invocations(command, cwd)
    ]


def test_git_invocation_exposes_named_fields():
    invocation = GitInvocation("merge", ["x"], "/w", False)

    assert (invocation.subcommand, invocation.args) == ("merge", ["x"])
    assert (invocation.directory, invocation.unresolved) == ("/w", False)


# --- split_segments ---------------------------------------------------------


@pytest.mark.parametrize(
    "command, expected",
    [
        ("a && b", [["a"], ["b"]]),
        ("a || b", [["a"], ["b"]]),
        ("a ; b", [["a"], ["b"]]),
        ("a | b", [["a"], ["b"]]),
        ("a & b", [["a"], ["b"]]),
        ("a\nb", [["a"], ["b"]]),
        ("a $(b)", [["a", "$"], ["b"]]),
        ("a `b`", [["a", "`"], ["b", "`"]]),
        ("(a) b", [["a"], ["b"]]),
    ],
)
def test_split_segments_cuts_at_every_separator(command, expected):
    assert split_segments(command) == expected


def test_split_segments_returns_tokens_per_segment():
    segments = split_segments("ls -la && git merge x; echo done")

    assert segments == [["ls", "-la"], ["git", "merge", "x"], ["echo", "done"]]


def test_split_segments_keeps_quoted_separator_inside_one_token():
    segments = split_segments('git commit -m "texto; git merge x"')

    assert segments == [["git", "commit", "-m", "texto; git merge x"]]


def test_split_segments_drops_redirections_and_their_target():
    segments = split_segments("git merge x > out.txt")

    assert segments == [["git", "merge", "x"]]


@pytest.mark.parametrize("command", ["", "   ", None, 5, ";", "&&", "()"])
def test_split_segments_returns_empty_list_for_empty_or_invalid_input(command):
    assert split_segments(command) == []


def test_split_segments_keeps_words_that_follow_a_redirection_target():
    segments = split_segments("git merge > out.txt x")

    assert segments == [["git", "merge", "x"]]


def test_split_segments_closes_an_unbalanced_double_quote():
    assert split_segments('git merge "x') == [["git", "merge", "x"]]


def test_split_segments_closes_an_unbalanced_single_quote():
    assert split_segments("git merge 'x") == [["git", "merge", "x"]]


def test_split_segments_falls_back_to_whitespace_split_on_dangling_escape():
    assert split_segments('git merge "x\\') == [["git", "merge", '"x\\']]


# --- find_git_invocations: basics -------------------------------------------


def test_finds_merge_with_working_directory():
    assert summarize("git merge feature") == [("merge", ["feature"], "/w", False)]


@pytest.mark.parametrize("command", ["git", "git --version"])
def test_subcommand_is_none_without_subcommand(command):
    assert summarize(command) == [(None, [], "/w", False)]


def test_merge_base_is_not_merge():
    result = summarize("git merge-base main feature")

    assert result == [("merge-base", ["main", "feature"], "/w", False)]


def test_mergetool_is_not_merge():
    assert summarize("git mergetool")[0][0] == "mergetool"


@pytest.mark.parametrize("command", ["", "   ", "ls -la", "echo hi", "gitk", "digit merge x"])
def test_no_invocation_for_non_git_commands(command):
    assert find_git_invocations(command, WORKDIR) == []


@pytest.mark.parametrize("command", [None, 5, [], b"git merge x"])
def test_no_invocation_for_non_string_commands(command):
    assert find_git_invocations(command, WORKDIR) == []


@pytest.mark.parametrize("command", ['echo "git merge x"', 'grep -r "git push origin main" .'])
def test_git_text_inside_arguments_is_not_an_invocation(command):
    assert find_git_invocations(command, WORKDIR) == []


def test_unbalanced_quote_does_not_raise():
    assert summarize('git merge "x') == [("merge", ["x"], "/w", False)]


# --- find_git_invocations: separators ---------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        "ls && git merge x",
        "ls || git merge x",
        "ls ; git merge x",
        "ls | git merge x",
        "ls & git merge x",
        "ls\ngit merge x",
        "echo $(git merge x)",
        "(git merge x)",
    ],
)
def test_detects_git_after_each_separator(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


def test_detects_git_inside_backticks():
    result = summarize("echo `git merge x`")

    assert [item[0] for item in result] == ["merge"]


def test_detects_git_in_every_segment():
    result = summarize("git fetch && git merge x; git push origin main")

    assert [item[0] for item in result] == ["fetch", "merge", "push"]


def test_quoted_separator_yields_a_single_commit_invocation():
    result = summarize('git commit -m "texto; git merge x"')

    assert result == [("commit", ["-m", "texto; git merge x"], "/w", False)]


def test_unquoted_separator_in_commit_message_yields_two_invocations():
    result = summarize("git commit -m a; git merge x")

    assert [item[0] for item in result] == ["commit", "merge"]


# --- find_git_invocations: directories --------------------------------------


def test_dash_c_absolute_path_sets_directory():
    assert summarize("git -C /repo merge x") == [("merge", ["x"], "/repo", False)]


def test_repeated_dash_c_options_accumulate():
    assert summarize("git -C a -C b merge x")[0][2] == "/w/a/b"


def test_dash_c_relative_parent_is_resolved():
    assert summarize("git -C ../x merge y")[0][2] == "/x"


def test_dash_c_without_subcommand_keeps_the_directory():
    assert summarize("git -C /repo") == [(None, [], "/repo", False)]


def test_dash_c_with_previous_directory_marker_is_unresolved():
    assert summarize("git -C - merge x")[0][3] is True


def test_dash_c_with_variable_is_unresolved():
    assert summarize("git -C $REPO merge y")[0][3] is True


def test_dash_c_without_value_is_unresolved():
    assert summarize("git -C")[0][3] is True


def test_dash_lowercase_c_value_is_skipped():
    result = summarize("git -c user.name=x merge y")

    assert result == [("merge", ["y"], "/w", False)]


def test_cd_absolute_sets_directory_for_following_git():
    assert summarize("cd /repo && git merge x") == [("merge", ["x"], "/repo", False)]


@pytest.mark.parametrize("separator", [";", "||", "\n"])
def test_cd_not_chained_with_and_leaves_the_directory_unresolved(separator):
    result = summarize("cd sub " + separator + " git merge x")

    assert result == [("merge", ["x"], None, True)]


def test_cd_accepts_option_before_the_target():
    assert summarize("cd -P sub && git merge x")[0][2] == "/w/sub"


def test_cd_and_dash_c_combine():
    assert summarize("cd sub && git -C inner merge x")[0][2] == "/w/sub/inner"


@pytest.mark.parametrize("target", ["$DIR", "-", "~", "~/proj", "$(pwd)"])
def test_cd_to_unknown_target_makes_later_git_unresolved(target):
    result = summarize("cd " + target + " && git merge x")

    assert result[0][0] == "merge"
    assert result[0][3] is True


def test_cd_without_target_is_unresolved():
    assert summarize("cd && git merge x")[0][3] is True


def test_unresolved_directory_stays_unresolved_after_relative_cd():
    assert summarize("cd $DIR && cd sub && git merge x")[0][3] is True


def test_missing_cwd_makes_invocation_unresolved():
    result = [item.unresolved for item in find_git_invocations("git merge x", None)]

    assert result == [True]


@pytest.mark.parametrize("cwd", [5, "", "relative/path"])
def test_invalid_cwd_makes_invocation_unresolved(cwd):
    result = [item.unresolved for item in find_git_invocations("git merge x", cwd)]

    assert result == [True]


# --- find_git_invocations: wrappers -----------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        "sudo git merge x",
        "sudo -u root git merge x",
        "sudo -E git merge x",
        "env A=1 git merge x",
        "env -i A=1 git merge x",
        "A=1 git merge x",
        "command git merge x",
        "time git merge x",
        "nohup git merge x",
        "exec git merge x",
        "/usr/bin/git merge x",
        "sudo env A=1 nohup /usr/bin/git merge x",
        "sudo -g wheel git merge x",
        "nice -n 5 git merge x",
        "nice git merge x",
    ],
)
def test_wrappers_are_stripped(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


def test_wrapper_without_command_yields_nothing():
    assert find_git_invocations("sudo", WORKDIR) == []


@pytest.mark.parametrize(
    "command",
    [
        'bash -c "git merge x"',
        "sh -c 'git merge x'",
        "zsh -c 'git merge x'",
        "bash -lc 'git merge x'",
        "sudo bash -c 'git merge x'",
        "/bin/bash -c 'cd /w && git merge x'",
        "dash -c 'git merge x'",
        "ksh -c 'git merge x'",
        "bash -x -c 'git merge x'",
        "bash -c 'git merge x' arg0",
    ],
)
def test_nested_shell_commands_are_parsed(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


def test_nested_shell_inherits_the_current_directory():
    assert summarize("cd sub && bash -c 'git merge x'")[0][2] == "/w/sub"


def test_nested_shell_cd_does_not_leak_to_the_outer_shell():
    result = summarize("bash -c 'cd /other' && git merge x")

    assert result == [("merge", ["x"], "/w", False)]


def test_nested_shell_inherits_unresolved_directory():
    assert summarize("cd $D && bash -c 'git merge x'")[0][3] is True


def test_shell_without_dash_c_is_not_parsed():
    assert find_git_invocations("bash script.sh git merge x", WORKDIR) == []


def test_shell_dash_c_without_script_yields_nothing():
    assert find_git_invocations("bash -c", WORKDIR) == []


# --- find_git_invocations: unresolved ---------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        "GIT_DIR=/x git merge y",
        "GIT_WORK_TREE=/x git merge y",
        "env GIT_DIR=/x git merge y",
        "git --git-dir=/x merge y",
        "git --work-tree=/x merge y",
        "git --git-dir /x merge y",
        "git --work-tree /x merge y",
        "export GIT_DIR=/x; git merge y",
        "GIT_DIR=/x; git merge y",
    ],
)
def test_git_directory_overrides_are_unresolved(command):
    result = summarize(command)

    assert result[-1][0] == "merge"
    assert result[-1][1] == ["y"]
    assert result[-1][3] is True


def test_other_environment_assignments_do_not_make_it_unresolved():
    assert summarize("export A=1; git merge y")[0][3] is False


@pytest.mark.parametrize("option", ["--namespace", "--super-prefix", "--config-env"])
def test_global_options_with_value_are_skipped(option):
    result = summarize("git " + option + " v merge y")

    assert result == [("merge", ["y"], "/w", False)]


def test_global_options_without_value_are_skipped():
    result = summarize("git --no-pager -p merge y")

    assert result == [("merge", ["y"], "/w", False)]


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git push origin $BRANCH", ("push", ["origin", "$BRANCH"])),
        ("git merge $(cat f)", ("merge", ["$"])),
        ("git merge `cat f`", ("merge", ["`"])),
    ],
)
def test_arguments_with_expansions_are_unresolved(command, expected):
    result = summarize(command)

    assert result[0][:2] == expected
    assert result[0][3] is True


def test_literal_arguments_are_resolved():
    assert summarize("git push origin main")[0][3] is False


def test_invocations_are_returned_in_command_order():
    result = summarize("git a && bash -c 'git b' && git c")

    assert [item[0] for item in result] == ["a", "b", "c"]


# --- revision 1: characterization of behavior that already works -------------


def test_uppercase_letters_in_arguments_are_preserved():
    assert summarize("git merge FIX/X") == [("merge", ["FIX/X"], "/w", False)]


def test_uppercase_assignment_names_are_not_git_location_variables():
    assert summarize("X=1 git merge FIX/X") == [("merge", ["FIX/X"], "/w", False)]


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git $(echo merge) x", ("$", [])),
        ("git `echo merge` x", ("`", [])),
        ("git $SUB x", ("$SUB", ["x"])),
    ],
)
def test_subcommand_with_an_expansion_is_unresolved(command, expected):
    result = summarize(command)

    assert result == [(expected[0], expected[1], "/w", True)]


def test_case_clauses_hide_nothing():
    result = summarize("case x in a) git merge x;; esac")

    assert result == [("merge", ["x"], "/w", False)]


@pytest.mark.parametrize(
    "command", ["git merge x &> out", "git merge x >> out", "git merge x >&2", "git merge x > out"]
)
def test_redirection_operators_are_dropped_with_their_target(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


def test_a_number_separated_from_the_redirection_is_an_argument():
    assert summarize("git merge 2 > out") == [("merge", ["2"], "/w", False)]


def test_a_quoted_number_before_a_redirection_is_an_argument():
    assert summarize('git merge "2">out') == [("merge", ["2"], "/w", False)]


def test_cd_relative_chained_with_and_is_resolved():
    assert summarize("cd sub && git merge x") == [("merge", ["x"], "/w/sub", False)]


def test_consecutive_cd_chained_with_and_accumulate():
    assert summarize("cd /x && cd y && git merge z")[0][2] == "/x/y"


def test_cd_chained_with_and_reaches_a_following_subshell_and_command():
    result = summarize("cd /x && (git a) && git b")

    assert result == [("a", [], "/x", False), ("b", [], "/x", False)]


def test_cd_through_command_builtin_wrapper_changes_directory():
    assert summarize("command cd /x && git merge y") == [("merge", ["y"], "/x", False)]


@pytest.mark.parametrize("command", ["echo '$(git merge x)'", "echo 'a `git merge x` b'"])
def test_substitution_text_inside_single_quotes_is_not_an_invocation(command):
    assert find_git_invocations(command, WORKDIR) == []


def test_shell_flag_cluster_with_c_is_recognised():
    assert summarize("bash -ec 'git merge x'") == [("merge", ["x"], "/w", False)]


# --- revision 1: '#' is only a plain character -------------------------------


@pytest.mark.parametrize(
    "command, expected",
    [
        ("echo issue#12 && git push origin main", [("push", ["origin", "main"], "/w", False)]),
        ("echo a#b; git merge x", [("merge", ["x"], "/w", False)]),
        ("cd /a#b && git merge x", [("merge", ["x"], "/a#b", False)]),
        ("cd /a#b; git merge x", [("merge", ["x"], None, True)]),
        ("git push origin main #x", [("push", ["origin", "main", "#x"], "/w", False)]),
        ("ls # ; git merge x", [("merge", ["x"], "/w", False)]),
    ],
)
def test_hash_never_starts_a_comment(command, expected):
    assert summarize(command) == expected


def test_split_segments_keeps_a_hash_inside_a_word():
    assert split_segments("a#b c") == [["a#b", "c"]]


# --- revision 1: numeric file descriptors in redirections --------------------


@pytest.mark.parametrize(
    "command",
    [
        "git push origin main 2>&1",
        "git push origin main 2> /dev/null",
        "git push origin main 1>out",
        "git push origin main 2>>err",
        "git push origin main 0<in",
        "git push origin main 10>out",
        "git push 2>&1 origin main",
        "git push origin main 2>&1 | tee log",
    ],
)
def test_file_descriptor_before_a_redirection_is_not_an_argument(command):
    assert summarize(command)[:1] == [("push", ["origin", "main"], "/w", False)]


def test_file_descriptor_redirection_without_arguments_leaves_no_arguments():
    assert summarize("git push 2>&1") == [("push", [], "/w", False)]


def test_split_segments_drops_the_file_descriptor_of_a_redirection():
    assert split_segments("git push 2>&1") == [["git", "push"]]


# --- revision 1: where a cd really applies -----------------------------------


@pytest.mark.parametrize(
    "command, expected_last",
    [
        ("(cd /tmp); git merge x", ("merge", ["x"], "/w", False)),
        ("(cd /tmp) && git merge x", ("merge", ["x"], "/w", False)),
        ("cd /x | git merge y", ("merge", ["y"], "/w", False)),
        ("echo a | cd /x && git merge y", ("merge", ["y"], "/w", False)),
        ("cd /x & git merge y", ("merge", ["y"], "/w", False)),
        ("cd /x && git status & git merge y", ("merge", ["y"], "/w", False)),
        ("echo $(cd /tmp && true) && git merge x", ("merge", ["x"], "/w", False)),
        ("echo `cd /tmp && true`; git merge x", ("merge", ["x"], "/w", False)),
        ("(cd /o && git status); git merge x", ("merge", ["x"], "/w", False)),
    ],
)
def test_cd_inside_a_subshell_or_pipeline_does_not_reach_later_commands(command, expected_last):
    assert summarize(command)[-1:] == [expected_last]


def test_cd_followed_by_a_closing_parenthesis_in_a_case_pattern_is_kept():
    command = "(cd /x && case a in b) git m;; esac); git n"

    assert summarize(command) == [("m", [], "/x", False), ("n", [], "/w", False)]


@pytest.mark.parametrize(
    "command",
    [
        "{ cd /x; }; git merge y",
        "cd /x && git a || git merge y",
        "cd /x && git a; git merge y",
        "if cd /x; then git merge y; fi",
        "! cd /x && git merge y",
        "popd && git merge y",
        "pushd && git merge y",
        "pushd +1 && git merge y",
        "cd /tm* && git merge y",
        "cd /tm? && git merge y",
        "cd /tm[a] && git merge y",
        "cd {a,b} && git merge y",
        "sudo cd /x && git merge y",
        "env cd /x && git merge y",
    ],
)
def test_cd_that_may_not_apply_leaves_the_directory_unresolved(command):
    assert summarize(command)[-1:] == [("merge", ["y"], None, True)]


def test_cd_chain_with_or_keeps_the_directory_for_the_commands_after_and():
    result = summarize("cd /x && git a || git b")

    assert result == [("a", [], "/x", False), ("b", [], None, True)]


def test_pushd_is_treated_as_cd():
    assert summarize("pushd /x && git merge y") == [("merge", ["y"], "/x", False)]


def test_builtin_cd_changes_directory():
    assert summarize("builtin cd /x && git merge y") == [("merge", ["y"], "/x", False)]


def test_subshell_cd_does_not_reach_the_commands_after_it_in_the_pipeline():
    result = summarize("(cd /x && git a) | git b")

    assert result == [("a", [], "/x", False), ("b", [], "/w", False)]


# --- revision 1: reserved words and braces do not hide an invocation ---------


@pytest.mark.parametrize(
    "command",
    [
        "{ git merge x; }",
        "if true; then git merge x; fi",
        "if false; then true; elif true; then git merge x; fi",
        "if false; then true; else git merge x; fi",
        "for i in 1; do git merge x; done",
        "while true; do git merge x; done",
        "until false; do git merge x; done",
        "! git merge x",
        "coproc git merge x",
        "coproc NAME { git merge x; }",
        "select i in a; do git merge x; done",
        "time ! git merge x",
    ],
)
def test_reserved_words_do_not_hide_the_invocation(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


def test_reserved_words_do_not_hide_a_push():
    result = summarize("for i in 1; do git push origin main; done")

    assert result == [("push", ["origin", "main"], "/w", False)]


@pytest.mark.parametrize(
    "command",
    [
        "f(){ git merge x; }; f",
        "f() { git merge x; }",
        "f () { git merge x; }",
        "function f { git merge x; }",
        "function f() { git merge x; }",
    ],
)
def test_function_bodies_are_scanned_and_unresolved(command):
    assert summarize(command) == [("merge", ["x"], "/w", True)]


def test_a_function_definition_makes_later_invocations_unresolved():
    assert summarize("f(){ :; }; git merge x") == [("merge", ["x"], "/w", True)]


# --- revision 1: wrapper options ---------------------------------------------


@pytest.mark.parametrize(
    "command, expected_directory",
    [
        ("env -C /x git merge y", "/x"),
        ("env --chdir=/x git merge y", "/x"),
        ("env --chdir /x git merge y", "/x"),
        ("env -C sub git merge y", "/w/sub"),
        ("sudo -D /x git merge y", "/x"),
        ("sudo --chdir=/x git merge y", "/x"),
        ("sudo -u root -D /x git merge y", "/x"),
        ("sudo -D/x git merge y", "/x"),
        ("sudo env -C /x git merge y", "/x"),
    ],
)
def test_wrapper_change_directory_options_set_the_directory(command, expected_directory):
    assert summarize(command) == [("merge", ["y"], expected_directory, False)]


def test_wrapper_change_directory_option_with_unknown_target_is_unresolved():
    assert summarize("env -C $D git merge y") == [("merge", ["y"], None, True)]


def test_wrapper_change_directory_option_takes_the_next_word_as_its_value():
    assert find_git_invocations("env -C git merge y", WORKDIR) == []


@pytest.mark.parametrize(
    "command",
    [
        "timeout 60 git push origin main",
        "timeout -s KILL 5 git push origin main",
        "timeout -k 3 5 git push origin main",
        "timeout --signal=KILL 5 git push origin main",
        "timeout --kill-after=3 5 git push origin main",
        "timeout --foreground 5 git push origin main",
        "timeout -- 5 git push origin main",
    ],
)
def test_timeout_options_and_duration_are_skipped(command):
    assert summarize(command) == [("push", ["origin", "main"], "/w", False)]


@pytest.mark.parametrize(
    "command",
    [
        "echo x | xargs git merge",
        "echo x | xargs -I {} git merge",
        "echo x | xargs -I{} git merge",
        "echo x | xargs -n 1 -P 4 git merge",
        "echo x | xargs -n1 git merge",
        "echo x | xargs -d , git merge",
        "echo x | xargs -a f git merge",
        "echo x | xargs -L 1 git merge",
        "echo x | xargs -s 100 git merge",
        "echo x | xargs -0 -r git merge",
        "echo x | xargs --max-args=1 git merge",
    ],
)
def test_xargs_runs_the_command_with_arguments_that_are_unknown(command):
    assert summarize(command)[-1:] == [("merge", [], "/w", True)]


@pytest.mark.parametrize(
    "command",
    [
        "stdbuf -oL git merge x",
        "stdbuf -o L git merge x",
        "stdbuf --output=L git merge x",
        "doas git merge x",
        "doas -u root git merge x",
        "sudo -iu root git merge x",
        "sudo --user root git merge x",
        "setsid git merge x",
        "setsid -w git merge x",
        "ionice -c 3 git merge x",
        "builtin command git merge x",
    ],
)
def test_more_wrappers_are_stripped(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


@pytest.mark.parametrize(
    "command",
    [
        "sudo --weird git merge x",
        "sudo -X val git merge x",
        "sudo -Xu root git merge x",
        "timeout --weird 5 git merge x",
        "env --weird git merge x",
        "doas -X git merge x",
    ],
)
def test_wrapper_with_an_unknown_option_still_finds_git_and_is_unresolved(command):
    assert summarize(command) == [("merge", ["x"], "/w", True)]


def test_wrapper_with_an_unknown_option_still_finds_a_nested_shell():
    assert summarize("sudo -X val bash -c 'git merge x'") == [("merge", ["x"], "/w", True)]


@pytest.mark.parametrize(
    "command",
    [
        "bash -o pipefail -c 'git merge x'",
        "bash -O extglob -c 'git merge x'",
        "bash +O extglob -c 'git merge x'",
        "bash +o noglob -c 'git merge x'",
        "bash -co pipefail 'git merge x'",
        "bash --rcfile f -c 'git merge x'",
        "bash -o pipefail -O extglob -c 'git merge x'",
    ],
)
def test_shell_options_with_a_value_are_skipped_before_dash_c(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


@pytest.mark.parametrize(
    "command",
    [
        "GIT_DIR=/x bash -c 'git merge y'",
        "env GIT_DIR=/x sh -c 'git merge y'",
        "GIT_WORK_TREE=/x eval git merge y",
    ],
)
def test_git_location_variables_reach_a_nested_script(command):
    assert summarize(command) == [("merge", ["y"], "/w", True)]


# --- revision 1: indirect forms that fit in the parser -----------------------


@pytest.mark.parametrize(
    "command",
    ['eval "git merge x"', "eval git merge x", "eval 'git merge x'"],
)
def test_eval_arguments_are_parsed_as_a_script(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


def test_eval_cd_changes_the_directory_of_the_current_shell():
    assert summarize('eval "cd /x" && git merge y') == [("merge", ["y"], "/x", False)]


def test_eval_cd_not_chained_leaves_the_directory_unresolved():
    assert summarize('eval "cd /x"; git merge y') == [("merge", ["y"], None, True)]


def test_eval_inherits_the_current_directory():
    assert summarize('cd /x && eval "git merge y"') == [("merge", ["y"], "/x", False)]


@pytest.mark.parametrize(
    "command",
    [
        "git -c alias.m=merge m x",
        "git -c ALIAS.m=merge m x",
        "git --config-env alias.m=VAR m x",
        "git --config-env=alias.m=VAR m x",
        "git -c include.path=f m x",
        "git -c includeIf.gitdir:/a.path=f m x",
    ],
)
def test_git_alias_definitions_on_the_command_line_are_unresolved(command):
    assert [item[3] for item in summarize(command)] == [True]


@pytest.mark.parametrize(
    "command",
    [
        "declare -x GIT_DIR=/x; git merge y",
        "typeset -x GIT_DIR=/x; git merge y",
        "declare GIT_WORK_TREE=/x; git merge y",
        "readonly GIT_DIR=/x; git merge y",
        "export GIT_CONFIG_COUNT=1; git merge y",
        "GIT_CONFIG_PARAMETERS=x git merge y",
        "env GIT_CONFIG_COUNT=1 git merge y",
    ],
)
def test_more_environment_setters_and_variables_are_unresolved(command):
    assert summarize(command)[-1:] == [("merge", ["y"], "/w", True)]


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git merge \\\nx", [("merge", ["x"], "/w", False)]),
        ("git \\\nmerge x", [("merge", ["x"], "/w", False)]),
        ("cd /x && \\\ngit merge y", [("merge", ["y"], "/x", False)]),
    ],
)
def test_line_continuation_joins_the_lines(command, expected):
    assert summarize(command) == expected


def test_split_segments_joins_a_continued_line():
    assert split_segments("git merge \\\nx") == [["git", "merge", "x"]]


@pytest.mark.parametrize(
    "command",
    ['echo "$(git merge x)"', 'echo "a `git merge x` b"', 'echo "$(echo "b") $(git merge x)"'],
)
def test_substitutions_inside_double_quotes_are_scanned(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


def test_substitution_inside_double_quotes_runs_before_its_command():
    result = summarize('git commit -m "$(git merge x)"')

    assert [item[0] for item in result] == ["merge", "commit"]
    assert result[1][3] is True


def test_cd_inside_a_double_quoted_substitution_does_not_leak():
    result = summarize('echo "$(cd /x && git a)"; git b')

    assert result == [("a", [], "/x", False), ("b", [], "/w", False)]


def test_process_substitution_does_not_swallow_the_command_inside():
    assert summarize("diff <(git merge x) f") == [("merge", ["x"], "/w", False)]


def test_process_substitution_output_form_is_scanned():
    assert summarize("tee >(git merge x)") == [("merge", ["x"], "/w", False)]


def test_split_segments_keeps_the_command_inside_a_process_substitution():
    assert split_segments("a <(b) c") == [["a"], ["b"], ["c"]]



# --- revision 1: loops and wrappers, behavior that already holds ---------------


@pytest.mark.parametrize(
    "command",
    [
        "for d in a b; do cd $d && git merge x; done",
        "while cd /x; do git merge x; done",
        "for a in 1; do for b in 2; do cd /x; done; git merge x; done",
    ],
)
def test_invocations_after_a_cd_inside_a_loop_have_no_directory(command):
    assert summarize(command) == [("merge", ["x"], None, True)]


def test_directory_after_a_loop_that_changes_directory_is_unresolved():
    result = summarize("for d in a; do cd /x; done; git merge z")

    assert result == [("merge", ["z"], None, True)]


def test_a_loop_without_cd_keeps_the_directory_resolved():
    result = summarize("for d in a b; do git merge x; done; git push origin main")

    assert result == [("merge", ["x"], "/w", False), ("push", ["origin", "main"], "/w", False)]


def test_a_loop_closes_before_the_next_one_starts():
    command = "for a in 1; do cd /x; done; for b in 2; do git merge y; done"

    assert summarize(command) == [("merge", ["y"], None, True)]


def test_a_command_line_word_does_not_hide_a_git_that_comes_first():
    result = summarize("sudo -X 'a b' git merge x")

    assert result == [("merge", ["x"], "/w", True)]


def test_a_word_with_spaces_is_not_a_script_when_every_option_is_understood():
    assert find_git_invocations("sudo 'git merge x'", WORKDIR) == []


# --- revision 1: loops that change directory and wrappers that take a script --


@pytest.mark.parametrize(
    "command",
    [
        "for d in a b; do git merge x; cd ..; done",
        "until false; do git merge x; pushd /y; done",
        "ls | while read l; do git merge x; cd /y; done",
    ],
)
def test_invocations_before_a_cd_inside_a_loop_are_unresolved(command):
    assert summarize(command) == [("merge", ["x"], "/w", True)]


@pytest.mark.parametrize(
    "command",
    [
        "env -S 'git merge x'",
        "sudo -s 'git merge x'",
        "sudo -X 'git merge x'",
        "timeout --weird 'git merge x'",
    ],
)
def test_wrapper_that_receives_a_whole_command_line_is_scanned(command):
    assert summarize(command) == [("merge", ["x"], "/w", True)]


def test_env_lone_dash_is_an_option():
    assert summarize("env - git merge x") == [("merge", ["x"], "/w", False)]


# --- revision 1: conditional cd, brace groups in pipelines, shells, git-<sub> ---


@pytest.mark.parametrize(
    "command, expected",
    [
        ("cd /a || cd /b && git d", [("d", [], None, True)]),
        ("git a || cd /b && git d", [("a", [], "/w", False), ("d", [], None, True)]),
        ("cd /a && cd /b || cd /c && git d", [("d", [], None, True)]),
    ],
)
def test_cd_that_only_runs_when_the_previous_command_failed_is_unresolved(command, expected):
    assert summarize(command) == expected


def test_cd_inside_a_brace_group_in_a_pipeline_applies_inside_the_group():
    result = summarize("echo x | { cd /a && git merge y; }")

    assert result == [("merge", ["y"], "/a", False)]


def test_negated_cd_inside_a_brace_group_in_a_pipeline_is_unresolved():
    result = summarize("echo x | ! { cd /a && git merge y; }")

    assert result == [("merge", ["y"], None, True)]


@pytest.mark.parametrize(
    "command",
    [
        "sh -c -x 'git merge a'",
        "sh -c -- 'git merge a'",
        "bash -c -o pipefail 'git merge a'",
        "bash -c +O extglob 'git merge a'",
        "bash -x -c -e 'git merge a'",
    ],
)
def test_shell_options_after_dash_c_come_before_the_script(command):
    assert summarize(command) == [("merge", ["a"], "/w", False)]


@pytest.mark.parametrize(
    "command",
    [
        "fish -c 'git merge a'",
        "ash -c 'git merge a'",
        "csh -c 'git merge a'",
        "tcsh -c 'git merge a'",
        "busybox sh -c 'git merge a'",
    ],
)
def test_more_shells_are_parsed(command):
    assert summarize(command) == [("merge", ["a"], "/w", False)]


@pytest.mark.parametrize(
    "command",
    [
        "GIT_COMMON_DIR=/x git merge y",
        "GIT_CONFIG_GLOBAL=/x git merge y",
        "GIT_CONFIG_SYSTEM=/x git merge y",
        "GIT_EXEC_PATH=/x git merge y",
    ],
)
def test_more_git_variables_make_the_invocation_unresolved(command):
    assert summarize(command) == [("merge", ["y"], "/w", True)]


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git-merge a", [("merge", ["a"], "/w", False)]),
        ("/usr/lib/git-core/git-merge a", [("merge", ["a"], "/w", False)]),
        ("git-push origin main", [("push", ["origin", "main"], "/w", False)]),
        ("sudo git-merge a", [("merge", ["a"], "/w", False)]),
        ("git-merge $B", [("merge", ["$B"], "/w", True)]),
    ],
)
def test_dashed_git_commands_are_invocations(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize(
    "command",
    [
        "{ cd /a | git merge y; }",
        "if cd /a | git merge y; then :; fi",
        "echo x | { cd /a | git merge y; }",
        "! cd /a | git merge y",
    ],
)
def test_cd_that_feeds_a_pipe_never_applies_even_inside_a_group(command):
    assert summarize(command) == [("merge", ["y"], "/w", False)]


@pytest.mark.parametrize(
    "command, expected",
    [
        (
            "cd /a && if git m & git n; then :; fi",
            [("m", [], "/a", False), ("n", [], "/a", False)],
        ),
        (
            "cd /a && { cd /b | cd . & git n; }",
            [("n", [], "/a", False)],
        ),
        (
            "cd /a && while git m & git n; do :; done",
            [("m", [], "/a", False), ("n", [], "/a", False)],
        ),
    ],
)
def test_background_inside_a_compound_command_only_backgrounds_its_own_list(command, expected):
    assert summarize(command) == expected


@pytest.mark.parametrize(
    "command",
    ["eval 'cd /a' | git merge y", "git merge y | eval 'cd /a'; git merge y"],
)
def test_eval_in_a_pipeline_runs_in_a_subshell_and_keeps_the_directory(command):
    assert summarize(command)[-1] == ("merge", ["y"], "/w", False)


def test_background_inside_an_eval_only_backgrounds_its_own_list():
    assert summarize("cd /a && eval 'cd . & git m'") == [("m", [], "/a", False)]


@pytest.mark.parametrize(
    "command",
    [
        "cd /a && { true; } & git n",
        "cd /a && if true; then true; fi & git n",
        "cd /a && for i in 1; do true; done & git n",
        "cd /a && while false; do true; done & git n",
        "cd /a && case x in x) true;; esac & git n",
        "cd /a && until true; do true; done & git n",
    ],
)
def test_background_after_a_compound_command_backgrounds_the_whole_outer_list(command):
    assert summarize(command) == [("n", [], "/w", False)]


def test_background_inside_a_case_clause_only_backgrounds_its_own_list():
    command = "cd /a || case x in x) cd . & git m;; esac && git n"

    assert summarize(command) == [("m", [], None, True), ("n", [], None, True)]


def test_background_inside_an_eval_does_not_confirm_the_outer_cd():
    result = summarize("cd /a && eval 'true & true'; git z")

    assert result == [("z", [], None, True)]


def test_background_inside_a_case_does_not_confirm_the_outer_cd():
    command = "cd /a && case x in x) git m & git n;; esac; git z"

    expected = [("m", [], "/a", False), ("n", [], "/a", False), ("z", [], None, True)]
    assert summarize(command) == expected


def test_background_inside_a_compound_command_does_not_confirm_the_outer_cd():
    command = "cd /a && if true; then git m & git n; fi; git z"

    expected = [("m", [], "/a", False), ("n", [], "/a", False), ("z", [], None, True)]
    assert summarize(command) == expected


# --- revision 1: characterization restored and lexer branches ---------------


def test_an_empty_command_substitution_is_not_a_function_definition():
    assert summarize("echo $(); git merge x") == [("merge", ["x"], "/w", False)]


def test_declare_of_other_variables_stays_resolved():
    assert summarize("declare -x A=1; git merge y") == [("merge", ["y"], "/w", False)]


def test_escaped_dollar_inside_double_quotes_is_not_a_substitution():
    assert find_git_invocations('echo "\\$(git merge x)"', WORKDIR) == []


def test_git_config_options_that_are_not_aliases_stay_resolved():
    assert summarize("git --config-env=user.name=VAR merge x") == [("merge", ["x"], "/w", False)]


def test_shell_option_with_a_value_does_not_hide_a_script_file():
    assert find_git_invocations("bash -o pipefail script.sh", WORKDIR) == []


def test_subshell_keeps_its_own_directory_for_its_commands():
    result = summarize("(cd /o && git status); git merge x")

    assert result[0] == ("status", [], "/o", False)


def test_unbalanced_substitution_in_double_quotes_does_not_raise():
    assert find_git_invocations('echo "$(git merge x', WORKDIR) == []


def test_wrapper_option_missing_its_value_does_not_raise():
    assert find_git_invocations("sudo -u", WORKDIR) == []


def test_wrapper_with_an_unknown_option_and_no_git_yields_nothing():
    assert find_git_invocations("sudo -X val ls", WORKDIR) == []


@pytest.mark.parametrize(
    "command",
    [
        "nice -5 git merge x",
        "nice --adjustment=5 git merge x",
        "sudo -- git merge x",
        "time -p git merge x",
    ],
)
def test_numeric_terminator_and_flag_options_of_wrappers_are_skipped(command):
    assert summarize(command) == [("merge", ["x"], "/w", False)]


def test_shell_long_flag_before_dash_c_is_skipped():
    assert summarize("bash --norc -c 'git merge x'") == [("merge", ["x"], "/w", False)]


def test_an_escaped_character_outside_quotes_stays_in_the_word():
    assert summarize("git merge a\\ b") == [("merge", ["a b"], "/w", False)]


def test_a_dangling_backslash_does_not_raise_and_keeps_the_invocation():
    assert [item[0] for item in summarize("git merge x\\")] == ["merge"]


def test_an_escaped_newline_inside_double_quotes_joins_the_lines():
    assert summarize('git merge "a\\\nb"') == [("merge", ["ab"], "/w", False)]


def test_an_unbalanced_backtick_inside_double_quotes_does_not_raise():
    assert find_git_invocations('echo "`git merge x', WORKDIR) == []


def test_a_word_glued_to_a_redirection_is_kept_as_an_argument():
    assert summarize("git merge x>out") == [("merge", ["x"], "/w", False)]


@pytest.mark.parametrize(
    "command", ["GIT_DIR=/x git-merge a", "export GIT_DIR=/x; git-merge a", "GIT_DIR=/x git-push"]
)
def test_dashed_git_commands_honour_the_git_environment(command):
    assert summarize(command)[-1][3] is True


def test_the_condition_of_a_loop_that_changes_directory_is_unresolved():
    assert summarize("while git m; do cd ..; done") == [("m", [], "/w", True)]


def test_a_nested_list_after_a_confirmed_cd_keeps_the_directory():
    result = summarize("cd /a && if git m; then git n; fi")

    assert result == [("m", [], "/a", False), ("n", [], "/a", False)]
