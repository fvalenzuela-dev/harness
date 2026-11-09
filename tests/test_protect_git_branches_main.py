"""Tests for ``main`` of the S-04 hook, end to end and with injected collaborators.

End-to-end tests run the real script in a subprocess with a JSON payload on
stdin, real repositories in ``tmp_path`` and a local bare remote: no network is
used and git ignores the global configuration of the user.
"""

import io
import json
import os
import subprocess
import sys

import pytest

import protect_git_branches as hook

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPOSITORY_ROOT, "hooks", "scripts", "protect_git_branches.py")
HOOKS_JSON_PATH = os.path.join(REPOSITORY_ROOT, "hooks", "hooks.json")
ENV_NAME = "HARNESS_PROTECTED_BRANCHES"
BLOCK_CODE = 2
ALLOW_CODE = 0
BLOCKED_PREFIX = "Bloqueado por el harness"
GIT_TIMEOUT = 3
BUDGET_SECONDS = 6


@pytest.fixture(autouse=True)
def isolated_git_environment(tmp_path, monkeypatch):
    """Keep git away from the user's global configuration and SSH settings."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    monkeypatch.delenv("GIT_DIR", raising=False)
    monkeypatch.delenv("GIT_WORK_TREE", raising=False)
    monkeypatch.delenv(ENV_NAME, raising=False)
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Test")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Test")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "test@example.com")


def git(directory, *args):
    """Run a real git command in ``directory`` and return its trimmed stdout."""
    result = subprocess.run(
        ["git", *args], cwd=str(directory), capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


@pytest.fixture
def origin(tmp_path):
    """Return a bare local remote that already holds a ``main`` commit."""
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-b", "main")
    git(seed, "commit", "--allow-empty", "-m", "first")
    bare = tmp_path / "origin.git"
    git(tmp_path, "clone", "--bare", str(seed), str(bare))
    return bare


@pytest.fixture
def main_repo(tmp_path, origin):
    """Return a clone of the remote checked out on the protected ``main``."""
    path = tmp_path / "on_main"
    git(tmp_path, "clone", str(origin), str(path))
    return path


@pytest.fixture
def feature_repo(tmp_path, origin):
    """Return a clone of the remote checked out on the work branch ``feature``."""
    path = tmp_path / "on_feature"
    git(tmp_path, "clone", str(origin), str(path))
    git(path, "switch", "-c", "feature")
    return path


@pytest.fixture
def outside(tmp_path):
    """Return a folder that is not inside any repository."""
    path = tmp_path / "outside"
    path.mkdir()
    return path


def bash_payload(command, cwd=None):
    """Build the PreToolUse payload of a Bash call."""
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    if cwd is not None:
        payload["cwd"] = str(cwd)
    return payload


def run_script(payload, process_cwd=None, extra_env=None):
    """Run the hook script with ``payload`` (text or object) on stdin."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    environment = dict(os.environ)
    environment.update(extra_env or {})
    return subprocess.run(
        [sys.executable, SCRIPT_PATH],
        input=text,
        capture_output=True,
        text=True,
        cwd=str(process_cwd) if process_cwd else None,
        env=environment,
        timeout=30,
    )


def assert_blocked(result):
    """Check the exit code and that the message names the harness and the rule."""
    assert result.returncode == BLOCK_CODE
    assert result.stderr.startswith(BLOCKED_PREFIX)
    assert "S-04" in result.stderr
    assert result.stdout == ""


def assert_allowed(result):
    """Check that the hook said nothing and let the call go on."""
    assert result.returncode == ALLOW_CODE
    assert result.stderr == ""
    assert result.stdout == ""


