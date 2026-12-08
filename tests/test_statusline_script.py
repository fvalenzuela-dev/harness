"""Functional tests for the bundled status line script.

Each test runs ``statusline/statusline.sh`` with a JSON payload on stdin, as
Claude Code does, and checks the rendered segments. Requires bash and jq.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPOSITORY_ROOT, "statusline", "statusline.sh")
RED = "\033[31m"
YELLOW = "\033[33m"
GREEN = "\033[32m"
DAY_SECONDS = 86400
HOUR_SECONDS = 3600

CONFIG_DIR_VARIABLE = "CLAUDE_CONFIG_DIR"
INSTALLED_PLUGINS_RELATIVE_PATH = os.path.join("plugins", "installed_plugins.json")
HARNESS_PLUGIN_KEY = "harness@harness-marketplace"

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="jq is not installed")


@pytest.fixture(autouse=True)
def isolated_config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the config directory at an empty folder so the real install is never read."""
    config_dir = tmp_path / "isolated-config"
    config_dir.mkdir()
    monkeypatch.setenv(CONFIG_DIR_VARIABLE, str(config_dir))
    return config_dir


def write_installed_plugins(config_dir: Path, content: str) -> None:
    """Write ``content`` as the plugin registry inside ``config_dir``."""
    path = config_dir / INSTALLED_PLUGINS_RELATIVE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def run_script(payload: dict) -> subprocess.CompletedProcess[str]:
    """Run the status line script with ``payload`` on stdin and return the process result."""
    return subprocess.run(
        ["bash", SCRIPT_PATH],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
    )


def render(payload: dict) -> str:
    result = run_script(payload)
    assert result.returncode == 0, result.stderr
    return result.stdout


def make_repository(tmp_path, branch):
    repository = tmp_path / "my-project"
    repository.mkdir()
    subprocess.run(["git", "init", "-q", "-b", branch, str(repository)], check=True)
    return str(repository)


def full_payload(directory, context=42, five_hour=12.4, seven_day=55.6):
    now = int(time.time())
    return {
        "model": {"display_name": "Opus"},
        "workspace": {"current_dir": directory},
        "context_window": {"used_percentage": context},
        "cost": {"total_cost_usd": 1.5},
        "rate_limits": {
            "five_hour": {"used_percentage": five_hour, "resets_at": now + 2 * HOUR_SECONDS + 600},
            "seven_day": {"used_percentage": seven_day, "resets_at": now + 3 * DAY_SECONDS + 4 * HOUR_SECONDS + 60},
        },
    }


def test_renders_every_segment(tmp_path):
    directory = make_repository(tmp_path, "feature-x")

    output = render(full_payload(directory))

    assert "✨ Opus" in output
    assert "📁 my-project" in output
    assert "🌿 feature-x" in output
    assert "🧠 42%" in output
    assert "💰 $1.50" in output
    assert "5h " + GREEN + "12%" in output
    assert "↻ 2h 10m" in output or "↻ 2h 9m" in output
    assert "7d " + GREEN + "56%" in output
    assert "↻ 3d 4h" in output


@pytest.mark.parametrize(
    ("context", "color"),
    [(95, RED), (90, RED), (89, YELLOW), (70, YELLOW), (69, GREEN), (10, GREEN)],
)
def test_context_color_follows_the_thresholds(tmp_path, context, color):
    output = render(full_payload(str(tmp_path), context=context))

    assert color + "🧠 " + str(context) + "%" in output


def test_missing_rate_limits_render_a_dash(tmp_path):
    payload = full_payload(str(tmp_path))
    del payload["rate_limits"]

    output = render(payload)

    assert "5h \033[2m—" in output
    assert "7d \033[2m—" in output


def test_a_folder_outside_git_renders_a_dash_as_branch(tmp_path):
    output = render(full_payload(str(tmp_path)))

    assert "🌿 —" in output


