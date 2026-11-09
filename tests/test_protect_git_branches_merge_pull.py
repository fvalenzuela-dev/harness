"""Tests for the pure ``git merge`` and ``git pull`` decisions of the S-04 hook."""

import shlex

import pytest

import protect_git_branches as hook

DEFAULT_PROTECTED = ["main", "master", "develop", "qa"]
WORK_BRANCH = "feature"
PROTECTED_BRANCH = "main"
DIRECTORY = "/w"


def merge(command_args, directory=DIRECTORY, unresolved=False):
    """Build the invocation the reader would produce for ``git merge <args>``."""
    return hook.GitInvocation("merge", shlex.split(command_args), directory, unresolved)


def pull(command_args, directory=DIRECTORY, unresolved=False):
    """Build the invocation the reader would produce for ``git pull <args>``."""
    return hook.GitInvocation("pull", shlex.split(command_args), directory, unresolved)


def context(current=PROTECTED_BRANCH, protected=None, remotes=None, upstream="origin/main"):
    """Build a git context; the defaults describe a clean ``main`` tracking ``origin/main``."""
    return hook.GitContext(
        current_branch=current,
        protected=DEFAULT_PROTECTED if protected is None else protected,
        remotes=["origin", "upstream"] if remotes is None else remotes,
        upstream=upstream,
    )


BLOCKED_MERGES_ON_PROTECTED = [
    "feature",
    "origin/feature",
    "--no-ff feature",
    "--squash feature",
    "f1 f2",
    "FETCH_HEAD",
    "$X",
    "`echo feature`",
    "origin/main feature",
    "feature origin/main",
    "-m message feature",
    "-m origin/main feature",
    "--message=origin/main feature",
    "-s ours feature",
    "-X theirs feature",
    "--strategy-option theirs feature",
    "-- feature",
    "main",
    "upstream/develop",
    "origin/Main",
    "refs/heads/feature",
    "feature~1",
]

ALLOWED_MERGES_ON_PROTECTED = [
    "origin/main",
    "upstream/main",
    "@{u}",
    "@{upstream}",
    "--abort",
    "--quit",
    "--continue",
    "--ff-only origin/main",
    "--no-edit origin/main",
    "-m message origin/main",
    "-s recursive -X theirs origin/main",
    "-- origin/main",
    "origin/main origin/main",
]


@pytest.mark.parametrize("arguments", BLOCKED_MERGES_ON_PROTECTED)
def test_blocks_merge_of_other_branch_while_on_protected_branch(arguments):
    reason = hook.check_merge(merge(arguments), context())

    assert reason


@pytest.mark.parametrize("arguments", ALLOWED_MERGES_ON_PROTECTED)
def test_allows_merge_of_own_remote_copy_or_merge_control_while_on_protected_branch(arguments):
    reason = hook.check_merge(merge(arguments), context())

    assert reason is None


@pytest.mark.parametrize("current", ["qa", "develop", "master"])
def test_blocks_merge_of_work_branch_into_every_protected_branch(current):
    reason = hook.check_merge(merge("feature"), context(current=current))

    assert reason


@pytest.mark.parametrize("arguments", ["origin/qa", "@{u}", "--abort"])
def test_allows_merge_of_own_remote_copy_into_qa(arguments):
    reason = hook.check_merge(merge(arguments), context(current="qa", upstream="origin/qa"))

    assert reason is None


def test_remote_copy_of_a_different_protected_branch_is_blocked():
    reason = hook.check_merge(merge("origin/develop"), context(current=PROTECTED_BRANCH))

    assert reason


def test_blocks_merge_from_a_name_that_is_not_a_known_remote():
    reason = hook.check_merge(merge("fork/main"), context())

    assert reason


@pytest.mark.parametrize(
    "arguments", ["main", "origin/main", "origin/feature", "feature2", "$X", "--squash main", "f1 f2"]
)
def test_allows_any_merge_while_on_work_branch(arguments):
    reason = hook.check_merge(merge(arguments), context(current=WORK_BRANCH))

    assert reason is None


def test_blocks_merge_when_current_branch_is_unknown():
    reason = hook.check_merge(merge("feature"), context(current=hook.UNKNOWN))

    assert reason


def test_blocks_even_the_remote_copy_when_current_branch_is_unknown():
    reason = hook.check_merge(merge("origin/main"), context(current=hook.UNKNOWN))

    assert reason


@pytest.mark.parametrize(
    "state", [hook.DETACHED, hook.NOT_A_REPOSITORY, hook.GIT_UNAVAILABLE]
)
def test_allows_merge_when_there_is_no_branch_to_move(state):
    reason = hook.check_merge(merge("x"), context(current=state, protected=["*"]))

    assert reason is None


def test_blocks_merge_with_unresolved_folder_even_on_work_branch():
    reason = hook.check_merge(
        merge("main", directory=None, unresolved=True), context(current=WORK_BRANCH)
    )

    assert reason


def test_blocks_merge_with_custom_protected_pattern():
    reason = hook.check_merge(
        merge("feature"), context(current="release/1.0", protected=["release/*"])
    )

    assert reason


