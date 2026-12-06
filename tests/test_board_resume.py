"""Unit tests for the ``note-path`` and ``resume`` commands of ``board.py``.

``resume`` is the only place where a person's decision changes whether the job counts
as approved, so every test checks the exact stored state, and every error case
asserts the exit code, a fragment of the Spanish message and that ``board.json``
stays identical byte for byte. The clock is injected through ``board.current_time``.
"""

import json
import os
from datetime import datetime, timezone

import pytest

import board
from board_support import board_path, load, run

INVALID_USAGE_EXIT_CODE = 2
SUCCESS_EXIT_CODE = 0
JOB_ID = "demo"
OTHER_JOB_ID = "other"
FIXED_TIME = datetime(2026, 11, 29, 15, 4, 5, tzinfo=timezone.utc)
LATER_TIME = datetime(2026, 11, 29, 15, 4, 6, tzinfo=timezone.utc)
FIXED_NOTE_NAME = "nota-20261129T150405Z.md"
LATER_NOTE_NAME = "nota-20261129T150406Z.md"
NOTE_TEXT = "Corrija el nombre de la función y vuelva a probar."
PAUSE_REASONS = ["manual_review", "low_confidence", "three_rejections", "decision"]


def get_job(root, job_id=JOB_ID):
    return next(job for job in load(root)["jobs"] if job["id"] == job_id)


def start_job(root, job_id=JOB_ID):
    exit_code = run(
        root, "job-start", "--id", job_id, "--title", "Demo", "--path", "completo",
        "--branch", "feature/demo",
    )
    assert exit_code == 0
    return exit_code


def set_status(root, status, job_id=JOB_ID):
    return run(root, "status-set", "--id", job_id, "--status", status)


def reject_job(root, times, job_id=JOB_ID):
    """Move the job through ``times`` review rounds that end returned, leaving it in review."""
    for _ in range(times):
        set_status(root, "reviewing", job_id)
        set_status(root, "returned", job_id)
    set_status(root, "reviewing", job_id)


def pause(root, reason, job_id=JOB_ID):
    return run(root, "pause", "--id", job_id, "--reason", reason, "--detail", "Detalle")


def notes_dir(root, job_id=JOB_ID):
    return root / ".harness" / "trabajos" / job_id / "notas"


def write_note(root, name="nota.md", job_id=JOB_ID):
    path = notes_dir(root, job_id) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(NOTE_TEXT, encoding="utf-8")
    return path


def resume(root, decision, *extra, job_id=JOB_ID):
    return run(root, "resume", "--id", job_id, "--decision", decision, *extra)


def paused_board(root, reason="low_confidence"):
    start_job(root)
    pause(root, reason)


def assert_rejected(root, capsys, before, fragment, exit_code):
    """Check a failed command: code 2, the expected Spanish message and no changes."""
    error = capsys.readouterr().err
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert fragment in error
    assert board_path(root).read_bytes() == before


@pytest.mark.parametrize("reason", PAUSE_REASONS)
def test_approve_marks_the_job_approved_by_a_human_and_clears_the_pause(tmp_path, reason):
    paused_board(tmp_path, reason)

    exit_code = resume(tmp_path, "approve")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert job["status"] == "approved"
    assert job["approved_by"] == "human"
    assert job["pause"] is None
    assert job["phase"] == "reviewing"


def test_approve_does_not_add_notes(tmp_path):
    paused_board(tmp_path)
    note = write_note(tmp_path)

    exit_code = resume(tmp_path, "approve")

    assert exit_code == SUCCESS_EXIT_CODE
    assert get_job(tmp_path)["notes"] == []
    assert note.read_text(encoding="utf-8") == NOTE_TEXT


def test_approve_keeps_the_rejection_counters(tmp_path):
    start_job(tmp_path)
    reject_job(tmp_path, 3)
    pause(tmp_path, "three_rejections")

    exit_code = resume(tmp_path, "approve")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert job["status"] == "approved"
    assert job["rejections"] == 3
    assert job["rejection_base"] == 0


def test_return_marks_the_job_returned_and_records_the_note_and_the_rejection_base(tmp_path):
    start_job(tmp_path)
    reject_job(tmp_path, 2)
    pause(tmp_path, "low_confidence")
    note = write_note(tmp_path)

    exit_code = resume(tmp_path, "return", "--note-file", str(note))

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert job["status"] == "returned"
    assert job["rejections"] == 2
    assert job["rejection_base"] == 2
    assert job["approved_by"] is None
    assert job["notes"] == ["trabajos/demo/notas/nota.md"]
    assert job["pause"] is None
    assert job["phase"] == "implementing"


