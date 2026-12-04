"""Export the telemetry of a job from ``.harness/traces.db`` to ``eventos.jsonl``.

Run it as ``python3 -I telemetry_export.py --root <project> --id <job> (--batch N | --planner |
--direct) [--telemetry-dir DIR]``. It reads the database read-only, reusing the cascade and the
batch/iteration attribution of ``traces_query`` and
writes one JSON line per measurement with the schema of the ``self-evaluation`` skill (section 5)
plus ``fuente`` and the split token fields. ``tokens`` keeps meaning the context size
(``context_tokens``, comparable with the history); the consumed tokens go in ``tokens_entrada``,
``tokens_salida``, ``tokens_cache_lectura`` and ``tokens_cache_escritura``.

What is missing is ``null``, never estimated; ``segundos`` outside (0, 86 400) is ``null`` too.
The lines of the same plan and batch are replaced atomically (idempotent). A ``hooks+manual``
or ``manual`` line (completed or written by hand by the orchestrator) of the same key is replaced
too, but the manual values stay in the fields the new calculation leaves ``null``; one without a
counterpart is kept as is. Lines of other plans and old lines without ``fuente`` are kept untouched. The Markdown table of the batch goes to
stdout for the report.
"""

import argparse
import json
import os
import re
import sqlite3
import stat
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

BOARD_DIR = os.path.dirname(os.path.abspath(__file__))
if BOARD_DIR not in sys.path:
    sys.path.insert(0, BOARD_DIR)

import board  # noqa: E402
import trace_server  # noqa: E402
import traces_query  # noqa: E402
import traces_store  # noqa: E402

TELEMETRY_DIR_VARIABLE = "HARNESS_TELEMETRY_DIR"
DEFAULT_TELEMETRY_DIR = os.path.join("~", ".harness", "telemetria")
EVENTS_FILE_NAME = "eventos.jsonl"
SOURCE_HOOKS = "hooks"
SOURCE_MIXED = "hooks+manual"
SOURCE_MANUAL = "manual"
SOURCE_FIELD = "fuente"
HAND_SOURCES = (SOURCE_MANUAL, SOURCE_MIXED)
OWN_SOURCES = (SOURCE_HOOKS, *HAND_SOURCES)
LINE_KEY_FIELDS = ("agente", "iteracion", "etapa")
PATH_COMPLETE = "completo"
PATH_DIRECT = "directo"
AGENT_WALL = "revision_pared"
AGENT_BATCH_TOTAL = "tanda_total"
AGENT_STAGE_TOTAL = "etapa_total"
AGENT_DIRECT_TOTAL = "directo_total"
IMPLEMENTER = traces_query.IMPLEMENTER_TYPE
DELEGATED_TYPES = (IMPLEMENTER, "reviewer", "test-reviewer")
ROLE_ORDER = {name: position for position, name in enumerate(DELEGATED_TYPES)}
KIND_SUBAGENT_START = "subagent_start"
KIND_SUBAGENT_STOP = "subagent_stop"
KIND_DELEGATION = "delegation"
KIND_VERDICT_LINE = "verdict"
KIND_WALL = "wall"
KIND_TOTAL = "total"
TABLE_KINDS = (KIND_DELEGATION, KIND_WALL)
EXTRA_PREFIX = "_"
MAX_SECONDS = 86400
PLANNING_STAGE = 0
TOKEN_FIELDS = (
    ("tokens", "context"),
    ("tokens_entrada", "input"),
    ("tokens_salida", "output"),
    ("tokens_cache_lectura", "cache_read"),
    ("tokens_cache_escritura", "cache_creation"),
)
DATE_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
NOT_MEASURED = "no medido"
NO_VALUE = "—"
CONTEXT_NOTE = "(contexto, no consumo)"
RESUMED_SUFFIX = " (reanudado)"
NO_VERDICT = "sin veredicto"
NO_WAIT = "ninguna"
TABLE_HEADER = ("| Iteración | Agente | Tiempo | Tokens | Herramientas | Resultado |", "|---|---|---|---|---|---|")
NO_DATABASE_MESSAGE = "No existe {path}: no hay trazas que exportar."
NO_JOB_MESSAGE = "La base no tiene datos del trabajo {job}: no hay nada que exportar."
KIND_JOB_START = board.TRACE_KIND_JOB_START
KIND_RESUME = board.TRACE_KIND_RESUME
WRITE_ERROR_MESSAGE = "No se pudo escribir {path}: {detail}"
MIN_TURNS_FROM_EVENTS = 2
ROW_TEMPLATE = "| {} | {} | {} | {} | {} | {} |"
WALL_LABEL = "Revisión (pared)"
BATCH_TITLE = "## Tanda {} — etapas {}"
PLANNING_TITLE = "## Planificación"
DIRECT_TITLE = "## Camino directo"
STAGE_BULLET = "E{}: {}, {} rechazos"
TOTAL_BULLET = "- **Total de la tanda:** {} · {} de sub-agentes (sin espera de usuario)."
DIRECT_TOTAL_BULLET = "- **Total:** {} · {} de sub-agentes."
SECONDS_TEMPLATE = "{} s"
TOKENS_TEMPLATE = "{} tokens"
TOKENS_NOT_MEASURED = "tokens no medidos"
REPORT_TEMPLATE = "{date}_{job_id}"
READ_ERROR_MESSAGE = "No se pudo leer {path}: {detail}"
STAGES_BULLET = "- **Etapas:** "
WAIT_BULLET = "- **Espera de usuario:** "
REJECTIONS_BULLET = "- **Rechazos:** {} en total."
VERDICT_CELL = "E{} {}{}"
CONFIDENCE_SUFFIX = " ({})"
NEW_FILE_MODE = 0o666
EXIT_OK = 0
EXIT_ERROR = 2

