"""Integration tests for ``telemetry_export`` over a real SQLite database and a temp telemetry dir."""

import json
import os
import re

import pytest
import telemetry_export
import traces_store
from traces_support import (
    HUMAN_ACTOR,
    add_agent,
    add_event,
    add_verdict,
)

JOB = "web"
PROJECT = "proj"
REPORT = "20261203_web"
APPROVED = "APROBADA"
REJECTED = "RECHAZADA"
SUCCESS = 0
FAILURE = 2
ONE_DAY_SECONDS = 86400
FOREIGN_LINE = '{"plan": "other", "fuente": "hooks", "tanda": 1, "agente": "implementer"}'
OLD_LINE = '{"plan": "web", "tanda": 1, "etapa": 1, "agente": "implementer", "segundos": 5}'
SCHEMA_KEYS = {
    "fecha", "proyecto", "plan", "reporte", "tanda", "etapas", "etapa", "camino", "iteracion",
    "agente", "segundos", "tokens", "resultado", "confianza", "fuente", "tokens_entrada",
    "tokens_salida", "tokens_cache_lectura", "tokens_cache_escritura",
}
IMPL_TOKENS = (10, 20, 30, 40, 500, 3)
REVIEWER_TOKENS = (1, 2, 3, 4, 600, 0)
TEST_REVIEWER_TOKENS = (5, 6, 7, 8, 700, 0)


@pytest.fixture
def root(tmp_path):
    (tmp_path / ".harness").mkdir()
    return tmp_path


@pytest.fixture
def conn(root):
    connection = traces_store.open_store(str(root))
    yield connection
    connection.close()


def run_export(root, tmp_path, *args):
    return telemetry_export.main([
        "--root", str(root), "--id", JOB, "--project", PROJECT, "--report", REPORT,
        "--telemetry-dir", str(tmp_path / "telemetry"), *args,
    ])


def read_lines(tmp_path):
    path = tmp_path / "telemetry" / PROJECT / "eventos.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def pick(lines, agent, **fields):
    found = [
        line for line in lines
        if line["agente"] == agent and all(line[key] == value for key, value in fields.items())
    ]
    assert len(found) == 1, (agent, fields, found)
    return found[0]


def seed_stage_set(conn, seconds, stages, status="implementing", batch=1):
    for stage in stages:
        add_event(conn, "stage_set", seconds, batch=batch, stage=stage, detail={"status": status})


def seed_single_stage(conn):
    """Batch 1, stage 1: wait of 30 s inside, approved by both reviewers in round 1."""
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    seed_stage_set(conn, 5, [1])
    add_event(conn, "pause", 20, actor=HUMAN_ACTOR)
    add_event(conn, "resume", 50, actor=HUMAN_ACTOR)
    add_agent(conn, "a-impl", "harness:implementer", 10, 100, tokens=IMPL_TOKENS)
    add_event(conn, "review_start", 100, batch=1, iteration=1, detail={"stages": [1]})
    add_agent(conn, "a-rev", "harness:reviewer", 101, 180, tokens=REVIEWER_TOKENS)
    add_agent(conn, "a-tr", "harness:test-reviewer", 101, 190, tokens=TEST_REVIEWER_TOKENS)
    add_event(conn, "verdict", 180, actor="reviewer:reviewer", batch=1, stage=1, iteration=1,
              detail={"result": APPROVED, "confidence": 0.9})
    add_event(conn, "verdict", 190, actor="reviewer:test-reviewer", batch=1, stage=1,
              iteration=1, detail={"result": APPROVED, "confidence": 0.85})


def test_single_stage_batch_writes_delegation_total_and_wall_lines(root, conn, tmp_path):
    seed_single_stage(conn)

    code = run_export(root, tmp_path, "--batch", "1")
    lines = read_lines(tmp_path)

    assert code == SUCCESS
    assert {line["agente"] for line in lines} == {
        "implementer", "reviewer", "test-reviewer", "revision_pared", "etapa_total", "tanda_total",
    }
    implementer = pick(lines, "implementer")
    assert (implementer["segundos"], implementer["tokens"], implementer["reanudado"]) == (90, 500, False)
    assert (implementer["tokens_entrada"], implementer["tokens_salida"]) == (10, 20)
    assert (implementer["tokens_cache_lectura"], implementer["tokens_cache_escritura"]) == (30, 40)
    reviewer = pick(lines, "reviewer")
    assert (reviewer["segundos"], reviewer["resultado"], reviewer["confianza"]) == (79, APPROVED, 0.9)
    assert pick(lines, "test-reviewer")["confianza"] == 0.85
    wall = pick(lines, "revision_pared")
    assert (wall["segundos"], wall["tokens"]) == (90, None)
    assert pick(lines, "tanda_total")["segundos"] == 155
    stage_total = pick(lines, "etapa_total")
    assert (stage_total["segundos"], stage_total["resultado"], stage_total["etapa"]) == (155, APPROVED, 1)
    batch_total = pick(lines, "tanda_total")
    assert (batch_total["tokens"], batch_total["tokens_entrada"]) == (1800, 16)
    assert batch_total["etapa"] is None and batch_total["etapas"] == [1]


