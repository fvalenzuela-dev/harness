"""Unit tests for the job and status commands of ``board.py`` and the board normalization.

Every test runs ``board.main`` against a temporary project folder and reads
the resulting ``.harness/board.json``.
"""

import json
import os
import shutil
import sqlite3
import subprocess

import pytest

import board
import traces_store
from board_support import board_path, load, run

INVALID_USAGE_EXIT_CODE = 2
SUCCESS_EXIT_CODE = 0
JOB_ID = "demo"
REVIEWER = "reviewer"
BRANCH = "feature/demo"
GIT_AVAILABLE = shutil.which("git") is not None


def get_job(root, job_id=JOB_ID):
    return next(job for job in load(root)["jobs"] if job["id"] == job_id)


def start_job(root, *extra, path="completo"):
    return run(
        root, "job-start", "--id", JOB_ID, "--title", "Demo", "--path", path,
        "--branch", BRANCH, *extra,
    )


def start_planned_job(root, path="completo"):
    exit_code = start_job(root, "--plan", ".harness/planes/demo-20261129.md", path=path)
    assert exit_code == SUCCESS_EXIT_CODE
    return exit_code


def set_status(root, status, job_id=JOB_ID):
    return run(root, "status-set", "--id", job_id, "--status", status)


def test_job_start_creates_board_with_job_in_planning(tmp_path):
    exit_code = start_job(tmp_path, path="directo")

    data = load(tmp_path)
    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert data["schema_version"] == 3
    assert job["phase"] == "planning"
    assert job["path"] == "directo"
    assert job["branch"] == BRANCH
    assert job["result"] is None
    assert job["pause"] is None
    assert job["notes"] == []


def test_job_start_creates_a_pending_job_with_its_own_counters_and_no_stages(tmp_path):
    start_planned_job(tmp_path)

    job = get_job(tmp_path)
    assert "stages" not in job
    assert job["status"] == "pending"
    assert (job["rejections"], job["rejection_base"], job["approved_by"]) == (0, 0, None)
    assert job["plan"] == ".harness/planes/demo-20261129.md"
    assert job["phase"] == "planning"
    assert "current_batch" not in job


def test_job_start_on_existing_job_updates_path_and_plan_keeping_created_at_and_status(tmp_path):
    start_job(tmp_path, path="directo")
    created_at = get_job(tmp_path)["created_at"]
    run(tmp_path, "job-start", "--id", "other", "--title", "Other", "--path", "directo", "--branch", BRANCH)
    set_status(tmp_path, "implementing")

    start_planned_job(tmp_path)

    data = load(tmp_path)
    job = get_job(tmp_path)
    assert len(data["jobs"]) == 2
    assert job["path"] == "completo"
    assert job["plan"] == ".harness/planes/demo-20261129.md"
    assert job["status"] == "implementing"
    assert job["created_at"] == created_at


def make_rejected_direct_job(root, rejections):
    start_job(root, path="directo")
    for _ in range(rejections):
        set_status(root, "reviewing")
        set_status(root, "returned")


def test_job_start_that_changes_the_path_restarts_the_rejection_count_from_the_plan(tmp_path):
    make_rejected_direct_job(tmp_path, 2)

    start_planned_job(tmp_path)

    job = get_job(tmp_path)
    assert job["status"] == "returned"
    assert (job["rejections"], job["rejection_base"]) == (2, 2)


def test_job_start_with_the_same_path_keeps_the_rejection_base(tmp_path):
    make_rejected_direct_job(tmp_path, 2)

    start_job(tmp_path, "--plan", "p", path="directo")

    job = get_job(tmp_path)
    assert (job["rejections"], job["rejection_base"]) == (2, 0)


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


@pytest.mark.parametrize("spec", ["1|First", "1|Name|1", "1", "x|Name"])
def test_job_start_rejects_the_retired_stage_option_and_keeps_board_unchanged(tmp_path, capsys, spec):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()
    capsys.readouterr()

    exit_code = start_job(tmp_path, "--stage", spec)

    error = capsys.readouterr().err
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "--stage" in error
    assert "una sola vez" in error
    assert board_path(tmp_path).read_bytes() == before


