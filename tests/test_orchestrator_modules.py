"""Structural checks for the orchestrator skills: frontmatter, moved rules and valid references."""

import re
from pathlib import Path
from typing import List

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
FRONTMATTER_PATTERN = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
MARKDOWN_LINK_PATTERN = re.compile(r"\]\((?!https?://|#|mailto:)([^)#\s]+)")
REPO_PATH_PATTERN = re.compile(r"`((?:agents|skills|commands)/[\w./-]+\.md)`")
COMBINATION_TABLE_HEADER_PATTERN = re.compile(r"\|\s*Situación\s*\|\s*Acción\s*\|")

SKILL_CITATION_PATTERN = re.compile(r"(?<![/\w])harness:([\w-]+)")
CITATION_SOURCES = ["skills/*/SKILL.md", "commands/*.md", "agents/*.md"]
SIGUIENTE_COMMAND = "commands/siguiente.md"
SELF_EVALUATION_SKILL = "skills/self-evaluation/SKILL.md"

NEW_SKILLS = ["batch-flow", "direct-path", "paused-job"]
REFERENCE_FILES = [SIGUIENTE_COMMAND, SELF_EVALUATION_SKILL]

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
        "las etapas que `pause.detail` marca como `etapa N: three_rejections`",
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
    "direct-path": [
        "Lo hago directo",
        "avise con `Escalar: <motivo>`",
        "diff-check --base <base> --mode direct",
        "--direct --result",
        "harness:batch-flow",
        "harness:self-evaluation",
        "harness:paused-job",
        "ámbito `<id>` sin `-E<N>`",
        "revisión <k>:",
        "${CLAUDE_PLUGIN_ROOT}/board/board.py",
        "Ante la duda, rama nueva",
        "`job-start --path directo`",
        "que el `test-reviewer` no participa",
        "evidencia TDD básica",
        "`combine` no cuenta rechazos en el camino directo",
        "registras la pausa con `pause --reason three_rejections --detail <texto>` sin `--stage`",
        "(el exportador calcula `reanudado`)",
        "una ruta relativa a la raíz del proyecto hace fallar",
        "los 3 rechazos los cuentas tú",
        "se devuelve aunque otro revisor dude",
        "`next-k --id <id>` sin `--stage`",
        "`verdict --file` con la ruta **absoluta**",
        "`reanudado: true`",
        "Esto creció: paso al flujo completo porque",
        "registra el plan con `job-start --plan <ruta>`",
        "haz push de la rama",
        "sin pedir `--stage`",
    ],
    "paused-job": [
        "disable-model-invocation",
        "desde `rejection_base` (`rejections - rejection_base`",
        "approved_by",
        "notas/",
        "close --result stopped",
        "SendMessage",
        "nunca por iniciativa tuya",
        "`/loop`",
        "ignóralo y dilo en una línea",
        "una línea JSON con la pausa que quitó",
        "Si el plan no está en esa ruta",
        "`next-k --id <id> --stage <N>`",
        "no relaja `T-12`",
        "`✅ Aprobada` en el plan",
        "`🔁 Devuelta` en el plan",
        "aprobada por una persona",
        "un `implementer` nuevo",
        "ahora - since",
        "no salta ningún control posterior",
    ],
    SIGUIENTE_COMMAND: [
        'backlog.py" mark --status done',
        "mientras tanto queda `[~]`",
        "nunca encadenes",
        "Si el ítem es ambiguo",
        "usa el `<id>` con que se marcó",
        "falla con código 2 y no cierra nada",
        "nunca retoma, aprueba ni devuelve un trabajo pausado",
        "anótalo como fricción y sigue",
    ],
    SELF_EVALUATION_SKILL: [
        "cambia `fuente` a `\"hooks+manual\"`",
        "`date +%s` (guardado primero en una variable y comprobado)",
        "arquitecto sin `.harness/`",
        "no frenes la tanda: reejecuta el exportador",
    ],
}


def read_destination(key: str) -> str:
    """Return the text of a moved-rules destination: a skill name or a repo-relative file."""
    if key.endswith(".md"):
        path = REPO_ROOT / key
        assert path.is_file(), f"missing file: {path}"
        return path.read_text(encoding="utf-8")
    return read_skill(key)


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
    text = read_destination(name)

    assert marker in text


def missing_references(path: Path, text: str) -> List[str]:
    """Return the relative links and repo paths cited in ``text`` that do not exist."""
    links = [(path.parent / target).resolve() for target in MARKDOWN_LINK_PATTERN.findall(text)]
    repo_paths = [REPO_ROOT / target for target in REPO_PATH_PATTERN.findall(text)]
    return [str(target) for target in links + repo_paths if not target.exists()]


@pytest.mark.parametrize("name", NEW_SKILLS)
def test_skill_references_point_to_existing_files(name):
    path = SKILLS_DIR / name / "SKILL.md"

    assert missing_references(path, read_skill(name)) == []


@pytest.mark.parametrize("name", NEW_SKILLS)
def test_skill_does_not_copy_the_combination_table(name):
    text = read_skill(name)

    assert COMBINATION_TABLE_HEADER_PATTERN.search(text) is None


@pytest.mark.parametrize("relative", REFERENCE_FILES)
def test_changed_file_references_point_to_existing_files(relative):
    assert missing_references(REPO_ROOT / relative, read_destination(relative)) == []


def test_cited_harness_skills_exist_as_skill_folders():
    sources = [path for pattern in CITATION_SOURCES for path in REPO_ROOT.glob(pattern)]

    missing = sorted(
        f"{source.relative_to(REPO_ROOT)}: harness:{skill}"
        for source in sources
        for skill in SKILL_CITATION_PATTERN.findall(source.read_text(encoding="utf-8"))
        if not (SKILLS_DIR / skill / "SKILL.md").is_file()
    )

    assert missing == []


def test_siguiente_command_no_longer_points_to_the_orchestrator_section():
    text = read_destination(SIGUIENTE_COMMAND)

    assert "agents/orchestrator.md" not in text


def test_direct_path_does_not_close_the_job_on_the_third_rejection():
    text = read_skill("direct-path")

    assert "close --result stopped" not in text


def test_direct_path_states_the_returned_rejection_rule_once():
    text = read_skill("direct-path")

    assert text.count("se devuelve aunque otro revisor dude") == 1


def test_siguiente_command_states_one_item_per_invocation_once():
    text = read_destination(SIGUIENTE_COMMAND)

    assert text.count("por invocación") == 1
