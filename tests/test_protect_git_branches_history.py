"""Tests for the pure history-change and pointer-move decisions of the S-04 hook."""

import shlex

import pytest

import protect_git_branches as hook

DEFAULT_PROTECTED = ["main", "master", "develop", "qa"]
WORK_BRANCH = "feature"
PROTECTED_BRANCH = "main"
DIRECTORY = "/w"


def git(command_line, unresolved=False):
    """Build the invocation the reader would produce for ``git <command_line>``."""
    words = shlex.split(command_line)
    return hook.GitInvocation(words[0], words[1:], DIRECTORY, unresolved)


def context(current=PROTECTED_BRANCH, protected=None, remotes=None, upstream="origin/main"):
    """Build a git context; the defaults describe a clean ``main`` tracking ``origin/main``."""
    return hook.GitContext(
        current_branch=current,
        protected=DEFAULT_PROTECTED if protected is None else protected,
        remotes=["origin", "upstream"] if remotes is None else remotes,
        upstream=upstream,
    )


BLOCKED_HISTORY_ON_PROTECTED = [
    "rebase feature",
    "rebase --onto feature x",
    "rebase --onto=feature x",
    "rebase origin/feature",
    "rebase -i feature",
    "rebase --exec make feature",
    "rebase origin/main feature",
    "rebase $X",
    "cherry-pick abc123",
    "cherry-pick -x abc123",
    "reset --hard feature",
    "reset --soft origin/feature",
    "reset --mixed feature",
    "reset --keep feature",
    "reset --merge feature",
    "reset --hard origin/develop",
    "reset --hard $X",
    "reset --hard HEAD feature",
    "reset --hard stranger/main",
    "commit -m x",
    "commit --amend",
    "commit",
    "commit -a -m x",
    "revert abc123",
    "revert --no-edit abc123",
    "am parche.mbox",
]

ALLOWED_HISTORY_ON_PROTECTED = [
    "rebase",
    "rebase origin/main",
    "rebase upstream/main",
    "rebase -i HEAD~2",
    "rebase --interactive HEAD~10",
    "rebase --abort",
    "rebase --continue",
    "rebase --skip",
    "rebase --quit",
    "rebase --edit-todo",
    "rebase --show-current-patch",
    "rebase --exec make",
    "rebase -x make",
    "rebase -s recursive -X theirs",
    "rebase origin/main main",
    "rebase HEAD",
    "rebase @",
    "cherry-pick --abort",
    "cherry-pick --quit",
    "cherry-pick --skip",
    "cherry-pick --continue",
    "reset --hard HEAD",
    "reset --hard origin/main",
    "reset --hard HEAD~1",
    "reset --hard HEAD^",
    "reset --hard HEAD~",
    "reset --hard @",
    "reset --soft @~2",
    "reset --hard @{u}",
    "reset --hard",
    "reset --mixed",
    "reset HEAD archivo.txt",
    "reset feature",
    "reset origin/feature",
    "reset -- archivo.txt",
    "revert --abort",
    "revert --quit",
    "revert --continue",
    "revert --skip",
    "am --abort",
    "am --quit",
    "am --continue",
    "am --skip",
    "am --resolved",
    "am --retry",
    "am --show-current-patch",
    "status",
    "stash",
    "log --oneline",
    "diff",
    "merge feature",
    "push origin feature",
]


@pytest.mark.parametrize("command_line", BLOCKED_HISTORY_ON_PROTECTED)
def test_blocks_history_change_while_on_protected_branch(command_line):
    reason = hook.check_history_change(git(command_line), context())

    assert reason


@pytest.mark.parametrize("command_line", ALLOWED_HISTORY_ON_PROTECTED)
def test_allows_safe_history_operation_while_on_protected_branch(command_line):
    reason = hook.check_history_change(git(command_line), context())

    assert reason is None


@pytest.mark.parametrize("current", ["qa", "develop", "master"])
@pytest.mark.parametrize("command_line", ["commit -m x", "rebase feature", "cherry-pick abc"])
def test_blocks_history_change_on_every_protected_branch(current, command_line):
    reason = hook.check_history_change(git(command_line), context(current=current))

    assert reason


@pytest.mark.parametrize(
    "command_line",
    [
        "commit -m x",
        "rebase main",
        "rebase --onto main x",
        "cherry-pick abc123",
        "reset --hard origin/feature",
        "reset --hard main",
        "revert abc123",
        "am parche.mbox",
        "commit --amend",
    ],
)
def test_allows_every_history_change_while_on_work_branch(command_line):
    reason = hook.check_history_change(git(command_line), context(current=WORK_BRANCH))

    assert reason is None