@pytest.mark.parametrize("reason", PAUSE_REASONS)
def test_return_works_for_every_pause_reason(tmp_path, reason):
    paused_board(tmp_path, reason)
    note = write_note(tmp_path)

    exit_code = resume(tmp_path, "return", "--note-file", str(note))

    assert exit_code == SUCCESS_EXIT_CODE
    assert get_job(tmp_path)["status"] == "returned"


def test_return_after_three_rejections_restarts_the_count_from_the_current_rejections(tmp_path):
    start_job(tmp_path)
    reject_job(tmp_path, 3)
    pause(tmp_path, "three_rejections")
    note = write_note(tmp_path)

    resume(tmp_path, "return", "--note-file", str(note))

    job = get_job(tmp_path)
    assert (job["rejections"], job["rejection_base"]) == (3, 3)


def test_return_accepts_a_note_path_relative_to_the_harness_folder(tmp_path):
    paused_board(tmp_path)
    write_note(tmp_path)

    exit_code = resume(tmp_path, "return", "--note-file", "trabajos/demo/notas/nota.md")

    assert exit_code == SUCCESS_EXIT_CODE
    assert get_job(tmp_path)["notes"] == ["trabajos/demo/notas/nota.md"]


def test_return_appends_to_the_notes_of_earlier_decisions(tmp_path):
    paused_board(tmp_path)
    first_note = write_note(tmp_path, "first.md")
    resume(tmp_path, "return", "--note-file", str(first_note))
    set_status(tmp_path, "reviewing")
    pause(tmp_path, "decision")
    second_note = write_note(tmp_path, "second.md")

    resume(tmp_path, "return", "--note-file", str(second_note))

    assert get_job(tmp_path)["notes"] == ["trabajos/demo/notas/first.md", "trabajos/demo/notas/second.md"]


def test_a_resumed_job_can_be_paused_again(tmp_path):
    paused_board(tmp_path)
    resume_code = resume(tmp_path, "approve")

    exit_code = pause(tmp_path, "decision")

    assert resume_code == SUCCESS_EXIT_CODE
    assert exit_code == SUCCESS_EXIT_CODE
    job = get_job(tmp_path)
    assert job["pause"]["reason"] == "decision"
    assert job["status"] == "waiting_human"


def test_return_without_a_note_file_fails_and_changes_nothing(tmp_path, capsys):
    paused_board(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "return")

    assert_rejected(tmp_path, capsys, before, "--note-file", exit_code)


def test_return_with_a_missing_note_file_fails_and_changes_nothing(tmp_path, capsys):
    paused_board(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "return", "--note-file", str(notes_dir(tmp_path) / "nope.md"))

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de nota", exit_code)


def test_return_with_a_folder_instead_of_a_note_file_fails(tmp_path, capsys):
    paused_board(tmp_path)
    (notes_dir(tmp_path) / "folder").mkdir(parents=True)
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "return", "--note-file", str(notes_dir(tmp_path) / "folder"))

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de nota", exit_code)


def test_return_rejects_the_notes_folder_itself(tmp_path, capsys):
    paused_board(tmp_path)
    notes_dir(tmp_path).mkdir(parents=True)
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "return", "--note-file", str(notes_dir(tmp_path)))

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de nota", exit_code)


@pytest.mark.parametrize(
    "location",
    [
        "trabajos/demo/veredictos/note.md",
        "trabajos/demo/notas-extra/note.md",
        "trabajos/demo/note.md",
        "trabajos/other/notas/note.md",
        "trabajos/demo/notas/../veredictos/note.md",
        "note.md",
    ],
)
def test_return_rejects_a_note_file_outside_the_notes_folder_of_the_job(tmp_path, capsys, location):
    paused_board(tmp_path)
    target = tmp_path / ".harness" / location
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(NOTE_TEXT, encoding="utf-8")
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "return", "--note-file", location)

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de nota", exit_code)