Row = Dict[str, Any]


class Meta(NamedTuple):
    """Fields shared by every line of one export."""

    project: str
    plan: str
    report: Optional[str]
    path: str
    batch: Optional[int]
    stages: Optional[List[int]]
    date: str


class Export(NamedTuple):
    """Lines to write plus what the Markdown table needs."""

    lines: List[Row]
    title: str
    bullets: List[str]


def sane_seconds(value: Optional[float]) -> Optional[int]:
    """Return ``value`` rounded when it is inside (0, 86 400), else ``None``."""
    if value is None or not 0 < value < MAX_SECONDS:
        return None
    return round(value)


def span_seconds(started_at: Optional[str], ended_at: Optional[str]) -> Optional[int]:
    """Return the sane seconds from ``started_at`` to ``ended_at`` (``None`` if either is missing)."""
    return sane_seconds(traces_query.seconds_between(started_at, ended_at))


def token_fields(tokens: Optional[Row]) -> Row:
    """Map the token dictionary of a lane to the ``eventos.jsonl`` token fields."""
    return {field: None if tokens is None else tokens[key] for field, key in TOKEN_FIELDS}


def sum_token_fields(token_list: Sequence[Optional[Row]]) -> Row:
    """Sum each token field over the measured values; a field never measured stays ``None``."""
    fields = [token_fields(tokens) for tokens in token_list]
    totals: Row = {}
    for field, _ in TOKEN_FIELDS:
        measured = [item[field] for item in fields if item[field] is not None]
        totals[field] = sum(measured) if measured else None
    return totals


def make_line(
    meta: Meta, agent: str, iteration: Optional[int], *, stage: Optional[int], path_kind: str,
    seconds: Optional[int], tokens: Row, result: Optional[str] = None,
    confidence: Optional[float] = None, resumed: Optional[bool] = None,
    kind: str = KIND_DELEGATION, tool_uses: Optional[int] = None,
) -> Row:
    """Build one ``eventos.jsonl`` line (keys starting with ``_`` are for the table only)."""
    line: Row = {
        "fecha": meta.date, "proyecto": meta.project, "plan": meta.plan, "reporte": meta.report,
        "tanda": meta.batch, "etapas": meta.stages, "etapa": stage, "camino": path_kind,
        "iteracion": iteration, "agente": agent, "segundos": seconds, "tokens": tokens["tokens"],
        "resultado": result, "confianza": confidence,
    }
    if resumed is not None:
        line["reanudado"] = resumed
    line[SOURCE_FIELD] = SOURCE_HOOKS
    for field, _ in TOKEN_FIELDS[1:]:
        line[field] = tokens[field]
    line[EXTRA_PREFIX + "kind"] = kind
    line[EXTRA_PREFIX + "tool_uses"] = tool_uses
    return line