@pytest.mark.parametrize(
    "current", [hook.DETACHED, hook.NOT_A_REPOSITORY, hook.GIT_UNAVAILABLE]
)
def test_allows_history_change_when_there_is_no_branch_to_change(current):
    reason = hook.check_history_change(
        git("commit -m x"), context(current=current, protected=["*"])
    )

    assert reason is None


@pytest.mark.parametrize(
    "command_line",
    ["commit -m x", "rebase feature", "cherry-pick abc", "reset --hard feature", "revert abc",
     "am x.mbox", "rebase --abort", "rebase"],
)
def test_blocks_history_change_when_current_branch_is_unknown(command_line):
    reason = hook.check_history_change(git(command_line), context(current=hook.UNKNOWN))

    assert reason


def test_unknown_current_branch_reason_asks_for_a_work_branch():
    reason = hook.check_history_change(git("commit -m x"), context(current=hook.UNKNOWN))

    assert "no se pudo determinar" in reason
    assert "commit" in reason


@pytest.mark.parametrize(
    "command_line",
    ["commit -m x", "rebase", "rebase --abort", "cherry-pick --abort", "reset --hard HEAD",
     "reset HEAD file", "revert abc", "am x.mbox"],
)
@pytest.mark.parametrize("current", [WORK_BRANCH, PROTECTED_BRANCH, hook.UNKNOWN, hook.DETACHED])
def test_blocks_unresolved_history_change_whatever_the_current_branch(command_line, current):
    reason = hook.check_history_change(
        git(command_line, unresolved=True), context(current=current)
    )

    assert reason
    assert "no se puede determinar" in reason


@pytest.mark.parametrize("command_line", ["status", "log", "branch -f main x", "fetch"])
def test_unresolved_invocation_of_another_command_is_not_a_history_change(command_line):
    reason = hook.check_history_change(git(command_line, unresolved=True), context())

    assert reason is None


def test_invocation_without_subcommand_is_not_a_history_change():
    invocation = hook.GitInvocation(None, [], DIRECTORY, True)

    assert hook.check_history_change(invocation, context()) is None


@pytest.mark.parametrize("upstream", ["origin/develop", None, "main", "stranger/main"])
@pytest.mark.parametrize("alias", ["@{u}", "@{upstream}"])
def test_reset_to_upstream_is_blocked_when_upstream_is_not_own_remote_copy(alias, upstream):
    reason = hook.check_history_change(git("reset --hard " + alias), context(upstream=upstream))

    assert reason


def test_rebase_onto_upstream_is_blocked_when_upstream_is_another_branch():
    reason = hook.check_history_change(git("rebase @{u}"), context(upstream="origin/develop"))

    assert reason


def test_rebase_onto_upstream_is_allowed_when_upstream_is_own_remote_copy():
    reason = hook.check_history_change(git("rebase @{u}"), context(upstream="origin/main"))

    assert reason is None


def test_remote_copy_of_a_branch_with_a_slash_is_an_own_history_reference():
    reason = hook.check_history_change(
        git("reset --hard origin/release/1.0"),
        context(current="release/1.0", protected=["release/*"]),
    )

    assert reason is None


def test_custom_protected_pattern_blocks_commit():
    reason = hook.check_history_change(
        git("commit -m x"), context(current="release/1.0", protected=["release/*"])
    )

    assert reason


def test_protected_branch_match_ignores_case():
    reason = hook.check_history_change(git("commit -m x"), context(current="Main"))

    assert reason


def test_commit_reason_suggests_creating_a_work_branch():
    reason = hook.check_history_change(git("commit -m x"), context())

    assert "git switch -c <rama-de-trabajo>" in reason
    assert "'main'" in reason
    assert "hacer commit directamente en la rama protegida" in reason
    assert "cambiaría el historial" not in reason


@pytest.mark.parametrize(
    "command_line, command",
    [
        ("rebase feature", "rebase"),
        ("cherry-pick abc", "cherry-pick"),
        ("reset --hard feature", "reset"),
        ("revert abc", "revert"),
        ("am x.mbox", "am"),
    ],
)
def test_history_reason_names_the_command_and_the_branch(command_line, command):
    reason = hook.check_history_change(git(command_line), context())

    assert "git " + command in reason
    assert "'main'" in reason
    assert "persona" in reason


