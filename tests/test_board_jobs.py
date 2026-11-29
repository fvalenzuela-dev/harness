"""Unit tests for the job and stage commands of ``board.py``.

Every test runs ``board.main`` against a temporary project folder and reads
the resulting ``.harness/board.json``.
"""

import json
import os
import shutil
import subprocess

import pytest

import board

INVALID_USAGE_EXIT_CODE = 2
SUCCESS_EXIT_CODE = 0
JOB_ID = "demo"
BRANCH = "feature/demo"
GIT_AVAILABLE = shutil.which("git") is not None


def run(root, *args):
    """Run ``board.main`` for ``root`` and return its exit code."""
    return board.main(["--root", str(root), *args])


def board_path(root):
    return root / ".harness" / "board.json"


def load(root):
    return json.loads(board_path(root).read_text(encoding="utf-8"))


def get_job(root, job_id=JOB_ID):
    return next(job for job in load(root)["jobs"] if job["id"] == job_id)


def start_job(root, *extra, path="completo"):
    return run(
        root, "job-start", "--id", JOB_ID, "--title", "Demo", "--path", path,
        "--branch", BRANCH, *extra,
    )


def start_staged_job(root):
    return start_job(root, "--plan", "docs/plans/demo.md", "--stage", "1|First|1", "--stage", "2|Second|1")


def set_stage(root, number, status):
    return run(root, "stage-set", "--id", JOB_ID, "--stage", str(number), "--status", status)


def test_job_start_creates_board_with_job_in_planning(tmp_path):
    exit_code = start_job(tmp_path, path="directo")

    data = load(tmp_path)
    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert data["schema_version"] == 1
    assert job["phase"] == "planning"
    assert job["stages"] == []
    assert job["path"] == "directo"
    assert job["branch"] == BRANCH
    assert job["result"] is None
    assert job["pause"] is None
    assert job["notes"] == []


def test_job_start_with_stages_creates_pending_stages_and_implementing_phase(tmp_path):
    start_staged_job(tmp_path)

    job = get_job(tmp_path)
    assert job["phase"] == "implementing"
    assert job["plan"] == "docs/plans/demo.md"
    assert job["stages"] == [
        {"number": 1, "name": "First", "batch": 1, "status": "pending",
         "rejections": 0, "rejection_base": 0, "approved_by": None},
        {"number": 2, "name": "Second", "batch": 1, "status": "pending",
         "rejections": 0, "rejection_base": 0, "approved_by": None},
    ]


def test_job_start_on_existing_job_updates_path_plan_and_stages_keeping_created_at(tmp_path):
    start_job(tmp_path, path="directo")
    created_at = get_job(tmp_path)["created_at"]
    run(tmp_path, "job-start", "--id", "other", "--title", "Other", "--path", "directo", "--branch", BRANCH)

    start_staged_job(tmp_path)

    data = load(tmp_path)
    job = get_job(tmp_path)
    assert len(data["jobs"]) == 2
    assert job["path"] == "completo"
    assert job["plan"] == "docs/plans/demo.md"
    assert len(job["stages"]) == 2
    assert job["created_at"] == created_at


