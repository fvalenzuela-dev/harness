"""Tests for ``combine_round`` and the read-only ``combine`` command of ``board.py``.

``combine_round`` is pure, so most tests feed it plain job dictionaries with one
open round. Each test names the row of the "Contrato de veredicto"
table of ``AGENTS.md`` it covers. The command tests run ``board.main`` against a
temporary project folder.
"""

import json

import board
from board_support import board_path, run

SUCCESS_EXIT_CODE = 0
INVALID_USAGE_EXIT_CODE = 2
JOB_ID = "demo"
REVIEWER = "reviewer"
TEST_REVIEWER = "test-reviewer"
APPROVED = "APROBADA"
REJECTED = "RECHAZADA"
MANUAL = "REVISIÓN MANUAL"
NO_REVIEW_FRAGMENT = "no tiene una ronda de revisión"
UNKNOWN_JOB_FRAGMENT = "No existe el trabajo"
OMITTED_FRAGMENT = "omitió"
OUTPUT_KEYS = {"id", "path", "iteration", "action", "reasons", "rejections_so_far", "pause"}
PAUSE_KEYS = {"reason", "detail"}


def make_job(verdicts=(), reviewers=(REVIEWER,), rejections=0, base=0, iteration=1, path="completo"):
    """Build a job with an open review round and its own rejection counters."""
    review = {
        "iteration": iteration,
        "expected_reviewers": list(reviewers),
        "verdicts": list(verdicts),
    }
    return {
        "id": JOB_ID, "path": path, "status": "reviewing", "rejections": rejections,
        "rejection_base": base, "result": None, "pause": None, "review": review,
    }


def verdict(result=APPROVED, confidence=0.9, reviewer=REVIEWER):
    return {"reviewer": reviewer, "result": result, "confidence": confidence,
            "file": "x.md", "reviewed_sha": "abc1234"}


def combine(job):
    """Run ``combine_round`` and check the output has exactly the keys of the job contract."""
    assert board.is_valid_job(job)
    outcome = board.combine_round(job)
    assert set(outcome) == OUTPUT_KEYS
    return outcome


def test_all_approved_with_high_confidence_approves():
    """Row: every verdict APROBADA with confidence >= 0.7 approves the job."""
    job = make_job(reviewers=(REVIEWER, TEST_REVIEWER), verdicts=[
        verdict(confidence=0.9), verdict(confidence=0.8, reviewer=TEST_REVIEWER),
    ])

    outcome = combine(job)

    assert outcome["action"] == "approve"
    assert outcome["pause"] is None
    assert outcome["reasons"] == []


def test_output_has_exactly_the_job_keys_and_the_round_identity():
    """The output has no stage, batch, return, approved or stages keys."""
    job = make_job(verdicts=[verdict()], iteration=3)

    outcome = combine(job)

    assert (outcome["id"], outcome["path"], outcome["iteration"]) == (JOB_ID, "completo", 3)
    assert outcome["rejections_so_far"] == 0


def test_confidence_exactly_at_threshold_approves():
    """Row: confidence >= 0.7 approves; 0.7 exactly is not low."""
    job = make_job(verdicts=[verdict(confidence=0.7)])

    outcome = combine(job)

    assert outcome["action"] == "approve"