def test_history_reason_mentions_the_work_branch_alternative():
    reason = hook.check_history_change(git("rebase feature"), context())

    assert "git switch -c <rama-de-trabajo>" in reason


BLOCKED_POINTER_MOVES = [
    "branch -f main feature",
    "branch -f main",
    "branch --force main feature",
    "branch -f Main feature",
    "branch -f qa x",
    "branch -M feature main",
    "branch -m feature main",
    "branch -m main",
    "branch -m main old",
    "branch -c feature main",
    "branch -C feature main",
    "branch --move feature main",
    "branch -f $B x",
    "checkout -B main feature",
    "checkout -f -B main",
    "checkout -B $B",
    "switch -C main feature",
    "switch --force-create main",
    "switch -C $B",
    "update-ref refs/heads/main abc123",
    "update-ref -m reason refs/heads/main abc123",
    "update-ref -d refs/heads/main",
    "update-ref --no-deref refs/heads/master abc",
    "update-ref $REF abc",
    "fetch origin feature:main",
    "fetch origin +feature:main",
    "fetch origin feature:refs/heads/main",
    "fetch --depth 1 origin feature:main",
    "fetch origin refs/pull/1/head:main",
    "fetch origin main:develop",
    "fetch origin a:b feature:main",
    "fetch origin :main",
    "fetch origin $A:$B",
    "fetch origin feature:$B",
]

ALLOWED_POINTER_MOVES = [
    "branch",
    "branch -a",
    "branch --list",
    "branch -d feature",
    "branch feature",
    "branch feature main",
    "branch -f feature/otra main",
    "branch -m feature/otra feature/nueva",
    "branch -m feature/nueva",
    "branch -c main feature",
    "branch -f",
    "branch -u origin/main",
    "branch --set-upstream-to origin/main",
    "branch -u origin/main -f feature",
    "checkout main",
    "checkout -b feature/nueva",
    "checkout -B feature/x main",
    "checkout -B",
    "checkout -- archivo.txt",
    "switch main",
    "switch -c feature/nueva",
    "switch -C feature/x main",
    "update-ref refs/heads/feature abc123",
    "update-ref -d refs/heads/feature",
    "update-ref -m main refs/heads/feature abc",
    "update-ref",
    "fetch",
    "fetch origin",
    "fetch origin main",
    "fetch origin main:main",
    "fetch origin +main:main",
    "fetch origin refs/heads/main:refs/heads/main",
    "fetch origin main:refs/remotes/origin/main",
    "fetch --all",
    "fetch origin feature:feature",
    "fetch --depth 1 origin main",
    "fetch -j 4 origin main:main",
    "fetch origin feature:origin/feature",
    "status",
    "stash",
    "commit -m x",
    "merge feature",
]


@pytest.mark.parametrize("current", [WORK_BRANCH, PROTECTED_BRANCH, hook.DETACHED, hook.UNKNOWN])
@pytest.mark.parametrize("command_line", BLOCKED_POINTER_MOVES)
def test_blocks_pointer_move_of_protected_branch_from_any_branch(command_line, current):
    reason = hook.check_pointer_move(git(command_line), context(current=current))

    assert reason


@pytest.mark.parametrize("current", [WORK_BRANCH, PROTECTED_BRANCH])
@pytest.mark.parametrize("command_line", ALLOWED_POINTER_MOVES)
def test_allows_operation_that_does_not_move_a_protected_branch(command_line, current):
    reason = hook.check_pointer_move(git(command_line), context(current=current))

    assert reason is None


@pytest.mark.parametrize(
    "command_line",
    [
        "branch -f feature/x main",
        "branch -m a b",
        "checkout -B feature/x",
        "switch -C feature/x",
        "update-ref refs/heads/feature abc",
        "fetch origin a:b",
    ],
)
def test_blocks_unresolved_pointer_move_even_with_unprotected_target(command_line):
    reason = hook.check_pointer_move(git(command_line, unresolved=True), context())

    assert reason
    assert "no se puede determinar" in reason


@pytest.mark.parametrize("command_line", ["branch", "branch -a", "checkout main", "fetch",
                                          "fetch origin main:main", "status", "commit -m x"])
def test_unresolved_invocation_that_moves_no_pointer_is_allowed(command_line):
    reason = hook.check_pointer_move(git(command_line, unresolved=True), context())

    assert reason is None


def test_invocation_without_subcommand_moves_no_pointer():
    invocation = hook.GitInvocation(None, [], DIRECTORY, True)

    assert hook.check_pointer_move(invocation, context()) is None