def test_every_line_has_the_schema_fields_and_constants(root, conn, tmp_path):
    seed_single_stage(conn)

    run_export(root, tmp_path, "--batch", "1")
    lines = read_lines(tmp_path)

    for line in lines:
        assert SCHEMA_KEYS <= set(line)
        assert not [key for key in line if key.startswith("_")]
        assert (line["fuente"], line["camino"], line["tanda"]) == ("hooks", "completo", 1)
        assert (line["proyecto"], line["plan"], line["reporte"]) == (PROJECT, JOB, REPORT)
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", line["fecha"])
        assert ("reanudado" in line) == (line["agente"] == "implementer")


def seed_three_stages(conn):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    seed_stage_set(conn, 5, [1, 2, 3])
    add_agent(conn, "a-impl", "harness:implementer", 10, 100, tokens=IMPL_TOKENS)
    add_event(conn, "review_start", 100, batch=1, iteration=1, detail={"stages": [1, 2, 3]})
    add_agent(conn, "a-rev", "harness:reviewer", 101, 180, tokens=REVIEWER_TOKENS)
    add_agent(conn, "a-tr", "harness:test-reviewer", 101, 190, tokens=TEST_REVIEWER_TOKENS)
    add_verdict(conn, 170, JOB, 1, APPROVED)
    add_verdict(conn, 171, JOB, 2, APPROVED)
    add_verdict(conn, 172, JOB, 3, REJECTED)
    add_verdict(conn, 190, JOB, 2, APPROVED, reviewer="test-reviewer")


def test_three_stage_batch_writes_verdict_lines_with_null_cost(root, conn, tmp_path):
    seed_three_stages(conn)

    run_export(root, tmp_path, "--batch", "1")
    lines = read_lines(tmp_path)

    delegation = pick(lines, "reviewer", etapa=None)
    assert (delegation["resultado"], delegation["segundos"]) == (None, 79)
    verdict = pick(lines, "reviewer", etapa=3)
    assert (verdict["resultado"], verdict["segundos"], verdict["tokens"]) == (REJECTED, None, None)
    assert pick(lines, "test-reviewer", etapa=2)["resultado"] == APPROVED
    assert not [line for line in lines if line["agente"] == "test-reviewer" and line["etapa"] == 1]
    totals = {line["etapa"]: line for line in lines if line["agente"] == "etapa_total"}
    assert {stage: total["resultado"] for stage, total in totals.items()} == {
        1: APPROVED, 2: APPROVED, 3: REJECTED,
    }
    assert all(total["segundos"] is None and total["tokens"] is None for total in totals.values())
    assert pick(lines, "tanda_total")["etapas"] == [1, 2, 3]


def test_resumed_implementer_turn_is_iteration_two_and_flagged(root, conn, tmp_path):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 250, tokens=IMPL_TOKENS)
    add_event(conn, "subagent_start", 10, agent_id="a-impl")
    add_event(conn, "subagent_stop", 100, agent_id="a-impl")
    add_event(conn, "review_start", 100, batch=1, iteration=1, detail={"stages": [1]})
    add_verdict(conn, 150, JOB, 1, REJECTED)
    seed_stage_set(conn, 160, [1], status="returned")
    add_event(conn, "subagent_start", 200, agent_id="a-impl")
    add_event(conn, "subagent_stop", 250, agent_id="a-impl")

    run_export(root, tmp_path, "--batch", "1")
    lines = read_lines(tmp_path)

    first = pick(lines, "implementer", iteracion=1)
    second = pick(lines, "implementer", iteracion=2)
    assert (first["reanudado"], first["segundos"], first["tokens"]) == (False, 90, None)
    assert (second["reanudado"], second["segundos"], second["tokens"]) == (True, 50, 500)