def test_a_reset_in_the_past_says_now(tmp_path):
    payload = full_payload(str(tmp_path))
    payload["rate_limits"]["five_hour"]["resets_at"] = int(time.time()) - 10

    output = render(payload)

    assert "↻ ya" in output


def test_a_reset_under_an_hour_shows_minutes(tmp_path):
    payload = full_payload(str(tmp_path))
    payload["rate_limits"]["five_hour"]["resets_at"] = int(time.time()) + 25 * 60 + 50

    output = render(payload)

    assert "↻ 25m" in output


def test_empty_payload_uses_defaults():
    output = render({})

    assert "✨ Claude" in output
    assert "🧠 0%" in output
    assert "💰 $0.00" in output


def installed_plugins_json(version: str) -> str:
    """Return a plugin registry JSON with harness installed at ``version``."""
    return json.dumps({"plugins": {HARNESS_PLUGIN_KEY: [{"scope": "user", "version": version}]}})


def test_shows_the_installed_harness_version(isolated_config_dir):
    write_installed_plugins(isolated_config_dir, installed_plugins_json("1.2.3"))

    output = render({})

    assert "🧰 harness 1.2.3" in output


def test_omits_the_version_when_the_file_is_missing():
    result = run_script({})

    assert result.returncode == 0
    assert "harness" not in result.stdout
    assert result.stderr == ""


def test_omits_the_version_when_the_file_is_invalid_json(isolated_config_dir):
    write_installed_plugins(isolated_config_dir, "{not json")

    result = run_script({})

    assert result.returncode == 0
    assert "harness" not in result.stdout
    assert result.stderr == ""


def test_omits_the_version_when_harness_is_not_installed(isolated_config_dir):
    write_installed_plugins(isolated_config_dir, json.dumps({"plugins": {}}))

    result = run_script({})

    assert result.returncode == 0
    assert "harness" not in result.stdout
    assert result.stderr == ""


def test_falls_back_to_home_when_the_config_dir_is_not_set(tmp_path, monkeypatch):
    home = tmp_path / "home"
    write_installed_plugins(home / ".claude", installed_plugins_json("4.5.6"))
    monkeypatch.delenv(CONFIG_DIR_VARIABLE)
    monkeypatch.setenv("HOME", str(home))

    output = render({})

    assert "🧰 harness 4.5.6" in output


ANSI_PATTERN = re.compile(r"\033\[[0-9;]*m")
LINE_COUNT = 2


def plain_lines(output: str) -> list[str]:
    """Return the output lines with ANSI color codes removed."""
    return ANSI_PATTERN.sub("", output).splitlines()


def test_prints_exactly_two_lines(tmp_path):
    output = render(full_payload(str(tmp_path)))

    assert len(plain_lines(output)) == LINE_COUNT


def test_first_line_has_version_model_project_and_branch_in_order(tmp_path, isolated_config_dir):
    write_installed_plugins(isolated_config_dir, installed_plugins_json("1.2.3"))
    directory = make_repository(tmp_path, "feature-x")

    first_line = plain_lines(render(full_payload(directory)))[0]

    assert first_line == "🧰 harness 1.2.3 │ ✨ Opus │ 📁 my-project │ 🌿 feature-x"


def test_second_line_has_context_cost_and_limits_in_order(tmp_path):
    second_line = plain_lines(render(full_payload(str(tmp_path))))[1]

    assert re.fullmatch(r"🧠 42% │ 💰 \$1\.50 │ ⏳ 5h 12% ↻ .+ │ 📅 7d 56% ↻ .+", second_line)


def test_first_line_starts_with_the_model_when_there_is_no_version(tmp_path):
    directory = make_repository(tmp_path, "feature-x")

    lines = plain_lines(render(full_payload(directory)))

    assert lines[0] == "✨ Opus │ 📁 my-project │ 🌿 feature-x"
    assert len(lines) == LINE_COUNT