@pytest.mark.parametrize("current", [PROTECTED_BRANCH, "qa"])
def test_blocks_update_ref_of_head_while_on_protected_branch(current):
    reason = hook.check_pointer_move(git("update-ref HEAD abc123"), context(current=current))

    assert reason


def test_blocks_update_ref_of_head_when_current_branch_is_unknown():
    reason = hook.check_pointer_move(git("update-ref HEAD abc123"), context(current=hook.UNKNOWN))

    assert reason
    assert "no se pudo determinar" in reason


def test_allows_update_ref_of_head_while_on_work_branch():
    reason = hook.check_pointer_move(git("update-ref HEAD abc123"), context(current=WORK_BRANCH))

    assert reason is None


@pytest.mark.parametrize(
    "current", [hook.DETACHED, hook.NOT_A_REPOSITORY, hook.GIT_UNAVAILABLE]
)
def test_allows_update_ref_of_head_when_there_is_no_branch_to_move(current):
    reason = hook.check_pointer_move(
        git("update-ref HEAD abc123"), context(current=current, protected=["*"])
    )

    assert reason is None


def test_custom_protected_pattern_blocks_pointer_move():
    reason = hook.check_pointer_move(
        git("branch -f release/1.0 x"), context(protected=["release/*"])
    )

    assert reason


def test_custom_protected_patterns_replace_the_default_list_for_pointer_moves():
    reason = hook.check_pointer_move(git("branch -f main x"), context(protected=["release/*"]))

    assert reason is None


def test_pointer_move_reason_names_the_command_and_the_branch():
    reason = hook.check_pointer_move(git("branch -f main feature"), context())

    assert "git branch" in reason
    assert "'main'" in reason
    assert "sin un merge" in reason
    assert "persona" in reason


@pytest.mark.parametrize(
    "command_line, command",
    [
        ("checkout -B main x", "checkout"),
        ("switch -C main x", "switch"),
        ("update-ref refs/heads/main x", "update-ref"),
        ("fetch origin feature:main", "fetch"),
    ],
)
def test_pointer_move_reason_names_each_command(command_line, command):
    reason = hook.check_pointer_move(git(command_line), context())

    assert "git " + command in reason


def test_pointer_move_reason_for_expansion_says_the_target_cannot_be_determined():
    reason = hook.check_pointer_move(git("branch -f $B x"), context(current=WORK_BRANCH))

    assert "no se puede determinar" in reason
    assert "rama" in reason


def test_pointer_move_blocks_only_the_protected_target_of_several():
    reason = hook.check_pointer_move(git("fetch origin a:b c:main"), context())

    assert "'main'" in reason


@pytest.mark.parametrize(
    "option",
    [
        "--depth",
        "--deepen",
        "--shallow-since",
        "--shallow-exclude",
        "-j",
        "--jobs",
        "--upload-pack",
        "--negotiation-tip",
        "-o",
        "--server-option",
    ],
)
def test_fetch_option_value_is_not_read_as_a_refspec(option):
    reason = hook.check_pointer_move(git("fetch origin " + option + " x:main main"), context())

    assert reason is None


@pytest.mark.parametrize("option", ["-u", "--set-upstream-to"])
def test_branch_upstream_value_is_not_read_as_the_forced_branch(option):
    reason = hook.check_pointer_move(git("branch " + option + " main -f feature"), context())

    assert reason is None


def test_fetch_from_a_remote_url_with_a_colon_is_not_read_as_a_refspec():
    reason = hook.check_pointer_move(git("fetch git@example.com:main"), context())

    assert reason is None


@pytest.mark.parametrize("command_line", ["branch -f", "branch -m", "update-ref"])
def test_unresolved_pointer_move_without_target_is_blocked(command_line):
    reason = hook.check_pointer_move(git(command_line, unresolved=True), context())

    assert reason


def test_pointer_reason_names_the_short_branch_for_a_full_reference():
    reason = hook.check_pointer_move(git("update-ref refs/heads/main abc123"), context())

    assert "'main'" in reason


def test_rebase_option_value_is_not_read_as_a_reference():
    reason = hook.check_history_change(git("rebase -C 2 origin/main"), context())

    assert reason is None


@pytest.mark.parametrize("command_line", ["rebase --onto origin/main HEAD~2", "rebase --onto=origin/main HEAD~2"])
def test_rebase_onto_is_blocked_even_when_every_reference_is_own_history(command_line):
    reason = hook.check_history_change(git(command_line), context())

    assert reason