def agent_turns(lane: Row, events: Sequence[Row]) -> List[Tuple[Optional[str], Optional[str]]]:
    """Return the ``(start, end)`` of each turn of an agent (a resumed agent has several).

    Turns come from the ``subagent_start`` / ``subagent_stop`` events of the agent; without
    two or more starts the single turn is the lane itself, with no end when there are two or
    more stops (the turns cannot be told apart, so the duration is not guessed).
    """
    own = [event for event in events if event["agent_id"] == lane["agent_id"]]
    starts = [event["at"] for event in own if event["kind"] == KIND_SUBAGENT_START]
    stops = [event["at"] for event in own if event["kind"] == KIND_SUBAGENT_STOP]
    if len(starts) < MIN_TURNS_FROM_EVENTS:
        unverified = len(stops) >= MIN_TURNS_FROM_EVENTS
        return [(lane["started_at"], None if unverified else lane["ended_at"])]
    turns = []
    for start in starts:
        end = next((stop for stop in stops if stop > start), None)
        turns.append((start, end))
    return turns


def delegation_turns(lanes: Sequence[Row], events: Sequence[Row]) -> List[Row]:
    """Expand lanes into turns ``{lane, start, end, index, last}`` ordered by start."""
    turns = []
    for lane in lanes:
        spans = agent_turns(lane, events)
        for index, (start, end) in enumerate(spans):
            turns.append({"lane": lane, "start": start, "end": end, "index": index,
                          "last": index == len(spans) - 1})
    return sorted(turns, key=lambda turn: turn["start"] or "")


def turn_line(meta: Meta, turn: Row, iteration: Optional[int], stage: Optional[int],
              path_kind: str, verdict: Tuple[Optional[str], Optional[float]] = (None, None)) -> Row:
    """Build the delegation line of one turn; only the last turn carries the lane tokens."""
    lane = turn["lane"]
    is_implementer = lane["agent_type"] == IMPLEMENTER
    return make_line(
        meta, lane["agent_type"], iteration, stage=stage, path_kind=path_kind,
        seconds=span_seconds(turn["start"], turn["end"]),
        tokens=token_fields(lane["tokens"] if turn["last"] else None),
        result=verdict[0], confidence=verdict[1],
        resumed=(turn["index"] > 0) if is_implementer else None,
        tool_uses=lane["tool_uses"] if turn["last"] else None,
    )


def counted_lines(meta: Meta, turns: Sequence[Row], stage: Optional[int], path_kind: str) -> List[Row]:
    """Delegation lines numbered 1, 2... per agent type in start order (planner and direct)."""
    counters: Dict[str, int] = {}
    lines = []
    for turn in turns:
        agent_type = turn["lane"]["agent_type"]
        counters[agent_type] = counters.get(agent_type, 0) + 1
        lines.append(turn_line(meta, turn, counters[agent_type], stage, path_kind))
    return lines


def agent_lanes(timeline: Sequence[Row], types: Sequence[str]) -> List[Row]:
    """Return the agent lanes whose type is one of ``types`` (the shared orchestrator is out)."""
    return [
        lane for lane in timeline
        if lane["lane_kind"] == traces_query.LANE_AGENT and lane["agent_type"] in types
    ]


def latest_verdicts(events: Sequence[Row], batch: int) -> Dict[Tuple[str, int, int], Tuple[Any, Any]]:
    """Return ``(reviewer, stage, iteration) -> (result, confidence)``; the last verdict wins."""
    verdicts = {}
    for event in events:
        if event["kind"] == board.TRACE_KIND_VERDICT and event["batch"] == batch:
            reviewer = (event["actor"] or "").removeprefix(board.TRACE_ACTOR_REVIEWER_PREFIX)
            verdicts[(reviewer, event["stage"], event["iteration"])] = (
                event["detail"].get("result"), event["detail"].get("confidence"),
            )
    return verdicts


