"""Unit tests for the ``dashboard`` command of ``board.py``.

Every test runs ``board.main`` against a temporary project folder. The command
must publish the plugin dashboard as ``.harness/index.html``, print the command
that serves only that folder on ``127.0.0.1`` and never touch ``board.json``.
"""

import shlex
from pathlib import Path

import pytest

import board
from board_support import board_path, run

INVALID_USAGE_EXIT_CODE = 2
SUCCESS_EXIT_CODE = 0
DASHBOARD_SOURCE = Path(__file__).resolve().parent.parent / "board" / "dashboard.html"
DEFAULT_PORT = 8765
CUSTOM_PORT = 9000
LOW_PORT = 80
HIGH_PORT = 65536
MIN_VALID_PORT = 1024
MAX_VALID_PORT = 65535
SERVER_PREFIX = ["python3", "-I", "-u", "-m", "http.server"]
PORT_INDEX = len(SERVER_PREFIX)
STALE_INDEX = "<html>old dashboard</html>"
EXISTING_BOARD = '{"schema_version": 1, "jobs": []}\n'


def index_path(root):
    return root / ".harness" / "index.html"


def serve_command(output):
    """Return the printed server command, the first line of the output."""
    return output.splitlines()[0]


def test_dashboard_creates_harness_folder_and_copies_the_plugin_dashboard(tmp_path):
    exit_code = run(tmp_path, "dashboard")

    assert exit_code == SUCCESS_EXIT_CODE
    assert index_path(tmp_path).read_bytes() == DASHBOARD_SOURCE.read_bytes()


def test_dashboard_replaces_an_old_index_with_the_plugin_version(tmp_path):
    index_path(tmp_path).parent.mkdir()
    index_path(tmp_path).write_text(STALE_INDEX, encoding="utf-8")

    exit_code = run(tmp_path, "dashboard")

    assert exit_code == SUCCESS_EXIT_CODE
    assert index_path(tmp_path).read_bytes() == DASHBOARD_SOURCE.read_bytes()


def test_dashboard_excludes_harness_folder_from_git_once(tmp_path):
    (tmp_path / ".git").mkdir()

    first_exit_code = run(tmp_path, "dashboard")
    second_exit_code = run(tmp_path, "dashboard")

    assert (first_exit_code, second_exit_code) == (SUCCESS_EXIT_CODE, SUCCESS_EXIT_CODE)
    exclude = (tmp_path / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert exclude.splitlines().count(".harness/") == 1


def test_dashboard_without_git_folder_still_succeeds(tmp_path):
    exit_code = run(tmp_path, "dashboard")

    assert exit_code == SUCCESS_EXIT_CODE
    assert not (tmp_path / ".git").exists()


def test_dashboard_prints_server_command_serving_only_harness_on_loopback(tmp_path, capsys):
    exit_code = run(tmp_path, "dashboard")

    assert exit_code == SUCCESS_EXIT_CODE
    command = shlex.split(serve_command(capsys.readouterr().out))
    assert command[:PORT_INDEX] == SERVER_PREFIX
    assert command[PORT_INDEX] == str(DEFAULT_PORT)
    assert command[command.index("--bind") + 1] == "127.0.0.1"
    assert command[command.index("--directory") + 1] == str(tmp_path / ".harness")


def test_dashboard_quotes_a_harness_path_with_spaces(tmp_path, capsys):
    root = tmp_path / "my project"
    root.mkdir()

    exit_code = run(root, "dashboard")

    assert exit_code == SUCCESS_EXIT_CODE
    command = shlex.split(serve_command(capsys.readouterr().out))
    assert command[command.index("--directory") + 1] == str(root / ".harness")


def test_dashboard_prints_the_url_with_the_default_port(tmp_path, capsys):
    exit_code = run(tmp_path, "dashboard")

    assert exit_code == SUCCESS_EXIT_CODE
    assert "http://127.0.0.1:%d/" % DEFAULT_PORT in capsys.readouterr().out.splitlines()


def test_dashboard_with_custom_port_uses_it_in_command_and_url(tmp_path, capsys):
    exit_code = run(tmp_path, "dashboard", "--port", str(CUSTOM_PORT))

    lines = capsys.readouterr().out.splitlines()
    assert exit_code == SUCCESS_EXIT_CODE
    assert shlex.split(lines[0])[PORT_INDEX] == str(CUSTOM_PORT)
    assert "http://127.0.0.1:%d/" % CUSTOM_PORT in lines


def test_dashboard_with_port_below_range_fails_without_creating_anything(tmp_path, capsys):
    exit_code = run(tmp_path, "dashboard", "--port", str(LOW_PORT))

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "1024" in capsys.readouterr().err
    assert not (tmp_path / ".harness").exists()


@pytest.mark.parametrize("port", [MIN_VALID_PORT, MAX_VALID_PORT])
def test_dashboard_accepts_the_exact_port_limits(tmp_path, capsys, port):
    exit_code = run(tmp_path, "dashboard", "--port", str(port))

    assert exit_code == SUCCESS_EXIT_CODE
    assert "http://127.0.0.1:%d/" % port in capsys.readouterr().out.splitlines()


def test_dashboard_with_port_above_range_fails(tmp_path, capsys):
    exit_code = run(tmp_path, "dashboard", "--port", str(HIGH_PORT))

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "65535" in capsys.readouterr().err


def test_dashboard_with_non_numeric_port_fails(tmp_path, capsys):
    exit_code = run(tmp_path, "dashboard", "--port", "abc")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "--port" in capsys.readouterr().err
    assert not (tmp_path / ".harness").exists()


def test_dashboard_does_not_create_board_json(tmp_path):
    exit_code = run(tmp_path, "dashboard")

    assert exit_code == SUCCESS_EXIT_CODE
    assert index_path(tmp_path).is_file()
    assert not board_path(tmp_path).exists()


def test_dashboard_does_not_modify_an_existing_board_json(tmp_path):
    board_path(tmp_path).parent.mkdir()
    board_path(tmp_path).write_text(EXISTING_BOARD, encoding="utf-8")

    exit_code = run(tmp_path, "dashboard")

    assert exit_code == SUCCESS_EXIT_CODE
    assert index_path(tmp_path).is_file()
    assert board_path(tmp_path).read_text(encoding="utf-8") == EXISTING_BOARD


def test_dashboard_reports_a_missing_plugin_dashboard_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(board, "DASHBOARD_SOURCE_PATH", str(tmp_path / "missing.html"))

    exit_code = run(tmp_path, "dashboard")

    assert exit_code == INVALID_USAGE_EXIT_CODE
    assert "dashboard" in capsys.readouterr().err
    assert not index_path(tmp_path).exists()