def test_new_agent_in_second_round_is_not_resumed(root, conn, tmp_path):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 100, tokens=IMPL_TOKENS)
    add_event(conn, "review_start", 100, batch=1, iteration=1, detail={"stages": [1]})
    add_verdict(conn, 150, JOB, 1, REJECTED)
    seed_stage_set(conn, 160, [1], status="returned")
    add_agent(conn, "a-impl2", "harness:implementer", 200, 260, tokens=IMPL_TOKENS)

    run_export(root, tmp_path, "--batch", "1")
    lines = read_lines(tmp_path)

    assert pick(lines, "implementer", iteracion=2)["reanudado"] is False
    assert pick(lines, "implementer", iteracion=1)["reanudado"] is False


def test_planner_option_writes_batch_zero_lines(root, conn, tmp_path):
    add_event(conn, "plan_path", 0, detail={"branch": "b", "plan": "web"})
    add_agent(conn, "a-plan", "harness:planner", 1, 60, tokens=(1, 2, 3, 4, 90, 5))
    add_agent(conn, "a-arch", "harness:architect-howard", 61, 80)

    run_export(root, tmp_path, "--planner")
    lines = read_lines(tmp_path)

    planner = pick(lines, "planner")
    assert (planner["tanda"], planner["etapas"], planner["etapa"], planner["iteracion"]) == (0, [0], 0, 1)
    assert (planner["segundos"], planner["tokens"], planner["camino"]) == (59, 90, "completo")
    architect = pick(lines, "architect-howard")
    assert (architect["tokens"], architect["tokens_entrada"], architect["segundos"]) == (None, None, 19)


def test_direct_option_writes_direct_lines_and_total(root, conn, tmp_path):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    add_agent(conn, "a-impl", "harness:implementer", 10, 100, tokens=IMPL_TOKENS)
    add_agent(conn, "a-rev", "harness:reviewer", 101, 180, tokens=REVIEWER_TOKENS)

    run_export(root, tmp_path, "--direct", "--result", APPROVED)
    lines = read_lines(tmp_path)

    assert {line["agente"] for line in lines} == {"implementer", "reviewer", "directo_total"}
    for line in lines:
        assert line["camino"] == "directo"
        assert (line["reporte"], line["tanda"], line["etapas"], line["etapa"]) == (None,) * 4
    assert pick(lines, "implementer")["iteracion"] == 1
    total = pick(lines, "directo_total")
    assert (total["segundos"], total["tokens"], total["resultado"]) == (180, 1100, APPROVED)


def test_rerun_replaces_own_lines_and_keeps_foreign_and_old_ones(root, conn, tmp_path):
    seed_single_stage(conn)
    folder = tmp_path / "telemetry" / PROJECT
    folder.mkdir(parents=True)
    path = folder / "eventos.jsonl"
    path.write_text(FOREIGN_LINE + "\n" + OLD_LINE + "\n")

    run_export(root, tmp_path, "--batch", "1")
    first = path.read_text().splitlines()
    run_export(root, tmp_path, "--batch", "1")
    second = path.read_text().splitlines()

    assert len(first) == len(second)
    assert second[:2] == [FOREIGN_LINE, OLD_LINE]
    assert not list(folder.glob("*.tmp*"))


def test_missing_end_and_out_of_range_durations_are_null(root, conn, tmp_path):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 10 + ONE_DAY_SECONDS)
    add_event(conn, "review_start", 100, batch=1, iteration=1, detail={"stages": [1]})
    add_agent(conn, "a-rev", "harness:reviewer", 101, None, tokens=REVIEWER_TOKENS)

    run_export(root, tmp_path, "--batch", "1")
    lines = read_lines(tmp_path)

    implementer = pick(lines, "implementer")
    assert (implementer["segundos"], implementer["tokens"], implementer["tokens_entrada"]) == (None,) * 3
    reviewer = pick(lines, "reviewer")
    assert (reviewer["segundos"], reviewer["tokens"]) == (None, 600)
    assert pick(lines, "revision_pared")["segundos"] is None
    assert pick(lines, "tanda_total")["segundos"] is None


def test_missing_database_exits_with_two_and_touches_nothing(root, tmp_path, capsys):
    code = run_export(root, tmp_path, "--batch", "1")

    assert code == FAILURE
    assert "traces.db" in capsys.readouterr().err
    assert not (tmp_path / "telemetry").exists()