def human_approved_stages(events: Sequence[Row]) -> Set[int]:
    """Stages a person approved with ``resume approve``."""
    approved: Set[int] = set()
    for event in events:
        if event["kind"] == KIND_RESUME and event["detail"].get("decision") == board.DECISION_APPROVE:
            approved.update(event["detail"].get("stages") or [])
    return approved


def stage_result(verdicts: Dict[Tuple[str, int, int], Tuple[Any, Any]], stage: int, approved: Set[int]) -> Optional[str]:
    """Final result of a stage from its last round: rejected if any reviewer rejected.

    A manual-review verdict stays as is until a person approves the stage.
    """
    rounds = [key[2] for key in verdicts if key[1] == stage]
    if not rounds:
        return None
    results = [value[0] for key, value in verdicts.items() if key[1] == stage and key[2] == max(rounds)]
    if board.VERDICT_REJECTED in results:
        return board.VERDICT_REJECTED
    if board.VERDICT_MANUAL_REVIEW in results and stage not in approved:
        return board.VERDICT_MANUAL_REVIEW
    return board.VERDICT_APPROVED


def rejections_by_stage(verdicts: Dict[Tuple[str, int, int], Tuple[Any, Any]]) -> Dict[int, int]:
    """Rejected rounds per stage of one batch: one per iteration with a rejecting reviewer."""
    rounds = {(key[1], key[2]) for key, value in verdicts.items() if value[0] == board.VERDICT_REJECTED}
    counts: Dict[int, int] = {key[1]: 0 for key in verdicts}
    for stage, _ in rounds:
        counts[stage] += 1
    return counts


def human_wait_seconds(timeline: Sequence[Row], start: str, end: str) -> float:
    """Seconds of waits for a person that overlap ``[start, end]``."""
    total = 0.0
    for lane in timeline:
        if lane["lane_kind"] != traces_query.LANE_HUMAN_WAIT:
            continue
        begin, finish = max(start, lane["started_at"]), min(end, lane["ended_at"] or end)
        if begin < finish:
            total += traces_query.seconds_between(begin, finish) or 0
    return total


def batch_interval(events: Sequence[Row], lanes: Sequence[Row], batch: int) -> Tuple[Optional[str], Optional[str]]:
    """Return the first start and the last end of a batch (``None`` end while anything runs)."""
    starts = [lane["started_at"] for lane in lanes if lane["started_at"]]
    starts += [e["at"] for e in events if e["kind"] == board.TRACE_KIND_STAGE_SET and e["batch"] == batch]
    ends = [e["at"] for e in events if e["kind"] == board.TRACE_KIND_VERDICT and e["batch"] == batch]
    if any(lane["ended_at"] is None for lane in lanes):
        return min(starts, default=None), None
    ends += [lane["ended_at"] for lane in lanes]
    return min(starts, default=None), max(ends, default=None)


def interval_total(timeline: Sequence[Row], start: Optional[str], end: Optional[str]) -> Tuple[float, Optional[int]]:
    """Return the waits for a person inside ``[start, end]`` and the sane seconds without them."""
    if start is None or end is None:
        return 0.0, None
    waits = human_wait_seconds(timeline, start, end)
    return waits, sane_seconds((traces_query.seconds_between(start, end) or 0) - waits)


def wall_lines(meta: Meta, lanes: Sequence[Row], events: Sequence[Row], batch: int, single: Optional[int]) -> List[Row]:
    """One ``revision_pared`` line per review round: from the round start to the last reviewer end."""
    lines = []
    reviewers = [lane for lane in lanes if lane["agent_type"] != IMPLEMENTER]
    for iteration in sorted({lane["iteration"] for lane in reviewers if lane["iteration"] is not None}):
        round_lanes = [lane for lane in reviewers if lane["iteration"] == iteration]
        starts = [lane["started_at"] for lane in round_lanes if lane["started_at"]]
        starts += [
            e["at"] for e in events
            if e["kind"] == board.TRACE_KIND_REVIEW_START and e["batch"] == batch and e["iteration"] == iteration
        ]
        ended = [lane["ended_at"] for lane in round_lanes]
        end = None if None in ended else max(ended)
        lines.append(make_line(
            meta, AGENT_WALL, iteration, stage=single, path_kind=PATH_COMPLETE,
            seconds=span_seconds(min(starts, default=None), end), tokens=token_fields(None),
            kind=KIND_WALL,
        ))
    return lines