def test_return_rejects_a_note_file_outside_the_harness_folder(tmp_path, capsys):
    paused_board(tmp_path)
    outside = tmp_path / "note.md"
    outside.write_text(NOTE_TEXT, encoding="utf-8")
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "return", "--note-file", str(outside))

    assert_rejected(tmp_path, capsys, before, "No existe el archivo de nota", exit_code)


def test_approve_rejects_a_note_file_and_changes_nothing(tmp_path, capsys):
    paused_board(tmp_path)
    note = write_note(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "approve", "--note-file", str(note))

    assert_rejected(tmp_path, capsys, before, "solo se usa con --decision return", exit_code)


def test_resume_on_a_job_without_a_pause_fails_and_changes_nothing(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "approve")

    assert_rejected(tmp_path, capsys, before, "no está pausado", exit_code)


def test_resume_cannot_be_applied_twice(tmp_path, capsys):
    paused_board(tmp_path)
    resume(tmp_path, "approve")
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "approve")

    assert_rejected(tmp_path, capsys, before, "no está pausado", exit_code)


def test_resume_on_an_unknown_job_fails_and_changes_nothing(tmp_path, capsys):
    paused_board(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "approve", job_id="missing")

    assert_rejected(tmp_path, capsys, before, "No existe el trabajo 'missing'", exit_code)