def test_job_without_traces_exits_with_two(root, conn, tmp_path, capsys):
    code = run_export(root, tmp_path, "--batch", "1")

    assert code == FAILURE
    assert JOB in capsys.readouterr().err
    assert not (tmp_path / "telemetry").exists()


def test_markdown_table_follows_the_report_template(root, conn, tmp_path, capsys):
    seed_single_stage(conn)

    run_export(root, tmp_path, "--batch", "1")
    out = capsys.readouterr().out.splitlines()

    assert out[0] == "## Tanda 1 — etapas 1"
    assert "| Iteración | Agente | Tiempo | Tokens | Herramientas | Resultado |" in out
    assert "| 1 | implementer | 90 s | 500 | 3 | — |" in out
    assert "| 1 | reviewer | 79 s | 600 | — | APROBADA (0.9) |" in out
    assert "| 1 | Revisión (pared) | 90 s | — | — | — |" in out
    assert "- **Total de la tanda:** 155 s · 1800 tokens de sub-agentes (sin espera de usuario)." in out
    assert "- **Etapas:** E1: APROBADA, 0 rechazos" in out
    assert "- **Espera de usuario:** 30 s" in out
    assert "- **Rechazos:** 0 en total." in out


def test_markdown_marks_resumed_turn_and_multi_stage_verdicts(root, conn, tmp_path, capsys):
    seed_three_stages(conn)
    add_event(conn, "subagent_start", 10, agent_id="a-impl")
    add_event(conn, "subagent_stop", 50, agent_id="a-impl")
    add_event(conn, "subagent_start", 60, agent_id="a-impl")

    run_export(root, tmp_path, "--batch", "1")
    out = capsys.readouterr().out

    assert "| 2 | implementer (reanudado) | " in out
    assert "(contexto, no consumo)" in out
    assert "E1 APROBADA · E2 APROBADA · E3 RECHAZADA" in out
    assert "- **Etapas:** E1: APROBADA, 0 rechazos · E2: APROBADA, 0 rechazos · E3: RECHAZADA, 1 rechazos" in out
    assert "- **Rechazos:** 1 en total." in out


def test_default_telemetry_dir_comes_from_the_environment(root, conn, tmp_path, monkeypatch):
    seed_single_stage(conn)
    target = tmp_path / "env-dir"
    monkeypatch.setenv(telemetry_export.TELEMETRY_DIR_VARIABLE, str(target))

    code = telemetry_export.main([
        "--root", str(root), "--id", JOB, "--project", PROJECT, "--batch", "1",
    ])

    assert code == SUCCESS
    assert (target / PROJECT / "eventos.jsonl").is_file()


def test_report_defaults_to_the_date_of_the_plan_file(root, conn, tmp_path):
    seed_single_stage(conn)
    plans_dir = root / ".harness" / "planes"
    plans_dir.mkdir()
    (plans_dir / "web-20261203.md").write_text("plan")

    code = telemetry_export.main([
        "--root", str(root), "--id", JOB, "--project", PROJECT, "--batch", "1",
        "--telemetry-dir", str(tmp_path / "telemetry"),
    ])

    assert code == SUCCESS
    assert {line["reporte"] for line in read_lines(tmp_path)} == {"20261203_web"}


def test_unparseable_stored_lines_are_kept(root, conn, tmp_path):
    seed_single_stage(conn)
    folder = tmp_path / "telemetry" / PROJECT
    folder.mkdir(parents=True)
    (folder / "eventos.jsonl").write_text("not json\n")

    run_export(root, tmp_path, "--batch", "1")

    assert (folder / "eventos.jsonl").read_text().splitlines()[0] == "not json"


@pytest.mark.parametrize("mode", ["--planner", "--direct"])
def test_modes_without_matching_agents_exit_with_two(root, conn, tmp_path, mode):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})

    assert run_export(root, tmp_path, mode) == FAILURE


def test_unwritable_telemetry_dir_exits_with_two(root, conn, tmp_path, capsys):
    seed_single_stage(conn)
    blocker = tmp_path / "telemetry"
    blocker.write_text("a file, not a folder")

    code = run_export(root, tmp_path, "--batch", "1")

    assert code == FAILURE
    assert "eventos.jsonl" in capsys.readouterr().err


