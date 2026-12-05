"""Tests for ``combine_round`` and the read-only ``combine`` command of ``board.py``.

``combine_round`` is pure, so most tests feed it plain job dictionaries. Each
test names the row of the "Contrato de veredicto" table of ``AGENTS.md`` it covers.
The command tests run ``board.main`` against a temporary project folder.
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


def make_job(stages=(1, 2), verdicts=(), reviewers=(REVIEWER,), scopes=None, rejections=None, bases=None, batch=1):
    """Build a job dictionary with an open round; ``stages=None`` means the direct path."""
    rejections = rejections or {}
    bases = bases or {}
    review = {
        "batch": batch if stages is not None else None,
        "iteration": 1,
        "stages": list(stages) if stages is not None else None,
        "expected_reviewers": list(reviewers),
        "verdicts": list(verdicts),
    }
    if scopes is not None:
        review["scopes"] = scopes
    job_stages = [
        {"number": number, "status": "reviewing", "rejections": rejections.get(number, 0),
         "rejection_base": bases.get(number, 0)}
        for number in (stages or ())
    ]
    return {"id": JOB_ID, "path": "completo", "stages": job_stages, "review": review}


def verdict(stage, result=APPROVED, confidence=0.9, reviewer=REVIEWER):
    return {"reviewer": reviewer, "stage": stage, "result": result, "confidence": confidence,
            "file": "x.md", "reviewed_sha": "abc1234"}


def stage_entry(outcome, number):
    return next(entry for entry in outcome["stages"] if entry["stage"] == number)


def test_all_approved_with_high_confidence_approves_the_batch():
    """Row: stage with every verdict APROBADA and confidence >= 0.7; row: all stages approved."""
    job = make_job(verdicts=[verdict(1), verdict(2)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "approve_batch"
    assert outcome["approved"] == [1, 2]
    assert outcome["return"] == []
    assert outcome["pause"] is None
    assert [entry["decision"] for entry in outcome["stages"]] == ["approve", "approve"]


def test_output_carries_job_identity_and_round_numbers():
    job = make_job(verdicts=[verdict(1), verdict(2)], batch=3)

    outcome = board.combine_round(job)

    assert (outcome["id"], outcome["path"], outcome["batch"], outcome["iteration"]) == (JOB_ID, "completo", 3, 1)


def test_confidence_exactly_at_threshold_approves():
    """Row: confidence >= 0.7 approves; 0.7 exactly is not low."""
    job = make_job(stages=(1,), verdicts=[verdict(1, confidence=0.7)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "approve_batch"


def test_confidence_just_below_threshold_pauses_for_low_confidence():
    """Row: reviewer with confidence < 0.7 pauses the batch."""
    job = make_job(stages=(1,), verdicts=[verdict(1, confidence=0.69)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "low_confidence"
    assert outcome["pause"]["stages"] == [1]
    assert stage_entry(outcome, 1)["decision"] == "pause"
    assert outcome["approved"] == []


def test_manual_review_pauses_even_with_high_confidence():
    """Row: REVISIÓN MANUAL pauses the batch."""
    job = make_job(stages=(1,), verdicts=[verdict(1, result=MANUAL, confidence=0.95)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "manual_review"


def test_rejection_with_low_confidence_of_another_reviewer_returns_without_pause():
    """Row: a stage with any RECHAZADA returns and never enters the pause (person's decision)."""
    job = make_job(
        stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(1, result=REJECTED), verdict(1, confidence=0.5, reviewer=TEST_REVIEWER)],
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None
    assert outcome["return"] == [1]
    assert stage_entry(outcome, 1)["decision"] == "return"


def test_rejection_with_manual_review_of_another_reviewer_returns_without_pause():
    """Row: same as above when the other reviewer asked for REVISIÓN MANUAL."""
    job = make_job(
        stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(1, result=REJECTED), verdict(1, result=MANUAL, reviewer=TEST_REVIEWER)],
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None


def test_returned_stage_keeps_the_other_reviewer_doubts_as_reasons():
    """The doubts of the other reviewer travel in the ``reasons`` of the returned stage."""
    job = make_job(
        stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(1, result=REJECTED), verdict(1, confidence=0.5, reviewer=TEST_REVIEWER)],
    )

    outcome = board.combine_round(job)

    reasons = stage_entry(outcome, 1)["reasons"]
    assert any(TEST_REVIEWER in reason and "0.5" in reason for reason in reasons)


