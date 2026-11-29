"""Structural tests for ``board/dashboard.html``.

The dashboard is a single self-contained file, so these tests read it as
text. The helper returns an empty string when the file does not exist, which
makes every missing-file failure an assertion failure instead of an I/O error.
Labels are checked against the constants of ``board.py`` so adding a phase,
status, pause reason or verdict without a label fails here.
"""

import re
from pathlib import Path

import board

DASHBOARD_PATH = Path(__file__).resolve().parent.parent / "board" / "dashboard.html"
EXTERNAL_URL_ATTRIBUTE = re.compile(r"""\b(?:src|href)\s*=\s*["']\s*(?:https?:)?//""", re.IGNORECASE)
EXTERNAL_CSS_IMPORT = re.compile(r"""@import|url\(\s*["']?\s*(?:https?:)?//""", re.IGNORECASE)
EXTERNAL_FETCH = re.compile(r"""fetch\(\s*["'`]\s*(?:https?:)?//""", re.IGNORECASE)
FETCH_BOARD = re.compile(r"fetch\(", re.IGNORECASE)
HTML_INJECTION_APIS = ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write")
ENGLISH_UI_WORDS = ("Loading", "Error", "Waiting")
POLL_INTERVAL_MS = "3000"
ALL_LABELLED_VALUES = (
    board.STAGE_STATUSES
    + (
        board.PHASE_PLANNING,
        board.PHASE_IMPLEMENTING,
        board.PHASE_REVIEWING,
        board.PHASE_WAITING_HUMAN,
        board.PHASE_DONE,
        board.PHASE_STOPPED,
    )
    + board.PAUSE_REASONS
    + board.VERDICT_RESULTS
    + board.JOB_PATHS
)


def read_dashboard() -> str:
    """Return the dashboard text, or an empty string if the file is missing."""
    if not DASHBOARD_PATH.is_file():
        return ""
    return DASHBOARD_PATH.read_text(encoding="utf-8")


def test_dashboard_file_exists_and_is_not_empty():
    assert read_dashboard().strip() != ""


def test_declares_spanish_language():
    assert 'lang="es"' in read_dashboard()


def test_references_no_external_resources():
    text = read_dashboard()

    assert text != ""
    assert EXTERNAL_URL_ATTRIBUTE.search(text) is None
    assert EXTERNAL_CSS_IMPORT.search(text) is None
    assert EXTERNAL_FETCH.search(text) is None


def test_fetches_board_json_without_cache():
    text = read_dashboard()

    assert FETCH_BOARD.search(text) is not None
    assert board.BOARD_FILE_NAME in text
    assert "no-store" in text


def test_polls_every_three_seconds():
    assert POLL_INTERVAL_MS in read_dashboard()


def test_every_value_of_board_py_has_a_label():
    text = read_dashboard()

    missing = [value for value in ALL_LABELLED_VALUES if f'"{value}":' not in text]

    assert text != ""
    assert missing == []


def test_never_injects_html():
    text = read_dashboard()

    found = [api for api in HTML_INJECTION_APIS if api in text]

    assert text != ""
    assert found == []


def test_paints_file_contents_with_text_content():
    assert "textContent" in read_dashboard()


def test_has_no_english_interface_words():
    text = read_dashboard()

    found = [word for word in ENGLISH_UI_WORDS if re.search(rf"\b{word}\b", text)]

    assert text != ""
    assert found == []


def test_supports_light_and_dark_themes_and_small_screens():
    text = read_dashboard()

    assert "prefers-color-scheme: dark" in text
    assert "name=\"viewport\"" in text
    assert "@media" in text