def test_job_start_with_the_retired_stage_option_creates_nothing(tmp_path):
    exit_code = start_job(tmp_path, "--stage", "1|First")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert not board_path(tmp_path).exists()


def test_job_start_with_the_retired_stage_option_leaves_no_trace_event(tmp_path):
    (tmp_path / ".harness").mkdir()
    traces_store.open_store(str(tmp_path)).close()

    start_job(tmp_path, "--stage", "1|First")

    assert read_event_kinds(tmp_path) == []


def read_event_kinds(root):
    conn = sqlite3.connect(str(root / ".harness" / "traces.db"))
    try:
        return [row[0] for row in conn.execute("SELECT kind FROM events")]
    finally:
        conn.close()


def test_stage_set_is_retired_and_points_to_status_set(tmp_path, capsys):
    start_planned_job(tmp_path)
    before = board_path(tmp_path).read_bytes()
    capsys.readouterr()

    exit_code = run(tmp_path, "stage-set", "--id", JOB_ID, "--stage", "1", "--status", "implementing")

    error = capsys.readouterr().err
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "status-set" in error
    assert board_path(tmp_path).read_bytes() == before


def test_stage_set_without_options_is_also_retired(tmp_path, capsys):
    start_planned_job(tmp_path)

    exit_code = run(tmp_path, "stage-set")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "status-set" in capsys.readouterr().err


def test_stage_set_with_a_valueless_stage_option_gives_the_retired_message(tmp_path, capsys):
    start_planned_job(tmp_path)
    capsys.readouterr()

    exit_code = run(tmp_path, "stage-set", "--id", JOB_ID, "--stage")

    error = capsys.readouterr().err
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "status-set" in error
    assert "expected one argument" not in error


def test_status_set_reviewing_sets_phase_reviewing(tmp_path):
    start_planned_job(tmp_path)

    exit_code = set_status(tmp_path, "reviewing")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert job["status"] == "reviewing"
    assert job["phase"] == "reviewing"


def test_status_set_implementing_sets_phase_implementing(tmp_path):
    start_planned_job(tmp_path)

    set_status(tmp_path, "implementing")

    assert get_job(tmp_path)["phase"] == "implementing"


def test_phase_stays_reviewing_when_approved_until_close(tmp_path):
    start_planned_job(tmp_path)
    set_status(tmp_path, "reviewing")

    set_status(tmp_path, "approved")

    assert get_job(tmp_path)["phase"] == "reviewing"


def test_status_set_from_reviewing_to_returned_increments_rejections(tmp_path):
    start_planned_job(tmp_path)
    set_status(tmp_path, "reviewing")

    set_status(tmp_path, "returned")

    job = get_job(tmp_path)
    assert job["rejections"] == 1
    assert job["status"] == "returned"
    assert job["phase"] == "implementing"


def test_status_set_from_implementing_to_returned_keeps_rejections(tmp_path):
    start_planned_job(tmp_path)
    set_status(tmp_path, "implementing")

    set_status(tmp_path, "returned")

    assert get_job(tmp_path)["rejections"] == 0


def test_status_set_with_unknown_job_fails_and_keeps_board_unchanged(tmp_path, capsys):
    start_planned_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = set_status(tmp_path, "reviewing", job_id="missing")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "No existe el trabajo" in capsys.readouterr().err
    assert board_path(tmp_path).read_bytes() == before


def test_status_set_with_invalid_status_fails_and_keeps_board_unchanged(tmp_path, capsys):
    start_planned_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = set_status(tmp_path, "done")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "El estado 'done' no es válido" in capsys.readouterr().err
    assert board_path(tmp_path).read_bytes() == before