def test_rejected_stage_with_omission_returns_and_names_the_omission():
    job = make_job(
        stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER), verdicts=[verdict(1, result=REJECTED)],
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert any(OMITTED_FRAGMENT in reason for reason in stage_entry(outcome, 1)["reasons"])


def test_mixed_stage_does_not_hide_another_stage_that_waits_for_a_decision():
    """Row: pause only for the stage without RECHAZADA; the mixed one stays in ``return``."""
    job = make_job(
        reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[
            verdict(1, result=REJECTED), verdict(1, confidence=0.5, reviewer=TEST_REVIEWER),
            verdict(2, confidence=0.5), verdict(2, reviewer=TEST_REVIEWER),
        ],
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["stages"] == [2]
    assert outcome["return"] == [1]


def test_third_rejection_still_pauses_when_another_reviewer_doubts():
    """Row: 3 rejections stop the batch; the reason is three_rejections, not the doubt."""
    job = make_job(
        stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(1, result=REJECTED), verdict(1, confidence=0.5, reviewer=TEST_REVIEWER)],
        rejections={1: 2},
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "three_rejections"
    assert outcome["return"] == []


def test_pause_detail_lists_every_reason_of_a_stage():
    job = make_job(
        stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(1, result=MANUAL), verdict(1, confidence=0.1, reviewer=TEST_REVIEWER)],
    )

    outcome = board.combine_round(job)

    assert outcome["pause"]["detail"] == "etapa 1: manual_review, low_confidence"


def test_direct_path_never_counts_rejections():
    """Characterization: without stages there is no rejection counter, so a rejection only returns."""
    job = make_job(stages=None, verdicts=[verdict(None, result=REJECTED)])
    job["stages"] = [{"number": 1, "status": "reviewing", "rejections": 5, "rejection_base": 0}]

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None
    assert outcome["stages"][0]["rejections_so_far"] == 0