def batch_export(conn: Any, job_id: str, batch: int, meta: Meta) -> Optional[Export]:
    """Build the lines of one batch; ``None`` when the database has nothing about it."""
    events = traces_query.fetch_job_events(conn, job_id)
    timeline = traces_query.job_timeline(conn, job_id)
    lanes = [lane for lane in agent_lanes(timeline, DELEGATED_TYPES) if lane["batch"] == batch]
    verdicts = latest_verdicts(events, batch)
    reviews = [e for e in events if e["kind"] == board.TRACE_KIND_REVIEW_START and e["batch"] == batch]
    stages = sorted({
        stage for stage in
        [e["stage"] for e in events if e["kind"] == board.TRACE_KIND_STAGE_SET and e["batch"] == batch]
        + [stage for lane in lanes for stage in lane["stages"]]
        + [stage for review in reviews for stage in review["detail"].get("stages") or []]
        + [key[1] for key in verdicts]
        if stage is not None
    })
    if not lanes and not stages:
        return None
    approved = human_approved_stages(events)
    meta = meta._replace(batch=batch, stages=stages)
    single = stages[0] if len(stages) == 1 else None
    lines = []
    for turn in delegation_turns(lanes, events):
        lane = turn["lane"]
        iteration = lane["iteration"] if lane["iteration"] is None else lane["iteration"] + turn["index"]
        verdict = verdicts.get((lane["agent_type"], single, iteration), (None, None))
        lines.append(turn_line(meta, turn, iteration, single, PATH_COMPLETE, verdict))
    if single is None:
        for (reviewer, stage, iteration), (result, confidence) in sorted(verdicts.items()):
            lines.append(make_line(
                meta, reviewer, iteration, stage=stage, path_kind=PATH_COMPLETE, seconds=None,
                tokens=token_fields(None), result=result, confidence=confidence,
                kind=KIND_VERDICT_LINE,
            ))
    lines += wall_lines(meta, lanes, events, batch, single)
    start, end = batch_interval(events, lanes, batch)
    waits, total = interval_total(timeline, start, end)
    totals = sum_token_fields([lane["tokens"] for lane in lanes])
    rounds = [lane["iteration"] for lane in lanes if lane["iteration"] is not None]
    rounds += [key[2] for key in verdicts] + [review["iteration"] for review in reviews]
    for stage in stages:
        stage_rounds = [key[2] for key in verdicts if key[1] == stage]
        lines.append(make_line(
            meta, AGENT_STAGE_TOTAL, max(stage_rounds, default=1), stage=stage, path_kind=PATH_COMPLETE,
            seconds=total if single else None, tokens=totals if single else token_fields(None),
            result=stage_result(verdicts, stage, approved), kind=KIND_TOTAL,
        ))
    lines.append(make_line(
        meta, AGENT_BATCH_TOTAL, max(rounds, default=1), stage=None, path_kind=PATH_COMPLETE,
        seconds=total, tokens=totals, kind=KIND_TOTAL,
    ))
    return Export(lines, BATCH_TITLE.format(batch, ", ".join(map(str, stages))),
                  batch_bullets(stages, verdicts, approved, total, totals["tokens"], waits))


def tokens_text(tokens: Optional[int]) -> str:
    """Format a token total for the report (``tokens no medidos`` when ``None``)."""
    return TOKENS_NOT_MEASURED if tokens is None else TOKENS_TEMPLATE.format(tokens)


def batch_bullets(stages: Sequence[int], verdicts: Dict, approved: Set[int], total: Optional[int],
                  tokens: Optional[int], waits: float) -> List[str]:
    """Bullets of the report template: total, stages, user wait and rejections."""
    rejections = rejections_by_stage(verdicts)
    per_stage = [
        STAGE_BULLET.format(
            stage, stage_result(verdicts, stage, approved) or NO_VERDICT, rejections.get(stage, 0))
        for stage in stages
    ]
    return [
        TOTAL_BULLET.format(format_seconds(total), tokens_text(tokens)),
        STAGES_BULLET + " · ".join(per_stage),
        WAIT_BULLET + (format_seconds(round(waits)) if waits else NO_WAIT),
        REJECTIONS_BULLET.format(sum(rejections.get(stage, 0) for stage in stages)),
    ]