def test_custom_list_replaces_default_protection_for_merge():
    reason = hook.check_merge(merge("feature"), context(protected=["release/*"]))

    assert reason is None


def test_merge_without_arguments_is_allowed_when_upstream_is_own_remote_copy():
    reason = hook.check_merge(merge(""), context(upstream="origin/main"))

    assert reason is None


@pytest.mark.parametrize("upstream", ["origin/develop", None, "main", "stranger/main"])
def test_merge_without_arguments_is_blocked_when_upstream_is_not_own_remote_copy(upstream):
    reason = hook.check_merge(merge(""), context(upstream=upstream))

    assert reason


def test_merge_with_only_options_is_checked_like_merge_without_arguments():
    reason = hook.check_merge(merge("--no-edit"), context(upstream="origin/develop"))

    assert reason


def test_merge_option_value_is_not_read_as_a_commit():
    reason = hook.check_merge(merge("-m origin/main origin/main"), context())

    assert reason is None


def test_trailing_merge_option_without_value_does_not_raise():
    reason = hook.check_merge(merge("origin/main -m"), context())

    assert reason is None


def test_merge_words_after_double_dash_are_positional():
    reason = hook.check_merge(merge("-- --abort"), context())

    assert reason


@pytest.mark.parametrize(
    "arguments",
    [
        "origin develop",
        "--rebase origin feature",
        "origin feature",
        "origin main feature",
        "origin main develop",
        "origin HEAD",
        "origin $BRANCH",
        "$REMOTE main",
        "https://example.com/r.git main",
        "fork main",
        "--ff-only origin develop",
        "-s ours origin feature",
        "-X theirs origin develop",
        "origin refs/heads/feature",
        "origin main:feature",
        "origin Main",
        "-- origin feature",
    ],
)
def test_blocks_pull_of_other_branch_while_on_protected_branch(arguments):
    reason = hook.check_pull(pull(arguments), context())

    assert reason


def test_blocks_pull_without_arguments_when_upstream_is_another_branch():
    reason = hook.check_pull(pull(""), context(upstream="origin/develop"))

    assert reason


@pytest.mark.parametrize("upstream", [None, "main", "stranger/main"])
def test_blocks_pull_without_arguments_when_upstream_is_not_own_remote_copy(upstream):
    reason = hook.check_pull(pull(""), context(upstream=upstream))

    assert reason


def test_blocks_pull_without_arguments_when_upstream_is_a_work_branch():
    reason = hook.check_pull(pull(""), context(upstream="origin/feature"))

    assert reason


@pytest.mark.parametrize(
    "arguments",
    [
        "",
        "--ff-only",
        "--rebase",
        "--no-rebase",
        "--rebase=true",
        "origin",
        "origin main",
        "upstream main",
        "--ff-only origin main",
        "-r origin main",
        "-s recursive origin main",
        "-X theirs origin main",
        "--strategy-option theirs origin main",
        "--depth 1 origin main",
        "-- origin main",
    ],
)
def test_allows_pull_of_own_branch_from_its_remote_while_on_protected_branch(arguments):
    reason = hook.check_pull(pull(arguments), context())

    assert reason is None


@pytest.mark.parametrize("arguments", ["", "origin"])
def test_pull_that_uses_the_upstream_follows_the_upstream_rule(arguments):
    reason = hook.check_pull(pull(arguments), context(upstream="origin/develop"))

    assert reason


@pytest.mark.parametrize("arguments", ["", "--rebase origin feature", "origin main", "origin $X"])
def test_allows_every_pull_while_on_work_branch(arguments):
    reason = hook.check_pull(pull(arguments), context(current=WORK_BRANCH))

    assert reason is None


@pytest.mark.parametrize("current", ["qa", "develop", "master"])
def test_blocks_pull_of_other_branch_into_every_protected_branch(current):
    reason = hook.check_pull(pull("origin feature"), context(current=current))

    assert reason


def test_allows_pull_of_own_branch_into_qa():
    reason = hook.check_pull(
        pull("origin qa"), context(current="qa", upstream="origin/qa")
    )

    assert reason is None


@pytest.mark.parametrize("arguments", ["", "origin main"])
def test_blocks_pull_when_current_branch_is_unknown(arguments):
    reason = hook.check_pull(pull(arguments), context(current=hook.UNKNOWN))

    assert reason


@pytest.mark.parametrize(
    "state", [hook.DETACHED, hook.NOT_A_REPOSITORY, hook.GIT_UNAVAILABLE]
)
def test_allows_pull_when_there_is_no_branch_to_move(state):
    reason = hook.check_pull(pull("origin develop"), context(current=state, protected=["*"]))

    assert reason is None


def test_blocks_pull_with_unresolved_folder_even_on_work_branch():
    reason = hook.check_pull(
        pull("origin main", directory=None, unresolved=True), context(current=WORK_BRANCH)
    )

    assert reason


def test_blocks_pull_with_custom_protected_pattern():
    reason = hook.check_pull(
        pull("origin feature"), context(current="release/1.0", protected=["release/*"])
    )

    assert reason