MANUAL = "REVISIÓN MANUAL"
PERMISSIONS = 0o640
GARBAGE_DB = b"this is not a sqlite database" * 20


def export_report(root, tmp_path, *args):
    return telemetry_export.main([
        "--root", str(root), "--id", JOB, "--project", PROJECT,
        "--telemetry-dir", str(tmp_path / "telemetry"), *args,
    ])


def test_report_uses_the_latest_plan_of_the_job(root, conn, tmp_path):
    seed_single_stage(conn)
    plans_dir = root / ".harness" / "planes"
    plans_dir.mkdir()
    for name in ("web-20261201.md", "web-20261203.md", "web-extra-20261210.md"):
        (plans_dir / name).write_text("plan")

    export_report(root, tmp_path, "--batch", "1")

    assert {line["reporte"] for line in read_lines(tmp_path)} == {"20261203_web"}


def test_report_ignores_plans_of_a_job_whose_id_starts_the_same(root, conn, tmp_path):
    seed_single_stage(conn)
    plans_dir = root / ".harness" / "planes"
    plans_dir.mkdir()
    (plans_dir / "web-extra-20261210.md").write_text("plan")

    export_report(root, tmp_path, "--batch", "1")

    assert {line["reporte"] for line in read_lines(tmp_path)} == {None}


def seed_same_stage_in_two_batches(conn):
    """Stage 1 reviewed in batch 1 (rejected) and again in batch 2 (approved), same round number."""
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 100, tokens=IMPL_TOKENS)
    add_event(conn, "review_start", 100, batch=1, iteration=1, detail={"stages": [1]})
    add_agent(conn, "a-rev", "harness:reviewer", 101, 150, tokens=REVIEWER_TOKENS)
    add_verdict(conn, 150, JOB, 1, REJECTED, batch=1)
    seed_stage_set(conn, 200, [1], batch=2)
    add_agent(conn, "a-impl2", "harness:implementer", 210, 260, tokens=IMPL_TOKENS)
    add_event(conn, "review_start", 260, batch=2, iteration=1, detail={"stages": [1]})
    add_verdict(conn, 300, JOB, 1, APPROVED, batch=2)


def test_rejections_are_counted_per_batch_from_its_own_verdicts(root, conn, tmp_path, capsys):
    seed_same_stage_in_two_batches(conn)

    run_export(root, tmp_path, "--batch", "1")
    out = capsys.readouterr().out

    assert "- **Etapas:** E1: RECHAZADA, 1 rechazos" in out
    assert "- **Rechazos:** 1 en total." in out


def test_batch_stages_and_rounds_include_reviews_and_verdicts(root, conn, tmp_path):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 100, tokens=IMPL_TOKENS)
    add_event(conn, "review_start", 100, batch=1, iteration=1, detail={"stages": [1, 2]})
    add_event(conn, "review_start", 150, batch=1, iteration=2, detail={"stages": [1, 2]})
    add_verdict(conn, 170, JOB, 3, APPROVED)

    run_export(root, tmp_path, "--batch", "1")
    total = pick(read_lines(tmp_path), "tanda_total")

    assert total["etapas"] == [1, 2, 3]
    assert total["iteracion"] == 2


def stage_total_result(root, tmp_path):
    run_export(root, tmp_path, "--batch", "1")
    return pick(read_lines(tmp_path), "etapa_total")["resultado"]


def test_manual_review_without_a_human_approval_stays_manual(root, conn, tmp_path):
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 100)
    add_verdict(conn, 170, JOB, 1, MANUAL)

    assert stage_total_result(root, tmp_path) == MANUAL


def test_manual_review_becomes_approved_with_a_human_approval(root, conn, tmp_path):
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 100)
    add_verdict(conn, 170, JOB, 1, MANUAL)
    add_event(conn, "resume", 175, actor=HUMAN_ACTOR, detail={"stages": [1], "decision": "approve"})

    assert stage_total_result(root, tmp_path) == APPROVED


def test_agent_with_more_stops_than_starts_has_no_seconds(root, conn, tmp_path):
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 250, tokens=IMPL_TOKENS)
    add_event(conn, "subagent_start", 10, agent_id="a-impl")
    add_event(conn, "subagent_stop", 100, agent_id="a-impl")
    add_event(conn, "subagent_stop", 250, agent_id="a-impl")

    run_export(root, tmp_path, "--batch", "1")

    assert pick(read_lines(tmp_path), "implementer")["segundos"] is None