def format_seconds(value: Optional[int]) -> str:
    """Format seconds for the report (``no medido`` when ``None``)."""
    return NOT_MEASURED if value is None else SECONDS_TEMPLATE.format(value)


def planner_export(conn: Any, job_id: str, meta: Meta) -> Optional[Export]:
    """Lines of the architect and the planner: batch 0, stages ``[0]``."""
    lanes = agent_lanes(traces_query.job_timeline(conn, job_id), tuple(traces_query.PLANNING_TYPES))
    if not lanes:
        return None
    meta = meta._replace(batch=traces_query.PLANNING_BATCH, stages=[PLANNING_STAGE])
    events = traces_query.fetch_job_events(conn, job_id)
    lines = counted_lines(meta, delegation_turns(lanes, events), PLANNING_STAGE, PATH_COMPLETE)
    return Export(lines, PLANNING_TITLE, [])


def direct_export(conn: Any, job_id: str, meta: Meta, result: Optional[str]) -> Optional[Export]:
    """Lines of a direct-path job: delegations plus ``directo_total``."""
    events = traces_query.fetch_job_events(conn, job_id)
    timeline = traces_query.job_timeline(conn, job_id)
    lanes = agent_lanes(timeline, DELEGATED_TYPES)
    if not lanes:
        return None
    meta = meta._replace(report=None, batch=None, stages=None)
    lines = counted_lines(meta, delegation_turns(lanes, events), None, PATH_DIRECT)
    start, end = batch_interval(events, lanes, None)
    job_starts = [e["at"] for e in events if e["kind"] == KIND_JOB_START]
    if job_starts:
        start = min(job_starts + ([start] if start else []))
    waits, total = interval_total(timeline, start, end)
    totals = sum_token_fields([lane["tokens"] for lane in lanes])
    lines.append(make_line(
        meta, AGENT_DIRECT_TOTAL, max((line["iteracion"] or 1) for line in lines), stage=None,
        path_kind=PATH_DIRECT, seconds=total, tokens=totals, result=result, kind=KIND_TOTAL,
    ))
    bullet = DIRECT_TOTAL_BULLET.format(format_seconds(total), tokens_text(totals["tokens"]))
    return Export(lines, DIRECT_TITLE, [bullet])


def table_row(line: Row, verdict_lines: Sequence[Row]) -> str:
    """Render one delegation or wall line as a row of the report table."""
    agent = line["agente"]
    if agent == AGENT_WALL:
        return ROW_TEMPLATE.format(
            line["iteracion"], WALL_LABEL, format_seconds(line["segundos"]), NO_VALUE, NO_VALUE, NO_VALUE)
    resumed = line.get("reanudado")
    tokens = NOT_MEASURED if line["tokens"] is None else str(line["tokens"])
    if resumed:
        tokens += " " + CONTEXT_NOTE
    uses = line[EXTRA_PREFIX + "tool_uses"]
    tools = NO_VALUE if uses is None or agent != IMPLEMENTER else str(uses)
    return ROW_TEMPLATE.format(
        line["iteracion"], agent + (RESUMED_SUFFIX if resumed else ""),
        format_seconds(line["segundos"]), tokens, tools, result_cell(line, verdict_lines))


def result_cell(line: Row, verdict_lines: Sequence[Row]) -> str:
    """Result column of a reviewer row: its verdict, or the verdict of each stage."""
    if line["agente"] == IMPLEMENTER:
        return NO_VALUE
    rounds = [
        verdict for verdict in verdict_lines
        if verdict["agente"] == line["agente"] and verdict["iteracion"] == line["iteracion"]
    ]
    if rounds:
        return " · ".join(
            VERDICT_CELL.format(v["etapa"], v["resultado"], confidence_suffix(v["confianza"])) for v in rounds)
    if line["resultado"] is None:
        return NO_VALUE
    return line["resultado"] + confidence_suffix(line["confianza"])