def test_reviewer_without_verdict_in_its_scope_counts_as_omission():
    """Row: a reviewer that omitted the stage counts as low confidence."""
    job = make_job(stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER), verdicts=[verdict(1)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "low_confidence"
    reasons = stage_entry(outcome, 1)["reasons"]
    assert any(OMITTED_FRAGMENT in reason and TEST_REVIEWER in reason for reason in reasons)


def test_reviewer_without_scope_is_expected_on_every_stage():
    """Without ``scopes`` every reviewer must answer every stage of the round."""
    job = make_job(reviewers=(REVIEWER, TEST_REVIEWER), verdicts=[
        verdict(1), verdict(2), verdict(1, reviewer=TEST_REVIEWER),
    ])

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["stages"] == [2]
    assert stage_entry(outcome, 1)["decision"] == "approve"


def test_stage_outside_a_reviewer_scope_is_not_an_omission():
    """Row: only reviewers with a verdict on the stage count; out-of-scope is not omission."""
    job = make_job(
        reviewers=(REVIEWER, TEST_REVIEWER), scopes={TEST_REVIEWER: [2]},
        verdicts=[verdict(1), verdict(2), verdict(2, reviewer=TEST_REVIEWER)],
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "approve_batch"
    assert outcome["approved"] == [1, 2]


def test_scope_does_not_excuse_a_reviewer_without_scope_entry():
    job = make_job(
        reviewers=(REVIEWER, TEST_REVIEWER), scopes={TEST_REVIEWER: [2]},
        verdicts=[verdict(2), verdict(2, reviewer=TEST_REVIEWER)],
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["stages"] == [1]


def test_rejected_stage_returns_and_other_stage_is_approved():
    """Row: a stage with a RECHAZADA verdict goes back to the implementer."""
    job = make_job(verdicts=[verdict(1, result=REJECTED), verdict(2)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert outcome["return"] == [1]
    assert outcome["approved"] == [2]
    assert outcome["pause"] is None
    assert stage_entry(outcome, 1)["decision"] == "return"


def test_pause_keeps_rejected_stages_in_return_and_out_of_pause():
    """Row: pause wins over return, but rejected stages still follow their cycle."""
    job = make_job(verdicts=[verdict(1, result=REJECTED), verdict(2, confidence=0.5)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["stages"] == [2]
    assert outcome["return"] == [1]
    assert outcome["approved"] == []


def test_one_rejection_among_approvals_in_the_same_stage_returns():
    """Row: any RECHAZADA in the stage returns it even if another reviewer approved."""
    job = make_job(
        stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(1, result=REJECTED), verdict(1, reviewer=TEST_REVIEWER)],
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert outcome["return"] == [1]


def test_third_rejection_pauses_with_three_rejections():
    """Row: 3 rejections in the same stage stop the batch and ask a person."""
    job = make_job(stages=(1,), verdicts=[verdict(1, result=REJECTED)], rejections={1: 2})

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "three_rejections"
    assert outcome["pause"]["stages"] == [1]
    assert outcome["return"] == []
    assert stage_entry(outcome, 1)["rejections_so_far"] == 2


def test_second_rejection_after_rejection_base_still_returns():
    """Row: rejections are counted from ``rejection_base``."""
    job = make_job(stages=(1,), verdicts=[verdict(1, result=REJECTED)], rejections={1: 4}, bases={1: 3})

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert stage_entry(outcome, 1)["rejections_so_far"] == 1


def test_past_rejections_do_not_block_an_approval():
    job = make_job(stages=(1,), verdicts=[verdict(1)], rejections={1: 2})

    outcome = board.combine_round(job)

    assert outcome["action"] == "approve_batch"
    assert outcome["approved"] == [1]


def test_pause_reason_follows_precedence_and_stages_are_the_union():
    """Several pause reasons: manual_review > low_confidence > three_rejections."""
    job = make_job(
        stages=(1, 2, 3),
        verdicts=[verdict(1, result=REJECTED), verdict(2, confidence=0.4), verdict(3, result=MANUAL)],
        rejections={1: 2},
    )

    outcome = board.combine_round(job)

    assert outcome["pause"]["reason"] == "manual_review"
    assert outcome["pause"]["stages"] == [1, 2, 3]
    assert "low_confidence" in outcome["pause"]["detail"]
    assert "three_rejections" in outcome["pause"]["detail"]


def test_low_confidence_outranks_three_rejections():
    job = make_job(
        verdicts=[verdict(1, result=REJECTED), verdict(2, confidence=0.4)], rejections={1: 2},
    )

    outcome = board.combine_round(job)

    assert outcome["pause"]["reason"] == "low_confidence"
    assert outcome["pause"]["stages"] == [1, 2]


def test_manual_review_outranks_low_confidence_inside_one_stage():
    job = make_job(
        stages=(1,), reviewers=(REVIEWER, TEST_REVIEWER),
        verdicts=[verdict(1, result=MANUAL), verdict(1, confidence=0.1, reviewer=TEST_REVIEWER)],
    )

    outcome = board.combine_round(job)

    assert outcome["pause"]["reason"] == "manual_review"


def test_direct_path_approved_uses_null_stage():
    """Direct path (no stages) is evaluated as one stage with ``stage: null``."""
    job = make_job(stages=None, verdicts=[verdict(None)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "approve_batch"
    assert outcome["stages"] == [
        {"stage": None, "decision": "approve", "reasons": [], "rejections_so_far": 0},
    ]
    assert outcome["batch"] is None


def test_direct_path_rejected_returns():
    job = make_job(stages=None, verdicts=[verdict(None, result=REJECTED)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert stage_entry(outcome, None)["decision"] == "return"


def test_direct_path_low_confidence_pauses_without_stage_numbers():
    job = make_job(stages=None, verdicts=[verdict(None, confidence=0.3)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["reason"] == "low_confidence"
    assert outcome["pause"]["stages"] == []


def test_stage_without_any_expected_reviewer_pauses():
    """A stage nobody has to review can never be approved automatically."""
    job = make_job(reviewers=(TEST_REVIEWER,), scopes={TEST_REVIEWER: [2]}, verdicts=[verdict(2, reviewer=TEST_REVIEWER)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "pause"
    assert outcome["pause"]["stages"] == [1]


def test_combine_does_not_mutate_the_job():
    job = make_job(verdicts=[verdict(1, result=REJECTED), verdict(2)])
    snapshot = json.dumps(job, sort_keys=True)

    board.combine_round(job)

    assert json.dumps(job, sort_keys=True) == snapshot


def start_round_in(root, stages=("1", "2"), round_stage="1"):
    stage_options = [option for number in stages for option in ("--stage", "%s|S%s" % (number, number))]
    started = run(root, "job-start", "--id", JOB_ID, "--title", "Demo", "--path", "completo",
                  "--branch", "feature/demo", *stage_options)
    assert started == SUCCESS_EXIT_CODE
    run(root, "review-start", "--id", JOB_ID, "--iteration", "1", "--base-sha", "24257cd",
        "--reviewer", REVIEWER, "--stage", round_stage)


def record(root, stage, result="APROBADA", confidence="0.9"):
    verdict_file = root / ".harness" / "trabajos" / JOB_ID / "veredictos" / ("v%s.md" % stage)
    verdict_file.parent.mkdir(parents=True, exist_ok=True)
    verdict_file.write_text("answer", encoding="utf-8")
    run(root, "verdict", "--id", JOB_ID, "--reviewer", REVIEWER, "--result", result,
        "--confidence", confidence, "--file", str(verdict_file), "--reviewed-sha", "abc1234",
        "--stage", str(stage))


def run_combine(root, *extra):
    """Run ``combine`` and return its exit code; an unknown command counts as a usage failure."""
    try:
        return run(root, "combine", *extra)
    except SystemExit as error:
        return error.code


def test_combine_command_prints_one_json_line_and_leaves_board_untouched(tmp_path, capsys):
    start_round_in(tmp_path)
    record(tmp_path, 1, result="RECHAZADA")
    before = board_path(tmp_path).read_bytes()
    capsys.readouterr()

    exit_code = run_combine(tmp_path, "--id", JOB_ID)

    output = capsys.readouterr().out
    assert exit_code == SUCCESS_EXIT_CODE
    assert len(output.strip().splitlines()) == 1
    outcome = json.loads(output)
    assert outcome["action"] == "return"
    assert outcome["return"] == [1]
    assert outcome["approved"] == []
    assert board_path(tmp_path).read_bytes() == before


def test_combine_command_reads_the_single_stage_of_the_round(tmp_path, capsys):
    start_round_in(tmp_path, round_stage="2")
    record(tmp_path, 2)
    capsys.readouterr()

    exit_code = run_combine(tmp_path, "--id", JOB_ID)

    outcome = json.loads(capsys.readouterr().out)
    assert exit_code == SUCCESS_EXIT_CODE
    assert [entry["stage"] for entry in outcome["stages"]] == [2]
    assert outcome["action"] == "approve_batch"


def test_combine_command_adds_no_trace_events_and_creates_no_database(tmp_path, capsys):
    start_round_in(tmp_path)
    record(tmp_path, 1)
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


def test_verdicts_after_an_omission_are_still_evaluated():
    """Characterization: an omitted reviewer does not hide the next reviewer's manual review."""
    job = make_job(
        stages=(1,), reviewers=(TEST_REVIEWER, REVIEWER), verdicts=[verdict(1, result=MANUAL)],
    )

    outcome = board.combine_round(job)

    assert outcome["pause"]["reason"] == "manual_review"
    assert len(stage_entry(outcome, 1)["reasons"]) == 2


def test_missing_rejection_base_counts_from_zero():
    """Characterization: a stage without ``rejection_base`` counts every rejection."""
    job = make_job(stages=(1,), verdicts=[verdict(1, result=REJECTED)], rejections={1: 2})
    del job["stages"][0]["rejection_base"]

    outcome = board.combine_round(job)

    assert outcome["pause"]["reason"] == "three_rejections"
    assert stage_entry(outcome, 1)["rejections_so_far"] == 2


def test_third_rejection_reason_names_the_count():
    """Characterization: the reason says it would be the third rejection."""
    job = make_job(stages=(1,), verdicts=[verdict(1, result=REJECTED)], rejections={1: 2})

    outcome = board.combine_round(job)

    assert any("número 3" in reason for reason in stage_entry(outcome, 1)["reasons"])


def test_pause_detail_names_stage_or_direct_round():
    """Characterization: the detail labels numbered stages and the direct round differently."""
    staged = board.combine_round(make_job(stages=(1,), verdicts=[verdict(1, confidence=0.1)]))
    direct = board.combine_round(make_job(stages=None, verdicts=[verdict(None, confidence=0.1)]))

    assert staged["pause"]["detail"] == "etapa 1: low_confidence"
    assert direct["pause"]["detail"] == "ronda directa: low_confidence"


def test_single_reviewer_rejection_with_low_confidence_returns():
    """Row: a stage with any RECHAZADA returns even when its own confidence is below 0.7."""
    job = make_job(stages=(1,), verdicts=[verdict(1, result=REJECTED, confidence=0.5)])

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None
    assert outcome["return"] == [1]


def test_omission_of_the_first_reviewer_does_not_hide_a_later_rejection():
    """Row: a stage with any RECHAZADA returns; the omission of an earlier reviewer is only context."""
    job = make_job(
        stages=(1,), reviewers=(TEST_REVIEWER, REVIEWER), verdicts=[verdict(1, result=REJECTED)],
    )

    outcome = board.combine_round(job)

    assert outcome["action"] == "return"
    assert outcome["pause"] is None
    assert any(OMITTED_FRAGMENT in reason for reason in stage_entry(outcome, 1)["reasons"])