def test_job_start_with_invalid_path_fails_and_keeps_board_unchanged(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = start_job(tmp_path, path="rapido")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert capsys.readouterr().err.strip() != ""
    assert board_path(tmp_path).read_bytes() == before


def test_job_start_with_invalid_path_does_not_create_board(tmp_path):
    exit_code = start_job(tmp_path, path="rapido")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert not board_path(tmp_path).exists()


def test_job_start_with_malformed_stage_fails_and_keeps_board_unchanged(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = start_job(tmp_path, "--stage", "1|Name")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert capsys.readouterr().err.strip() != ""
    assert board_path(tmp_path).read_bytes() == before


def test_job_start_with_non_numeric_stage_number_fails(tmp_path):
    exit_code = start_job(tmp_path, "--stage", "x|Name|1")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert not board_path(tmp_path).exists()


def test_stage_set_reviewing_sets_phase_reviewing(tmp_path):
    start_staged_job(tmp_path)

    exit_code = set_stage(tmp_path, 1, "reviewing")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert job["stages"][0]["status"] == "reviewing"
    assert job["phase"] == "reviewing"


def test_stage_set_implementing_sets_phase_implementing(tmp_path):
    start_staged_job(tmp_path)

    set_stage(tmp_path, 1, "implementing")

    assert get_job(tmp_path)["phase"] == "implementing"


def test_phase_stays_reviewing_when_all_stages_approved_until_close(tmp_path):
    start_staged_job(tmp_path)
    set_stage(tmp_path, 1, "reviewing")

    set_stage(tmp_path, 1, "approved")
    set_stage(tmp_path, 2, "approved")

    assert get_job(tmp_path)["phase"] == "reviewing"


def test_stage_set_from_reviewing_to_returned_increments_rejections(tmp_path):
    start_staged_job(tmp_path)
    set_stage(tmp_path, 1, "reviewing")

    set_stage(tmp_path, 1, "returned")

    stages = get_job(tmp_path)["stages"]
    assert stages[0]["rejections"] == 1
    assert stages[1]["rejections"] == 0


def test_stage_set_from_implementing_to_returned_keeps_rejections(tmp_path):
    start_staged_job(tmp_path)
    set_stage(tmp_path, 1, "implementing")

    set_stage(tmp_path, 1, "returned")

    assert get_job(tmp_path)["stages"][0]["rejections"] == 0


def test_stage_set_with_unknown_job_fails_and_keeps_board_unchanged(tmp_path, capsys):
    start_staged_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "stage-set", "--id", "missing", "--stage", "1", "--status", "reviewing")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert capsys.readouterr().err.strip() != ""
    assert board_path(tmp_path).read_bytes() == before


def test_stage_set_with_unknown_stage_fails_and_keeps_board_unchanged(tmp_path):
    start_staged_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = set_stage(tmp_path, 9, "reviewing")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert board_path(tmp_path).read_bytes() == before


def test_stage_set_with_invalid_status_fails_and_keeps_board_unchanged(tmp_path):
    start_staged_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = set_stage(tmp_path, 1, "done")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert board_path(tmp_path).read_bytes() == before


def test_close_approved_sets_phase_done(tmp_path):
    start_staged_job(tmp_path)

    exit_code = run(tmp_path, "close", "--id", JOB_ID, "--result", "approved")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert job["phase"] == "done"
    assert job["result"] == "approved"


def test_close_stopped_and_escalated_set_phase_stopped(tmp_path):
    start_staged_job(tmp_path)

    run(tmp_path, "close", "--id", JOB_ID, "--result", "stopped")
    stopped_phase = get_job(tmp_path)["phase"]
    run(tmp_path, "close", "--id", JOB_ID, "--result", "escalated")
    escalated_phase = get_job(tmp_path)["phase"]

    assert stopped_phase == "stopped"
    assert escalated_phase == "stopped"


def test_close_with_unknown_job_fails_and_keeps_board_unchanged(tmp_path):
    start_staged_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "close", "--id", "missing", "--result", "approved")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert board_path(tmp_path).read_bytes() == before


def test_close_with_invalid_result_fails(tmp_path):
    start_staged_job(tmp_path)

    exit_code = run(tmp_path, "close", "--id", JOB_ID, "--result", "maybe")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert get_job(tmp_path)["result"] is None