@pytest.mark.parametrize(
    "status, round_open, expected_phase",
    [
        ("pending", False, "planning"),
        ("pending", True, "reviewing"),
        ("implementing", False, "implementing"),
        ("returned", False, "implementing"),
        ("returned", True, "implementing"),
        ("reviewing", False, "reviewing"),
        ("approved", False, "reviewing"),
        ("waiting_human", False, "implementing"),
    ],
)
def test_phase_follows_the_job_status_and_falls_back_to_the_round_while_pending(
    tmp_path, status, round_open, expected_phase
):
    start_job(tmp_path, path="directo")
    if round_open:
        run(tmp_path, "review-start", "--id", JOB_ID, "--iteration", "1", "--base-sha", "abc1234",
            "--reviewer", REVIEWER)
    if status != "pending":
        assert set_status(tmp_path, status) == SUCCESS_EXIT_CODE

    assert get_job(tmp_path)["phase"] == expected_phase


def test_close_approved_sets_phase_done(tmp_path):
    start_planned_job(tmp_path)

    exit_code = run(tmp_path, "close", "--id", JOB_ID, "--result", "approved")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert job["phase"] == "done"
    assert job["result"] == "approved"


def test_close_stopped_and_escalated_set_phase_stopped(tmp_path):
    start_planned_job(tmp_path)

    run(tmp_path, "close", "--id", JOB_ID, "--result", "stopped")
    stopped_phase = get_job(tmp_path)["phase"]
    run(tmp_path, "close", "--id", JOB_ID, "--result", "escalated")
    escalated_phase = get_job(tmp_path)["phase"]

    assert stopped_phase == "stopped"
    assert escalated_phase == "stopped"


def test_close_with_unknown_job_fails_and_keeps_board_unchanged(tmp_path):
    start_planned_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "close", "--id", "missing", "--result", "approved")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert board_path(tmp_path).read_bytes() == before


def test_close_with_invalid_result_fails(tmp_path):
    start_planned_job(tmp_path)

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
    start_planned_job(tmp_path)
    set_status(tmp_path, "reviewing")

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


def write_v2_board(root, stages, review=None, pause=None, path="completo", result=None):
    """Write a schema version 2 ``board.json`` whose only job has the given stages."""
    job = {
        "id": JOB_ID, "title": "Demo", "path": path, "branch": BRANCH, "plan": None,
        "phase": "implementing", "base_sha": None, "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z", "result": result, "stages": stages,
        "review": review, "pause": pause, "notes": [],
    }
    data = {"schema_version": 2, "updated_at": "2026-01-01T00:00:00Z", "jobs": [job]}
    board_path(root).parent.mkdir(parents=True, exist_ok=True)
    board_path(root).write_text(json.dumps(data), encoding="utf-8")


def v2_stage(number, status, rejections=0, rejection_base=0, approved_by=None):
    return {"number": number, "name": "Stage %d" % number, "status": status, "rejections": rejections,
            "rejection_base": rejection_base, "approved_by": approved_by}


def test_version_two_job_takes_the_state_of_its_first_unapproved_stage(tmp_path):
    write_v2_board(tmp_path, [v2_stage(1, "approved", 1), v2_stage(2, "returned", 2, 1), v2_stage(3, "pending")])

    exit_code = set_status(tmp_path, "returned")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert (job["status"], job["rejections"], job["rejection_base"], job["approved_by"]) == ("returned", 2, 1, None)
    assert "stages" not in job


def test_version_two_job_reads_the_state_of_the_first_unapproved_stage_before_any_change(tmp_path):
    write_v2_board(tmp_path, [v2_stage(1, "approved", 1), v2_stage(2, "returned", 2, 1), v2_stage(3, "pending")])

    exit_code = run(tmp_path, "note-path", "--id", JOB_ID)
    run(tmp_path, "close", "--id", JOB_ID, "--result", "stopped")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert (job["status"], job["rejections"], job["rejection_base"]) == ("returned", 2, 1)


