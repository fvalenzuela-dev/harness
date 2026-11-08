"""Tests for the protected branch list and the git state queries of the S-04 hook."""

import os
import subprocess

import pytest

import protect_git_branches as hook

ENV_NAME = "HARNESS_PROTECTED_BRANCHES"
DEFAULT_LIST = ["main", "master", "develop", "qa"]
GIT_TIMEOUT = 3
NO_REPOSITORY_STDERR = "fatal: not a git repository (or any of the parent directories): .git\n"
DUBIOUS_OWNERSHIP_STDERR = "fatal: detected dubious ownership in repository\n"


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
def repo(tmp_path):
    """Return a fresh repository on ``main`` with no commits."""
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-b", "main")
    return path


def commit(directory):
    """Create an empty commit so the branch exists."""
    git(directory, "commit", "--allow-empty", "-m", "first")


def completed(returncode=0, stdout="", stderr=""):
    """Build a fake finished process."""
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


class SpyRunner:
    """Runner that records every call and delegates to the real subprocess."""

    def __init__(self):
        self.calls = []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        return subprocess.run(command, **kwargs)


def raising(error):
    """Return a runner that always raises ``error``."""

    def runner(command, **kwargs):
        raise error

    return runner


def scripted(*results):
    """Return a runner that answers each call with the next scripted result."""
    queue = list(results)

    def runner(command, **kwargs):
        return queue.pop(0)

    return runner


class TestProtectedBranchList:
    def test_default_list_when_variable_is_missing(self):
        assert hook.load_protected_branches({}) == DEFAULT_LIST

    def test_default_list_constant_is_the_agreed_one(self):
        assert list(hook.DEFAULT_PROTECTED_BRANCHES) == DEFAULT_LIST

    def test_environment_variable_name_is_fixed(self):
        assert hook.PROTECTED_BRANCHES_ENV == ENV_NAME

    def test_variable_replaces_the_list_and_trims_entries(self):
        environ = {ENV_NAME: " main, release/* ,"}

        assert hook.load_protected_branches(environ) == ["main", "release/*"]

    def test_variable_replaces_defaults_instead_of_adding_to_them(self):
        assert hook.load_protected_branches({ENV_NAME: "prod"}) == ["prod"]

    @pytest.mark.parametrize("value", ["", " , ,", "   ", ","])
    def test_empty_variable_keeps_the_default_list(self, value):
        assert hook.load_protected_branches({ENV_NAME: value}) == DEFAULT_LIST

    def test_default_list_is_not_shared_between_calls(self):
        first = hook.load_protected_branches({})
        first.append("extra")

        assert hook.load_protected_branches({}) == DEFAULT_LIST


class TestIsProtected:
    @pytest.mark.parametrize(
        "branch", ["main", "Main", "refs/heads/main", "MASTER", "develop", "qa"]
    )
    def test_default_names_are_protected(self, branch):
        assert hook.is_protected(branch, DEFAULT_LIST) is True

    @pytest.mark.parametrize("branch", ["maintenance", "feature/main", "mainline", "qa2", ""])
    def test_other_names_are_not_protected(self, branch):
        assert hook.is_protected(branch, DEFAULT_LIST) is False

    def test_glob_pattern_matches_nested_names(self):
        assert hook.is_protected("release/1.0", ["release/*"]) is True

    def test_glob_pattern_does_not_match_a_prefix_without_slash(self):
        assert hook.is_protected("releases", ["release/*"]) is False

    def test_pattern_is_matched_case_insensitively(self):
        assert hook.is_protected("main", ["MAIN"]) is True

    def test_full_reference_matches_glob_pattern(self):
        assert hook.is_protected("refs/heads/release/2", ["release/*"]) is True

    def test_empty_pattern_list_protects_nothing(self):
        assert hook.is_protected("main", []) is False

    def test_second_pattern_is_also_checked(self):
        assert hook.is_protected("qa", ["main", "qa"]) is True