def test_custom_list_replaces_default_protection_for_pull():
    reason = hook.check_pull(pull("origin feature"), context(protected=["release/*"]))

    assert reason is None


def test_pull_option_value_is_not_read_as_remote_or_branch():
    reason = hook.check_pull(pull("-s ours origin"), context())

    assert reason is None


def test_trailing_pull_option_without_value_does_not_raise():
    reason = hook.check_pull(pull("origin main -s"), context())

    assert reason is None


def test_pull_words_after_double_dash_are_positional():
    reason = hook.check_pull(pull("origin -- feature"), context())

    assert reason


def test_merge_block_reason_names_branch_and_explains_what_is_allowed():
    reason = hook.check_merge(merge("feature"), context())

    assert "main" in reason
    assert "merge" in reason
    assert "rama de trabajo" in reason
    assert "persona" in reason


def test_pull_block_reason_names_branch_and_explains_what_is_allowed():
    reason = hook.check_pull(pull("origin feature"), context())

    assert "main" in reason
    assert "pull" in reason
    assert "rama de trabajo" in reason
    assert "persona" in reason


def test_merge_unknown_branch_reason_says_the_branch_is_unknown():
    reason = hook.check_merge(merge("feature"), context(current=hook.UNKNOWN))

    assert "no se pudo determinar" in reason
    assert "merge" in reason
    assert "persona" in reason


def test_pull_unknown_branch_reason_says_the_branch_is_unknown():
    reason = hook.check_pull(pull("origin main"), context(current=hook.UNKNOWN))

    assert "no se pudo determinar" in reason
    assert "pull" in reason
    assert "persona" in reason


def test_merge_unresolved_reason_asks_for_a_literal_path():
    reason = hook.check_merge(merge("x", directory=None, unresolved=True), context())

    assert "literal" in reason
    assert "merge" in reason
    assert "persona" in reason


def test_pull_unresolved_reason_asks_for_a_literal_path():
    reason = hook.check_pull(pull("x", directory=None, unresolved=True), context())

    assert "literal" in reason
    assert "pull" in reason
    assert "persona" in reason


def test_pull_upstream_reason_mentions_the_upstream_when_it_is_the_cause():
    reason = hook.check_pull(pull(""), context(upstream="origin/develop"))

    assert "origin/develop" in reason


def test_pull_upstream_reason_handles_missing_upstream():
    reason = hook.check_pull(pull(""), context(upstream=None))

    assert "upstream" in reason


@pytest.mark.parametrize(
    "command", ["git merge-base main feature", "git mergetool", "git log --merges"]
)
def test_similar_commands_are_not_read_as_merge_or_pull(command):
    invocations = hook.find_git_invocations(command, DIRECTORY)

    assert [item.subcommand for item in invocations if item.subcommand in ("merge", "pull")] == []


@pytest.mark.parametrize("arguments", ["--abort", "--quit", "--continue"])
def test_merge_control_options_are_allowed_even_without_a_valid_upstream(arguments):
    reason = hook.check_merge(merge(arguments), context(upstream=None))

    assert reason is None


def test_pull_upstream_reason_says_when_there_is_no_upstream():
    reason = hook.check_pull(pull(""), context(upstream=None))

    assert "ninguno" in reason


def test_pull_upstream_reason_explains_who_merges():
    reason = hook.check_pull(pull(""), context(upstream="origin/develop"))

    assert "persona" in reason


def test_remote_copy_of_a_branch_with_a_slash_is_recognised():
    current = "release/1.0"

    reason = hook.check_merge(
        merge("origin/release/1.0"),
        context(current=current, protected=["release/*"], upstream="origin/release/1.0"),
    )

    assert reason is None


@pytest.mark.parametrize("alias", ["@{u}", "@{upstream}"])
@pytest.mark.parametrize("upstream", ["origin/develop", None])
def test_merge_of_upstream_alias_is_blocked_when_upstream_is_not_own_remote_copy(alias, upstream):
    reason = hook.check_merge(merge(alias), context(upstream=upstream))

    assert reason


@pytest.mark.parametrize(
    "arguments",
    [
        "--upload-pack custom origin main",
        "-j 4 origin main",
        "--jobs 4 origin main",
        "--deepen 2 origin main",
        "--shallow-since 2020-01-01 origin main",
        "--shallow-exclude v1 origin main",
        "--negotiation-tip feature origin main",
        "-o feature origin main",
        "--server-option feature origin main",
    ],
)
def test_pull_option_value_is_not_read_as_a_branch_while_on_protected_branch(arguments):
    reason = hook.check_pull(pull(arguments), context())

    assert reason is None


def test_pull_says_that_the_remote_list_is_unavailable_when_it_is_empty():
    reason = hook.check_pull(pull("origin main"), context(remotes=[]))

    assert "remotos" in reason
    assert "no se pudieron listar" in reason
    assert "distintos de" not in reason


def test_pull_from_an_unknown_remote_keeps_the_protected_message_when_remotes_exist():
    reason = hook.check_pull(pull("fork main"), context())

    assert "distintos de" in reason
    assert "no se pudieron listar" not in reason
