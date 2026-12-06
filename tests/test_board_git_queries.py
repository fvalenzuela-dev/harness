"""Tests for the ``next-k`` command of ``board.py``.

Every test builds a real git repository in ``tmp_path`` (git is local and
deterministic, so it is not mocked) and runs ``board.main`` against it.
"""

import json
import subprocess

import pytest

from board_support import run

SUCCESS_EXIT_CODE = 0
INVALID_USAGE_EXIT_CODE = 2
JOB_ID = "demo"
USAGE_ERROR_MARKER = "Uso incorrecto"


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    commit(tmp_path, "chore: base", {"base.txt": "base"})
    return tmp_path


def commit(root, subject, files=None):
    """Create a commit with ``subject``; ``files`` maps names to contents."""
    for name, content in (files or {"f.txt": subject}).items():
        (root / name).write_text(content, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", subject)
    return git(root, "rev-parse", "HEAD")


def query(repo, capsys, *args):
    """Run a command and return ``(exit_code, parsed_stdout, stderr)``."""
    capsys.readouterr()
    code = run(repo, *args)
    captured = capsys.readouterr()
    out = json.loads(captured.out) if captured.out.strip() else None
    return code, out, captured.err


def test_next_k_adds_one_to_the_highest_revision_of_the_job(repo, capsys):
    commit(repo, "test(demo): 🔴 first")
    commit(repo, "feat(demo): 🟢 revisión 1: second")
    commit(repo, "fix(demo): revisión 2: third")

    code, out, _ = query(repo, capsys, "next-k", "--id", JOB_ID)

    assert code == SUCCESS_EXIT_CODE
    assert out == {"id": JOB_ID, "k": 3, "previous": [1, 2]}


def test_next_k_is_one_when_the_job_has_no_revision_commits(repo, capsys):
    commit(repo, "feat(demo): 🟢 first")

    code, out, _ = query(repo, capsys, "next-k", "--id", JOB_ID)

    assert code == SUCCESS_EXIT_CODE
    assert out == {"id": JOB_ID, "k": 1, "previous": []}


def test_next_k_ignores_the_retired_stage_scopes(repo, capsys):
    commit(repo, "feat(demo-E1): revisión 5: stage scope")
    commit(repo, "fix(demo-E12): revisión 7: other stage scope")

    _, out, _ = query(repo, capsys, "next-k", "--id", JOB_ID)

    assert out["k"] == 1
    assert out["previous"] == []


def test_next_k_matches_the_scope_exactly(repo, capsys):
    commit(repo, "fix(demoo): revisión 9: longer id")
    commit(repo, "fix(xdemo): revisión 8: prefixed id")

    _, out, _ = query(repo, capsys, "next-k", "--id", JOB_ID)

    assert out["k"] == 1


@pytest.mark.parametrize("stage_arguments", [["--stage", "1"], ["--stage"]], ids=["with-value", "without-value"])
def test_next_k_rejects_the_retired_stage_option(repo, capsys, stage_arguments):
    commit(repo, "fix(demo): revisión 1: direct")

    code, out, err = query(repo, capsys, "next-k", "--id", JOB_ID, *stage_arguments)

    assert code == INVALID_USAGE_EXIT_CODE
    assert out is None
    assert "--stage" in err
    assert "una sola vez" in err


def test_next_k_matches_regex_characters_in_id_literally(repo, capsys):
    commit(repo, "fix(a.b): revisión 1: literal")
    commit(repo, "fix(axb): revisión 9: lookalike")

    _, out, _ = query(repo, capsys, "next-k", "--id", "a.b")

    assert out["k"] == 2


def test_next_k_ignores_scope_mentioned_only_in_message_body(repo, capsys):
    commit(repo, "chore: unrelated\n\nsee fix(demo): revisión 6: quoted")

    _, out, _ = query(repo, capsys, "next-k", "--id", JOB_ID)

    assert out["k"] == 1


def test_overlap_check_is_an_unknown_subcommand(repo, capsys):
    base = git(repo, "rev-parse", "HEAD")

    code, out, err = query(
        repo, capsys, "overlap-check", "--id", JOB_ID, "--base", base, "--last", base, "--stage", "1"
    )

    assert code == INVALID_USAGE_EXIT_CODE
    assert out is None
    assert err.strip()


def test_next_k_outside_a_git_repository_fails(tmp_path, capsys):
    code, out, err = query(tmp_path, capsys, "next-k", "--id", JOB_ID)

    assert code == INVALID_USAGE_EXIT_CODE
    assert out is None
    assert err.strip()
    assert USAGE_ERROR_MARKER not in err


@pytest.mark.parametrize("bad_id", ["has space", "a/b"])
def test_invalid_job_id_is_rejected(repo, capsys, bad_id):
    code, _, err = query(repo, capsys, "next-k", "--id", bad_id)

    assert code == INVALID_USAGE_EXIT_CODE
    assert err.strip()
    assert USAGE_ERROR_MARKER not in err


def test_next_k_does_not_create_harness_folder_or_traces(repo, capsys):
    commit(repo, "feat(demo): 🟢 first")

    code, _, _ = query(repo, capsys, "next-k", "--id", JOB_ID)

    assert code == SUCCESS_EXIT_CODE
    assert not (repo / ".harness").exists()
