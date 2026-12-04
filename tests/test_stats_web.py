"""Structural tests for the "Estadísticas" tab of the board: ``board/stats.js`` and its panel in ``dashboard.html``.

There is no JavaScript runner in the project, so the sources are read as text (same approach and
helpers as ``test_traces_web``). The numeric keys that need a Spanish label are taken from the real
output of ``traces_stats`` over a seeded database, so a new key breaks the test until it is labelled.
"""

import re

import pytest
import trace_server
import traces_stats
import traces_store
from test_dashboard_html import function_body, label_map_keys
from test_traces_web import (
    ABSOLUTE_URL,
    BOARD_DIR,
    DASHBOARD_PATH,
    DECLARATION_KEYWORDS,
    DYNAMIC_IMPORT,
    ENGLISH_UI_WORDS,
    HTML_INJECTION_APIS,
    IIFE_CLOSING,
    IIFE_OPENING,
    PAGE_HELPERS,
    SVG_NAMESPACE,
    TRACES_PATH,
    read_source,
)
from traces_support import JOB, SESSION, add_agent, add_event, add_tool, add_verdict, at

STATS_PATH = BOARD_DIR / "stats.js"
SHARED_NAMES = ("svg", "getJson", "formatDuration", "formatCount")
TAB_EVENT_CONSTANT = re.compile(r'const EVENT_TAB_SHOWN = "([^"]+)";')
NO_DATA_CONSTANT = re.compile(r'const TEXT_NO_DATA = "Sin datos";')


def read_stats() -> str:
    return read_source(STATS_PATH)


def numeric_keys(value, found=None):
    """Collect every key whose value is a number or ``None`` in a nested stats payload."""
    found = set() if found is None else found
    if isinstance(value, dict):
        for key, item in value.items():
            if item is None or (isinstance(item, (int, float)) and not isinstance(item, bool)):
                found.add(key)
            numeric_keys(item, found)
    elif isinstance(value, list):
        for item in value:
            numeric_keys(item, found)
    return found


@pytest.fixture
def seeded_payloads(tmp_path):
    (tmp_path / ".harness").mkdir()
    conn = traces_store.open_store(str(tmp_path))
    add_event(conn, "job_start", 0, JOB, detail={"title": "T", "branch": "b"})
    traces_store.upsert_session(conn, SESSION, started_at=at(0))
    add_agent(conn, "main:" + SESSION, "orchestrator", 0, None, None, (1, 1, 1, 1, 1, 1))
    add_agent(conn, "impl", "implementer", 10, 50, JOB, (1, 1, 1, 1, 1, 1))
    add_tool(conn, "t1", "impl", JOB, "Bash", 11, 12, "ok")
    add_tool(conn, "t2", "impl", JOB, "Bash", 13, 14, "error")
    add_event(conn, "review_start", 60, JOB, batch=1, iteration=1, detail={"stages": [1]})
    add_verdict(conn, 70, JOB, 1, "RECHAZADA")
    add_event(conn, "pause", 80, JOB, detail={"reason": "x"})
    add_event(conn, "resume", 90, JOB, actor="human", detail={"decision": "approve"})
    payloads = (traces_stats.job_stats(conn, JOB, now=at(200)), traces_stats.overall_stats(conn, now=at(200)))
    conn.close()
    return payloads


def test_stats_file_exists_and_is_not_empty():
    assert read_stats().strip() != ""


def test_never_injects_html():
    text = read_stats()

    assert text != ""
    assert [api for api in HTML_INJECTION_APIS if api in text] == []


def test_references_no_external_resources_besides_the_svg_namespace():
    text = read_stats().replace(SVG_NAMESPACE, "")

    assert text != ""
    assert ABSOLUTE_URL.search(text) is None
    assert DYNAMIC_IMPORT.search(text) is None


def test_asks_only_relative_api_routes():
    text = read_stats()
    routes = re.findall(r"^const API_[A-Z_]+ = (.+?);$", text, re.MULTILINE)

    assert len(routes) >= 3
    assert all(route.startswith('"/api/') for route in routes)
    assert "fetch(" not in text


