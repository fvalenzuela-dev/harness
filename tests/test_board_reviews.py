"""Unit tests for the review round, verdict and pause commands of ``board.py``.

Every test runs ``board.main`` against a temporary project folder and reads
the resulting ``.harness/board.json``. Error cases assert a specific Spanish
message so they cannot pass because of a generic usage error.
"""

import json
import os
import re

import pytest

from board_support import board_path, load, run

INVALID_USAGE_EXIT_CODE = 2
SUCCESS_EXIT_CODE = 0
JOB_ID = "demo"
REVIEWER = "reviewer"
TEST_REVIEWER = "test-reviewer"
BASE_SHA = "24257cd"
REVIEWED_SHA = "abc1234"
ISO_UTC_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def get_job(root):
    return next(job for job in load(root)["jobs"] if job["id"] == JOB_ID)


def start_job(root, path="completo"):
    exit_code = run(
        root, "job-start", "--id", JOB_ID, "--title", "Demo", "--path", path,
        "--branch", "feature/demo",
    )
    assert exit_code == SUCCESS_EXIT_CODE
    return exit_code


def start_round(root, iteration=1, reviewers=(REVIEWER, TEST_REVIEWER)):
    reviewer_options = [option for name in reviewers for option in ("--reviewer", name)]
    exit_code = run(
        root, "review-start", "--id", JOB_ID, "--iteration", str(iteration),
        "--base-sha", BASE_SHA, *reviewer_options,
    )
    assert exit_code == SUCCESS_EXIT_CODE
    return exit_code


def verdict_file(root, name="completo-i1-reviewer.md"):
    path = root / ".harness" / "trabajos" / JOB_ID / "veredictos" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("full reviewer answer", encoding="utf-8")
    return path


def record_verdict(root, *extra, reviewer=REVIEWER, result="APROBADA", confidence="0.9"):
    file_path = verdict_file(root, "completo-i1-%s.md" % reviewer)
    return run(
        root, "verdict", "--id", JOB_ID, "--reviewer", reviewer, "--result", result,
        "--confidence", confidence, "--file", str(file_path), "--reviewed-sha", REVIEWED_SHA,
        *extra,
    )


def assert_rejected(root, capsys, before, fragment, exit_code):
    """Check a failed command: code 2, the expected Spanish message and no changes."""
    error = capsys.readouterr().err
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert fragment in error
    assert board_path(root).read_bytes() == before


def test_review_start_records_round_with_reviewers_and_empty_verdicts(tmp_path):
    start_job(tmp_path)

    exit_code = start_round(tmp_path)

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert job["review"] == {
        "iteration": 1, "expected_reviewers": [REVIEWER, TEST_REVIEWER], "verdicts": [],
    }
    assert job["base_sha"] == BASE_SHA
    assert "current_batch" not in job


def test_review_start_replaces_previous_round(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)
    record_verdict(tmp_path)

    start_round(tmp_path, iteration=2, reviewers=(REVIEWER,))

    review = get_job(tmp_path)["review"]
    assert review["iteration"] == 2
    assert review["expected_reviewers"] == [REVIEWER]
    assert review["verdicts"] == []


def test_review_start_for_direct_job_records_a_round_without_stage(tmp_path):
    start_job(tmp_path, path="directo")

    exit_code = start_round(tmp_path, reviewers=(REVIEWER,))

    review = get_job(tmp_path)["review"]
    assert exit_code == SUCCESS_EXIT_CODE
    assert set(review) == {"iteration", "expected_reviewers", "verdicts"}


