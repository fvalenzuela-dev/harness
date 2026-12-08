"""Structural checks for the orchestrator skills: frontmatter, moved rules and valid references."""

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

import backlog
import board
import pytest
import telemetry_export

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

ORCHESTRATOR = "agents/orchestrator.md"
MAX_CORE_WORDS = 2000
CORE_SKILL_NAMES = ["full-path", "direct-path", "paused-job", "self-evaluation"]
HEADING_PATTERN = re.compile(r"^#+\s+(.*?)\s*$", re.MULTILINE)
QUOTED_TITLE_PATTERN = re.compile(r'"([^"]+)"')
CORE_QUOTED_TITLE_PATTERN = re.compile(r'"([^"]+)" del núcleo')
RETIRED_MIGRATION_PHRASES = ["durante la migración", "El detalle vive en", "Detalle en la sección"]
MOVED_MECHANICS = [r"git log --grep", r"git diff --shortstat", r"--numstat", r"(?<![\d.])0\.7(?!\d)"]
SCRIPT_LOCATION_MARKER = "installed_plugins.json"
SCRIPT_LOCATION_FILES = [
    "skills/full-path/SKILL.md",
    "skills/direct-path/SKILL.md",
    "skills/paused-job/SKILL.md",
]
REFERENCE_SOURCES = ["AGENTS.md", "README.md", "agents/*.md", "skills/*/SKILL.md", "commands/*.md"]

NEW_SKILLS = ["full-path", "direct-path", "paused-job"]
REFERENCE_FILES = [SIGUIENTE_COMMAND, SELF_EVALUATION_SKILL]

TELEMETRY_COMPLETE_MARKER = "telemetry_export.py\" --root \"$(git rev-parse --show-toplevel)\" --id <id> --complete"
OMISSION_RULE = "un revisor que no responde o no entrega el bloque de veredicto cuenta como confianza < 0.7"