def test_is_one_iife_that_declares_nothing_global():
    text = read_stats()
    before_iife = text.partition(IIFE_OPENING)[0]

    assert text != ""
    assert IIFE_OPENING in text
    assert IIFE_CLOSING.search(text) is not None
    assert DECLARATION_KEYWORDS.search(re.sub(r"/\*.*?\*/", "", before_iife, flags=re.DOTALL)) is None


def test_reuses_page_and_traces_helpers_instead_of_redefining_them():
    text = read_stats()

    redefined = [name for name in PAGE_HELPERS + SHARED_NAMES if re.search(rf"function {name}\(", text)]

    assert text != ""
    assert redefined == []
    assert "window.harnessShared" in text


def test_traces_js_shares_its_helpers_and_announces_the_tab():
    traces = read_source(TRACES_PATH)
    shared = re.search(r"window\.harnessShared = \{(.*?)\};", traces, re.DOTALL)

    assert shared is not None
    assert all(re.search(rf"\b{name}\b", shared.group(1)) for name in SHARED_NAMES)
    assert "AGENT_TYPE_LABELS" in shared.group(1) and "TEXT_SHARED" in shared.group(1)
    assert "dispatchEvent(" in function_body(traces, "showTab")


def test_listens_to_the_same_tab_event_that_traces_js_announces():
    traces_event = TAB_EVENT_CONSTANT.search(read_source(TRACES_PATH))
    stats_event = TAB_EVENT_CONSTANT.search(read_stats())

    assert traces_event is not None and stats_event is not None
    assert traces_event.group(1) == stats_event.group(1)
    assert "addEventListener(EVENT_TAB_SHOWN" in read_stats()


def test_dashboard_loads_stats_js_after_traces_js_and_drops_the_placeholder():
    text = read_source(DASHBOARD_PATH)
    panel = re.search(r'id="panel-stats".*?\n</div>', text, re.DOTALL).group(0)
    ids = re.findall(r'getElementById\("([\w-]+)"\)', read_stats())

    assert re.search(r'<script src="traces\.js"></script>\s*<script src="stats\.js"></script>', text)
    assert "próximamente" not in panel
    assert ids != []
    assert [name for name in ids if f'id="{name}"' not in panel] == []


def test_every_numeric_key_of_the_api_has_a_spanish_label_and_a_format(seeded_payloads):
    text = read_stats()
    keys = set().union(*(numeric_keys(payload) for payload in seeded_payloads))
    labels = set(label_map_keys(text, "STAT_LABELS"))

    assert "tokens" in keys and "median_seconds" in keys and "avg_rejections_per_stage" in keys
    assert sorted(keys - labels) == []
    assert set(label_map_keys(text, "STAT_FORMATS")) == labels


def test_null_values_show_no_data_instead_of_zero():
    text = read_stats()
    body = function_body(text, "valueText")

    assert NO_DATA_CONSTANT.search(text) is not None
    assert "TEXT_NO_DATA" in body
    assert body.index("TEXT_NO_DATA") < body.index("STAT_FORMATS")
    assert re.search(r"=== null|== null", body) is not None


def test_marks_the_orchestrator_as_shared_with_the_session():
    text = read_stats()

    assert "TEXT_SHARED" in function_body(text, "agentLabel")
    assert 'ORCHESTRATOR_TYPE = "orchestrator"' in text


def test_has_no_english_interface_words():
    text = read_stats()

    assert text != ""
    assert [word for word in ENGLISH_UI_WORDS if re.search(rf"\b{word}\b", text)] == []


def test_every_declared_constant_is_used():
    text = read_stats()
    names = re.findall(r"^const ([A-Z][A-Z_]+) =", text, re.MULTILINE)

    unused = [name for name in names if len(re.findall(rf"\b{name}\b", text)) < 2]

    assert names != []
    assert unused == []


def test_server_whitelist_serves_the_real_stats_js(tmp_path):
    served = trace_server.resolve_static("/stats.js", str(tmp_path), str(BOARD_DIR))

    assert served == str(STATS_PATH.resolve())
