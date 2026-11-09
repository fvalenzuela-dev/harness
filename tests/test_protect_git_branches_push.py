"""Tests for the pure ``git push`` decision of the S-04 hook."""

import shlex

import pytest

import protect_git_branches as hook

DEFAULT_PROTECTED = ["main", "master", "develop", "qa"]
WORK_BRANCH = "feature"
PROTECTED_BRANCH = "main"
DIRECTORY = "/w"


def push(command_args, directory=DIRECTORY, unresolved=False):
    """Build the invocation the reader would produce for ``git push <args>``."""
    return hook.GitInvocation("push", shlex.split(command_args), directory, unresolved)


def context(current=WORK_BRANCH, protected=None, remotes=None, upstream=None):
    """Build a git context; the defaults describe a clean work branch."""
    return hook.GitContext(
        current_branch=current,
        protected=DEFAULT_PROTECTED if protected is None else protected,
        remotes=["origin"] if remotes is None else remotes,
        upstream=upstream,
    )


BLOCKED_ON_WORK_BRANCH = [
    "origin main",
    "origin HEAD:main",
    "origin feature:main",
    "origin +feature:main",
    "origin feature:refs/heads/main",
    "origin :main",
    "origin --delete main",
    "--delete origin main",
    "-f origin main",
    "--force-with-lease origin main",
    "--force-with-lease=main:abc origin main",
    "origin feature main",
    "origin main feature",
    "--all origin",
    "--mirror",
    "origin $BRANCH",
    "origin feature:$BRANCH",
    "origin `echo main`",
    "-o merge_request.merge_when_pipeline_succeeds origin feature",
    "-o merge_request.auto_merge origin feature",
    "--push-option=merge_request.auto_merge origin feature",
    "--push-option merge_request.merge_when_pipeline_succeeds origin feature",
    "-o merge_request.create origin main",
    "origin Main",
    "origin refs/heads/main",
    "origin master",
    "-- origin main",
    "--follow-tags origin main",
]

ALLOWED_ON_WORK_BRANCH = [
    "origin feature",
    "-u origin feature/x",
    "",
    "origin HEAD",
    "origin main:feature",
    "--tags",
    "origin v1.0",
    "origin maintenance",
    "-o merge_request.create origin feature",
    "origin --delete feature",
    "origin feature:feature",
    "-o ci.skip origin feature",
    "--push-option=ci.skip origin feature",
    "--force-with-lease origin feature",
    "--tags origin",
    "--follow-tags origin feature",
]


@pytest.mark.parametrize("arguments", BLOCKED_ON_WORK_BRANCH)
def test_blocks_push_that_reaches_protected_branch_from_work_branch(arguments):
    reason = hook.check_push(push(arguments), context())

    assert reason


@pytest.mark.parametrize("arguments", ALLOWED_ON_WORK_BRANCH)
def test_allows_push_that_only_touches_work_branches_or_tags(arguments):
    reason = hook.check_push(push(arguments), context())

    assert reason is None


@pytest.mark.parametrize("arguments", ["", "origin", "origin HEAD", "-u origin HEAD", "origin HEAD:HEAD"])
def test_blocks_implicit_push_while_on_protected_branch(arguments):
    reason = hook.check_push(push(arguments), context(current=PROTECTED_BRANCH))

    assert reason


@pytest.mark.parametrize("arguments", ["", "origin", "origin HEAD", "-u origin HEAD"])
def test_blocks_implicit_push_when_current_branch_is_unknown(arguments):
    reason = hook.check_push(push(arguments), context(current=hook.UNKNOWN))

    assert reason


def test_allows_explicit_work_branch_when_current_branch_is_unknown():
    reason = hook.check_push(push("origin feature"), context(current=hook.UNKNOWN))

    assert reason is None


def test_blocks_explicit_protected_branch_when_current_branch_is_unknown():
    reason = hook.check_push(push("origin main"), context(current=hook.UNKNOWN))

    assert reason


def test_blocks_custom_protected_pattern():
    patterns = ["release/*"]

    reason = hook.check_push(push("origin release/1.0"), context(protected=patterns))

    assert reason


def test_custom_list_replaces_default_protection():
    patterns = ["release/*"]

    reason = hook.check_push(push("origin main"), context(protected=patterns))

    assert reason is None


@pytest.mark.parametrize("arguments", ["", "origin", "origin HEAD", "-u origin HEAD"])
@pytest.mark.parametrize(
    "state", [hook.DETACHED, hook.NOT_A_REPOSITORY, hook.GIT_UNAVAILABLE]
)
def test_allows_implicit_push_when_there_is_no_branch_to_move(arguments, state):
    reason = hook.check_push(push(arguments), context(current=state))

    assert reason is None