@pytest.mark.parametrize("path", ["completo", "directo"])
def test_review_start_rejects_the_retired_stage_option(tmp_path, capsys, path):
    start_job(tmp_path, path=path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(
        tmp_path, "review-start", "--id", JOB_ID, "--iteration", "1", "--base-sha", BASE_SHA,
        "--reviewer", REVIEWER, "--stage", "1",
    )

    assert_rejected(tmp_path, capsys, before, "una sola vez", exit_code)


def test_verdict_path_prints_the_complete_file_and_creates_folder(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(
        tmp_path, "verdict-path", "--id", JOB_ID, "--iteration", "1", "--reviewer", REVIEWER,
    )

    folder = tmp_path / ".harness" / "trabajos" / JOB_ID / "veredictos"
    assert exit_code == SUCCESS_EXIT_CODE
    assert capsys.readouterr().out.strip() == str(folder / "completo-i1-reviewer.md")
    assert folder.is_dir()
    assert board_path(tmp_path).read_bytes() == before


def test_verdict_path_of_a_direct_job_uses_the_direct_name(tmp_path, capsys):
    start_job(tmp_path, path="directo")

    run(tmp_path, "verdict-path", "--id", JOB_ID, "--iteration", "3", "--reviewer", TEST_REVIEWER)

    printed = capsys.readouterr().out.strip()
    assert printed.endswith("veredictos/directo-i3-test-reviewer.md")


@pytest.mark.parametrize("path", ["completo", "directo"])
def test_verdict_path_rejects_the_retired_stage_option_and_creates_nothing(tmp_path, capsys, path):
    start_job(tmp_path, path=path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(
        tmp_path, "verdict-path", "--id", JOB_ID, "--iteration", "1", "--reviewer", REVIEWER, "--stage", "2"
    )

    assert_rejected(tmp_path, capsys, before, "una sola vez", exit_code)
    assert not (tmp_path / ".harness" / "trabajos" / JOB_ID / "veredictos").exists()


def test_verdict_path_with_unknown_job_fails(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "verdict-path", "--id", "other", "--iteration", "1", "--reviewer", REVIEWER)

    assert_rejected(tmp_path, capsys, before, "No existe el trabajo", exit_code)


def test_verdict_path_with_reviewer_name_that_escapes_the_folder_fails(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "verdict-path", "--id", JOB_ID, "--iteration", "1", "--reviewer", "../evil")

    assert_rejected(tmp_path, capsys, before, "revisor", exit_code)


def test_verdict_records_entry_with_relative_file_and_reviewed_sha(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)

    exit_code = record_verdict(tmp_path)

    assert exit_code == SUCCESS_EXIT_CODE
    assert get_job(tmp_path)["review"]["verdicts"] == [
        {"reviewer": REVIEWER, "result": "APROBADA", "confidence": 0.9,
         "file": "trabajos/demo/veredictos/completo-i1-reviewer.md", "reviewed_sha": REVIEWED_SHA},
    ]


def test_verdict_accepts_manual_review_result_as_is(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)

    exit_code = record_verdict(tmp_path, result="REVISIÓN MANUAL")

    assert exit_code == SUCCESS_EXIT_CODE
    assert get_job(tmp_path)["review"]["verdicts"][0]["result"] == "REVISIÓN MANUAL"


def test_verdict_rejects_the_retired_stage_option(tmp_path, capsys):
    start_job(tmp_path)
    start_round(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = record_verdict(tmp_path, "--stage", "1")

    assert_rejected(tmp_path, capsys, before, "una sola vez", exit_code)


@pytest.mark.parametrize(
    "result,confidence,fragment",
    [
        ("APPROVED", "0.9", "resultado"),
        ("aprobada", "0.9", "resultado"),
        ("APROBADA", "1.5", "confianza"),
        ("APROBADA", "-0.1", "confianza"),
        ("APROBADA", "alta", "confianza"),
        ("APROBADA", "nan", "confianza"),
    ],
)
def test_verdict_with_invalid_result_or_confidence_fails_and_keeps_board(
    tmp_path, capsys, result, confidence, fragment
):
    start_job(tmp_path)
    start_round(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = record_verdict(tmp_path, result=result, confidence=confidence)

    assert_rejected(tmp_path, capsys, before, fragment, exit_code)


def test_verdict_accepts_confidence_limits(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)

    low = record_verdict(tmp_path, confidence="0")
    high = record_verdict(tmp_path, confidence="1")

    assert (low, high) == (SUCCESS_EXIT_CODE, SUCCESS_EXIT_CODE)


def test_verdict_from_reviewer_not_expected_fails(tmp_path, capsys):
    start_job(tmp_path)
    start_round(tmp_path, reviewers=(REVIEWER,))
    before = board_path(tmp_path).read_bytes()

    exit_code = record_verdict(tmp_path, reviewer=TEST_REVIEWER)

    assert_rejected(tmp_path, capsys, before, "no está entre los revisores", exit_code)


def test_verdict_without_review_start_fails(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = record_verdict(tmp_path)

    assert_rejected(tmp_path, capsys, before, "ronda de revisión", exit_code)


def test_repeated_verdict_for_same_reviewer_replaces_previous(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)
    record_verdict(tmp_path, result="RECHAZADA", confidence="0.8")

    record_verdict(tmp_path, result="APROBADA", confidence="0.95")

    verdicts = get_job(tmp_path)["review"]["verdicts"]
    assert len(verdicts) == 1
    assert (verdicts[0]["result"], verdicts[0]["confidence"]) == ("APROBADA", 0.95)


def test_verdicts_for_other_reviewer_are_kept(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)

    record_verdict(tmp_path)
    record_verdict(tmp_path, reviewer=TEST_REVIEWER)

    assert len(get_job(tmp_path)["review"]["verdicts"]) == 2


def test_verdict_with_missing_file_fails(tmp_path, capsys):
    start_job(tmp_path)
    start_round(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(
        tmp_path, "verdict", "--id", JOB_ID, "--reviewer", REVIEWER, "--result", "APROBADA",
        "--confidence", "0.9", "--file", "trabajos/demo/veredictos/missing.md",
        "--reviewed-sha", REVIEWED_SHA,
    )

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de veredicto", exit_code)


def test_verdict_with_file_outside_harness_folder_fails(tmp_path, capsys):
    start_job(tmp_path)
    start_round(tmp_path)
    outside = tmp_path / "outside.md"
    outside.write_text("x", encoding="utf-8")
    before = board_path(tmp_path).read_bytes()

    exit_code = run(
        tmp_path, "verdict", "--id", JOB_ID, "--reviewer", REVIEWER, "--result", "APROBADA",
        "--confidence", "0.9", "--file", str(outside), "--reviewed-sha", REVIEWED_SHA,
    )

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de veredicto", exit_code)


def test_verdict_with_a_symlink_to_a_file_outside_the_verdicts_folder_fails(tmp_path, capsys):
    root = tmp_path.resolve()
    start_job(root)
    start_round(root)
    outside = root / "outside.md"
    outside.write_text("x", encoding="utf-8")
    link = root / ".harness" / "trabajos" / JOB_ID / "veredictos" / "link.md"
    link.parent.mkdir(parents=True)
    os.symlink(outside, link)
    before = board_path(root).read_bytes()

    exit_code = run(
        root, "verdict", "--id", JOB_ID, "--reviewer", REVIEWER, "--result", "APROBADA",
        "--confidence", "0.9", "--file", str(link), "--reviewed-sha", REVIEWED_SHA,
    )

    assert_rejected(root, capsys, before, "No existe el archivo de veredicto", exit_code)


OTHER_JOB_ID = "other"


def verdict_with_file(root, file_option):
    return run(
        root, "verdict", "--id", JOB_ID, "--reviewer", REVIEWER, "--result", "APROBADA",
        "--confidence", "0.9", "--file", file_option, "--reviewed-sha", REVIEWED_SHA,
    )


def harness_file(root, relative):
    path = root / ".harness" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("content", encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "relative",
    ["board.json", "trabajos/demo/notas/nota.md", "trabajos/other/veredictos/completo-i1-reviewer.md", "index.html"],
)
def test_verdict_rejects_a_file_inside_harness_but_outside_the_verdicts_folder_of_the_job(
    tmp_path, capsys, relative
):
    start_job(tmp_path)
    start_round(tmp_path)
    harness_file(tmp_path, relative)
    before = board_path(tmp_path).read_bytes()

    exit_code = verdict_with_file(tmp_path, relative)

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de veredicto", exit_code)


def test_verdict_rejects_an_absolute_path_to_the_board_file(tmp_path, capsys):
    start_job(tmp_path)
    start_round(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = verdict_with_file(tmp_path, str(board_path(tmp_path)))

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de veredicto", exit_code)


def test_verdict_rejects_a_link_in_the_verdicts_folder_that_points_inside_harness_but_outside_it(
    tmp_path, capsys
):
    root = tmp_path.resolve()
    start_job(root)
    start_round(root)
    link = root / ".harness" / "trabajos" / JOB_ID / "veredictos" / "link.md"
    link.parent.mkdir(parents=True)
    os.symlink(board_path(root), link)
    before = board_path(root).read_bytes()

    exit_code = verdict_with_file(root, str(link))

    assert_rejected(root, capsys, before, "No existe el archivo de veredicto", exit_code)


def test_verdict_names_the_verdicts_folder_of_the_job_in_the_error(tmp_path, capsys):
    start_job(tmp_path)
    start_round(tmp_path)

    verdict_with_file(tmp_path, "board.json")

    folder = tmp_path / ".harness" / "trabajos" / JOB_ID / "veredictos"
    assert str(folder) in capsys.readouterr().err


def test_verdict_stores_the_path_relative_to_harness_for_a_file_in_a_subfolder_of_the_verdicts_folder(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)
    nested = harness_file(tmp_path, "trabajos/demo/veredictos/round1/answer.md")

    exit_code = verdict_with_file(tmp_path, str(nested))

    stored = get_job(tmp_path)["review"]["verdicts"][0]["file"]
    assert exit_code == SUCCESS_EXIT_CODE
    assert stored == "trabajos/demo/veredictos/round1/answer.md"


def test_verdict_accepts_a_path_relative_to_the_harness_folder_and_stores_it_unchanged(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)
    harness_file(tmp_path, "trabajos/demo/veredictos/answer.md")

    exit_code = verdict_with_file(tmp_path, "trabajos/demo/veredictos/answer.md")

    assert exit_code == SUCCESS_EXIT_CODE
    assert get_job(tmp_path)["review"]["verdicts"][0]["file"] == "trabajos/demo/veredictos/answer.md"


def test_pause_records_reason_and_waiting_human_status_and_phase(tmp_path):
    start_job(tmp_path)

    exit_code = run(
        tmp_path, "pause", "--id", JOB_ID, "--reason", "low_confidence", "--detail", "Confianza baja",
    )

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert set(job["pause"]) == {"reason", "since", "detail"}
    assert job["pause"]["reason"] == "low_confidence"
    assert job["pause"]["detail"] == "Confianza baja"
    assert ISO_UTC_PATTERN.match(job["pause"]["since"])
    assert job["status"] == "waiting_human"
    assert job["phase"] == "waiting_human"


def test_pause_with_invalid_reason_fails_and_keeps_board(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "pause", "--id", JOB_ID, "--reason", "boredom", "--detail", "x")

    assert_rejected(tmp_path, capsys, before, "motivo", exit_code)


def test_pause_rejects_the_retired_stage_option_and_keeps_board(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(
        tmp_path, "pause", "--id", JOB_ID, "--reason", "decision", "--detail", "x", "--stage", "1",
    )

    assert_rejected(tmp_path, capsys, before, "una sola vez", exit_code)


def start_direct_job(root):
    return run(
        root, "job-start", "--id", JOB_ID, "--title", "Demo", "--path", "directo", "--branch", "feature/demo",
    )


def start_direct_round(root, reviewers=(REVIEWER,)):
    reviewer_options = [option for name in reviewers for option in ("--reviewer", name)]
    return run(
        root, "review-start", "--id", JOB_ID, "--iteration", "1", "--base-sha", BASE_SHA, *reviewer_options,
    )


def test_direct_job_without_a_round_stays_in_planning(tmp_path):
    start_direct_job(tmp_path)

    assert get_job(tmp_path)["phase"] == "planning"


def test_direct_job_with_an_open_round_is_reviewing(tmp_path):
    start_direct_job(tmp_path)

    exit_code = start_direct_round(tmp_path)

    assert exit_code == SUCCESS_EXIT_CODE
    assert get_job(tmp_path)["phase"] == "reviewing"


def test_direct_job_stays_reviewing_while_an_expected_reviewer_has_no_verdict(tmp_path):
    start_direct_job(tmp_path)
    start_direct_round(tmp_path, reviewers=(REVIEWER, TEST_REVIEWER))

    record_verdict(tmp_path)

    job = get_job(tmp_path)
    assert len(job["review"]["verdicts"]) == 1
    assert job["phase"] == "reviewing"


def test_direct_job_leaves_reviewing_when_every_expected_reviewer_has_a_verdict(tmp_path):
    start_direct_job(tmp_path)
    start_direct_round(tmp_path, reviewers=(REVIEWER, TEST_REVIEWER))

    record_verdict(tmp_path)
    record_verdict(tmp_path, reviewer=TEST_REVIEWER)

    assert get_job(tmp_path)["phase"] == "implementing"


def test_direct_job_is_reviewing_again_when_a_new_round_starts(tmp_path):
    start_direct_job(tmp_path)
    start_direct_round(tmp_path)
    record_verdict(tmp_path, result="RECHAZADA")

    start_direct_round(tmp_path)

    assert get_job(tmp_path)["phase"] == "reviewing"


def test_direct_job_with_an_open_round_and_a_pause_is_waiting_human(tmp_path):
    start_direct_job(tmp_path)
    start_direct_round(tmp_path)

    run(tmp_path, "pause", "--id", JOB_ID, "--reason", "decision", "--detail", "Elegir diseño")

    assert get_job(tmp_path)["phase"] == "waiting_human"


@pytest.mark.parametrize(
    "result, expected_phase", [("approved", "done"), ("stopped", "stopped"), ("escalated", "stopped")]
)
def test_direct_job_with_an_open_round_and_a_close_result_takes_the_closed_phase(tmp_path, result, expected_phase):
    start_direct_job(tmp_path)
    start_direct_round(tmp_path)

    run(tmp_path, "close", "--id", JOB_ID, "--result", result)

    assert get_job(tmp_path)["phase"] == expected_phase


def test_complete_job_with_a_round_but_no_status_change_is_reviewing_like_a_direct_one(tmp_path):
    start_job(tmp_path)

    start_round(tmp_path)

    assert get_job(tmp_path)["phase"] == "reviewing"


LEGACY_STAGES = [
    {"number": 1, "name": "First", "batch": 1, "status": "approved", "rejections": 0,
     "rejection_base": 0, "approved_by": None},
    {"number": 2, "name": "Second", "batch": 1, "status": "reviewing", "rejections": 1,
     "rejection_base": 0, "approved_by": None},
]


def write_legacy_board(root, review, pause=None):
    """Write a version 1 ``board.json`` with batch keys and the given review round."""
    job = {
        "id": JOB_ID, "title": "Demo", "path": "completo", "branch": "feature/demo", "plan": None,
        "phase": "reviewing", "base_sha": BASE_SHA, "current_batch": 1,
        "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z", "result": None,
        "stages": [dict(stage) for stage in LEGACY_STAGES], "review": review, "pause": pause, "notes": [],
    }
    board = {"schema_version": 1, "updated_at": "2026-01-01T00:00:00Z", "jobs": [job]}
    path = board_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(board), encoding="utf-8")


def touch_board(root):
    """Run a subcommand that writes ``board.json`` without changing the round."""
    return run(root, "status-set", "--id", JOB_ID, "--status", "implementing")


def test_version_one_round_of_one_stage_is_normalized_to_version_three_on_write(tmp_path):
    review = {"batch": 1, "iteration": 2, "stages": [2], "scopes": {REVIEWER: [2]},
              "expected_reviewers": [REVIEWER], "verdicts": []}
    write_legacy_board(tmp_path, review)

    exit_code = touch_board(tmp_path)

    board = load(tmp_path)
    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert board["schema_version"] == 3
    assert job["review"] == {"iteration": 2, "expected_reviewers": [REVIEWER], "verdicts": []}
    assert "current_batch" not in job
    assert "stages" not in job
    assert (job["id"], job["base_sha"], job["branch"], job["created_at"]) == (
        JOB_ID, BASE_SHA, "feature/demo", "2026-01-01T00:00:00Z")


def test_version_one_job_takes_the_state_of_its_first_unapproved_stage(tmp_path):
    write_legacy_board(tmp_path, None)

    run(tmp_path, "close", "--id", JOB_ID, "--result", "stopped")

    job = get_job(tmp_path)
    assert (job["status"], job["rejections"], job["rejection_base"]) == ("reviewing", 1, 0)


def test_version_one_round_of_several_stages_is_discarded(tmp_path, capsys):
    review = {"batch": 1, "iteration": 1, "stages": [1, 2],
              "expected_reviewers": [REVIEWER], "verdicts": []}
    write_legacy_board(tmp_path, review)

    touch_board(tmp_path)
    exit_code = record_verdict(tmp_path)

    assert get_job(tmp_path)["review"] is None
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "ronda de revisión" in capsys.readouterr().err


def test_version_one_direct_round_is_normalized_without_stage(tmp_path):
    review = {"batch": None, "iteration": 1, "stages": None,
              "expected_reviewers": [REVIEWER], "verdicts": []}
    write_legacy_board(tmp_path, review)

    touch_board(tmp_path)

    review = get_job(tmp_path)["review"]
    assert set(review) == {"iteration", "expected_reviewers", "verdicts"}


def test_version_one_pause_loses_its_stage_list(tmp_path):
    pause = {"reason": "low_confidence", "stages": [2], "since": "2026-01-01T00:00:00Z", "detail": "x"}
    write_legacy_board(tmp_path, None, pause=pause)

    touch_board(tmp_path)

    assert get_job(tmp_path)["pause"] == {
        "reason": "low_confidence", "since": "2026-01-01T00:00:00Z", "detail": "x"}


def test_version_three_board_is_written_with_schema_version_three(tmp_path):
    start_job(tmp_path)

    assert load(tmp_path)["schema_version"] == 3


def test_verdict_on_a_complete_round_needs_no_stage(tmp_path):
    start_job(tmp_path)
    start_round(tmp_path)

    exit_code = record_verdict(tmp_path)

    assert exit_code == SUCCESS_EXIT_CODE


def test_version_one_round_with_an_invalid_stage_list_is_an_unreadable_board(tmp_path, capsys):
    review = {"batch": 1, "iteration": 1, "stages": "1",
              "expected_reviewers": [REVIEWER], "verdicts": []}
    write_legacy_board(tmp_path, review)
    before = board_path(tmp_path).read_bytes()

    exit_code = touch_board(tmp_path)

    assert_rejected(tmp_path, capsys, before, "No se pudo leer", exit_code)


def test_version_one_round_of_one_stage_keeps_its_verdicts_without_the_stage(tmp_path):
    answer = {"reviewer": REVIEWER, "stage": 2, "result": "APROBADA", "confidence": 0.9,
              "file": "trabajos/demo/veredictos/t1-i1-reviewer.md", "reviewed_sha": REVIEWED_SHA}
    review = {"batch": 1, "iteration": 1, "stages": [2],
              "expected_reviewers": [REVIEWER], "verdicts": [answer]}
    write_legacy_board(tmp_path, review)

    touch_board(tmp_path)

    assert get_job(tmp_path)["review"]["verdicts"] == [
        {key: value for key, value in answer.items() if key != "stage"}]