def test_confidence_just_below_threshold_pauses_for_low_confidence():
    """Row: a reviewer with confidence < 0.7 pauses the job."""
    job = make_job(verdicts=[verdict(confidence=0.69)])

    outcome = combine(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "low_confidence"
    assert set(outcome["pause"]) == PAUSE_KEYS
    assert any("0.69" in reason and REVIEWER in reason for reason in outcome["reasons"])


def test_manual_review_pauses_even_with_high_confidence():
    """Row: REVISIÓN MANUAL pauses the job."""
    job = make_job(verdicts=[verdict(result=MANUAL, confidence=0.95)])

    outcome = combine(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "manual_review"
    assert set(outcome["pause"]) == PAUSE_KEYS


def test_manual_review_outranks_low_confidence_and_detail_names_both():
    """Precedence manual_review > low_confidence; the detail lists every reason."""
    job = make_job(
        reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(result=MANUAL, confidence=0.9), verdict(confidence=0.5, reviewer=TEST_REVIEWER)],
    )

    outcome = combine(job)

    assert outcome["pause"]["reason"] == "manual_review"
    assert outcome["pause"]["detail"] == "ronda de revisión: manual_review, low_confidence"


def test_omitted_reviewer_pauses_for_low_confidence_and_is_named():
    """Row: a reviewer that did not answer counts as low confidence."""
    job = make_job(reviewers=(REVIEWER, TEST_REVIEWER), verdicts=[verdict()])

    outcome = combine(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "low_confidence"
    assert outcome["pause"]["detail"] == "ronda de revisión: low_confidence"
    assert any(OMITTED_FRAGMENT in reason and TEST_REVIEWER in reason for reason in outcome["reasons"])


def test_round_without_expected_reviewers_pauses():
    """A job nobody has to review can never be approved automatically."""
    job = make_job(reviewers=())

    outcome = combine(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "low_confidence"
    assert outcome["reasons"] == ["Ningún revisor debía opinar sobre el trabajo."]


def test_rejection_returns_and_keeps_the_doubts_of_the_other_reviewer_as_context():
    """Row: any RECHAZADA returns the job and never pauses for another reviewer's doubt."""
    job = make_job(
        reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(result=REJECTED), verdict(confidence=0.5, reviewer=TEST_REVIEWER)],
    )

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None
    assert any(TEST_REVIEWER in reason and "0.5" in reason for reason in outcome["reasons"])
    assert any(REVIEWER in reason and "rechazó" in reason for reason in outcome["reasons"])


def test_rejection_wins_over_manual_review_of_another_reviewer():
    """Row: RECHAZADA and REVISIÓN MANUAL in the same round, first rejection: it returns."""
    job = make_job(
        reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(result=REJECTED), verdict(result=MANUAL, reviewer=TEST_REVIEWER)],
    )

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None


def test_rejection_with_an_omission_returns_and_names_the_omission():
    job = make_job(reviewers=(REVIEWER, TEST_REVIEWER), verdicts=[verdict(result=REJECTED)])

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert any(OMITTED_FRAGMENT in reason for reason in outcome["reasons"])


def test_omission_of_the_first_reviewer_does_not_hide_a_later_rejection():
    job = make_job(reviewers=(TEST_REVIEWER, REVIEWER), verdicts=[verdict(result=REJECTED)])

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None


def test_rejection_with_its_own_low_confidence_still_returns():
    """Row: a round with any RECHAZADA returns even when its own confidence is below 0.7."""
    job = make_job(verdicts=[verdict(result=REJECTED, confidence=0.5)])

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None


def test_first_rejection_returns_with_zero_rejections_so_far():
    job = make_job(verdicts=[verdict(result=REJECTED)], rejections=0)

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert outcome["rejections_so_far"] == 0


def test_second_rejection_returns_with_one_rejection_so_far():
    job = make_job(verdicts=[verdict(result=REJECTED)], rejections=1)

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert outcome["rejections_so_far"] == 1


def test_third_rejection_pauses_with_three_rejections():
    """Row: the third rejection since ``rejection_base`` stops the job and asks a person."""
    job = make_job(verdicts=[verdict(result=REJECTED)], rejections=2)

    outcome = combine(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "three_rejections"
    assert set(outcome["pause"]) == PAUSE_KEYS
    assert outcome["pause"]["detail"] == "ronda de revisión: three_rejections"
    assert outcome["rejections_so_far"] == 2
    assert any("número 3" in reason for reason in outcome["reasons"])


def test_rejections_count_from_the_rejection_base():
    """Row: 4 rejections with base 3 is only the second since the decision of a person."""
    job = make_job(verdicts=[verdict(result=REJECTED)], rejections=4, base=3)

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert outcome["rejections_so_far"] == 1


def test_third_rejection_since_the_rejection_base_pauses():
    job = make_job(verdicts=[verdict(result=REJECTED)], rejections=5, base=3)

    outcome = combine(job)

    assert outcome["pause"]["reason"] == "three_rejections"
    assert outcome["rejections_so_far"] == 2


def test_more_rejections_than_the_limit_still_pause():
    job = make_job(verdicts=[verdict(result=REJECTED)], rejections=7)

    outcome = combine(job)

    assert outcome["pause"]["reason"] == "three_rejections"


def test_third_rejection_pauses_even_when_another_reviewer_doubts():
    """The reason is three_rejections and the doubt travels in ``reasons``."""
    job = make_job(
        reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(result=REJECTED), verdict(confidence=0.5, reviewer=TEST_REVIEWER)],
        rejections=2,
    )

    outcome = combine(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "three_rejections"
    assert any(TEST_REVIEWER in reason for reason in outcome["reasons"])


def test_past_rejections_do_not_block_an_approval():
    job = make_job(verdicts=[verdict()], rejections=2)

    outcome = combine(job)

    assert outcome["action"] == "approve"
    assert outcome["rejections_so_far"] == 2


def test_reviewer_after_an_omission_is_still_evaluated():
    """Characterization: an omitted reviewer does not hide the next reviewer's manual review."""
    job = make_job(reviewers=(TEST_REVIEWER, REVIEWER), verdicts=[verdict(result=MANUAL)])

    outcome = combine(job)

    assert outcome["pause"]["reason"] == "manual_review"
    assert len(outcome["reasons"]) == 2


def test_direct_path_approved_has_the_same_output_shape():
    """Both paths share the contract: no stage in the output and a ``pause`` without stage numbers."""
    job = make_job(path="directo", verdicts=[verdict()])

    outcome = combine(job)

    assert outcome == {
        "id": JOB_ID, "path": "directo", "iteration": 1, "action": "approve",
        "reasons": [], "rejections_so_far": 0, "pause": None,
    }


def test_direct_path_second_rejection_returns_and_counts_it():
    job = make_job(path="directo", verdicts=[verdict(result=REJECTED)], rejections=1)

    outcome = combine(job)

    assert outcome["action"] == "return"
    assert outcome["rejections_so_far"] == 1
    assert outcome["pause"] is None


def test_direct_path_third_rejection_pauses_with_three_rejections():
    """The cap of 3 rejections is counted by ``combine`` on both paths."""
    job = make_job(path="directo", verdicts=[verdict(result=REJECTED)], rejections=2)

    outcome = combine(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "three_rejections"
    assert outcome["rejections_so_far"] == 2


def test_direct_path_low_confidence_pauses_with_the_shared_detail():
    job = make_job(path="directo", verdicts=[verdict(confidence=0.5)])

    outcome = combine(job)

    assert outcome["action"] == "pause"
    assert set(outcome["pause"]) == PAUSE_KEYS
    assert outcome["pause"]["detail"] == "ronda de revisión: low_confidence"


def test_combine_does_not_mutate_the_job():
    job = make_job(verdicts=[verdict(result=REJECTED)])
    snapshot = json.dumps(job, sort_keys=True)

    combine(job)

    assert json.dumps(job, sort_keys=True) == snapshot


def start_round_in(root, path="completo"):
    started = run(root, "job-start", "--id", JOB_ID, "--title", "Demo", "--path", path,
                  "--branch", "feature/demo")
    assert started == SUCCESS_EXIT_CODE
    opened = run(root, "review-start", "--id", JOB_ID, "--iteration", "1", "--base-sha", "24257cd",
                 "--reviewer", REVIEWER)
    assert opened == SUCCESS_EXIT_CODE


def record(root, result="APROBADA", confidence="0.9"):
    verdict_file = root / ".harness" / "trabajos" / JOB_ID / "veredictos" / "v.md"
    verdict_file.parent.mkdir(parents=True, exist_ok=True)
    verdict_file.write_text("answer", encoding="utf-8")
    recorded = run(root, "verdict", "--id", JOB_ID, "--reviewer", REVIEWER, "--result", result,
                   "--confidence", confidence, "--file", str(verdict_file), "--reviewed-sha", "abc1234")
    assert recorded == SUCCESS_EXIT_CODE


def run_combine(root, *extra):
    """Run ``combine`` and return its exit code; an unknown command counts as a usage failure."""
    try:
        return run(root, "combine", *extra)
    except SystemExit as error:
        return error.code


def test_combine_command_prints_one_json_line_and_leaves_board_untouched(tmp_path, capsys):
    start_round_in(tmp_path)
    record(tmp_path, result="RECHAZADA")
    before = board_path(tmp_path).read_bytes()
    capsys.readouterr()

    exit_code = run_combine(tmp_path, "--id", JOB_ID)

    output = capsys.readouterr().out
    assert exit_code == SUCCESS_EXIT_CODE
    assert len(output.strip().splitlines()) == 1
    outcome = json.loads(output)
    assert outcome["action"] == "return"
    assert set(outcome) == OUTPUT_KEYS
    assert board_path(tmp_path).read_bytes() == before


def reject_twice(root):
    for _ in range(2):
        assert run(root, "status-set", "--id", JOB_ID, "--status", "reviewing") == SUCCESS_EXIT_CODE
        assert run(root, "status-set", "--id", JOB_ID, "--status", "returned") == SUCCESS_EXIT_CODE


def test_combine_command_pauses_a_direct_job_on_its_third_rejection(tmp_path, capsys):
    start_round_in(tmp_path, path="directo")
    reject_twice(tmp_path)
    record(tmp_path, result="RECHAZADA")
    capsys.readouterr()

    exit_code = run_combine(tmp_path, "--id", JOB_ID)

    outcome = json.loads(capsys.readouterr().out)
    assert exit_code == SUCCESS_EXIT_CODE
    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "three_rejections"
    assert outcome["rejections_so_far"] == 2


def test_combine_command_approves_a_complete_job_with_a_good_verdict(tmp_path, capsys):
    start_round_in(tmp_path)
    record(tmp_path)
    capsys.readouterr()

    exit_code = run_combine(tmp_path, "--id", JOB_ID)

    outcome = json.loads(capsys.readouterr().out)
    assert exit_code == SUCCESS_EXIT_CODE
    assert set(outcome) == OUTPUT_KEYS
    assert outcome["action"] == "approve"


def test_combine_command_adds_no_trace_events_and_creates_no_database(tmp_path, capsys):
    start_round_in(tmp_path)
    record(tmp_path)
    traces = tmp_path / ".harness" / "traces.db"
    existed = traces.exists()
    size = traces.stat().st_size if existed else None
    capsys.readouterr()

    exit_code = run_combine(tmp_path, "--id", JOB_ID)

    assert exit_code == SUCCESS_EXIT_CODE
    assert traces.exists() == existed
    assert (traces.stat().st_size if existed else None) == size


def test_combine_without_round_fails_with_message(tmp_path, capsys):
    run(tmp_path, "job-start", "--id", JOB_ID, "--title", "Demo", "--path", "completo", "--branch", "feature/demo")
    before = board_path(tmp_path).read_bytes()
    capsys.readouterr()

    exit_code = run_combine(tmp_path, "--id", JOB_ID)

    captured = capsys.readouterr()
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert NO_REVIEW_FRAGMENT in captured.err
    assert captured.out == ""
    assert board_path(tmp_path).read_bytes() == before


def test_combine_unknown_job_fails_with_message(tmp_path, capsys):
    run(tmp_path, "job-start", "--id", JOB_ID, "--title", "Demo", "--path", "completo", "--branch", "feature/demo")
    capsys.readouterr()

    exit_code = run_combine(tmp_path, "--id", "other")

    captured = capsys.readouterr()
    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert UNKNOWN_JOB_FRAGMENT in captured.err



def test_reasons_are_the_exact_spanish_sentences_of_each_finding():
    """Characterization: the orchestrator copies these sentences into the plan log."""
    job = make_job(
        reviewers=(REVIEWER, TEST_REVIEWER, "other"),
        verdicts=[verdict(result=REJECTED), verdict(result=MANUAL, reviewer=TEST_REVIEWER)],
    )

    outcome = combine(job)

    assert outcome["reasons"] == [
        "reviewer rechazó el trabajo.",
        "test-reviewer pidió revisión manual.",
        "other omitió la revisión.",
    ]


def test_low_confidence_and_third_rejection_sentences_are_exact():
    job = make_job(verdicts=[verdict(result=REJECTED, confidence=0.5)], rejections=2)

    outcome = combine(job)

    assert outcome["reasons"] == [
        "reviewer dio confianza 0.5, menor que 0.7.",
        "reviewer rechazó el trabajo.",
        "Sería el rechazo número 3 desde la última decisión de una persona.",
    ]