def test_version_two_job_with_every_stage_approved_is_approved_by_the_last_one(tmp_path):
    write_v2_board(tmp_path, [v2_stage(1, "approved", approved_by=None), v2_stage(2, "approved", 3, 3, "human")])

    run(tmp_path, "close", "--id", JOB_ID, "--result", "approved")

    job = get_job(tmp_path)
    assert (job["status"], job["approved_by"]) == ("approved", "human")
    assert (job["rejections"], job["rejection_base"]) == (3, 3)


def test_version_two_direct_job_without_stages_becomes_pending_with_zero_counters(tmp_path):
    write_v2_board(tmp_path, [], path="directo")

    run(tmp_path, "close", "--id", JOB_ID, "--result", "stopped")

    job = get_job(tmp_path)
    assert (job["status"], job["rejections"], job["rejection_base"], job["approved_by"]) == ("pending", 0, 0, None)
    assert "stages" not in job


def test_version_two_stage_without_rejection_base_counts_from_zero(tmp_path):
    stage = v2_stage(1, "returned", 2)
    del stage["rejection_base"]
    del stage["approved_by"]
    write_v2_board(tmp_path, [stage])

    run(tmp_path, "close", "--id", JOB_ID, "--result", "stopped")

    job = get_job(tmp_path)
    assert (job["rejection_base"], job["approved_by"]) == (0, None)


def test_version_two_round_pause_and_verdicts_lose_their_stage_keys(tmp_path):
    answer = {"reviewer": REVIEWER, "stage": 2, "result": "APROBADA", "confidence": 0.9,
              "file": "trabajos/demo/veredictos/e2-i1-reviewer.md", "reviewed_sha": "abc1234"}
    review = {"stage": 2, "iteration": 1, "expected_reviewers": [REVIEWER], "verdicts": [answer]}
    pause = {"reason": "low_confidence", "stages": [2], "since": "2026-01-01T00:00:00Z", "detail": "x"}
    write_v2_board(tmp_path, [v2_stage(2, "waiting_human")], review=review, pause=pause)

    run(tmp_path, "close", "--id", JOB_ID, "--result", "stopped")

    job = get_job(tmp_path)
    assert job["review"] == {"iteration": 1, "expected_reviewers": [REVIEWER], "verdicts": [
        {key: value for key, value in answer.items() if key != "stage"}]}
    assert job["pause"] == {"reason": "low_confidence", "since": "2026-01-01T00:00:00Z", "detail": "x"}
    assert job["status"] == "waiting_human"


def test_every_subcommand_that_saves_writes_schema_version_three_over_a_version_two_board(tmp_path):
    write_v2_board(tmp_path, [v2_stage(1, "pending")])

    set_status(tmp_path, "implementing")

    assert load(tmp_path)["schema_version"] == 3


def test_version_two_board_with_an_invalid_stage_is_unreadable_and_is_not_overwritten(tmp_path, capsys):
    stage = v2_stage(1, "pending")
    del stage["status"]
    write_v2_board(tmp_path, [stage])
    before = board_path(tmp_path).read_bytes()

    exit_code = set_status(tmp_path, "reviewing")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "No se pudo leer" in capsys.readouterr().err
    assert board_path(tmp_path).read_bytes() == before


@pytest.mark.parametrize(
    "mutate",
    [
        lambda job: job.pop("status"),
        lambda job: job.pop("rejections"),
        lambda job: job.pop("rejection_base"),
        lambda job: job.pop("result"),
        lambda job: job.pop("pause"),
        lambda job: job.update(stages="not a list"),
        lambda job: job.update(stages=["not a stage"]),
    ],
    ids=["no-status", "no-rejections", "no-rejection-base", "no-result", "no-pause", "stages-not-a-list",
         "stage-not-an-object"],
)
def test_job_with_incomplete_structure_fails_and_keeps_board_unchanged(tmp_path, capsys, mutate):
    start_planned_job(tmp_path)
    before = corrupt_job(tmp_path, mutate)

    exit_code = set_status(tmp_path, "reviewing")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "Traceback" not in capsys.readouterr().err
    assert board_path(tmp_path).read_bytes() == before