class TestEndToEndBranchRules:
    def test_blocks_a_merge_while_on_a_protected_branch(self, main_repo):
        result = run_script(bash_payload("git merge feature", main_repo))

        assert_blocked(result)

    def test_allows_a_merge_while_on_a_work_branch(self, feature_repo):
        result = run_script(bash_payload("git merge feature", feature_repo))

        assert_allowed(result)

    def test_allows_pushing_a_work_branch(self, feature_repo):
        result = run_script(bash_payload("git push origin feature", feature_repo))

        assert_allowed(result)

    def test_blocks_pushing_to_a_protected_branch_from_a_work_branch(self, feature_repo):
        result = run_script(bash_payload("git push origin HEAD:main", feature_repo))

        assert_blocked(result)

    def test_blocks_a_push_without_arguments_while_on_a_protected_branch(self, main_repo):
        result = run_script(bash_payload("git push", main_repo))

        assert_blocked(result)

    def test_blocks_a_commit_while_on_a_protected_branch(self, main_repo):
        result = run_script(bash_payload("git commit -m x", main_repo))

        assert_blocked(result)

    def test_blocks_moving_a_protected_branch_from_a_work_branch(self, feature_repo):
        result = run_script(bash_payload("git branch -f main feature", feature_repo))

        assert_blocked(result)

    def test_allows_pulling_its_own_remote_while_on_a_protected_branch(self, main_repo):
        result = run_script(bash_payload("git pull origin main", main_repo))

        assert_allowed(result)

    def test_blocks_a_pull_of_another_branch_while_on_a_protected_branch(self, main_repo):
        result = run_script(bash_payload("git pull origin feature", main_repo))

        assert_blocked(result)

    def test_allows_a_git_command_that_changes_nothing_on_a_protected_branch(self, main_repo):
        result = run_script(bash_payload("git status && git log --oneline", main_repo))

        assert_allowed(result)

    def test_allows_a_merge_in_a_folder_that_is_not_a_repository(self, outside):
        result = run_script(bash_payload("git merge feature", outside))

        assert_allowed(result)


class TestEndToEndFolders:
    def test_blocks_a_merge_after_cd_into_a_repository_on_a_protected_branch(
        self, main_repo, outside
    ):
        result = run_script(bash_payload("cd %s && git merge feature" % main_repo, outside))

        assert_blocked(result)

    def test_blocks_a_merge_with_dash_c_into_a_protected_repository(
        self, main_repo, feature_repo
    ):
        command = "git -C %s merge x" % main_repo

        result = run_script(bash_payload(command, feature_repo))

        assert_blocked(result)

    def test_allows_a_merge_with_dash_c_into_a_work_branch_from_a_protected_one(
        self, main_repo, feature_repo
    ):
        command = "git -C %s merge x" % feature_repo

        result = run_script(bash_payload(command, main_repo))

        assert_allowed(result)

    def test_uses_the_process_folder_when_the_payload_has_no_cwd(self, main_repo):
        result = run_script(bash_payload("git merge feature"), process_cwd=main_repo)

        assert_blocked(result)

    def test_uses_the_process_folder_on_a_work_branch_when_the_payload_has_no_cwd(
        self, feature_repo
    ):
        result = run_script(bash_payload("git merge feature"), process_cwd=feature_repo)

        assert_allowed(result)

    def test_the_payload_cwd_wins_over_the_process_folder(self, main_repo, feature_repo):
        result = run_script(
            bash_payload("git merge feature", feature_repo), process_cwd=main_repo
        )

        assert_allowed(result)


class TestEndToEndPullRequests:
    def test_blocks_a_pull_request_merge_outside_a_repository(self, outside):
        result = run_script(bash_payload("gh pr merge 1", outside))

        assert_blocked(result)

    def test_blocks_a_pull_request_merge_on_a_work_branch(self, feature_repo):
        result = run_script(bash_payload("glab mr merge 5", feature_repo))

        assert_blocked(result)

    def test_allows_creating_a_pull_request_whose_body_mentions_the_merge(self, feature_repo):
        command = (
            "gh pr create --title t --body \"$(cat <<'EOF'\n"
            "## Summary\nThe user runs `gh pr merge 1` after review.\n"
            "(gh pr merge 1)\nEOF\n)\""
        )

        result = run_script(bash_payload(command, feature_repo))

        assert_allowed(result)

    def test_blocks_the_merge_tool_of_an_mcp_server(self, outside):
        payload = {"tool_name": "mcp__github__merge_pull_request", "tool_input": {}}

        result = run_script(payload)

        assert_blocked(result)
        assert "mcp__github__merge_pull_request" in result.stderr

    def test_allows_other_mcp_tools(self):
        payload = {"tool_name": "mcp__github__create_pull_request", "tool_input": {}}

        result = run_script(payload)

        assert_allowed(result)


