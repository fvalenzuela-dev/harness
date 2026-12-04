"""End-to-end tests for the ``capture_trace`` hook script and its ``hooks.json`` registration.

The script runs in a subprocess exactly as Claude Code runs it (``python3 -I -S``) with the
payload on ``stdin``; the registration tests protect the security hooks from edits.
"""

import json
import os
import sqlite3
import subprocess
import sys

import pytest

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPOSITORY_ROOT, "hooks", "scripts", "capture_trace.py")
HOOKS_JSON_PATH = os.path.join(REPOSITORY_ROOT, "hooks", "hooks.json")
SUCCESS_EXIT_CODE = 0
SCRIPT_NAME = "capture_trace.py"
HOOK_TIMEOUT_SECONDS = 5
ASYNC_EVENTS = ("PostToolUse", "PostToolUseFailure", "Stop", "SubagentStop", "SessionEnd")
SYNC_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "SubagentStart")
CAPTURED_EVENTS = ASYNC_EVENTS + SYNC_EVENTS
SECURITY_COMMAND_TEMPLATE = 'python3 "${{CLAUDE_PLUGIN_ROOT}}/hooks/scripts/{name}"'
ORIGINAL_GROUPS = {
    "SessionStart": {
        "matcher": "startup",
        "hooks": [
            {
                "type": "command",
                "command": SECURITY_COMMAND_TEMPLATE.format(name="check_plugin_update.py"),
                "timeout": 10,
            }
        ],
    },
    "PreToolUse": {
        "matcher": "*",
        "hooks": [
            {
                "type": "command",
                "command": SECURITY_COMMAND_TEMPLATE.format(name="protect_secrets.py"),
                "timeout": 10,
            },
            {
                "type": "command",
                "command": SECURITY_COMMAND_TEMPLATE.format(name="block_remote_databases.py"),
                "timeout": 10,
            },
        ],
    },
}


def run_hook(stdin_text, root, extra_env=None):
    env = {"PATH": os.environ.get("PATH", ""), "CLAUDE_PROJECT_DIR": str(root)}
    env.update(extra_env or {})
    return subprocess.run(
        [sys.executable, "-I", "-S", SCRIPT_PATH],
        input=stdin_text, capture_output=True, text=True, env=env, timeout=30,
    )


def payload(event, **fields):
    body = {"session_id": "s1", "cwd": "/unused", "hook_event_name": event}
    body.update(fields)
    return json.dumps(body)


def load_hooks():
    with open(HOOKS_JSON_PATH, encoding="utf-8") as handle:
        return json.load(handle)["hooks"]


@pytest.fixture
def root(tmp_path):
    project = tmp_path / "project"
    (project / ".harness").mkdir(parents=True)
    return project


def test_script_records_a_tool_call_end_to_end_with_no_output(root):
    pre = payload("PreToolUse", tool_name="Bash", tool_use_id="t1", tool_input={"command": "echo hi"})
    post = payload(
        "PostToolUse", tool_name="Bash", tool_use_id="t1",
        tool_input={"command": "echo hi"}, tool_response={"stdout": "hi"},
    )

    first = run_hook(pre, root)
    second = run_hook(post, root)

    assert (first.returncode, first.stdout, first.stderr) == (SUCCESS_EXIT_CODE, "", "")
    assert (second.returncode, second.stdout, second.stderr) == (SUCCESS_EXIT_CODE, "", "")
    conn = sqlite3.connect(str(root / ".harness" / "traces.db"))
    stored = conn.execute("SELECT status, tool_name, agent_id FROM tool_calls").fetchall()
    conn.close()
    assert stored == [("ok", "Bash", "main:s1")]


@pytest.mark.parametrize(
    "stdin_text",
    ["", "not json", "[]", payload("Mystery"), payload("SessionStart", source="startup")],
)
def test_script_stays_silent_and_exits_zero_for_any_input(root, stdin_text):
    result = run_hook(stdin_text, root)

    assert result.returncode == SUCCESS_EXIT_CODE
    assert result.stdout == ""


def test_script_without_harness_folder_creates_nothing(tmp_path):
    project = tmp_path / "plain"
    project.mkdir()

    result = run_hook(payload("SessionStart", source="startup"), project)

    assert result.returncode == SUCCESS_EXIT_CODE
    assert result.stdout == ""
    assert list(project.iterdir()) == []


def test_script_with_traces_off_writes_nothing(root):
    result = run_hook(payload("SessionStart", source="startup"), root, {"HARNESS_TRACES": "off"})

    assert result.returncode == SUCCESS_EXIT_CODE
    assert not (root / ".harness" / "traces.db").exists()


def test_existing_hook_entries_are_unchanged_and_still_first():
    hooks = load_hooks()

    assert hooks["SessionStart"][0] == ORIGINAL_GROUPS["SessionStart"]
    assert hooks["PreToolUse"][0] == ORIGINAL_GROUPS["PreToolUse"]


def trace_hooks(event):
    return [h for g in load_hooks().get(event, []) for h in g["hooks"] if SCRIPT_NAME in h["command"]]


@pytest.mark.parametrize("event", CAPTURED_EVENTS)
def test_every_captured_event_registers_the_trace_hook_once(event):
    found = trace_hooks(event)

    assert len(found) == 1
    assert "python3 -I -S" in found[0]["command"]
    assert "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/capture_trace.py" in found[0]["command"]


@pytest.mark.parametrize("event", ASYNC_EVENTS)
def test_events_that_do_not_need_to_block_run_async(event):
    assert [hook.get("async") for hook in trace_hooks(event)] == [True]


@pytest.mark.parametrize("event", SYNC_EVENTS)
def test_the_other_events_run_sync_with_a_five_second_timeout(event):
    found = trace_hooks(event)

    assert [hook.get("async") for hook in found] == [None]
    assert [hook.get("timeout") for hook in found] == [HOOK_TIMEOUT_SECONDS]