MOVED_RULES = {
    "full-path": [
        "plan-path",
        "gh pr list",
        "SendMessage",
        "revisión <k>:",
        "Plan cambió:",
        "board.py combine",
        "next-k",
        "board.py combine --id <id>",
        "el bloque `## Trabajo: implementado`",
        "diff-check --base <base> --mode complete",
        "review-start",
        "--iteration <i>",
        "espera su decisión",
        "solo tiene `next` y `mark`",
        "`- [ ] <pedido>`",
        "`approve`: ",
        "Declara en `review-start` solo a los revisores que participan",
        "Si `pause.reason` es `three_rejections`",
        "Antes de pedirla corre el exportador",
        "## 4. Cierre del trabajo",
        "una línea por ronda de revisión",
        TELEMETRY_COMPLETE_MARKER,
        "architect-howard",
        "antes de cualquier `status-set … returned`",
        "(y `🔁 Devuelto` en el plan) y luego `pause --id <id> --reason three_rejections",
        "--reason <pause.reason> --detail <pause.detail>",
        "`Plan cambió: sí` o `Plan cambió: no`",
        "\"Cobertura global\" y \"Mutación (si aplica)\"",
        "`next-k --id <id>`",
        "avisa a los revisores en el encargo",
        "la ruta del plan y el **SHA base del trabajo**",
        "`reasons` de `combine`",
        "ruta **absoluta**",
        "`rejection_base`",
        "nunca entra en la pausa",
        "Nunca se trabaja sobre una protegida",
        "Cierra el trabajo con `close --id <id> --result approved`",
        "un `implementer` nuevo",
        "o sus respuestas cambian la propuesta",
        "`✅ Completado` en el plan",
        "`🔁 Devuelto` en el plan",
        "`🔍 En revisión`",
        "`🔨 En implementación`",
        "`✋ Esperando usuario`",
    ],
    "direct-path": [
        "Lo hago directo",
        "avise con `## Encargo directo: escalar — <motivo>`",
        "diff-check --base <base> --mode direct",
        "--direct --result",
        "harness:full-path",
        "harness:self-evaluation",
        "harness:paused-job",
        "ámbito `<id>`: `(<id>)`",
        "revisión <k>:",
        "Ante la duda, rama nueva",
        "`job-start --id <id> --title <título> --path directo --branch <rama>`",
        "que el `test-reviewer` no participa",
        "evidencia TDD básica",
        "`combine` cuenta los rechazos del trabajo y decide `three_rejections`",
        "primero `status-set … returned` y luego `pause --id <id> --reason three_rejections",
        "antes de cualquier `status-set … returned`",
        "`status-set --id <id> --status implementing`",
        "`status-set --id <id> --status reviewing`",
        "`status-set --id <id> --status approved`",
        "la línea `Plan cambió: no`",
        "(el exportador calcula `reanudado`)",
        "una ruta relativa a la raíz del proyecto hace fallar",
        "se devuelve aunque otro revisor dude",
        "`next-k --id <id>`",
        "`verdict-path --id <id> --iteration <i> --reviewer reviewer`",
        "`reanudado: true`",
        "Esto creció: paso al flujo completo porque",
        "`job-start --id <id> --title <título> --path completo --branch <rama> --plan <ruta>`",
        "porque cambia el `path`",
        "el `reviewer` nuevo de cada ronda recibe también el SHA base del trabajo y los criterios de aceptación",
        "reporta `## Encargo directo: escalar — <motivo>`",
        "haz push de la rama",
        "`approve`: `status-set --id <id> --status approved` y sigue con el cierre",
        "commits con ámbito `(<id>)` ya son los del plan",
        "el SHA base del trabajo completo es el SHA base del camino directo",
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
        "`next-k --id <id>`",
        "no relaja `T-12`",
        "`✅ Completado` en el plan",
        "`🔁 Devuelto` en el plan",
        "aprobada por una persona",
        "un `implementer` nuevo",
        "ahora - since",
        "no salta ningún control posterior",
        "Cierra el trabajo como siempre",
        "`{\"since\", \"reason\", \"detail\", \"decision\"}`",
    ],
    ORCHESTRATOR: [
        "Invariantes",
        "si dudas, cárgala",
        "${CLAUDE_PLUGIN_ROOT}/board/board.py",
        "installed_plugins.json",
        "`combine`",
        "`next-k`",
        "`diff-check`",
        "`review-start`",
        "plan de una sola vez y revisores",
        "apruebas el trabajo",
        "`status-set`",
        "`--mode complete`",
        "si el archivo se pierde se vuelve a crear desde el plan",
        "cierre del plan",
        "arquitecto sin `.harness/`",
        "(dinero, reglas de negocio centrales)",
        "Elegir el camino",
        "architect-howard",
        "S-01",
        "Lo hago directo",
    ],
    "agents/planner.md": [
        "un solo `implementer`",
        "antes de empezar el trabajo",
        "su \"antes\" es la base del trabajo",
        "Una línea por ronda de revisión",
        "❓ Decisión pendiente",
    ],
    "agents/implementer.md": [
        "implementa un plan local",
        "en el mismo trabajo",
        "avísalo",
        "solo las pruebas",
    ],
    "agents/reviewer.md": [
        "SHA base del trabajo",
        "<ultimo>..HEAD",
        "Plan cambió: sí",
        OMISSION_RULE,
    ],
    "agents/test-reviewer.md": [
        "SHA base del trabajo",
        "cobertura global de referencia",
        "<ultimo>..HEAD",
        "una sola corrida por ronda de revisión del trabajo",
        "El rojo solo trae pruebas",
        "Las pruebas que ya existían deben pasar",
    ],
    "AGENTS.md": [
        "SHA base del trabajo",
        OMISSION_RULE,
        "## Ejecución de un trabajo",
        "Cada pedido se resuelve **de una sola vez**",
        "una sola ronda",
        "sin contar las pruebas",
        "`board.py diff-check --mode complete`",
        "un exceso es solo una fricción",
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
        "no frenes el cierre del trabajo: reejecuta el exportador",
        "--planner | --complete | --direct",
        "## Trabajo",
        "Total del trabajo",
        "- **Resultado:** ",
        "`trabajo_total`",
        "una línea con `tanda` es de un plan anterior",
        "una línea con `etapa` numérica es de un plan anterior",
        "se usan las nuevas",
        "`telemetry_export.py --id <id> --complete`",
        "`--stage` ya no existe",
        "`revision_pared` lleva solo `segundos`",
    ],
    "testing-standards": [
        "el \"antes\" es la base del trabajo",
        "una sola vez por ronda de revisión del trabajo",
        "la clave nueva del contrato de datos",
        "la opción de línea de comandos nueva",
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


def core_body() -> str:
    """Return the orchestrator prompt without its frontmatter."""
    text = read_destination(ORCHESTRATOR)
    return FRONTMATTER_PATTERN.sub("", text, count=1)


def core_headings() -> List[str]:
    """Return the titles of every heading of the orchestrator prompt."""
    return HEADING_PATTERN.findall(core_body())


def trigger_table_rows() -> List[str]:
    """Return the Markdown table rows of the orchestrator prompt that mention a harness skill."""
    return [line for line in core_body().splitlines() if line.startswith("|") and "harness:" in line]


def test_core_body_has_at_most_the_word_limit():
    words = len(core_body().split())

    assert words <= MAX_CORE_WORDS


@pytest.mark.parametrize("skill", CORE_SKILL_NAMES)
def test_core_trigger_table_names_each_skill_with_its_exact_name(skill):
    rows = trigger_table_rows()

    assert any(f"`harness:{skill}`" in row for row in rows)


def test_core_has_an_invariants_section_with_the_critical_rules():
    body = core_body()
    section = body.split("# Invariantes", 1)[1].split("\n# ", 1)[0] if "# Invariantes" in body else ""

    missing = [marker for marker in ["`resume`", "`main`", "`board.py`", "T-12", "R-09", "S-01"] if marker not in section]

    assert section
    assert missing == []


@pytest.mark.parametrize("mechanic", MOVED_MECHANICS)
def test_core_no_longer_contains_the_moved_mechanics(mechanic):
    assert re.search(mechanic, core_body()) is None


def test_core_direct_thresholds_match_the_board_constants():
    body = core_body()
    expected = [
        f"**{board.MAX_DIRECT_CHANGE_FILES} archivos de cambio**",
        f"**{board.MAX_DIRECT_CHANGE_LINES} líneas cambiadas**",
        f"**{board.MAX_DIRECT_TOTAL_LINES} líneas**",
    ]

    assert [phrase for phrase in expected if phrase not in body] == []


@pytest.mark.parametrize("relative", SCRIPT_LOCATION_FILES)
def test_script_location_lives_only_in_the_core(relative):
    assert SCRIPT_LOCATION_MARKER not in read_destination(relative)


def orchestrator_section_references() -> List[str]:
    """Return the quoted titles cited next to ``agents/orchestrator.md`` that are not headings of it."""
    titles = core_headings()
    cited = []
    for pattern in REFERENCE_SOURCES:
        for path in REPO_ROOT.glob(pattern):
            if path.name == "orchestrator.md":
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                if "agents/orchestrator.md" in line:
                    cited += [(path, title) for title in QUOTED_TITLE_PATTERN.findall(line)]
                cited += [(path, title) for title in CORE_QUOTED_TITLE_PATTERN.findall(line)]
    return sorted({f"{path.relative_to(REPO_ROOT)}: {title}" for path, title in cited if title not in titles})


def test_orchestrator_section_references_point_to_existing_headings():
    assert orchestrator_section_references() == []


@pytest.mark.parametrize("phrase", RETIRED_MIGRATION_PHRASES)
def test_agents_file_no_longer_describes_the_migration_or_points_to_orchestrator_sections(phrase):
    text = read_destination("AGENTS.md")

    assert phrase not in text


def test_retomar_command_tells_to_load_the_paused_job_skill():
    text = read_destination("commands/retomar.md")

    assert "carga `harness:paused-job`" in text


DOC_FILES = ["AGENTS.md", "README.md"]
STANDARDS_FILES = [
    "skills/testing-standards/SKILL.md",
    "skills/coding-standards/SKILL.md",
    "skills/lang-python/SKILL.md",
]
SMOKE_SECTION_TITLE = "### Probar cambios locales"
SMOKE_SCENARIO_MARKERS = {
    "1": [
        "SendMessage",
        "harness:full-path",
        "status_set",
        "revisión 1:",
        "completo-i1-",
        "completo-i2-",
        "`status` igual a `approved`",
    ],
    "2": [
        "low_confidence",
        "waiting_human",
        "harness:full-path",
        "pide un plan",
        "antes de `status-set … returned`",
        "`phase` y `status` en `waiting_human`",
    ],
    "3": [
        "harness:direct-path",
        "harness:full-path",
        "prefiero el flujo completo",
        "Esto creció",
        "`rejection_base` igual a `rejections`",
        "ya son los del plan",
    ],
    "4": [
        "/harness:retomar",
        "harness:paused-job",
        "después de `board.py resume`",
        "aprobar",
        "devolver",
        "el orquestador sigue con el cierre del trabajo",
        "el trabajo en `status` `returned`",
    ],
    "5": ["/harness:siguiente", "backlog.md"],
}
SMOKE_GENERAL_MARKERS = ["/harness:tablero", "board.json", "excepto"]
SMOKE_BLOCK_PATTERN = re.compile(r"^\*\*(\d)\. ", re.MULTILINE)


def direct_threshold_phrases() -> List[str]:
    """Return the numeric phrases of the direct path limits that only the core and board.py may state."""
    return [
        f"{board.MAX_DIRECT_CHANGE_FILES} archivos de cambio",
        f"{board.MAX_DIRECT_CHANGE_LINES} líneas",
        f"{board.MAX_DIRECT_TOTAL_LINES} líneas",
    ]


def stage_threshold_phrases() -> List[str]:
    """Return the numeric phrases of the complete-job size limits that live in full-path and board.py."""
    return ["400 líneas", f"{board.MAX_COMPLETE_LINES} líneas", f"{board.MAX_COMPLETE_FILES} archivos"]


def smoke_section() -> str:
    """Return the text of the README section that lists the orchestrator smoke scenarios."""
    text = read_destination("README.md")
    if SMOKE_SECTION_TITLE not in text:
        return ""
    return text.split(SMOKE_SECTION_TITLE, 1)[1].split("\n### ", 1)[0]


@pytest.mark.parametrize("relative", DOC_FILES)
def test_docs_do_not_repeat_the_direct_path_thresholds(relative):
    text = read_destination(relative)

    assert [phrase for phrase in direct_threshold_phrases() if phrase in text] == []


@pytest.mark.parametrize("relative", DOC_FILES + STANDARDS_FILES)
def test_docs_and_standards_do_not_repeat_the_size_thresholds(relative):
    text = read_destination(relative)

    assert [phrase for phrase in stage_threshold_phrases() if phrase in text] == []


@pytest.mark.parametrize("relative", DOC_FILES)
def test_docs_point_to_the_core_or_the_direct_path_skill(relative):
    text = read_destination(relative)

    assert "agents/orchestrator.md" in text or "skills/direct-path/SKILL.md" in text


def smoke_blocks() -> dict:
    """Return the text of each numbered smoke scenario, keyed by its number."""
    section = smoke_section()
    starts = list(SMOKE_BLOCK_PATTERN.finditer(section))
    blocks = {}
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(section)
        blocks[match.group(1)] = section[match.start() : end]
    return blocks


@pytest.mark.parametrize("scenario", sorted(SMOKE_SCENARIO_MARKERS))
def test_readme_smoke_section_covers_each_scenario_in_its_own_block(scenario):
    block = smoke_blocks().get(scenario, "")

    missing = [marker for marker in SMOKE_SCENARIO_MARKERS[scenario] if marker not in block]

    assert block
    assert missing == []


def test_readme_smoke_section_states_where_to_check_and_the_load_order_exception():
    section = smoke_section()

    assert [marker for marker in SMOKE_GENERAL_MARKERS if marker not in section] == []


RENAMED_SKILL_OLD_NAME = "batch" + "-flow"


def test_renamed_skill_old_name_has_no_live_reference_and_no_folder():
    files = [path for pattern in REFERENCE_SOURCES for path in REPO_ROOT.glob(pattern)]

    stale = sorted(
        str(path.relative_to(REPO_ROOT))
        for path in files
        if RENAMED_SKILL_OLD_NAME in path.read_text(encoding="utf-8")
    )

    assert stale == []
    assert not (REPO_ROOT / "skills" / RENAMED_SKILL_OLD_NAME).exists()


NO_BATCH_FILES = [
    "agents/planner.md",
    "agents/implementer.md",
    "agents/reviewer.md",
    "agents/test-reviewer.md",
    ORCHESTRATOR,
    "skills/full-path/SKILL.md",
    "skills/direct-path/SKILL.md",
    "skills/paused-job/SKILL.md",
    SELF_EVALUATION_SKILL,
    "skills/testing-standards/SKILL.md",
    "AGENTS.md",
    "README.md",
    *sorted(str(path.relative_to(REPO_ROOT)) for path in REPO_ROOT.glob("commands/*.md")),
]
HISTORICAL_LINE_PATTERN = re.compile(r"hist[óo]ric[ao]", re.IGNORECASE)
EXAMPLE_LINE_PREFIX = "{"
HISTORICAL_EXEMPT_FILES = [SELF_EVALUATION_SKILL, "AGENTS.md", "README.md"]
HISTORICAL_PROMPT_SAMPLE = "Las tandas ya no existen (nota histórica).\nUna línea limpia."
RESULT_PLACEHOLDER = "<APROBADA | RECHAZADA | REVISIÓN MANUAL | sin veredicto>"
IMPLEMENTER_AGENT = "implementer"
OPTIONAL_EXAMPLE_KEYS = {"reanudado"}
RETIRED_EXAMPLE_KEYS = {"tanda", "etapas", "etapa"}
BATCH_VOCABULARY_PATTERN = re.compile(
    r"\btandas?\b|\bbatch(?:es)?\b|--batch|--scope|approve_batch|overlap-check|batch-flow|--mode batch",
    re.IGNORECASE,
)
OUT_OF_SCOPE_RED_RULE_TOKEN = "SystemExit"
AGENT_CATALOG_ROWS = ["`planner`", "`implementer`", "`reviewer`", "`test-reviewer`"]
VERDICT_SECTION_TITLE = "## Contrato de veredicto"
FENCE_MARKER = "```"
OBSOLETE_VERDICT_PHRASES = ["### Etapa <N>", "lista de etapas a revisar", "SHA base** de la tanda"]


def batch_vocabulary_lines(text: str, allow_historical: bool = False) -> List[str]:
    """Return the lines that use the retired batch vocabulary.

    Args:
        text: Text to scan.
        allow_historical: When true, lines marked as historical are not reported.

    Returns:
        The offending lines.
    """
    return [
        line
        for line in text.splitlines()
        if BATCH_VOCABULARY_PATTERN.search(line)
        and not (allow_historical and HISTORICAL_LINE_PATTERN.search(line))
    ]


def exporter_line_keys() -> set:
    """Return the keys of an ``eventos.jsonl`` line as the exporter writes them."""
    meta = telemetry_export.Meta("project", "plan", None, "completo", "2026-01-01T00:00:00Z")
    empty_tokens = {field: None for field, _ in telemetry_export.TOKEN_FIELDS}
    line = telemetry_export.make_line(
        meta, "reviewer", 1, path_kind="completo", seconds=None, tokens=empty_tokens
    )
    return {key for key in line if not key.startswith(telemetry_export.EXTRA_PREFIX)}


def verdict_contract_section() -> str:
    """Return the text of the "Contrato de veredicto" section of AGENTS.md."""
    section = []
    in_section = False
    in_fence = False
    for line in read_destination("AGENTS.md").splitlines():
        if line.startswith(FENCE_MARKER):
            in_fence = not in_fence
        if not in_fence and line.startswith("## "):
            in_section = line.startswith(VERDICT_SECTION_TITLE)
        if in_section:
            section.append(line)
    return "\n".join(section)


@pytest.mark.parametrize("relative", NO_BATCH_FILES)
def test_file_does_not_mention_batches(relative):
    allow_historical = relative in HISTORICAL_EXEMPT_FILES

    assert batch_vocabulary_lines(read_destination(relative), allow_historical) == []


def test_historical_exemption_is_only_for_the_listed_files():
    assert HISTORICAL_EXEMPT_FILES == [SELF_EVALUATION_SKILL, "AGENTS.md", "README.md"]
    assert batch_vocabulary_lines(HISTORICAL_PROMPT_SAMPLE) == [HISTORICAL_PROMPT_SAMPLE.splitlines()[0]]
    assert batch_vocabulary_lines(HISTORICAL_PROMPT_SAMPLE, allow_historical=True) == []


STAGE_VOCABULARY_PATTERN = re.compile(
    r"--stage|stage-set|-E<N>|e<N>-i|--mode stage|## Etapas|por etapa|cada etapa", re.IGNORECASE
)
STAGE_HISTORY_PATTERN = re.compile(HISTORICAL_LINE_PATTERN.pattern + r"|versi[óo]n 2\b|0\.14", re.IGNORECASE)
LIVE_STAGE_COMMAND_PATTERN = re.compile(r"`(?=[^`\n]*(?:--id|--base))[^`\n]*(?:--stage|--mode stage|stage-set)")
STAGE_VOCABULARY_FILES = sorted(
    str(path.relative_to(REPO_ROOT)) for pattern in REFERENCE_SOURCES for path in REPO_ROOT.glob(pattern)
)
STAGE_VOCABULARY_SAMPLES = [
    "usa `--stage` en el prompt",
    "corre `stage-set` antes",
    "commits con ámbito `<id>-E<N>`",
    "el veredicto `e<N>-i1-reviewer.md`",
    "mide con `diff-check --mode stage`",
    "## Etapas",
    "cada uno se revisa por etapa",
    "cada etapa tiene su ronda",
]
HISTORICAL_STAGE_SAMPLE = "`--stage` salía con código 2 (histórico de 0.14)."
LIVE_STAGE_COMMAND_SAMPLE = "Nota histórica: `board.py job-start --id x --title t --path completo --branch b --stage 1`."


def stage_vocabulary_lines(text: str, allow_historical: bool = False) -> List[str]:
    """Return the lines that use the retired stage vocabulary.

    A historical line of an exempt file is allowed unless it spells a live command (a code span
    with ``--id`` or ``--base`` and a stage option), so a runnable command cannot hide behind a
    historical marker.

    Args:
        text: Text to scan.
        allow_historical: When true, lines marked as historical are not reported.

    Returns:
        The offending lines.
    """
    return [
        line
        for line in text.splitlines()
        if STAGE_VOCABULARY_PATTERN.search(line)
        and not (
            allow_historical
            and STAGE_HISTORY_PATTERN.search(line)
            and not LIVE_STAGE_COMMAND_PATTERN.search(line)
        )
    ]


@pytest.mark.parametrize("relative", STAGE_VOCABULARY_FILES)
def test_file_does_not_use_the_stage_vocabulary(relative):
    allow_historical = relative in HISTORICAL_EXEMPT_FILES

    assert stage_vocabulary_lines(read_destination(relative), allow_historical) == []


@pytest.mark.parametrize("relative", STAGE_VOCABULARY_FILES)
def test_stage_vocabulary_check_fails_when_a_prompt_gets_a_stage_option(relative):
    text = read_destination(relative) + "\n" + LIVE_STAGE_COMMAND_SAMPLE

    assert stage_vocabulary_lines(text, relative in HISTORICAL_EXEMPT_FILES) == [LIVE_STAGE_COMMAND_SAMPLE]


def test_stage_vocabulary_check_covers_the_files_of_the_prompts_and_the_docs():
    assert {"AGENTS.md", "README.md", ORCHESTRATOR, "skills/full-path/SKILL.md", SIGUIENTE_COMMAND} <= set(
        STAGE_VOCABULARY_FILES
    )


@pytest.mark.parametrize("sample", STAGE_VOCABULARY_SAMPLES)
def test_stage_vocabulary_check_detects_each_retired_term(sample):
    assert stage_vocabulary_lines(sample) == [sample]
    assert stage_vocabulary_lines(sample, allow_historical=True) == [sample]


def test_stage_vocabulary_historical_exemption_needs_a_marker_and_never_hides_a_live_command():
    assert stage_vocabulary_lines(HISTORICAL_STAGE_SAMPLE) == [HISTORICAL_STAGE_SAMPLE]
    assert stage_vocabulary_lines(HISTORICAL_STAGE_SAMPLE, allow_historical=True) == []
    assert stage_vocabulary_lines(LIVE_STAGE_COMMAND_SAMPLE, allow_historical=True) == [LIVE_STAGE_COMMAND_SAMPLE]


@pytest.mark.parametrize("name", AGENT_CATALOG_ROWS)
def test_agents_catalog_row_does_not_mention_batches(name):
    rows = [line for line in read_destination("AGENTS.md").splitlines() if line.startswith(f"| [{name}]")]

    assert len(rows) == 1
    assert batch_vocabulary_lines(rows[0]) == []


def test_verdict_contract_has_a_single_block_without_batch_vocabulary():
    section = verdict_contract_section()

    assert section
    assert [phrase for phrase in OBSOLETE_VERDICT_PHRASES if phrase in section] == []
    assert batch_vocabulary_lines(section) == []


@pytest.mark.parametrize("name", ["full-path", "direct-path"])
def test_pause_step_states_the_returned_status_set_once(name):
    text = read_skill(name)
    lines = [line for line in text.splitlines() if "three_rejections" in line and "status-set" in line]

    assert len(lines) == 1
    assert lines[0].count("status-set … returned") == 1


def test_self_evaluation_examples_match_the_lines_the_exporter_writes():
    text = read_destination(SELF_EVALUATION_SKILL)
    example_lines = [line for line in text.splitlines() if line.startswith(EXAMPLE_LINE_PREFIX)]
    examples = [json.loads(line) for line in example_lines]
    expected = exporter_line_keys()

    assert examples
    for example in examples:
        assert not RETIRED_EXAMPLE_KEYS & set(example)
        assert set(example) - OPTIONAL_EXAMPLE_KEYS == expected - OPTIONAL_EXAMPLE_KEYS
        if example["agente"] == IMPLEMENTER_AGENT:
            assert example["reanudado"] is False


def test_self_evaluation_result_bullet_matches_the_exporter_bullet():
    lines = read_destination(SELF_EVALUATION_SKILL).splitlines()

    assert telemetry_export.RESULT_BULLET.format(RESULT_PLACEHOLDER) in lines


def test_test_reviewer_does_not_define_extra_valid_red_reasons():
    assert OUT_OF_SCOPE_RED_RULE_TOKEN not in read_destination("agents/test-reviewer.md")


RED_REASONS_TABLE = 'tabla "Razón correcta del rojo"'
RED_ENUMERATION_PHRASES = ["ImportError", "una aserción o un error que nombre exactamente"]
RED_REASONS_FILES = ["agents/implementer.md", "agents/test-reviewer.md"]
OLD_EXECUTION_TITLE = "## Ejecución por tandas"
OLD_STAGE_EXECUTION_TITLE = "## Ejecución por etapas"
CHANGELOG_UNRELEASED_TITLE = "## [Sin publicar]"
CHANGELOG_SECTION_PATTERN = re.compile(r"^## ", re.MULTILINE)
CHANGELOG_SUBSECTION_TITLES = ["### Agregado", "### Cambiado"]
UNPUBLISHED_VOCABULARY = ["batch-flow", "overlap-check", "approve_batch", "--scope", "--mode batch"]
CHANGELOG_NET_MARKERS = [
    "schema_version: 3",
    "status-set",
    "--complete",
    "completo-i<k>",
    "(incompatible)",
    "eventos.jsonl",
    "trabajo_total",
    "avg_rejections_per_job",
    "0.14.0",
]
SELF_EVALUATION_WALL_TOKENS_PHRASE = "`revision_pared`, `etapa_total`"


@pytest.mark.parametrize("relative", RED_REASONS_FILES)
def test_red_reasons_point_to_the_t12_table_instead_of_listing_them(relative):
    text = read_destination(relative)

    assert RED_REASONS_TABLE in text
    assert [phrase for phrase in RED_ENUMERATION_PHRASES if phrase in text] == []


def test_agents_file_has_the_job_execution_section_and_neither_the_stage_nor_the_batch_one():
    text = read_destination("AGENTS.md")

    assert OLD_EXECUTION_TITLE not in text
    assert OLD_STAGE_EXECUTION_TITLE not in text
    assert "## Ejecución de un trabajo" in text.splitlines()


def changelog_section(text: str, title: str) -> str:
    """Return the body of the changelog section whose heading starts with ``title``."""
    section = text.split(title, 1)[1]
    return CHANGELOG_SECTION_PATTERN.split(section, 1)[0]


def current_changelog_section(text: str, version: str) -> str:
    """Return ``[Sin publicar]`` if it has content, else the section of ``version``."""
    unreleased = changelog_section(text, CHANGELOG_UNRELEASED_TITLE)
    if unreleased.strip():
        return unreleased
    return changelog_section(text, f"## [{version}]")


def current_changelog() -> str:
    """Return the current section of CHANGELOG.md for the version in plugin.json."""
    text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    manifest = json.loads((REPO_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    return current_changelog_section(text, manifest["version"])


CHANGELOG_SAMPLE_BODY = "\n### Agregado\n- algo\n\n"
CHANGELOG_SAMPLE_OLD = "## [0.1.0] - 2026-01-01\n### Agregado\n- viejo\n"


def test_current_changelog_section_prefers_unreleased_with_content():
    text = f"# Changelog\n\n## [Sin publicar]\n{CHANGELOG_SAMPLE_BODY}## [0.2.0] - 2026-02-02\n- otro\n\n{CHANGELOG_SAMPLE_OLD}"

    section = current_changelog_section(text, "0.2.0")

    assert "- algo" in section
    assert "- otro" not in section


def test_current_changelog_section_falls_back_to_the_manifest_version_when_unreleased_is_empty():
    text = f"# Changelog\n\n## [Sin publicar]\n\n## [0.2.0] - 2026-02-02\n- otro\n\n{CHANGELOG_SAMPLE_OLD}"

    section = current_changelog_section(text, "0.2.0")

    assert "- otro" in section
    assert "- viejo" not in section


@pytest.mark.parametrize("title", CHANGELOG_SUBSECTION_TITLES)
def test_current_changelog_has_each_subsection_once(title):
    assert current_changelog().splitlines().count(title) == 1


def test_current_changelog_describes_the_net_state_without_unpublished_features():
    section = current_changelog()

    assert [word for word in UNPUBLISHED_VOCABULARY if word in section] == []
    assert [marker for marker in CHANGELOG_NET_MARKERS if marker not in section] == []


def test_self_evaluation_does_not_give_tokens_to_the_wall_line():
    text = read_destination(SELF_EVALUATION_SKILL)

    assert SELF_EVALUATION_WALL_TOKENS_PHRASE not in text


PLANNER = "agents/planner.md"
TESTING_STANDARDS = "skills/testing-standards/SKILL.md"
NO_STAGE_FILES = [PLANNER, TESTING_STANDARDS, "skills/coding-standards/SKILL.md", "skills/lang-python/SKILL.md"]
STAGE_SCOPE_MARKER = "-E<N>"
STAGE_PHRASE = "la etapa"
PLANNER_RETIRED_PHRASES = ["## Etapas", "### Etapa", "Cómo divides en etapas"]
PLANNER_TEMPLATE_TITLE = "# Plantilla del plan"
PLANNER_TEMPLATE_HEADINGS = [
    "## Qué vamos a hacer",
    "## Archivos que se tocan",
    "## Documentación (R-09)",
    "## Pruebas",
    "## Cómo lo comprobamos",
    "## Lista para aprobar cuando",
    "## Bitácora",
]
PLANNER_KEPT_MARKERS = ["❓ Decisión pendiente", "backlog.md", "una sola tanda", "sin etapas"]
PLANNER_SIZE_RETIRED_PHRASES = [
    "## Cómo estimas el tamaño",
    "## Tamaño estimado",
    "Tamaño estimado:",
    "pedidos independientes",
    "400 líneas",
    "8 archivos",
]
PLANNER_RETIRED_DESCRIPTION_PHRASES = ["Estima el tamaño", "partir"]
FULL_PATH_SKILL = "skills/full-path/SKILL.md"
FULL_PATH_SIZE_RETIRED_PHRASES = ["pedidos independientes", "guía del `planner`", "400 líneas"]
FULL_PATH_DIFF_CHECK = "diff-check --base <base> --mode complete"
AGENTS_SPLIT_RETIRED_PHRASE = "partir el pedido en pedidos independientes"
PLANNER_ROW_SIZE_RETIRED_PHRASES = ["pedidos independientes", "estima su tamaño"]
README_SPLIT_RETIRED_PHRASE = "pedidos independientes"
FRONTMATTER_DELIMITER = "---"
T12_COMMIT_ROWS = ["`test(<id>): 🔴", "`feat(<id>): 🟢", "`refactor(<id>): 🔵", "`docs(<id>)", "`chore(<id>)"]
ESCALATION_STAGE_PHRASE = "etapa 1"
COMMIT_CONVENTION_PREFIX = "Convención de commits"
PLANNER_CATALOG_ROW_PREFIX = "| [`planner`]"
PLANNER_CATALOG_RETIRED_PHRASES = ["por etapas", "cada etapa"]
PLANNER_CATALOG_MARKERS = ["sin etapas"]


@pytest.mark.parametrize("relative", NO_STAGE_FILES)
def test_planner_and_standards_do_not_use_the_stage_scope_or_the_stage_phrase(relative):
    text = read_destination(relative)

    assert STAGE_SCOPE_MARKER not in text
    assert STAGE_PHRASE not in text


def test_planner_no_longer_splits_the_plan_into_stages():
    text = read_destination(PLANNER)

    assert [phrase for phrase in PLANNER_RETIRED_PHRASES if phrase in text] == []


def test_planner_template_has_the_single_unit_blocks_in_order():
    template = read_destination(PLANNER).split(PLANNER_TEMPLATE_TITLE, 1)[1]
    lines = template.splitlines()

    positions = [lines.index(heading) if heading in lines else -1 for heading in PLANNER_TEMPLATE_HEADINGS]

    assert -1 not in positions
    assert positions == sorted(positions)


def planner_description() -> str:
    """Return the ``description`` line of the planner frontmatter."""
    frontmatter = read_destination(PLANNER).split(FRONTMATTER_DELIMITER)[1]
    return next(line for line in frontmatter.splitlines() if line.startswith("description:"))


def test_planner_does_not_estimate_size_nor_propose_splitting_the_request():
    text = read_destination(PLANNER)

    assert [phrase for phrase in PLANNER_SIZE_RETIRED_PHRASES if phrase in text] == []


def test_planner_keeps_its_pending_decisions_and_states_a_single_batch_plan():
    text = read_destination(PLANNER)

    assert [marker for marker in PLANNER_KEPT_MARKERS if marker not in text] == []


def test_planner_description_does_not_mention_size_estimation_or_splitting():
    line = planner_description()

    assert [phrase for phrase in PLANNER_RETIRED_DESCRIPTION_PHRASES if phrase in line] == []


def test_planner_template_has_no_estimated_size_block():
    template = read_destination(PLANNER).split(PLANNER_TEMPLATE_TITLE, 1)[1]

    assert "## Tamaño estimado" not in template.splitlines()


def test_full_path_does_not_wait_for_a_split_decision_nor_cite_the_planner_size_guide():
    text = read_destination(FULL_PATH_SKILL)

    assert [phrase for phrase in FULL_PATH_SIZE_RETIRED_PHRASES if phrase in text] == []
    assert FULL_PATH_DIFF_CHECK in text


def test_agents_does_not_describe_splitting_the_request():
    text = read_destination("AGENTS.md")

    assert AGENTS_SPLIT_RETIRED_PHRASE not in text


def test_readme_does_not_describe_splitting_the_request():
    assert README_SPLIT_RETIRED_PHRASE not in read_destination("README.md")


def test_testing_standards_t12_uses_the_id_scope_in_both_paths():
    text = read_destination(TESTING_STANDARDS)

    assert [row for row in T12_COMMIT_ROWS if row not in text] == []


def test_testing_standards_escalation_case_does_not_mention_the_first_stage():
    assert ESCALATION_STAGE_PHRASE not in read_destination(TESTING_STANDARDS)


def agents_row(prefix: str) -> str:
    """Return the AGENTS.md line that starts with ``prefix``."""
    return next(line for line in read_destination("AGENTS.md").splitlines() if line.startswith(prefix))


def test_agents_commit_convention_uses_the_id_scope_without_stage_number():
    line = agents_row(COMMIT_CONVENTION_PREFIX)

    assert STAGE_SCOPE_MARKER not in line
    assert "`test(<id>): 🔴" in line


def test_agents_planner_row_describes_a_simple_plan_without_stages_nor_size_estimation():
    line = agents_row(PLANNER_CATALOG_ROW_PREFIX)

    assert [phrase for phrase in PLANNER_ROW_SIZE_RETIRED_PHRASES if phrase in line] == []
    assert [phrase for phrase in PLANNER_CATALOG_RETIRED_PHRASES if phrase in line] == []
    assert [marker for marker in PLANNER_CATALOG_MARKERS if marker not in line] == []


IMPLEMENTER_PROMPT = "agents/implementer.md"
REVIEWER_PROMPT = "agents/reviewer.md"
TEST_REVIEWER_PROMPT = "agents/test-reviewer.md"
ARCHITECT_PROMPT = "agents/architect-howard.md"
WORK_AGENT_PROMPTS = [IMPLEMENTER_PROMPT, REVIEWER_PROMPT, TEST_REVIEWER_PROMPT, ARCHITECT_PROMPT]
STAGE_WORD_PATTERN = re.compile(r"\betapas?\b", re.IGNORECASE)
TICKET_SCOPE_MARKER = "<TICKET>"
IMPLEMENTER_REPORT_TITLES = ["## Trabajo: implementado", "## Encargo directo: implementado"]
BASE_SHA_MARKER = "SHA base del trabajo"
INCREMENTAL_DIFF_MARKER = "<ultimo>..HEAD"
REVIEWERS_WITH_BASE = [REVIEWER_PROMPT, TEST_REVIEWER_PROMPT]
COMPLETE_MEASURE_MARKER = "diff-check --mode complete"
BASELINE_COVERAGE_MARKER = "cobertura global de referencia"
BASELINE_ONCE_MARKERS = ["una sola vez", "en la base"]
LOWER_CONFIDENCE_MARKER = "baja la confianza"
WORK_CATALOG_AGENTS = ["implementer", "reviewer", "test-reviewer"]
IMPLEMENTER_CATALOG_SCOPE_MARKER = "`<id>`"


@pytest.mark.parametrize("relative", WORK_AGENT_PROMPTS)
def test_work_agents_do_not_mention_stages_or_the_stage_commit_scope(relative):
    text = read_destination(relative)

    assert STAGE_WORD_PATTERN.search(text) is None
    assert STAGE_SCOPE_MARKER not in text
    assert TICKET_SCOPE_MARKER not in text


def test_implementer_reports_with_a_work_block_for_both_paths():
    text = read_destination(IMPLEMENTER_PROMPT)

    assert [title for title in IMPLEMENTER_REPORT_TITLES if title not in text] == []


@pytest.mark.parametrize("relative", REVIEWERS_WITH_BASE)
def test_reviewers_receive_the_work_base_sha_and_review_the_incremental_diff(relative):
    text = read_destination(relative)

    assert BASE_SHA_MARKER in text
    assert INCREMENTAL_DIFF_MARKER in text


def lines_with(text: str, marker: str) -> List[str]:
    """Return the lines of ``text`` that contain ``marker``."""
    return [line for line in text.splitlines() if marker in line]


@pytest.mark.parametrize("relative", REVIEWERS_WITH_BASE)
def test_reviewers_lower_confidence_when_the_complete_size_measure_was_exceeded(relative):
    lines = lines_with(read_destination(relative), COMPLETE_MEASURE_MARKER)

    assert any(LOWER_CONFIDENCE_MARKER in line for line in lines)


def test_test_reviewer_measures_the_reference_coverage_once_on_the_base():
    lines = lines_with(read_destination(TEST_REVIEWER_PROMPT), BASELINE_COVERAGE_MARKER)

    assert any(all(marker in line for marker in BASELINE_ONCE_MARKERS) for line in lines)


@pytest.mark.parametrize("agent", WORK_CATALOG_AGENTS)
def test_agents_catalog_rows_of_the_work_agents_do_not_mention_stages(agent):
    line = agents_row(f"| [`{agent}`]")

    assert STAGE_WORD_PATTERN.search(line) is None


def test_agents_implementer_row_names_the_id_commit_scope():
    assert IMPLEMENTER_CATALOG_SCOPE_MARKER in agents_row("| [`implementer`]")


PROCEDURE_FILES = [
    ORCHESTRATOR,
    "skills/full-path/SKILL.md",
    "skills/direct-path/SKILL.md",
    "skills/paused-job/SKILL.md",
    "commands/retomar.md",
]
RETIRED_PROCEDURE_TOKENS = ["--stage", "stage-set", "-E<N>", "e<N>-i", "stages"]
RETIRED_DIRECT_COUNT_PHRASES = ["los 3 rechazos los cuentas tú", "el contador es tuyo", "no cuenta rechazos"]
PLAN_STATE_LABELS = [
    "⬜ Pendiente",
    "🔨 En implementación",
    "🔍 En revisión",
    "🔁 Devuelto",
    "✋ Esperando usuario",
    "✅ Completado",
]
PLAN_STATE_PATTERN = re.compile(r"`([⬜🔨🔍🔁✋✅] [^`(]+)`")
PLAN_STATE_PROCEDURES = ["skills/full-path/SKILL.md", "skills/paused-job/SKILL.md"]
BOARD_COMMAND_PATTERN = re.compile(r"(?:board\.py\"? |`)([a-z][a-z-]*) (--[^`\n]*)")
MODE_VALUE_PATTERN = re.compile(r"--mode (\w+)")
OPTION_PATTERN = re.compile(r"--[a-z][a-z-]*")
STATUS_VALUE_PATTERN = re.compile(r"--status (\w+)")
TELEMETRY_MODE_PATTERN = re.compile(r"telemetry_export\.py\"? .*?--id <id> (--[a-z]+)")
REQUIRED_CITED_COMMANDS = {
    "skills/full-path/SKILL.md": {
        "job-start", "status-set", "review-start", "verdict-path", "verdict", "combine", "next-k", "pause", "close",
    },
    "skills/direct-path/SKILL.md": {
        "job-start", "status-set", "review-start", "verdict-path", "verdict", "combine", "next-k", "pause", "close",
    },
    "skills/paused-job/SKILL.md": {"resume", "next-k"},
    "commands/retomar.md": {"resume", "note-path"},
}
FULL_PATH_CYCLE_ORDER = [
    "job-start --id",
    "diff-check --base <base> --mode complete",
    "review-start --id",
    "verdict-path --id",
    "board.py combine --id <id>",
    "`status-set --id <id> --status returned`",
    "next-k --id <id>",
    "`status-set --id <id> --status implementing`",
    "SendMessage",
    TELEMETRY_COMPLETE_MARKER,
]
BACKLOG_SUBCOMMANDS = {"next", "mark"}
BACKLOG_CLAIM = "solo tiene `next` y `mark`"
STATUS_SET_ROW_PREFIX = "| `status-set`"


def subcommand_options(parser: argparse.ArgumentParser) -> Dict[str, Set[str]]:
    """Return the option strings of every subcommand of ``parser``, keyed by subcommand name."""
    action = next(item for item in parser._actions if isinstance(item, argparse._SubParsersAction))
    return {
        name: {option for item in sub._actions for option in item.option_strings}
        for name, sub in action.choices.items()
    }


def cited_board_commands(text: str) -> List[Tuple[str, str]]:
    """Return ``(subcommand, options text)`` for each ``<subcommand> --option ...`` command cited in ``text``.

    A command counts as cited when it opens a code span or follows ``board.py``.
    """
    return [(match.group(1), match.group(2)) for match in BOARD_COMMAND_PATTERN.finditer(text)]


@pytest.mark.parametrize("relative", PROCEDURE_FILES)
def test_procedure_files_do_not_mention_stages(relative):
    text = read_destination(relative)

    assert [token for token in RETIRED_PROCEDURE_TOKENS if token in text] == []
    assert STAGE_WORD_PATTERN.search(text) is None


def test_full_path_cites_the_single_cycle_in_order():
    text = read_skill("full-path")

    positions = []
    for marker in FULL_PATH_CYCLE_ORDER:
        positions.append(text.find(marker, positions[-1] + 1 if positions else 0))

    assert -1 not in positions


def test_direct_path_leaves_the_rejection_limit_to_combine():
    text = read_skill("direct-path")

    assert [phrase for phrase in RETIRED_DIRECT_COUNT_PHRASES if phrase in text] == []


@pytest.mark.parametrize("relative", sorted(REQUIRED_CITED_COMMANDS))
def test_board_commands_cited_by_the_procedure_exist_with_their_options(relative):
    cli = subcommand_options(board.build_parser())
    cited = cited_board_commands(read_destination(relative))

    unknown = [name for name, _ in cited if name not in cli]
    unknown += [
        f"{name} {option}"
        for name, tail in cited
        if name in cli
        for option in OPTION_PATTERN.findall(tail)
        if option not in cli[name]
    ]
    unknown += [
        f"{name} --mode {mode}"
        for name, tail in cited
        if name == board.COMMAND_DIFF_CHECK
        for mode in MODE_VALUE_PATTERN.findall(tail)
        if mode not in board.DIFF_MODES
    ]

    assert unknown == []
    assert REQUIRED_CITED_COMMANDS[relative] <= {name for name, _ in cited}


@pytest.mark.parametrize("relative", PROCEDURE_FILES)
def test_status_values_cited_by_the_procedure_are_job_statuses(relative):
    cited = STATUS_VALUE_PATTERN.findall(read_destination(relative))

    assert [status for status in cited if status not in board.JOB_STATUSES] == []


def test_telemetry_modes_cited_by_the_procedure_exist(capsys):
    with pytest.raises(SystemExit):
        telemetry_export.main(["--help"])
    help_text = capsys.readouterr().out
    cited = [
        mode
        for relative in PROCEDURE_FILES
        for mode in TELEMETRY_MODE_PATTERN.findall(read_destination(relative))
    ]

    assert cited
    assert [mode for mode in cited if mode not in help_text] == []


def test_planner_lists_the_plan_states_the_procedure_uses():
    text = read_destination(PLANNER)

    assert [label for label in PLAN_STATE_LABELS if f"`{label}`" not in text] == []


@pytest.mark.parametrize("relative", PLAN_STATE_PROCEDURES)
def test_procedure_plan_states_are_the_planner_states(relative):
    used = PLAN_STATE_PATTERN.findall(read_destination(relative))

    assert used
    assert [label for label in used if label not in PLAN_STATE_LABELS] == []


def test_full_path_backlog_claim_matches_the_backlog_script():
    action = next(item for item in backlog.build_parser()._actions if isinstance(item, argparse._SubParsersAction))

    assert set(action.choices) == BACKLOG_SUBCOMMANDS
    assert BACKLOG_CLAIM in read_skill("full-path")


def test_core_subcommand_table_lists_status_set():
    rows = [line for line in core_body().splitlines() if line.startswith(STATUS_SET_ROW_PREFIX)]

    assert len(rows) == 1