def test_resume_with_an_invalid_decision_fails_and_changes_nothing(tmp_path, capsys):
    paused_board(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = resume(tmp_path, "maybe")

    assert_rejected(tmp_path, capsys, before, "La decisión 'maybe' no es válida", exit_code)


def write_v2_paused_board(root):
    """Write a schema version 2 board whose pause lists the stage 3 and whose stages are not all approved."""
    stages = [
        {"number": number, "name": "S%d" % number, "status": status, "rejections": 0,
         "rejection_base": 0, "approved_by": None}
        for number, status in ((1, "approved"), (2, "waiting_human"), (3, "pending"))
    ]
    pause = {"reason": "low_confidence", "stages": [2], "since": "2026-01-01T00:00:00Z", "detail": "x"}
    job = {
        "id": JOB_ID, "title": "Demo", "path": "completo", "branch": "feature/demo", "plan": None,
        "phase": "waiting_human", "base_sha": None, "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z", "result": None, "stages": stages, "review": None,
        "pause": pause, "notes": [],
    }
    data = {"schema_version": 2, "updated_at": "2026-01-01T00:00:00Z", "jobs": [job]}
    board_path(root).parent.mkdir(parents=True, exist_ok=True)
    board_path(root).write_text(json.dumps(data), encoding="utf-8")


def test_resume_over_a_version_two_pause_with_stages_works_like_any_other(tmp_path, capsys):
    write_v2_paused_board(tmp_path)

    exit_code = resume(tmp_path, "approve")

    job = get_job(tmp_path)
    assert exit_code == SUCCESS_EXIT_CODE
    assert (job["status"], job["approved_by"], job["pause"]) == ("approved", "human", None)
    assert "stages" not in printed_pause(capsys)


def test_resume_requires_the_decision_option(tmp_path, capsys):
    paused_board(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "resume", "--id", JOB_ID)

    assert_rejected(tmp_path, capsys, before, "--decision", exit_code)


def test_note_path_prints_a_timestamped_path_inside_the_notes_folder_and_creates_it(tmp_path, monkeypatch, capsys):
    start_job(tmp_path)
    monkeypatch.setattr(board, "current_time", lambda: FIXED_TIME)

    exit_code = run(tmp_path, "note-path", "--id", JOB_ID)

    printed = capsys.readouterr().out.strip()
    assert exit_code == SUCCESS_EXIT_CODE
    assert printed == str(notes_dir(tmp_path) / FIXED_NOTE_NAME)
    assert notes_dir(tmp_path).is_dir()
    assert not (notes_dir(tmp_path) / FIXED_NOTE_NAME).exists()


def test_note_path_changes_with_the_time_and_keeps_existing_notes(tmp_path, monkeypatch, capsys):
    start_job(tmp_path)
    existing = write_note(tmp_path, FIXED_NOTE_NAME)
    clock = iter([LATER_TIME, LATER_TIME])
    monkeypatch.setattr(board, "current_time", lambda: next(clock))

    run(tmp_path, "note-path", "--id", JOB_ID)
    run(tmp_path, "note-path", "--id", JOB_ID)

    printed = capsys.readouterr().out.splitlines()
    assert printed == [str(notes_dir(tmp_path) / LATER_NOTE_NAME)] * 2
    assert existing.read_text(encoding="utf-8") == NOTE_TEXT


def run_note_path_with_clock(root, monkeypatch, capsys, time=FIXED_TIME):
    monkeypatch.setattr(board, "current_time", lambda: time)
    exit_code = run(root, "note-path", "--id", JOB_ID)
    assert exit_code == SUCCESS_EXIT_CODE
    return capsys.readouterr().out.strip()


def test_note_path_returns_a_free_name_when_a_note_already_has_the_name_of_this_second(
    tmp_path, monkeypatch, capsys
):
    start_job(tmp_path)
    existing = write_note(tmp_path, FIXED_NOTE_NAME)

    printed = run_note_path_with_clock(tmp_path, monkeypatch, capsys)

    assert printed == str(notes_dir(tmp_path) / "nota-20261129T150405Z-2.md")
    assert existing.read_text(encoding="utf-8") == NOTE_TEXT


def test_note_path_takes_the_first_free_number_without_skipping_any(tmp_path, monkeypatch, capsys):
    start_job(tmp_path)
    write_note(tmp_path, FIXED_NOTE_NAME)
    write_note(tmp_path, "nota-20261129T150405Z-2.md")

    printed = run_note_path_with_clock(tmp_path, monkeypatch, capsys)

    assert printed == str(notes_dir(tmp_path) / "nota-20261129T150405Z-3.md")


def test_note_path_keeps_counting_while_the_numbered_names_are_taken(tmp_path, monkeypatch, capsys):
    start_job(tmp_path)
    write_note(tmp_path, FIXED_NOTE_NAME)
    write_note(tmp_path, "nota-20261129T150405Z-2.md")
    write_note(tmp_path, "nota-20261129T150405Z-3.md")

    printed = run_note_path_with_clock(tmp_path, monkeypatch, capsys)

    assert printed == str(notes_dir(tmp_path) / "nota-20261129T150405Z-4.md")


def test_note_path_returns_the_plain_name_when_only_numbered_names_of_other_seconds_exist(
    tmp_path, monkeypatch, capsys
):
    start_job(tmp_path)
    write_note(tmp_path, "nota-20261129T150404Z-2.md")
    write_note(tmp_path, LATER_NOTE_NAME)

    printed = run_note_path_with_clock(tmp_path, monkeypatch, capsys)

    assert printed == str(notes_dir(tmp_path) / FIXED_NOTE_NAME)


def test_note_path_skips_a_name_taken_by_a_dangling_symlink(tmp_path, monkeypatch, capsys):
    start_job(tmp_path)
    notes = notes_dir(tmp_path)
    notes.mkdir(parents=True)
    os.symlink(tmp_path / "missing-target", notes / FIXED_NOTE_NAME)

    printed = run_note_path_with_clock(tmp_path, monkeypatch, capsys)

    assert printed == str(notes / "nota-20261129T150405Z-2.md")
    assert not (tmp_path / "missing-target").exists()


def test_note_path_skips_a_name_taken_by_a_symlink_to_a_file(tmp_path, monkeypatch, capsys):
    root = tmp_path.resolve()
    start_job(root)
    target = root / "target.md"
    target.write_text(NOTE_TEXT, encoding="utf-8")
    notes = notes_dir(root)
    notes.mkdir(parents=True)
    os.symlink(target, notes / FIXED_NOTE_NAME)

    printed = run_note_path_with_clock(root, monkeypatch, capsys)

    assert printed == str(notes / "nota-20261129T150405Z-2.md")
    assert target.read_text(encoding="utf-8") == NOTE_TEXT


def test_note_path_for_one_job_does_not_touch_another(tmp_path, monkeypatch, capsys):
    start_job(tmp_path)
    start_job(tmp_path, OTHER_JOB_ID)
    monkeypatch.setattr(board, "current_time", lambda: FIXED_TIME)

    run(tmp_path, "note-path", "--id", OTHER_JOB_ID)

    assert capsys.readouterr().out.strip() == str(notes_dir(tmp_path, OTHER_JOB_ID) / FIXED_NOTE_NAME)
    assert not notes_dir(tmp_path).exists()


def test_note_path_on_an_unknown_job_fails_and_creates_nothing(tmp_path, capsys):
    start_job(tmp_path)
    before = board_path(tmp_path).read_bytes()

    exit_code = run(tmp_path, "note-path", "--id", "missing")

    assert_rejected(tmp_path, capsys, before, "No existe el trabajo 'missing'", exit_code)
    assert not (tmp_path / ".harness" / "trabajos").exists()


def test_note_path_fails_with_a_message_when_the_folder_cannot_be_created(tmp_path, capsys):
    start_job(tmp_path)
    job_folder = tmp_path / ".harness" / "trabajos" / JOB_ID
    job_folder.mkdir(parents=True)
    (job_folder / "notas").write_text("not a folder", encoding="utf-8")

    exit_code = run(tmp_path, "note-path", "--id", JOB_ID)

    error = capsys.readouterr().err
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "No se pudo escribir" in error
    assert str(job_folder / "notas") in error


def test_return_rejects_a_note_file_that_is_a_symlink_to_a_file_outside_the_notes_folder(tmp_path, capsys):
    root = tmp_path.resolve()
    paused_board(root)
    outside = root / "outside.md"
    outside.write_text(NOTE_TEXT, encoding="utf-8")
    link = notes_dir(root) / "link.md"
    link.parent.mkdir(parents=True)
    os.symlink(outside, link)
    before = board_path(root).read_bytes()

    exit_code = resume(root, "return", "--note-file", str(link))

    assert_rejected(root, capsys, before, "No existe el archivo de nota", exit_code)


def test_return_rejects_a_note_file_inside_a_symlinked_folder_that_points_outside(tmp_path, capsys):
    root = tmp_path.resolve()
    paused_board(root)
    outside_folder = root / "outside"
    outside_folder.mkdir()
    (outside_folder / "note.md").write_text(NOTE_TEXT, encoding="utf-8")
    notes_dir(root).mkdir(parents=True)
    os.symlink(outside_folder, notes_dir(root) / "linked")
    before = board_path(root).read_bytes()

    exit_code = resume(root, "return", "--note-file", str(notes_dir(root) / "linked" / "note.md"))

    assert_rejected(root, capsys, before, "No existe el archivo de nota", exit_code)


def test_return_accepts_a_note_file_reached_through_a_symlinked_project_root(tmp_path):
    real_root = tmp_path / "real"
    real_root.mkdir()
    root_link = tmp_path / "link"
    os.symlink(real_root, root_link)
    paused_board(root_link)
    note = write_note(root_link)

    exit_code = resume(root_link, "return", "--note-file", str(note))

    assert exit_code == SUCCESS_EXIT_CODE
    assert get_job(root_link)["notes"] == ["trabajos/demo/notas/nota.md"]


def printed_pause(capsys):
    output = capsys.readouterr().out
    assert output.strip() != ""
    return json.loads(output)


def test_resume_prints_the_pause_it_removed_when_approving(tmp_path, capsys):
    start_job(tmp_path)
    pause(tmp_path, "low_confidence")
    removed = get_job(tmp_path)["pause"]
    capsys.readouterr()

    exit_code = resume(tmp_path, "approve")

    assert exit_code == SUCCESS_EXIT_CODE
    assert printed_pause(capsys) == {
        "since": removed["since"],
        "reason": "low_confidence",
        "detail": "Detalle",
        "decision": "approve",
    }


def test_resume_prints_the_pause_it_removed_when_returning(tmp_path, capsys):
    paused_board(tmp_path, "three_rejections")
    removed = get_job(tmp_path)["pause"]
    note = write_note(tmp_path)
    capsys.readouterr()

    exit_code = resume(tmp_path, "return", "--note-file", str(note))

    assert exit_code == SUCCESS_EXIT_CODE
    assert printed_pause(capsys) == {
        "since": removed["since"],
        "reason": "three_rejections",
        "detail": "Detalle",
        "decision": "return",
    }


def test_resume_prints_nothing_when_it_fails(tmp_path, capsys):
    paused_board(tmp_path)
    capsys.readouterr()

    exit_code = resume(tmp_path, "return")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert capsys.readouterr().out == ""


def test_resume_prints_the_detail_with_its_accents_unescaped(tmp_path, capsys):
    start_job(tmp_path)
    run(tmp_path, "pause", "--id", JOB_ID, "--reason", "decision", "--detail", "Revisión pendiente")
    capsys.readouterr()

    resume(tmp_path, "approve")

    assert "Revisión pendiente" in capsys.readouterr().out