@pytest.mark.parametrize(
    "review", [{"iteration": 1, "expected_reviewers": []}, "oops"], ids=["no-verdicts", "not-an-object"],
)
def test_version_two_job_with_a_round_without_verdicts_is_unreadable_and_is_not_overwritten(tmp_path, capsys, review):
    write_v2_board(tmp_path, [v2_stage(1, "reviewing")], review=review)
    before = board_path(tmp_path).read_bytes()

    exit_code = set_status(tmp_path, "returned")

    error = capsys.readouterr().err
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "No se pudo leer" in error
    assert "Traceback" not in error
    assert board_path(tmp_path).read_bytes() == before


RETIRED_STAGE_COMMAND_ARGUMENTS = {
    "job-start": ["--id", JOB_ID, "--title", "Demo", "--path", "completo", "--branch", BRANCH],
    "review-start": ["--id", JOB_ID, "--iteration", "1", "--base-sha", "abcd", "--reviewer", "reviewer"],
    "verdict-path": ["--id", JOB_ID, "--iteration", "1", "--reviewer", "reviewer"],
    "verdict": [
        "--id", JOB_ID, "--reviewer", "reviewer", "--result", "APROBADA", "--confidence", "0.9",
        "--file", "x.md", "--reviewed-sha", "abcd",
    ],
    "pause": ["--id", JOB_ID, "--reason", "decision", "--detail", "d"],
}


@pytest.mark.parametrize("command", list(RETIRED_STAGE_COMMAND_ARGUMENTS))
def test_retired_stage_option_without_a_value_gets_the_retired_message(tmp_path, capsys, command):
    start_planned_job(tmp_path)
    before = board_path(tmp_path).read_bytes()
    capsys.readouterr()

    exit_code = run(tmp_path, command, *RETIRED_STAGE_COMMAND_ARGUMENTS[command], "--stage")

    error = capsys.readouterr().err
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "una sola vez" in error
    assert board_path(tmp_path).read_bytes() == before


def test_job_that_is_not_an_object_fails_and_keeps_board_unchanged(tmp_path):
    start_planned_job(tmp_path)
    data = load(tmp_path)
    data["jobs"].append("oops")
    board_path(tmp_path).write_text(json.dumps(data), encoding="utf-8")
    before = board_path(tmp_path).read_bytes()

    exit_code = set_status(tmp_path, "reviewing")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert board_path(tmp_path).read_bytes() == before


def test_usage_error_prints_spanish_message_and_changes_nothing(tmp_path, capsys):
    start_planned_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "status-set")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "Uso incorrecto:" in capsys.readouterr().err
    assert board_path(tmp_path).read_bytes() == before


@pytest.mark.parametrize("job_id", ["..", ".", "../x", "a/b", "a\\b", "/abs", "x/..", "", " ", "dos palabras", "nulo\x00", "salto\nde línea"])
def test_job_start_rejects_an_id_that_could_leave_the_jobs_folder(tmp_path, capsys, job_id):
    exit_code = run(tmp_path, "job-start", "--id", job_id, "--title", "Demo", "--path", "directo", "--branch", BRANCH)

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "--id" in capsys.readouterr().err
    assert not board_path(tmp_path).exists()
    assert not (tmp_path / ".harness" / "trabajos").exists()


@pytest.mark.parametrize("job_id", ["LLT-101", "orquestador-conciso", "v1.2", "a..b", "ñandú_1", "x-", ".hidden"])
def test_job_start_accepts_ticket_and_kebab_case_ids(tmp_path, job_id):
    exit_code = run(tmp_path, "job-start", "--id", job_id, "--title", "Demo", "--path", "directo", "--branch", BRANCH)

    assert exit_code == SUCCESS_EXIT_CODE
    assert load(tmp_path)["jobs"][0]["id"] == job_id


