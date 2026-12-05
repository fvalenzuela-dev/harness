"""Structural checks for the orchestrator skills: frontmatter, moved rules and valid references."""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
FRONTMATTER_PATTERN = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
MARKDOWN_LINK_PATTERN = re.compile(r"\]\((?!https?://|#|mailto:)([^)#\s]+)")
REPO_PATH_PATTERN = re.compile(r"`((?:agents|skills|commands)/[\w./-]+\.md)`")
COMBINATION_TABLE_HEADER_PATTERN = re.compile(r"\|\s*Situación\s*\|\s*Acción\s*\|")

NEW_SKILLS = ["batch-flow"]

MOVED_RULES = {
    "batch-flow": [
        "plan-path",
        "gh pr list",
        "SendMessage",
        "revisión <k>:",
        "Plan cambió:",
        "board.py combine",
        "next-k",
        "overlap-check",
        "diff-check",
        "--scope",
        "base siguiente",
        "telemetry_export.py",
        "architect-howard",
        "antes de cualquier `stage-set … returned`",
        "`stage-set … returned` también para las etapas de tercer rechazo",
        "nunca las de `return` ni las ya aprobadas",
        "`decision: \"pause\"` que tienen algún `RECHAZADA`",
        "`pause.detail` la marca como `etapa N: three_rejections`",
        "`stages[].reasons`",
        "ruta **absoluta**",
        "${CLAUDE_PLUGIN_ROOT}/board/board.py",
        "`rejection_base`",
        "nunca entra en la pausa",
        "Nunca se trabaja sobre una protegida",
        "Cierra el trabajo con `close`",
        "un `implementer` nuevo",
        "o sus respuestas cambian la propuesta",
        "`✅ Aprobada` en el plan",
        "`🔁 Devuelta` en el plan",
        "`🔍 En revisión` en el plan",
    ],
}


def read_skill(name: str) -> str:
    """Return the text of a skill, failing with a clear message when it does not exist."""
    path = SKILLS_DIR / name / "SKILL.md"
    assert path.is_file(), f"missing skill file: {path}"
    return path.read_text(encoding="utf-8")


def parse_frontmatter(text: str) -> dict:
    """Parse the flat ``key: value`` frontmatter of a skill."""
    match = FRONTMATTER_PATTERN.match(text)
    assert match, "missing frontmatter"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


@pytest.mark.parametrize("name", NEW_SKILLS)
def test_skill_frontmatter_has_name_of_its_folder_and_a_description(name):
    fields = parse_frontmatter(read_skill(name))

    assert fields.get("name") == name
    assert fields.get("description")


@pytest.mark.parametrize("name", NEW_SKILLS)
def test_skill_description_says_when_to_load_it(name):
    description = parse_frontmatter(read_skill(name))["description"]

    assert "Cargar" in description


@pytest.mark.parametrize(
    ("name", "marker"),
    [(name, marker) for name, markers in MOVED_RULES.items() for marker in markers],
)
def test_moved_rule_marker_exists_in_its_destination(name, marker):
    text = read_skill(name)

    assert marker in text


@pytest.mark.parametrize("name", NEW_SKILLS)
def test_skill_references_point_to_existing_files(name):
    path = SKILLS_DIR / name / "SKILL.md"
    text = read_skill(name)

    links = [(path.parent / target).resolve() for target in MARKDOWN_LINK_PATTERN.findall(text)]
    repo_paths = [REPO_ROOT / target for target in REPO_PATH_PATTERN.findall(text)]

    missing = [str(target) for target in links + repo_paths if not target.exists()]
    assert missing == []


def test_batch_flow_does_not_copy_the_combination_table():
    text = read_skill("batch-flow")

    assert COMBINATION_TABLE_HEADER_PATTERN.search(text) is None