@pytest.mark.parametrize(
    "state", [hook.DETACHED, hook.NOT_A_REPOSITORY, hook.GIT_UNAVAILABLE, hook.UNKNOWN]
)
def test_states_are_never_matched_against_the_protected_patterns(state):
    wildcard = ["*"]

    reason = hook.check_push(push("origin HEAD"), context(current=state, protected=wildcard))

    assert (reason is None) == (state != hook.UNKNOWN)


def test_wildcard_pattern_still_blocks_a_real_work_branch():
    wildcard = ["*"]

    reason = hook.check_push(push(""), context(current=WORK_BRANCH, protected=wildcard))

    assert reason


def test_explicit_protected_refspec_is_blocked_even_when_detached():
    reason = hook.check_push(push("origin HEAD:main"), context(current=hook.DETACHED))

    assert reason


def test_blocks_push_whose_folder_is_unresolved():
    invocation = push("origin feature", directory=None, unresolved=True)

    reason = hook.check_push(invocation, context(current=hook.UNKNOWN))

    assert reason


def test_blocks_implicit_push_when_upstream_is_a_protected_branch():
    reason = hook.check_push(push(""), context(upstream="origin/main"))

    assert reason


def test_allows_implicit_push_when_upstream_is_a_work_branch():
    reason = hook.check_push(push(""), context(upstream="origin/feature"))

    assert reason is None


def test_allows_implicit_push_without_upstream_on_work_branch():
    reason = hook.check_push(push(""), context(upstream=None, remotes=[]))

    assert reason is None


def test_still_blocks_protected_branch_when_there_are_no_remotes():
    reason = hook.check_push(push("origin main"), context(remotes=[], upstream=None))

    assert reason


def test_block_reason_names_the_protected_branch():
    reason = hook.check_push(push("origin feature:main"), context())

    assert "main" in reason


def test_block_reason_explains_what_is_allowed_and_who_merges():
    reason = hook.check_push(push("origin main"), context())

    assert "ramas de trabajo" in reason
    assert "pull request" in reason
    assert "persona" in reason


def test_auto_merge_reason_explains_what_is_allowed_and_who_merges():
    reason = hook.check_push(
        push("-o merge_request.auto_merge origin feature"), context()
    )

    assert "auto-merge" in reason
    assert "pull request" in reason
    assert "persona" in reason


def test_unknown_branch_reason_asks_for_an_explicit_branch():
    reason = hook.check_push(push(""), context(current=hook.UNKNOWN))

    assert "explícita" in reason
    assert "persona" in reason


def test_unresolved_reason_asks_for_a_literal_path():
    reason = hook.check_push(push("origin feature", directory=None, unresolved=True), context())

    assert "literal" in reason
    assert "persona" in reason


def test_mirror_reason_mentions_mirror_and_all():
    reason = hook.check_push(push("--all origin"), context())

    assert "--all" in reason
    assert "--mirror" in reason


def test_push_option_value_is_not_read_as_remote_or_refspec():
    reason = hook.check_push(push("-o ci.skip origin"), context(current=PROTECTED_BRANCH))

    assert reason


def test_trailing_push_option_without_value_does_not_raise():
    reason = hook.check_push(push("origin feature -o"), context())

    assert reason is None


def test_words_after_double_dash_are_positional_not_options():
    reason = hook.check_push(push("origin -- --all"), context())

    assert reason is None


@pytest.mark.parametrize("arguments", ["origin @", "origin HEAD:@", "origin @:@", "-u origin @"])
def test_blocks_at_sign_alias_of_head_while_on_protected_branch(arguments):
    reason = hook.check_push(push(arguments), context(current=PROTECTED_BRANCH))

    assert reason


def test_allows_at_sign_alias_of_head_while_on_work_branch():
    reason = hook.check_push(push("origin @"), context())

    assert reason is None


def test_blocks_at_sign_destination_when_current_branch_is_unknown():
    reason = hook.check_push(push("origin @"), context(current=hook.UNKNOWN))

    assert reason


def test_blocks_forced_refspec_prefix_to_protected_branch():
    reason = hook.check_push(push("origin +main"), context())

    assert reason


def test_allows_tags_push_while_on_protected_branch():
    reason = hook.check_push(push("--tags"), context(current=PROTECTED_BRANCH))

    assert reason is None


def test_repo_option_consumes_origin_so_following_word_is_the_repository():
    reason = hook.check_push(push("--repo origin main"), context())

    assert reason is None


def test_repo_option_value_is_never_checked_as_a_branch():
    reason = hook.check_push(push("--repo main"), context())

    assert reason is None


def test_push_option_name_ignores_case():
    reason = hook.check_push(
        push("-o Merge_Request.Auto_Merge origin feature"), context()
    )

    assert reason