class TestResolveCurrentBranch:
    def test_unborn_repository_reports_its_branch(self, repo):
        assert hook.resolve_current_branch(str(repo)) == "main"

    def test_repository_on_main_with_commits(self, repo):
        commit(repo)

        assert hook.resolve_current_branch(str(repo)) == "main"

    def test_repository_on_feature_branch(self, repo):
        commit(repo)
        git(repo, "checkout", "-b", "feature/x")

        assert hook.resolve_current_branch(str(repo)) == "feature/x"

    def test_subfolder_of_a_repository_resolves_the_branch(self, repo):
        sub = repo / "a" / "b"
        sub.mkdir(parents=True)

        assert hook.resolve_current_branch(str(sub)) == "main"

    def test_detached_head(self, repo):
        commit(repo)
        git(repo, "checkout", "--detach")

        assert hook.resolve_current_branch(str(repo)) == hook.DETACHED

    def test_folder_that_is_not_a_repository(self, tmp_path):
        plain = tmp_path / "plain"
        plain.mkdir()

        assert hook.resolve_current_branch(str(plain)) == hook.NOT_A_REPOSITORY

    def test_folder_that_does_not_exist(self, tmp_path):
        missing = tmp_path / "missing"

        assert hook.resolve_current_branch(str(missing)) == hook.NOT_A_REPOSITORY

    def test_missing_folder_never_reaches_the_runner(self, tmp_path):
        runner = SpyRunner()

        hook.resolve_current_branch(str(tmp_path / "missing"), runner)

        assert runner.calls == []

    def test_git_not_installed(self, repo):
        runner = raising(FileNotFoundError("git"))

        assert hook.resolve_current_branch(str(repo), runner) == hook.GIT_UNAVAILABLE

    def test_timeout_is_unknown(self, repo):
        runner = raising(subprocess.TimeoutExpired("git", GIT_TIMEOUT))

        assert hook.resolve_current_branch(str(repo), runner) == hook.UNKNOWN

    def test_other_operating_system_error_is_unknown(self, repo):
        runner = raising(PermissionError("denied"))

        assert hook.resolve_current_branch(str(repo), runner) == hook.UNKNOWN

    def test_unexpected_git_failure_is_unknown(self, repo):
        runner = scripted(completed(0, ".git\n"), completed(128, "", DUBIOUS_OWNERSHIP_STDERR))

        assert hook.resolve_current_branch(str(repo), runner) == hook.UNKNOWN

    def test_failure_on_the_repository_check_without_marker_is_unknown(self, repo):
        runner = scripted(completed(128, "", DUBIOUS_OWNERSHIP_STDERR))

        assert hook.resolve_current_branch(str(repo), runner) == hook.UNKNOWN

    def test_failure_with_not_a_repository_message_is_not_a_repository(self, repo):
        runner = scripted(completed(128, "", NO_REPOSITORY_STDERR))

        assert hook.resolve_current_branch(str(repo), runner) == hook.NOT_A_REPOSITORY

    def test_failure_of_the_branch_query_after_a_valid_check_is_reported(self, repo):
        calls = []

        def runner(command, **kwargs):
            calls.append(command)
            if len(calls) > 1:
                raise FileNotFoundError("git")
            return completed(0, ".git\n")

        assert hook.resolve_current_branch(str(repo), runner) == hook.GIT_UNAVAILABLE

    def test_empty_branch_name_is_unknown(self, repo):
        runner = scripted(completed(0, ".git\n"), completed(0, "\n"))

        assert hook.resolve_current_branch(str(repo), runner) == hook.UNKNOWN

    def test_states_are_distinct_from_each_other(self):
        states = {hook.DETACHED, hook.NOT_A_REPOSITORY, hook.GIT_UNAVAILABLE, hook.UNKNOWN}

        assert len(states) == 4

    def test_states_cannot_be_valid_branch_names(self):
        states = [hook.DETACHED, hook.NOT_A_REPOSITORY, hook.GIT_UNAVAILABLE, hook.UNKNOWN]

        assert all(" " in state for state in states)

    def test_runner_receives_timeout_and_no_prompt_variable(self, repo):
        runner = SpyRunner()

        hook.resolve_current_branch(str(repo), runner)

        assert runner.calls
        for command, kwargs in runner.calls:
            assert command[0] == "git"
            assert kwargs["timeout"] == GIT_TIMEOUT
            assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
            assert kwargs["cwd"] == str(repo)
            assert kwargs["capture_output"] is True
            assert kwargs["text"] is True

    def test_runner_keeps_the_rest_of_the_environment(self, repo, monkeypatch):
        monkeypatch.setenv("HARNESS_MARKER", "kept")
        runner = SpyRunner()

        hook.resolve_current_branch(str(repo), runner)

        assert runner.calls[0][1]["env"]["HARNESS_MARKER"] == "kept"

    def test_git_messages_are_read_in_the_c_locale(self, repo):
        runner = SpyRunner()

        hook.resolve_current_branch(str(repo), runner)

        assert runner.calls[0][1]["env"]["LC_ALL"] == "C"

    def test_timeout_constant_is_three_seconds(self):
        assert hook.GIT_TIMEOUT_SECONDS == GIT_TIMEOUT