INVALID_ID_COMMANDS = [
    ("status-set", "--status", "approved"),
    ("close", "--result", "stopped"),
    ("review-start", "--iteration", "1", "--base-sha", "abc1234", "--reviewer", "reviewer"),
    ("verdict-path", "--iteration", "1", "--reviewer", "reviewer"),
    (
        "verdict", "--reviewer", "reviewer", "--result", "APROBADA", "--confidence", "0.9",
        "--file", "x.md", "--reviewed-sha", "abc1234",
    ),
    ("pause", "--reason", "decision", "--detail", "Detalle"),
    ("note-path",),
    ("resume", "--decision", "approve"),
]


@pytest.mark.parametrize("command", INVALID_ID_COMMANDS, ids=[command[0] for command in INVALID_ID_COMMANDS])
@pytest.mark.parametrize("job_id", ["../x", "a/b", "..", "dos palabras"])
def test_every_command_with_an_id_rejects_one_that_could_leave_the_jobs_folder(tmp_path, capsys, command, job_id):
    run(tmp_path, "job-start", "--id", "demo", "--title", "Demo", "--path", "directo", "--branch", BRANCH)
    before = board_path(tmp_path).read_bytes()
    capsys.readouterr()

    exit_code = run(tmp_path, command[0], "--id", job_id, *command[1:])

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "El valor de --id no es válido" in capsys.readouterr().err
    assert board_path(tmp_path).read_bytes() == before
    assert not (tmp_path / ".harness" / "trabajos").exists()


RETIRED_OPTION_COMMANDS = [
    ("job-start", "--title", "Demo", "--path", "completo", "--branch", BRANCH),
    ("review-start", "--iteration", "1", "--base-sha", "abc1234", "--reviewer", "reviewer"),
    ("verdict-path", "--iteration", "1", "--reviewer", "reviewer"),
    (
        "verdict", "--reviewer", "reviewer", "--result", "APROBADA", "--confidence", "0.9",
        "--file", "x.md", "--reviewed-sha", "abc1234",
    ),
    ("pause", "--reason", "decision", "--detail", "Detalle"),
]


@pytest.mark.parametrize(
    "command", RETIRED_OPTION_COMMANDS, ids=[command[0] for command in RETIRED_OPTION_COMMANDS]
)
def test_the_retired_stage_option_message_names_the_command_and_what_to_do(tmp_path, capsys, command):
    start_job(tmp_path)
    capsys.readouterr()

    exit_code = run(tmp_path, command[0], "--id", JOB_ID, *command[1:], "--stage", "1")

    error = capsys.readouterr().err.strip()
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert error == (
        "La opción --stage ya no se usa en %s: el trabajo se revisa de una sola vez, sin etapas. "
        "Quite --stage y vuelva a ejecutar el comando." % command[0]
    )


def test_the_stage_set_message_points_to_status_set_with_its_options(tmp_path, capsys):
    capsys.readouterr()

    exit_code = run(tmp_path, "stage-set", "--id", JOB_ID)

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert capsys.readouterr().err.strip() == (
        "El subcomando stage-set ya no existe: el estado es del trabajo, no de una etapa. "
        "Use status-set --id ID --status ESTADO."
    )


@pytest.mark.parametrize(
    "given, missing", [(("--status", "approved"), "--id"), (("--id", JOB_ID), "--status")],
    ids=["no-id", "no-status"],
)
def test_status_set_requires_both_the_id_and_the_status(tmp_path, capsys, given, missing):
    start_planned_job(tmp_path)
    before = board_path(tmp_path).read_bytes()
    capsys.readouterr()

    exit_code = run(tmp_path, "status-set", *given)

    error = capsys.readouterr().err.strip()
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert error == "Uso incorrecto: the following arguments are required: %s" % missing
    assert board_path(tmp_path).read_bytes() == before