def confidence_suffix(confidence: Optional[float]) -> str:
    """Return `` (0.9)`` for a known confidence and the empty string otherwise."""
    return "" if confidence is None else CONFIDENCE_SUFFIX.format(confidence)


def render_markdown(export: Export) -> str:
    """Render the title, the table of the template and the bullets."""
    delegations = [line for line in export.lines if line[EXTRA_PREFIX + "kind"] in TABLE_KINDS]
    verdict_lines = [line for line in export.lines if line[EXTRA_PREFIX + "kind"] == KIND_VERDICT_LINE]
    delegations.sort(key=lambda line: (line["iteracion"] or 0, ROLE_ORDER.get(line["agente"], len(ROLE_ORDER))))
    rows = [table_row(line, verdict_lines) for line in delegations]
    parts = [export.title, "", *TABLE_HEADER, *rows, "", *export.bullets]
    return "\n".join(parts) + "\n"


def public_line(line: Row) -> Row:
    """Drop the table-only keys of a line."""
    return {key: value for key, value in line.items() if not key.startswith(EXTRA_PREFIX)}


def parse_own_line(raw: str, meta: Meta, path_kind: str) -> Optional[Row]:
    """Return the stored line when it belongs to this export, else ``None``.

    Only lines with ``fuente`` ``hooks``, ``hooks+manual`` or ``manual`` of the same plan, batch
    and path count as own; old lines without ``fuente`` and unparseable lines do not.

    Args:
        raw: One line of ``eventos.jsonl``.
        meta: Plan and batch of the current export.
        path_kind: ``camino`` of the current export.

    Returns:
        The parsed line, or ``None`` when it is not one of this export.
    """
    try:
        line = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(line, dict):
        return None
    own = (
        line.get(SOURCE_FIELD) in OWN_SOURCES and line.get("plan") == meta.plan
        and line.get("tanda") == meta.batch and line.get("camino") == path_kind
    )
    return line if own else None


def line_key(line: Row) -> Tuple[Any, ...]:
    """Identify a line inside one export.

    Args:
        line: A stored or new line.

    Returns:
        The tuple of agent, iteration and stage of the line.
    """
    return tuple(line.get(field) for field in LINE_KEY_FIELDS)


def merge_manual(line: Row, previous: Optional[Row]) -> Row:
    """Fill the ``null`` fields of a new line with the manual values of the line it replaces.

    Args:
        line: The new line computed from the traces.
        previous: The stored line of the same key, if any.

    Returns:
        The new line, with ``fuente`` ``hooks+manual`` when a manual value was kept (only if
        ``previous`` is a ``hooks+manual`` or ``manual`` line) and ``hooks`` otherwise.
    """
    if previous is None or previous.get(SOURCE_FIELD) not in HAND_SOURCES:
        return line
    merged = dict(line)
    kept = False
    for field, value in previous.items():
        if field != SOURCE_FIELD and merged.get(field) is None and value is not None:
            merged[field] = value
            kept = True
    merged[SOURCE_FIELD] = SOURCE_MIXED if kept else SOURCE_HOOKS
    return merged


def file_mode(path: str) -> int:
    """Return the mode of an existing file, or the default of a new one (``0o666`` minus the umask)."""
    if os.path.isfile(path):
        return stat.S_IMODE(os.stat(path).st_mode)
    umask = os.umask(0)
    os.umask(umask)
    return NEW_FILE_MODE & ~umask