def test_rewrite_keeps_the_file_mode_and_blank_lines(root, conn, tmp_path):
    seed_single_stage(conn)
    folder = tmp_path / "telemetry" / PROJECT
    folder.mkdir(parents=True)
    path = folder / "eventos.jsonl"
    path.write_text("\n" + FOREIGN_LINE + "\n")
    path.chmod(PERMISSIONS)

    run_export(root, tmp_path, "--batch", "1")

    assert path.stat().st_mode & 0o777 == PERMISSIONS
    assert path.read_text().splitlines()[:2] == ["", FOREIGN_LINE]


def test_unreadable_database_exits_with_two(root, tmp_path, capsys):
    (root / ".harness" / "traces.db").write_bytes(GARBAGE_DB)

    code = run_export(root, tmp_path, "--batch", "1")

    assert code == FAILURE
    assert "traces.db" in capsys.readouterr().err
    assert not (tmp_path / "telemetry").exists()


def test_total_bullet_without_data_does_not_repeat_not_measured(root, conn, tmp_path, capsys):
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, None)

    run_export(root, tmp_path, "--batch", "1")

    assert (
        "- **Total de la tanda:** no medido · tokens no medidos de sub-agentes (sin espera de usuario)."
        in capsys.readouterr().out
    )


def stored(plan="web", batch=1, source="hooks", path_kind="completo"):
    line = {"plan": plan, "tanda": batch, "agente": "implementer", "marker": plan + str(batch)}
    if source is not None:
        line["fuente"] = source
    if path_kind is not None:
        line["camino"] = path_kind
    return json.dumps(line)


UNTOUCHED_LINES = [
    stored(plan="other"),
    stored(batch=2),
    stored(path_kind="directo"),
    stored(source=None),
    "[1]",
    "5",
]


def test_batch_export_keeps_every_line_that_is_not_its_own(root, conn, tmp_path):
    seed_single_stage(conn)
    folder = tmp_path / "telemetry" / PROJECT
    folder.mkdir(parents=True)
    path = folder / "eventos.jsonl"
    path.write_text("\n".join(UNTOUCHED_LINES + [stored()]) + "\n")

    run_export(root, tmp_path, "--batch", "1")
    kept = path.read_text().splitlines()

    assert kept[: len(UNTOUCHED_LINES)] == UNTOUCHED_LINES
    assert stored() not in kept


def test_exporting_another_batch_keeps_the_batch_already_exported(root, conn, tmp_path):
    seed_single_stage(conn)
    add_event(conn, "stage_set", 300, batch=2, stage=2, detail={"status": "implementing"})
    add_agent(conn, "a-impl2", "harness:implementer", 310, 350, tokens=IMPL_TOKENS)

    run_export(root, tmp_path, "--batch", "1")
    first = read_lines(tmp_path)
    run_export(root, tmp_path, "--batch", "2")
    lines = read_lines(tmp_path)

    assert [line for line in lines if line["tanda"] == 1] == first
    assert {line["tanda"] for line in lines} == {1, 2}


def test_direct_rerun_replaces_only_its_own_lines(root, conn, tmp_path):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    add_agent(conn, "a-impl", "harness:implementer", 10, 100, tokens=IMPL_TOKENS)
    folder = tmp_path / "telemetry" / PROJECT
    folder.mkdir(parents=True)
    path = folder / "eventos.jsonl"
    path.write_text(stored(batch=None, path_kind="completo") + "\n")

    run_export(root, tmp_path, "--direct")
    first = path.read_text().splitlines()
    run_export(root, tmp_path, "--direct")
    second = path.read_text().splitlines()

    assert len(first) == len(second) == 3
    assert second[0] == stored(batch=None, path_kind="completo")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, None), (-5, None), (1, 1), (86399, 86399), (86400, None), (None, None)],
)
def test_seconds_sanity_bounds(value, expected):
    assert telemetry_export.sane_seconds(value) == expected


def seed_two_rounds(conn, first, second):
    seed_stage_set(conn, 5, [1])
    add_agent(conn, "a-impl", "harness:implementer", 10, 100)
    add_verdict(conn, 120, JOB, 1, first, iteration=1)
    add_verdict(conn, 220, JOB, 1, second, iteration=2)