class TestListRemotes:
    def test_lists_every_remote(self, repo):
        git(repo, "remote", "add", "origin", "https://example.invalid/a.git")
        git(repo, "remote", "add", "upstream", "https://example.invalid/b.git")

        assert sorted(hook.list_remotes(str(repo))) == ["origin", "upstream"]

    def test_repository_without_remotes(self, repo):
        assert hook.list_remotes(str(repo)) == []

    def test_folder_that_is_not_a_repository(self, tmp_path):
        assert hook.list_remotes(str(tmp_path)) == []

    def test_folder_that_does_not_exist(self, tmp_path):
        assert hook.list_remotes(str(tmp_path / "missing")) == []

    @pytest.mark.parametrize(
        "error", [FileNotFoundError("git"), subprocess.TimeoutExpired("git", GIT_TIMEOUT)]
    )
    def test_runner_failures_yield_an_empty_list(self, repo, error):
        assert hook.list_remotes(str(repo), raising(error)) == []

    def test_failed_command_yields_an_empty_list(self, repo):
        runner = scripted(completed(1, "origin\n"))

        assert hook.list_remotes(str(repo), runner) == []

    def test_blank_lines_are_ignored(self, repo):
        runner = scripted(completed(0, "origin\n\nupstream\n"))

        assert hook.list_remotes(str(repo), runner) == ["origin", "upstream"]

    def test_runner_receives_timeout_and_no_prompt_variable(self, repo):
        runner = SpyRunner()

        hook.list_remotes(str(repo), runner)

        command, kwargs = runner.calls[0]
        assert command == ["git", "remote"]
        assert kwargs["timeout"] == GIT_TIMEOUT
        assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"


class TestResolveUpstream:
    @pytest.fixture
    def tracked(self, repo, tmp_path):
        """Return a repository whose ``main`` tracks ``origin/main`` (local remote)."""
        remote = tmp_path / "remote.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True,
                       capture_output=True)
        commit(repo)
        git(repo, "remote", "add", "origin", str(remote))
        git(repo, "push", "-u", "origin", "main")
        return repo

    def test_branch_with_upstream(self, tracked):
        assert hook.resolve_upstream(str(tracked)) == "origin/main"

    def test_branch_without_upstream(self, repo):
        commit(repo)

        assert hook.resolve_upstream(str(repo)) is None

    def test_folder_that_is_not_a_repository(self, tmp_path):
        assert hook.resolve_upstream(str(tmp_path)) is None

    def test_folder_that_does_not_exist(self, tmp_path):
        assert hook.resolve_upstream(str(tmp_path / "missing")) is None

    @pytest.mark.parametrize(
        "error", [FileNotFoundError("git"), subprocess.TimeoutExpired("git", GIT_TIMEOUT)]
    )
    def test_runner_failures_yield_none(self, repo, error):
        assert hook.resolve_upstream(str(repo), raising(error)) is None

    def test_empty_answer_yields_none(self, repo):
        assert hook.resolve_upstream(str(repo), scripted(completed(0, "\n"))) is None

    def test_runner_receives_timeout_and_no_prompt_variable(self, tracked):
        runner = SpyRunner()

        hook.resolve_upstream(str(tracked), runner)

        command, kwargs = runner.calls[0]
        assert command[0] == "git"
        assert kwargs["timeout"] == GIT_TIMEOUT
        assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