def write_events(path: str, export: Export, meta: Meta, path_kind: str) -> None:
    """Replace this export's lines in ``eventos.jsonl`` atomically, keeping every other line."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    kept: List[str] = []
    previous: Dict[Tuple[Any, ...], Row] = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            for raw in handle.read().splitlines():
                own = parse_own_line(raw, meta, path_kind)
                if own is None:
                    kept.append(raw)
                else:
                    previous[line_key(own)] = own
    kept += [
        json.dumps(merge_manual(public_line(line), previous.pop(line_key(line), None)), ensure_ascii=False)
        for line in export.lines
    ]
    kept += [
        json.dumps(line, ensure_ascii=False) for line in previous.values()
        if line.get(SOURCE_FIELD) in HAND_SOURCES
    ]
    descriptor, temp_path = tempfile.mkstemp(prefix=EVENTS_FILE_NAME + ".", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write("\n".join(kept) + "\n")
        os.chmod(temp_path, file_mode(path))
        os.replace(temp_path, path)
    except OSError:
        os.unlink(temp_path)
        raise


def default_report(root: str, job_id: str) -> Optional[str]:
    """Return ``<yyyymmdd>_<id>`` from the latest local plan file ``<id>-<yyyymmdd>.md``, if any."""
    folder = os.path.join(root, traces_store.HARNESS_DIR_NAME, board.PLANS_DIR_NAME)
    try:
        name = board.latest_plan_name(folder, job_id)
    except OSError:
        return None
    if name is None:
        return None
    pattern = board.PLAN_FILE_PATTERN_TEMPLATE.format(job_id=re.escape(job_id))
    return REPORT_TEMPLATE.format(date=re.fullmatch(pattern, name).group(1), job_id=job_id)


def parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(description="Export the telemetry of a job to eventos.jsonl.")
    parser.add_argument("--root", default=os.getcwd(), help="Project root (default: current folder).")
    parser.add_argument("--id", required=True, help="Job id.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--batch", type=int, help="Batch number to export.")
    mode.add_argument("--planner", action="store_true", help="Export the architect and planner.")
    mode.add_argument("--direct", action="store_true", help="Export a direct-path job.")
    parser.add_argument("--telemetry-dir", help="Telemetry folder (default: $HARNESS_TELEMETRY_DIR).")
    parser.add_argument("--project", help="Project name (default: root folder name).")
    parser.add_argument("--report", help="Report name <yyyymmdd>_<id> (default: from the plan file).")
    parser.add_argument("--result", help="Result of the direct total (APROBADA, RECHAZADA, ESCALADO).")
    return parser.parse_args(argv)


def build_export(conn: Any, args: argparse.Namespace, meta: Meta) -> Tuple[Optional[Export], str]:
    """Build the export for the chosen mode and return it with its ``camino``."""
    if args.planner:
        return planner_export(conn, args.id, meta), PATH_COMPLETE
    if args.direct:
        return direct_export(conn, args.id, meta, args.result), PATH_DIRECT
    return batch_export(conn, args.id, args.batch, meta), PATH_COMPLETE


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the export; return 0, or 2 (message on stderr) when there is nothing to export."""
    args = parse_args(argv)
    root = os.path.abspath(args.root)
    db_path = os.path.join(root, traces_store.HARNESS_DIR_NAME, traces_store.DB_FILE_NAME)
    conn = trace_server.open_readonly(root)
    if conn is None:
        print(NO_DATABASE_MESSAGE.format(path=db_path), file=sys.stderr)
        return EXIT_ERROR
    telemetry = os.path.expanduser(
        args.telemetry_dir or os.environ.get(TELEMETRY_DIR_VARIABLE) or DEFAULT_TELEMETRY_DIR
    )
    project = args.project or os.path.basename(root)
    meta = Meta(
        project, args.id, args.report or default_report(root, args.id),
        os.path.join(telemetry, project, EVENTS_FILE_NAME), None, None,
        datetime.now(timezone.utc).strftime(DATE_FORMAT),
    )
    try:
        export, path_kind = build_export(conn, args, meta)
    except sqlite3.Error as error:
        print(READ_ERROR_MESSAGE.format(path=db_path, detail=error), file=sys.stderr)
        return EXIT_ERROR
    finally:
        conn.close()
    if export is None:
        print(NO_JOB_MESSAGE.format(job=args.id), file=sys.stderr)
        return EXIT_ERROR
    meta = meta._replace(batch=export.lines[0]["tanda"])
    try:
        write_events(meta.path, export, meta, path_kind)
    except OSError as error:
        print(WRITE_ERROR_MESSAGE.format(path=meta.path, detail=error), file=sys.stderr)
        return EXIT_ERROR
    print(render_markdown(export), end="")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