def test_the_same_stage_rejected_in_two_rounds_counts_two_rejections(root, conn, tmp_path, capsys):
    seed_two_rounds(conn, REJECTED, REJECTED)

    run_export(root, tmp_path, "--batch", "1")
    out = capsys.readouterr().out

    assert "- **Etapas:** E1: RECHAZADA, 2 rechazos" in out
    assert "- **Rechazos:** 2 en total." in out


@pytest.mark.parametrize(
    ("first", "second"), [(REJECTED, APPROVED), (APPROVED, REJECTED)]
)
def test_stage_result_follows_the_last_round(root, conn, tmp_path, first, second):
    seed_two_rounds(conn, first, second)

    assert stage_total_result(root, tmp_path) == second


def test_seconds_are_rounded_to_the_nearest_whole_number():
    assert telemetry_export.sane_seconds(1.6) == 2


def test_new_events_file_follows_the_umask(root, conn, tmp_path):
    seed_single_stage(conn)
    umask = os.umask(0)
    os.umask(umask)

    run_export(root, tmp_path, "--batch", "1")

    path = tmp_path / "telemetry" / PROJECT / "eventos.jsonl"
    assert path.stat().st_mode & 0o777 == 0o666 & ~umask


MANUAL_TOKENS = 777
MANUAL_SOURCE = "manual"
MIXED_SOURCE = "hooks+manual"


def mixed_line(**fields):
    """A direct-path implementer line completed by hand over the exporter line."""
    line = {
        "plan": "web", "tanda": None, "camino": "directo", "etapa": None, "iteracion": 1,
        "agente": "implementer", "segundos": 5, "tokens": None, "fuente": MIXED_SOURCE,
    }
    line.update(fields)
    return json.dumps(line)


def seed_direct_implementer(conn, tokens):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    add_agent(conn, "a-impl", "harness:implementer", 10, 100, tokens=tokens)


def write_stored(tmp_path, *raw_lines):
    folder = tmp_path / "telemetry" / PROJECT
    folder.mkdir(parents=True)
    (folder / "eventos.jsonl").write_text("\n".join(raw_lines) + "\n")


def test_rerun_keeps_manual_value_where_the_new_calculation_is_null(root, conn, tmp_path):
    seed_direct_implementer(conn, tokens=None)
    write_stored(tmp_path, mixed_line(tokens=MANUAL_TOKENS))

    run_export(root, tmp_path, "--direct")
    implementers = [line for line in read_lines(tmp_path) if line["agente"] == "implementer"]

    assert len(implementers) == 1
    assert (implementers[0]["tokens"], implementers[0]["fuente"]) == (MANUAL_TOKENS, MIXED_SOURCE)
    assert implementers[0]["segundos"] == 90


def test_rerun_prefers_the_new_value_and_goes_back_to_hooks(root, conn, tmp_path):
    seed_direct_implementer(conn, tokens=IMPL_TOKENS)
    write_stored(tmp_path, mixed_line(tokens=MANUAL_TOKENS))

    run_export(root, tmp_path, "--direct")
    implementers = [line for line in read_lines(tmp_path) if line["agente"] == "implementer"]

    assert len(implementers) == 1
    assert (implementers[0]["tokens"], implementers[0]["fuente"]) == (500, "hooks")


def test_manual_line_with_the_same_key_is_replaced_and_the_new_value_wins(root, conn, tmp_path):
    seed_direct_implementer(conn, tokens=IMPL_TOKENS)
    write_stored(tmp_path, mixed_line(fuente=MANUAL_SOURCE, tokens=MANUAL_TOKENS))

    run_export(root, tmp_path, "--direct")
    implementers = [line for line in read_lines(tmp_path) if line["agente"] == "implementer"]

    assert len(implementers) == 1
    assert (implementers[0]["tokens"], implementers[0]["fuente"]) == (500, "hooks")


def test_manual_line_with_the_same_key_keeps_its_value_where_the_new_one_is_null(root, conn, tmp_path):
    seed_direct_implementer(conn, tokens=None)
    write_stored(tmp_path, mixed_line(fuente=MANUAL_SOURCE, tokens=MANUAL_TOKENS))

    run_export(root, tmp_path, "--direct")
    implementers = [line for line in read_lines(tmp_path) if line["agente"] == "implementer"]

    assert len(implementers) == 1
    assert (implementers[0]["tokens"], implementers[0]["fuente"]) == (MANUAL_TOKENS, MIXED_SOURCE)
    assert implementers[0]["segundos"] == 90