class TestEndToEndNotSensitive:
    def test_allows_the_read_tool(self, main_repo):
        payload = {"tool_name": "Read", "tool_input": {"file_path": "x.txt"}, "cwd": str(main_repo)}

        result = run_script(payload)

        assert_allowed(result)

    def test_allows_a_plain_command(self, main_repo):
        result = run_script(bash_payload("ls -la", main_repo))

        assert_allowed(result)

    @pytest.mark.parametrize("text", ["", "   ", "not json", "{", "[]", "null", "42", '"x"'])
    def test_allows_stdin_that_is_not_a_payload(self, text):
        result = run_script(text)

        assert_allowed(result)

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"tool_name": 3},
            {"tool_name": "Bash"},
            {"tool_name": "Bash", "tool_input": "git merge x"},
            {"tool_name": "Bash", "tool_input": {"command": 5}},
            {"tool_name": "Bash", "tool_input": {"command": None}},
            {"tool_name": "Bash", "tool_input": {"command": ["git", "merge"]}},
        ],
    )
    def test_allows_a_payload_with_no_usable_command(self, payload):
        result = run_script(payload)

        assert_allowed(result)


class TestEndToEndProtectedBranchVariable:
    def test_a_pattern_in_the_variable_protects_matching_branches(self, main_repo):
        git(main_repo, "switch", "-c", "release/1")
        env = {ENV_NAME: "release/*"}

        result = run_script(bash_payload("git merge feature", main_repo), extra_env=env)

        assert_blocked(result)

    def test_the_variable_replaces_the_default_list(self, main_repo):
        env = {ENV_NAME: "release/*"}

        result = run_script(bash_payload("git merge feature", main_repo), extra_env=env)

        assert_allowed(result)

    def test_an_empty_variable_keeps_the_default_list(self, main_repo):
        result = run_script(
            bash_payload("git merge feature", main_repo), extra_env={ENV_NAME: " , "}
        )

        assert_blocked(result)


class SpyRunner:
    """Runner that records every git call and delegates to the real subprocess."""

    def __init__(self):
        self.calls = []

    def __call__(self, command, **kwargs):
        self.calls.append((command[1:], kwargs))
        return subprocess.run(command, **kwargs)

    def arguments(self):
        """Return the git arguments of every call, without the program name."""
        return [call[0] for call in self.calls]


def run_main(payload, runner=None, environ=None, clock=None):
    """Run ``hook.main`` in this process and return its exit code."""
    stdin = io.StringIO(payload if isinstance(payload, str) else json.dumps(payload))
    arguments = {"stdin": stdin, "environ": {} if environ is None else environ}
    if runner is not None:
        arguments["runner"] = runner
    if clock is not None:
        arguments["clock"] = clock
    return hook.main(**arguments)


class TestMainResult:
    def test_returns_the_block_code_and_writes_the_reason_to_stderr(self, main_repo, capsys):
        code = run_main(bash_payload("git merge feature", main_repo))

        captured = capsys.readouterr()
        assert code == BLOCK_CODE
        assert captured.err.startswith(BLOCKED_PREFIX)
        assert "S-04" in captured.err
        assert captured.out == ""

    def test_returns_the_allow_code_without_output(self, feature_repo, capsys):
        code = run_main(bash_payload("git merge feature", feature_repo))

        captured = capsys.readouterr()
        assert code == ALLOW_CODE
        assert captured.err == ""
        assert captured.out == ""

    def test_reads_the_protected_list_from_the_given_environment(self, main_repo, capsys):
        code = run_main(bash_payload("git merge x", main_repo), environ={ENV_NAME: "other"})

        assert code == ALLOW_CODE
        assert capsys.readouterr().err == ""

    def test_the_mcp_message_names_the_tool(self, capsys):
        code = run_main({"tool_name": "mcp__x__merge_it", "tool_input": {}})

        assert code == BLOCK_CODE
        err = capsys.readouterr().err
        assert err.startswith(BLOCKED_PREFIX)
        assert "S-04" in err
        assert "mcp__x__merge_it" in err

    def test_the_pull_request_message_is_prefixed(self, capsys):
        code = run_main(bash_payload("gh pr merge 1", "/"))

        assert code == BLOCK_CODE
        err = capsys.readouterr().err
        assert err.startswith(BLOCKED_PREFIX)
        assert hook.PULL_REQUEST_MERGE_MESSAGE in err

    def test_a_pull_request_merge_is_blocked_without_asking_git(self, main_repo):
        spy = SpyRunner()

        code = run_main(bash_payload("gh pr merge 1", main_repo), runner=spy)

        assert code == BLOCK_CODE
        assert spy.calls == []

    def test_a_relative_cwd_leaves_the_call_unresolved(self, capsys):
        code = run_main(bash_payload("git merge x", "relative/dir"))

        assert code == BLOCK_CODE
        assert "S-04" in capsys.readouterr().err

    def test_a_cwd_that_is_not_text_falls_back_to_the_process_folder(
        self, main_repo, monkeypatch, capsys
    ):
        monkeypatch.chdir(main_repo)
        payload = bash_payload("git merge x")
        payload["cwd"] = 7

        code = run_main(payload)

        assert code == BLOCK_CODE
        assert capsys.readouterr().err.startswith(BLOCKED_PREFIX)

    def test_every_invocation_of_the_command_is_checked(self, main_repo, feature_repo):
        command = "git -C %s merge a && git -C %s merge b" % (feature_repo, main_repo)

        code = run_main(bash_payload(command, feature_repo))

        assert code == BLOCK_CODE


