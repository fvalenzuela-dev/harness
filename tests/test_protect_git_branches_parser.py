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


def test_cd_relative_is_resolved_against_cwd():
    assert summarize("cd sub; git merge x") == [("merge", ["x"], "/w/sub", False)]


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


# --- revision 1: more behavior that already works (guards for the fixes) -----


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