def test_first_write_adds_harness_folder_to_git_exclude_once(tmp_path):
    (tmp_path / ".git" / "info").mkdir(parents=True)

    start_job(tmp_path)
    start_job(tmp_path)

    exclude = (tmp_path / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert exclude.splitlines().count(".harness/") == 1


def test_git_exclude_keeps_existing_lines_and_adds_missing_newline(tmp_path):
    info = tmp_path / ".git" / "info"
    info.mkdir(parents=True)
    (info / "exclude").write_text("*.log", encoding="utf-8")

    start_job(tmp_path)

    assert (info / "exclude").read_text(encoding="utf-8").splitlines() == ["*.log", ".harness/"]


def git(cwd, *args):
    """Run git in ``cwd`` with a fixed identity and return its stdout."""
    completed = subprocess.run(
        [
            "git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
            "-c", "commit.gpgsign=false", *args,
        ],
        cwd=str(cwd), capture_output=True, text=True, check=True,
    )
    return completed.stdout


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git is not installed")
def test_job_start_in_git_worktree_excludes_harness_folder_once(tmp_path):
    main_repo = tmp_path / "main"
    worktree = tmp_path / "wt"
    main_repo.mkdir()
    git(main_repo, "init", "-q")
    git(main_repo, "commit", "-q", "--allow-empty", "-m", "init")
    git(main_repo, "worktree", "add", "-q", str(worktree), "-b", "work")
    assert worktree.joinpath(".git").is_file()

    start_job(worktree)
    start_job(worktree)

    status = git(worktree, "status", "--porcelain")
    exclude = (main_repo / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert ".harness" not in status
    assert exclude.splitlines().count(".harness/") == 1


def test_git_exclude_falls_back_to_git_folder_when_git_is_unavailable(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()

    def missing_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(board.subprocess, "run", missing_git)

    exit_code = start_job(tmp_path)

    exclude = (tmp_path / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert exit_code == SUCCESS_EXIT_CODE
    assert exclude.splitlines() == [".harness/"]


def test_git_exclude_failure_leaves_board_json_unchanged(tmp_path):
    start_job(tmp_path)
    before = board_path(tmp_path).read_text(encoding="utf-8")
    (tmp_path / ".git" / "info" / "exclude").mkdir(parents=True)

    exit_code = run(
        tmp_path, "job-start", "--id", "other", "--title", "Other", "--path", "directo",
        "--branch", BRANCH,
    )

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert board_path(tmp_path).read_text(encoding="utf-8") == before


def test_job_start_with_repeated_stage_numbers_fails_and_changes_nothing(tmp_path, capsys):
    exit_code = start_job(tmp_path, "--stage", "1|First|1", "--stage", "1|Again|1")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert capsys.readouterr().err.strip() != ""
    assert not board_path(tmp_path).exists()


def test_job_start_without_git_folder_succeeds_and_does_not_touch_gitignore(tmp_path):
    exit_code = start_job(tmp_path)

    assert exit_code == SUCCESS_EXIT_CODE
    assert not (tmp_path / ".git").exists()
    assert not (tmp_path / ".gitignore").exists()


def test_invalid_board_json_fails_and_is_not_overwritten(tmp_path, capsys):
    (tmp_path / ".harness").mkdir()
    board_path(tmp_path).write_text("{not json", encoding="utf-8")

    exit_code = start_job(tmp_path)

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert capsys.readouterr().err.strip() != ""
    assert board_path(tmp_path).read_text(encoding="utf-8") == "{not json"


def test_board_json_with_unexpected_structure_fails_and_is_not_overwritten(tmp_path):
    (tmp_path / ".harness").mkdir()
    board_path(tmp_path).write_text("[1, 2]", encoding="utf-8")

    exit_code = start_job(tmp_path)

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert board_path(tmp_path).read_text(encoding="utf-8") == "[1, 2]"


def test_save_leaves_no_temporary_files(tmp_path):
    start_staged_job(tmp_path)
    set_stage(tmp_path, 1, "reviewing")

    assert os.listdir(tmp_path / ".harness") == ["board.json"]


def test_default_root_is_current_directory_without_git(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    exit_code = board.main(["job-start", "--id", JOB_ID, "--title", "Demo", "--path", "directo", "--branch", BRANCH])

    assert exit_code == SUCCESS_EXIT_CODE
    assert board_path(tmp_path).exists()


def test_default_root_is_git_toplevel_from_subfolder(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subfolder = tmp_path / "sub"
    subfolder.mkdir()
    monkeypatch.chdir(subfolder)

    board.main(["job-start", "--id", JOB_ID, "--title", "Demo", "--path", "directo", "--branch", BRANCH])

    assert board_path(tmp_path.resolve()).exists()
    assert not (subfolder / ".harness").exists()


def corrupt_job(root, mutate):
    """Apply ``mutate`` to the stored job and return the resulting file bytes."""
    data = load(root)
    mutate(data["jobs"][0])
    board_path(root).write_text(json.dumps(data), encoding="utf-8")
    return board_path(root).read_bytes()


@pytest.mark.parametrize(
    "mutate",
    [
        lambda job: job.pop("stages"),
        lambda job: job.pop("result"),
        lambda job: job.pop("pause"),
        lambda job: job["stages"][0].pop("status"),
        lambda job: job.update(stages="not a list"),
    ],
    ids=["no-stages", "no-result", "no-pause", "stage-without-status", "stages-not-a-list"],
)
def test_job_with_incomplete_structure_fails_and_keeps_board_unchanged(tmp_path, capsys, mutate):
    start_staged_job(tmp_path)
    before = corrupt_job(tmp_path, mutate)

    exit_code = set_stage(tmp_path, 1, "reviewing")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "Traceback" not in capsys.readouterr().err
    assert board_path(tmp_path).read_bytes() == before


def test_job_that_is_not_an_object_fails_and_keeps_board_unchanged(tmp_path):
    start_staged_job(tmp_path)
    data = load(tmp_path)
    data["jobs"].append("oops")
    board_path(tmp_path).write_text(json.dumps(data), encoding="utf-8")
    before = board_path(tmp_path).read_bytes()

    exit_code = set_stage(tmp_path, 1, "reviewing")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert board_path(tmp_path).read_bytes() == before


def test_usage_error_prints_spanish_message_and_changes_nothing(tmp_path, capsys):
    start_staged_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "stage-set")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "Uso incorrecto:" in capsys.readouterr().err
    assert board_path(tmp_path).read_bytes() == before