def key_line(source=MIXED_SOURCE, **fields):
    """A stored line of the direct path completed by hand (``tokens_salida`` is the manual value)."""
    line = {
        "plan": "web", "tanda": None, "camino": "directo", "etapa": None, "iteracion": 1,
        "agente": "implementer", "fuente": source,
    }
    line.update(fields)
    return json.dumps(line)


def line_of(lines, agent, iteration, stage=None):
    found = [
        line for line in lines
        if (line["agente"], line["iteracion"], line["etapa"]) == (agent, iteration, stage)
    ]
    assert len(found) == 1, (agent, iteration, stage, found)
    return found[0]


def test_each_manual_line_recovers_its_own_value_by_agent_and_iteration(root, conn, tmp_path):
    add_event(conn, "job_start", 0, detail={"title": "T", "branch": "b"})
    add_agent(conn, "a-impl", "harness:implementer", 10, 100)
    add_agent(conn, "a-impl2", "harness:implementer", 110, 150)
    add_agent(conn, "a-rev", "harness:reviewer", 160, 200)
    write_stored(
        tmp_path,
        key_line(agente="implementer", iteracion=1, tokens_salida=11),
        key_line(agente="implementer", iteracion=2, tokens_salida=22),
        key_line(agente="reviewer", iteracion=1, tokens_salida=33),
    )

    run_export(root, tmp_path, "--direct")
    lines = read_lines(tmp_path)

    assert line_of(lines, "implementer", 1)["tokens_salida"] == 11
    assert line_of(lines, "implementer", 2)["tokens_salida"] == 22
    assert line_of(lines, "reviewer", 1)["tokens_salida"] == 33
    assert len(lines) == 4


def test_each_manual_stage_total_recovers_its_own_value_by_stage(root, conn, tmp_path):
    seed_three_stages(conn)
    write_stored(tmp_path, *[
        key_line(
            agente="etapa_total", tanda=1, camino="completo", etapa=stage, segundos=stage * 11)
        for stage in (1, 2, 3)
    ])

    run_export(root, tmp_path, "--batch", "1")
    lines = read_lines(tmp_path)

    totals = {line["etapa"]: line["segundos"] for line in lines if line["agente"] == "etapa_total"}
    assert totals == {1: 11, 2: 22, 3: 33}


@pytest.mark.parametrize("source", [MIXED_SOURCE, MANUAL_SOURCE])
def test_manual_line_without_a_counterpart_is_kept_untouched(root, conn, tmp_path, source):
    seed_direct_implementer(conn, tokens=IMPL_TOKENS)
    orphan = key_line(source=source, agente="ghost", tokens=MANUAL_TOKENS)
    write_stored(tmp_path, orphan)

    run_export(root, tmp_path, "--direct")
    lines = (tmp_path / "telemetry" / PROJECT / "eventos.jsonl").read_text().splitlines()

    assert orphan in lines
    assert lines.count(orphan) == 1


def test_previous_hooks_line_does_not_pass_its_values_to_the_new_one(root, conn, tmp_path):
    seed_direct_implementer(conn, tokens=None)
    write_stored(tmp_path, key_line(source="hooks", tokens=MANUAL_TOKENS))

    run_export(root, tmp_path, "--direct")
    implementer = line_of(read_lines(tmp_path), "implementer", 1)

    assert (implementer["tokens"], implementer["fuente"]) == (None, "hooks")


def test_manual_output_tokens_are_kept_when_the_new_value_is_null(root, conn, tmp_path):
    seed_direct_implementer(conn, tokens=None)
    write_stored(tmp_path, key_line(tokens_salida=MANUAL_TOKENS))

    run_export(root, tmp_path, "--direct")
    implementer = line_of(read_lines(tmp_path), "implementer", 1)

    assert (implementer["tokens_salida"], implementer["fuente"]) == (MANUAL_TOKENS, MIXED_SOURCE)


def test_old_line_without_source_is_left_untouched(root, conn, tmp_path):
    seed_direct_implementer(conn, tokens=IMPL_TOKENS)
    fields = json.loads(key_line(tokens=MANUAL_TOKENS))
    del fields["fuente"]
    old = json.dumps(fields)
    write_stored(tmp_path, old)

    run_export(root, tmp_path, "--direct")
    lines = (tmp_path / "telemetry" / PROJECT / "eventos.jsonl").read_text().splitlines()

    assert lines[0] == old
    assert len([line for line in read_lines(tmp_path) if line["agente"] == "implementer"]) == 2