class TestMainOnlyAsksGitWhenNeeded:
    @pytest.mark.parametrize("command", ["ls", "echo hello", "python3 -m pytest", "cat file.txt"])
    def test_a_command_that_is_not_sensitive_never_runs_git(self, command, main_repo):
        spy = SpyRunner()

        code = run_main(bash_payload(command, main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    def test_the_read_tool_never_runs_git(self, main_repo):
        spy = SpyRunner()
        payload = {"tool_name": "Read", "tool_input": {"file_path": "a"}, "cwd": str(main_repo)}

        code = run_main(payload, runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    @pytest.mark.parametrize(
        "command", ["git status", "git log --oneline", "git diff", "git add .", "git stash list"]
    )
    def test_a_git_command_that_is_not_checked_never_runs_git(self, command, main_repo):
        spy = SpyRunner()

        code = run_main(bash_payload(command, main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    def test_a_merge_on_a_work_branch_only_asks_for_the_branch(self, feature_repo):
        spy = SpyRunner()

        code = run_main(bash_payload("git merge main", feature_repo), runner=spy)

        assert code == ALLOW_CODE
        assert ["remote"] not in spy.arguments()
        assert not any(hook.UPSTREAM_ARGS == arguments for arguments in spy.arguments())

    def test_a_merge_with_a_named_branch_does_not_ask_for_the_upstream(self, main_repo):
        spy = SpyRunner()

        code = run_main(bash_payload("git merge origin/main", main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert ["remote"] in spy.arguments()
        assert hook.UPSTREAM_ARGS not in spy.arguments()

    def test_a_merge_without_arguments_asks_for_the_upstream(self, main_repo):
        spy = SpyRunner()

        code = run_main(bash_payload("git merge", main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert hook.UPSTREAM_ARGS in spy.arguments()

    def test_a_push_with_an_explicit_work_branch_does_not_ask_for_remotes_or_upstream(
        self, main_repo
    ):
        spy = SpyRunner()

        code = run_main(bash_payload("git push origin feature", main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    def test_a_pointer_move_that_names_a_branch_does_not_ask_for_the_current_branch(
        self, feature_repo
    ):
        spy = SpyRunner()

        code = run_main(bash_payload("git branch -f work2 feature", feature_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    def test_the_branch_of_a_folder_is_asked_only_once_per_command(self, feature_repo):
        spy = SpyRunner()
        command = "git merge a && git merge b && git merge c"

        code = run_main(bash_payload(command, feature_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.arguments().count(hook.CURRENT_BRANCH_ARGS) == 1

    def test_each_folder_is_asked_on_its_own(self, main_repo, feature_repo):
        spy = SpyRunner()
        command = "git -C %s merge a && git -C %s merge b" % (feature_repo, main_repo)

        run_main(bash_payload(command, "/"), runner=spy)

        directories = {call[1]["cwd"] for call in spy.calls}
        assert directories == {str(feature_repo), str(main_repo)}

    def test_git_is_never_run_without_a_folder(self):
        spy = SpyRunner()

        code = run_main(bash_payload("cd $X && git merge a", "/"), runner=spy)

        assert code == BLOCK_CODE
        assert spy.calls == []

    def test_a_relative_cwd_never_runs_git(self):
        spy = SpyRunner()

        run_main(bash_payload("git merge a", "relative"), runner=spy)

        assert spy.calls == []


class FakeClock:
    """Clock that only moves when a test moves it."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class SlowGit:
    """Runner whose every call takes four seconds and answers like a repository on main."""

    def __init__(self, clock):
        self.clock = clock
        self.timeouts = []

    def __call__(self, command, **kwargs):
        self.timeouts.append(kwargs["timeout"])
        self.clock.now += 4
        arguments = command[1:]
        if arguments == hook.CURRENT_BRANCH_ARGS:
            return subprocess.CompletedProcess(command, 0, "main\n", "")
        return subprocess.CompletedProcess(command, 0, ".git\n", "")


class TestMainTimeBudget:
    def test_the_calls_to_git_share_one_budget_below_the_hook_timeout(self, outside):
        clock = FakeClock()
        slow = SlowGit(clock)

        code = run_main(
            bash_payload("git merge", outside), runner=slow, clock=clock
        )

        assert code == BLOCK_CODE
        assert slow.timeouts == [GIT_TIMEOUT, BUDGET_SECONDS - 4]

    def test_a_spent_budget_stops_further_calls_and_fails_closed(self, outside, capsys):
        clock = FakeClock()
        slow = SlowGit(clock)

        code = run_main(bash_payload("git merge origin/main", outside), runner=slow, clock=clock)

        assert code == BLOCK_CODE
        assert len(slow.timeouts) == 2
        assert capsys.readouterr().err.startswith(BLOCKED_PREFIX)

    def test_the_budget_is_smaller_than_the_timeout_of_hooks_json(self):
        with open(HOOKS_JSON_PATH, encoding="utf-8") as handle:
            hooks = json.load(handle)
        timeouts = [
            entry["timeout"]
            for block in hooks["hooks"]["PreToolUse"]
            for entry in block["hooks"]
            if "protect_git_branches" in entry["command"]
        ]

        assert timeouts
        assert all(hook.GIT_BUDGET_SECONDS < timeout for timeout in timeouts)


class TestMainUnresolvedInvocations:
    @pytest.mark.parametrize(
        "command",
        [
            'git -C "$DIR" merge x',
            "cd $X && git merge x",
            "git merge x\ngit status",
            "GIT_EDITOR=true git rebase --continue",
            "git merge @{u}",
            "git push origin $BRANCH",
            "git reset --hard @{u}",
        ],
    )
    def test_blocks_the_command_and_says_how_to_rewrite_it(self, command, feature_repo, capsys):
        code = run_main(bash_payload(command, feature_repo))

        err = capsys.readouterr().err
        assert code == BLOCK_CODE
        assert err.startswith(BLOCKED_PREFIX)
        assert "S-04" in err

    @pytest.mark.parametrize(
        "command",
        [
            'git -C "$DIR" merge x',
            "git merge @{u}",
            "GIT_EDITOR=true git rebase --continue",
        ],
    )
    def test_the_message_for_an_unresolved_call_explains_how_to_rewrite_it(
        self, command, feature_repo, capsys
    ):
        run_main(bash_payload(command, feature_repo))

        err = capsys.readouterr().err
        assert "una llamada a git por comando" in err
        assert "'&&'" in err
        assert "'@{u}'" in err
        assert "<<'EOF'" in err
        assert "asignaciones de variables" in err

    def test_a_resolved_block_does_not_carry_the_rewriting_advice(self, main_repo, capsys):
        run_main(bash_payload("git merge feature", main_repo))

        err = capsys.readouterr().err
        assert "una llamada a git por comando" not in err

    def test_an_unresolved_call_of_a_harmless_subcommand_is_allowed(self, feature_repo):
        spy = SpyRunner()

        code = run_main(bash_payload("git log $(echo -1)", feature_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    @pytest.mark.parametrize("command", ["git -P", "git --no-pager", "git --paginate"])
    def test_a_call_without_a_readable_subcommand_is_blocked_when_unresolved(
        self, command, feature_repo, capsys
    ):
        spy = SpyRunner()

        code = run_main(bash_payload(command, feature_repo), runner=spy)

        err = capsys.readouterr().err
        assert code == BLOCK_CODE
        assert "S-04" in err
        assert "una llamada a git por comando" in err
        assert spy.calls == []

    def test_a_bare_git_call_that_is_resolved_prints_help_and_is_allowed(self, main_repo):
        spy = SpyRunner()

        code = run_main(bash_payload("git", main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    def test_a_resolved_subcommand_with_a_variable_gets_every_rule_while_on_main(
        self, main_repo
    ):
        code = run_main(bash_payload("git '$X'", main_repo))

        assert code == BLOCK_CODE

    def test_a_resolved_subcommand_with_a_variable_is_allowed_on_a_work_branch(
        self, feature_repo
    ):
        code = run_main(bash_payload("git '$X'", feature_repo))

        assert code == ALLOW_CODE

    def test_a_resolved_subcommand_with_a_variable_gets_the_history_rules(self, main_repo):
        code = run_main(bash_payload("git '`x`' --hard abc", main_repo))

        assert code == BLOCK_CODE


class TestMainSensitiveSubcommandRules:
    def test_a_subcommand_with_a_variable_gets_the_push_rules_on_a_work_branch(
        self, feature_repo
    ):
        code = run_main(bash_payload("git '$X' --all", feature_repo))

        assert code == BLOCK_CODE

    def test_a_subcommand_with_a_variable_gets_the_pointer_rules_on_a_work_branch(
        self, feature_repo
    ):
        code = run_main(bash_payload("git '$X' -f main", feature_repo))

        assert code == BLOCK_CODE


class RaisingRunner:
    """Runner that fails with an unexpected error."""

    def __call__(self, command, **kwargs):
        raise RuntimeError("boom")


class TestMainUnexpectedErrors:
    @pytest.mark.parametrize(
        "command",
        [
            "git merge x",
            "/usr/bin/git merge x",
            "gh pr list",
            "glab mr list",
            "az repos list",
            "curl https://example.com",
            "wget https://example.com",
            "echo MERGE",
        ],
    )
    def test_blocks_with_a_generic_message_when_a_sensitive_command_breaks_the_analysis(
        self, command, main_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr(hook, "find_git_invocations", _raise_runtime_error)

        code = run_main(bash_payload(command, main_repo))

        err = capsys.readouterr().err
        assert code == BLOCK_CODE
        assert err.startswith(BLOCKED_PREFIX)
        assert "S-04" in err
        assert "no se pudo analizar" in err

    def test_a_runner_that_raises_blocks_a_git_command(self, main_repo, capsys):
        code = run_main(bash_payload("git merge x", main_repo), runner=RaisingRunner())

        err = capsys.readouterr().err
        assert code == BLOCK_CODE
        assert "no se pudo analizar" in err

    @pytest.mark.parametrize(
        "command", ["ls", "echo lazy", "cat adz.txt", "python3 x.py", "echo mygit", "echo pigh"]
    )
    def test_allows_a_command_that_mentions_nothing_sensitive_when_the_analysis_breaks(
        self, command, main_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr(hook, "find_git_invocations", _raise_runtime_error)

        code = run_main(bash_payload(command, main_repo))

        assert code == ALLOW_CODE
        assert capsys.readouterr().err == ""

    def test_allows_a_failure_of_the_analysis_in_a_tool_without_a_command(self, monkeypatch):
        monkeypatch.setattr(hook, "is_merge_tool", _raise_runtime_error)

        code = run_main({"tool_name": "Read", "tool_input": {"file_path": "a"}})

        assert code == ALLOW_CODE


def _raise_runtime_error(*arguments, **keywords):
    """Fail the way an unexpected bug would."""
    raise RuntimeError("boom")


class TestHooksJson:
    @pytest.fixture
    def hooks(self):
        with open(HOOKS_JSON_PATH, encoding="utf-8") as handle:
            return json.load(handle)

    def test_the_file_is_valid_json_with_the_three_pre_tool_use_hooks(self, hooks):
        entries = hooks["hooks"]["PreToolUse"][0]["hooks"]

        assert len(hooks["hooks"]["PreToolUse"]) == 1
        assert len(entries) == 3

    def test_the_session_start_hook_is_unchanged(self, hooks):
        expected = [
            {
                "matcher": "startup",
                "hooks": [
                    {
                        "type": "command",
                        "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/check_plugin_update.py"',
                        "timeout": 10,
                    }
                ],
            }
        ]

        assert hooks["hooks"]["SessionStart"] == expected

    def test_the_two_previous_pre_tool_use_hooks_are_unchanged(self, hooks):
        expected = [
            {
                "type": "command",
                "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/protect_secrets.py"',
                "timeout": 10,
            },
            {
                "type": "command",
                "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/block_remote_databases.py"',
                "timeout": 10,
            },
        ]

        assert hooks["hooks"]["PreToolUse"][0]["hooks"][:2] == expected

    def test_the_new_hook_runs_the_script_for_every_tool_with_a_short_timeout(self, hooks):
        block = hooks["hooks"]["PreToolUse"][0]
        new_entry = block["hooks"][2]

        assert block["matcher"] == "*"
        assert new_entry["type"] == "command"
        assert (
            new_entry["command"]
            == 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/protect_git_branches.py"'
        )
        assert new_entry["timeout"] <= 10

    def test_the_registered_script_exists(self, hooks):
        command = hooks["hooks"]["PreToolUse"][0]["hooks"][2]["command"]
        relative = command.split("${CLAUDE_PLUGIN_ROOT}/")[1].rstrip('"')

        assert os.path.isfile(os.path.join(REPOSITORY_ROOT, relative))

    def test_the_description_mentions_the_protected_branches(self, hooks):
        description = hooks["description"].lower()

        assert "rama" in description
        assert "protegid" in description


class BrokenInput:
    """Stdin whose read fails the way a closed pipe does."""

    def read(self, *arguments):
        raise OSError("closed")


class TestMainInputAndDefaults:
    @pytest.mark.parametrize("text", ["", "not json", "[]", "null", "42"])
    def test_in_process_input_that_is_not_a_payload_is_allowed(self, text, capsys):
        code = run_main(text)

        assert code == ALLOW_CODE
        assert capsys.readouterr().err == ""

    def test_an_unreadable_stdin_is_allowed(self, capsys):
        code = hook.main(stdin=BrokenInput(), environ={})

        assert code == ALLOW_CODE
        assert capsys.readouterr().err == ""

    def test_without_arguments_it_reads_the_process_stdin_and_environment(
        self, main_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(bash_payload("git merge x", main_repo))))
        monkeypatch.setenv(ENV_NAME, "release/*")

        code = hook.main()

        assert code == ALLOW_CODE
        assert capsys.readouterr().err == ""

    def test_without_arguments_the_process_environment_can_protect_main(
        self, main_repo, monkeypatch
    ):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(bash_payload("git merge x", main_repo))))

        code = hook.main()

        assert code == BLOCK_CODE


PULL_REQUEST_BODY_WITH_GIT = (
    "gh pr create --title t --body \"$(cat <<'EOF'\n"
    "## Steps\nRun `git merge feature` then git push origin main.\n"
    "Finally git commit -m done and (git merge feature)\nEOF\n)\""
)


class TestPullRequestTextMentioningGit:
    @pytest.mark.parametrize(
        "command",
        [
            PULL_REQUEST_BODY_WITH_GIT,
            'gh pr create --body "explains why git merge feature is safe"',
            'gh pr create --title "fix git rebase"',
            "gh pr comment 3 --body 'git commit and git merge x'",
            'gh pr edit 3 -t "git push origin main" -b "git reset --hard"',
            'gh pr create --body="git merge x"',
            'glab mr create --title "git rebase" --description "git merge x"',
            'glab mr note 4 --message "git merge feature"',
        ],
    )
    def test_text_of_a_pull_request_is_data_on_a_work_branch(self, command, feature_repo):
        spy = SpyRunner()

        code = run_main(bash_payload(command, feature_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    def test_end_to_end_allows_a_pull_request_body_that_mentions_git(self, feature_repo):
        result = run_script(bash_payload(PULL_REQUEST_BODY_WITH_GIT, feature_repo))

        assert_allowed(result)

    def test_end_to_end_allows_a_pull_request_title_that_mentions_git(self, feature_repo):
        result = run_script(bash_payload('gh pr create --title "fix git rebase"', feature_repo))

        assert_allowed(result)

    def test_the_unresolved_advice_offers_a_body_file(self, outside, capsys):
        code = run_main(bash_payload('git -C "$DIR" merge x', outside))

        assert code == BLOCK_CODE
        assert "--body-file" in capsys.readouterr().err


class TestGitInformationOptions:
    @pytest.mark.parametrize("command", ["git --version", "git --help", "git -h"])
    def test_information_options_are_allowed_without_asking_git(self, command, main_repo):
        spy = SpyRunner()

        code = run_main(bash_payload(command, main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    def test_information_option_after_a_directory_option_is_allowed(self, main_repo, outside):
        spy = SpyRunner()

        code = run_main(bash_payload(f"git -C {main_repo} --version", outside), runner=spy)

        assert code == ALLOW_CODE
        assert spy.calls == []

    def test_end_to_end_allows_git_version_on_a_protected_branch(self, main_repo):
        result = run_script(bash_payload("git --version", main_repo))

        assert_allowed(result)

    def test_a_real_git_call_after_the_pull_request_is_still_checked(self, main_repo):
        command = "gh pr create --body x && git merge feature"

        code = run_main(bash_payload(command, main_repo))

        assert code == BLOCK_CODE

    @pytest.mark.parametrize(
        "command",
        [
            "gh pr create --body x; echo 'git merge x' | sh",
            'gh pr create --body "$(git merge x)"',
            'gh pr create --body "`git merge x`"',
            "gh pr create --title t git merge feature",
        ],
    )
    def test_git_outside_the_text_value_is_still_blocked(self, command, feature_repo):
        code = run_main(bash_payload(command, feature_repo))

        assert code == BLOCK_CODE

    def test_an_unknown_global_option_is_still_unresolved(self, main_repo, capsys):
        code = run_main(bash_payload("git --exec-path=/x merge feature", main_repo))

        assert code == BLOCK_CODE
        assert capsys.readouterr().err.startswith(BLOCKED_PREFIX)


class TestMainEdges:
    def test_the_budget_is_spent_when_nothing_is_left(self):
        clock = FakeClock()
        calls = []
        runner = hook._BudgetedRunner(lambda command, **kwargs: calls.append(command), clock)
        clock.now += BUDGET_SECONDS

        with pytest.raises(subprocess.TimeoutExpired):
            runner(["git", "status"])

        assert calls == []

    def test_the_last_instant_of_the_budget_still_runs_the_call(self):
        clock = FakeClock()
        timeouts = []
        runner = hook._BudgetedRunner(lambda command, **kwargs: timeouts.append(kwargs["timeout"]), clock)
        clock.now += BUDGET_SECONDS - 1

        runner(["git", "status"])

        assert timeouts == [1]

    def test_an_empty_cwd_uses_the_directory_of_the_process(self, main_repo, monkeypatch):
        monkeypatch.chdir(main_repo)
        payload = bash_payload("git merge feature")
        payload["cwd"] = ""

        code = run_main(payload)

        assert code == BLOCK_CODE

    @pytest.mark.parametrize("command", [123, None, ["git", "merge"], {"a": 1}])
    def test_a_command_that_is_not_text_is_allowed(self, command, capsys):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}

        code = run_main(payload)

        assert code == ALLOW_CODE
        assert capsys.readouterr().err == ""

    def test_the_remotes_are_asked_once_per_folder_and_command(self, main_repo):
        spy = SpyRunner()
        command = "git pull origin main && git pull origin main && git pull origin main"

        code = run_main(bash_payload(command, main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.arguments().count(hook.REMOTES_ARGS) == 1

    def test_the_upstream_is_asked_once_per_folder_and_command(self, main_repo):
        spy = SpyRunner()
        command = "git pull origin && git pull origin"

        code = run_main(bash_payload(command, main_repo), runner=spy)

        assert code == ALLOW_CODE
        assert spy.arguments().count(hook.UPSTREAM_ARGS) == 1


class TestTextValuesOnlyForPullRequestCommands:
    @pytest.mark.parametrize(
        "command",
        [
            "ssh host pr create --body 'git merge x'",
            "ssh host mr create --description 'git merge x'",
            "gh issue create --body 'git merge x'",
            "glab issue create --description 'git merge x'",
            "/usr/bin/git merge feature",
        ],
    )
    def test_text_that_mentions_git_is_blocked_outside_pull_request_commands(
        self, command, feature_repo
    ):
        code = run_main(bash_payload(command, feature_repo))

        assert code == BLOCK_CODE


class TestMessagesAreInSpanish:
    def test_a_blocked_merge_explains_in_spanish_who_merges(self, main_repo):
        git(main_repo, "branch", "feature")

        result = run_script(bash_payload("git merge feature", main_repo))

        assert_blocked(result)
        assert "traería a la rama protegida 'main'" in result.stderr
        assert "lo realiza una persona" in result.stderr
        assert "would bring" not in result.stderr

    def test_a_blocked_push_explains_in_spanish_what_is_allowed(self, feature_repo):
        result = run_script(bash_payload("git push origin main", feature_repo))

        assert_blocked(result)
        assert "actualizaría la rama protegida 'main'" in result.stderr
        assert "ramas de trabajo" in result.stderr
        assert "would update" not in result.stderr

    def test_an_unresolved_command_explains_in_spanish_how_to_rewrite_it(self, main_repo):
        result = run_script(bash_payload("GIT_EDITOR=true git rebase --continue", main_repo))

        assert_blocked(result)
        assert "una llamada a git por comando" in result.stderr
        assert "--body-file" in result.stderr
        assert "To make the command readable" not in result.stderr
