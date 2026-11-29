# fabrica-visual — Tablero en vivo, cola de trabajo y retomar trabajos pausados

**Rama sugerida:** `feature/fabrica-visual` (ya creada)
**Fecha:** 2026-11-29
**Estado:** ✅ Implementado (pruebas manuales pendientes, ver bitácora)

## ¿Qué queremos lograr?
Hoy, para saber en qué va un trabajo hay que leer la conversación, el plan y la telemetría por separado, y los veredictos de los revisores se pierden al cerrar la sesión. Agregamos un **estado durable por proyecto** (`.harness/board.json` y una carpeta por trabajo con los veredictos como archivos), un **tablero HTML local** que lo muestra en vivo, una **cola** (`backlog.md`) para encadenar trabajos y **comandos** para que una persona retome un trabajo pausado desde otra sesión. Al final, el orquestador **reanuda al mismo `implementer`** tras un rechazo para ahorrar tokens. Ningún control actual se afloja: TDD `T-12`, contrato de veredicto con confianza, tandas, camino directo, `S-01` a `S-03` y merge a ramas protegidas solo por una persona.

## Lo que sabemos hoy
- El estado de un trabajo vive en el plan (`docs/plans/<plan>.md`: estados de etapa y bitácora) y en la telemetría fuera del repo (`skills/self-evaluation/SKILL.md:10-16`, `eventos.jsonl` en `:84-91`). Los veredictos solo existen en la respuesta del revisor a la conversación (`AGENTS.md`, "Contrato de veredicto").
- El orquestador marca estados de etapa en el plan (`agents/orchestrator.md:108`, `:110`, `:113-115`), combina veredictos por etapa (`:111-116`) y pausa toda la tanda ante confianza < 0.7 o `REVISIÓN MANUAL` (`:112`). El límite de 3 rechazos es por etapa (`:116`).
- Tras un rechazo, el orquestador crea un `implementer` nuevo con las observaciones (`agents/orchestrator.md:113`, `agents/implementer.md:46-59`). El nuevo agente relee plan, skills y archivos: es el mayor consumidor individual de tokens según la telemetría.
- Los revisores exigen árbol limpio salvo `docs/plans/` (`agents/reviewer.md:23`, `agents/test-reviewer.md:24` y `:68`), miden `git diff <base>..HEAD` y el tamaño se mide excluyendo `docs/plans` (`agents/orchestrator.md:109`). El commit de aprobación de tanda incluye solo el plan (`:115`). Cualquier archivo nuevo sin seguimiento en el árbol rompería esas condiciones.
- Los revisores no tienen herramientas de escritura (`agents/reviewer.md:4`, `agents/test-reviewer.md:4`; convención 4 de `AGENTS.md`).
- Precedente de comando del plugin que ejecuta un script: `commands/statusline.md` llama a `python3 "${CLAUDE_PLUGIN_ROOT}/statusline/install_statusline.py"`, con respaldo vía `installPath` de `~/.claude/plugins/installed_plugins.json` si la variable no se reemplaza. Precedente de escritura atómica (archivo temporal + reemplazo): `statusline/install_statusline.py`.
- Lenguaje: Python (`requirements-dev.txt`), skill `lang-python`. Suite `pytest` en `tests/`, con `pytest.ini` (`pythonpath = hooks/scripts statusline`). Requisito declarado: Python 3.9 o superior (`README.md:61`), así que el código nuevo respeta 3.9 (`PY-04`: `from __future__ import annotations` para anotaciones modernas). No hay linter configurado (`PY-08`: no se agrega).
- En este repo los prompts no tienen pruebas: las etapas que solo cambian agentes, skills o documentación son `TDD: no`, con commits `docs|chore(fabrica-visual-E<N>)`.
- `CHANGELOG.md:7` tiene `[Sin publicar]` vacío; `.claude-plugin/plugin.json` está en `0.10.0`.

## Decisiones de diseño
Estas decisiones cambian contratos entre agentes; por eso el trabajo va por el camino completo. Las etapas las aplican en archivos distintos, así que las que comparten tanda no dependen una de otra.

**D1 · Todo vive en `.harness/` en la raíz del proyecto destino, ignorado por git localmente.** Estructura:
```
<proyecto>/.harness/
├── board.json                         # estado de los trabajos (único escritor: orquestador)
├── index.html                         # copia del tablero (la deja /harness:tablero)
├── backlog.md                         # cola de trabajo
└── trabajos/<id>/
    ├── veredictos/t<T>-i<k>-<revisor>.md      # camino directo: directo-i<k>-<revisor>.md
    └── notas/<AAAAMMDDTHHMMSS>.md             # notas de una persona al devolver
```
`board.py` agrega la línea `.harness/` a `.git/info/exclude` (local, no se commitea) la primera vez. Por qué: así `git status` sigue limpio, los revisores no ven archivos nuevos, el diff `<base>..HEAD` no cambia y el commit de aprobación sigue siendo "solo del plan". *Descartada:* commitear la carpeta en `docs/plans/<plan>/`, porque obliga a cambiar el árbol limpio de los revisores y el commit de aprobación, y no sirve para el camino directo, que no tiene plan. P1 resuelta: local.

**D2 · Los archivos de veredicto los escribe el orquestador, tal cual los respondió el revisor.** El orquestador guarda la respuesta completa del revisor, sin editar, en la ruta que le da `board.py verdict-path`, y registra el resultado y la confianza por etapa con `board.py verdict`. Por qué: los revisores siguen sin herramientas de escritura (menor privilegio) y el orquestador ya es quien interpreta y combina los veredictos. *Descartada:* que el revisor escriba su archivo, porque le daría `Write` a un agente de solo lectura.

**D3 · `board.json` se escribe solo a través de `board/board.py`, un script Python del plugin con pruebas.** El orquestador nunca edita el JSON a mano. El script valida los valores, deriva la fase de cada trabajo y escribe de forma atómica (archivo temporal en la misma carpeta + `os.replace`), para que el tablero nunca lea un JSON a medias. Las claves y los valores de estado van en inglés (`R-01`: son datos que lee código); los resultados de veredicto conservan los valores del contrato (`APROBADA`, `RECHAZADA`, `REVISIÓN MANUAL`). Los mensajes del script van en español neutro, como los del instalador de la status line. *Descartada:* que el orquestador escriba el JSON con `Write`, porque sin validación un error de formato deja el tablero en blanco y el esquema quedaría repartido en prosa.

**D4 · Esquema de `board.json` (versión 1).** Ejemplo:
```json
{
  "schema_version": 1,
  "updated_at": "2026-11-29T15:04:05Z",
  "jobs": [
    {
      "id": "fabrica-visual",
      "title": "Tablero en vivo y cola de trabajo",
      "path": "completo",
      "branch": "feature/fabrica-visual",
      "plan": "docs/plans/fabrica-visual.md",
      "phase": "reviewing",
      "base_sha": "b3c3de1",
      "current_batch": 2,
      "created_at": "2026-11-29T14:00:00Z",
      "updated_at": "2026-11-29T15:04:05Z",
      "result": null,
      "stages": [
        {"number": 2, "name": "Rondas y veredictos", "batch": 2, "status": "reviewing",
         "rejections": 1, "rejection_base": 0, "approved_by": null}
      ],
      "review": {
        "batch": 2, "iteration": 2, "stages": [2, 3],
        "expected_reviewers": ["reviewer", "test-reviewer"],
        "verdicts": [
          {"reviewer": "reviewer", "stage": 2, "result": "APROBADA", "confidence": 0.9,
           "file": "trabajos/fabrica-visual/veredictos/t2-i2-reviewer.md", "reviewed_sha": "abc1234"}
        ]
      },
      "pause": null,
      "notes": []
    }
  ]
}
```
- `path`: `completo` | `directo` (igual que `camino` en `eventos.jsonl`).
- `stages[].status`: `pending` | `implementing` | `reviewing` | `returned` | `waiting_human` | `approved` (equivalen a ⬜ 🔨 🔍 🔁 ✋ ✅ del plan).
- `phase` (derivada por el script, nunca la escribe el orquestador): `planning` (sin etapas), `implementing`, `reviewing`, `waiting_human` (hay `pause`), `done` (`result` = `approved`), `stopped` (`result` = `stopped` o `escalated`). Son las columnas del tablero.
- `review`: solo la **ronda actual** (tanda, iteración, etapas, revisores esperados y sus veredictos). Las rondas anteriores quedan en los archivos de `veredictos/`. `reviewed_sha` es el "último SHA revisado" de cada revisor, que hace falta para retomar en otra sesión.
- `pause`: `null` o `{"reason": "manual_review" | "low_confidence" | "three_rejections" | "decision", "stages": [..], "since": "<ISO>", "detail": "<texto>"}`.
- `rejections` sube cuando una etapa pasa de `reviewing` a `returned`; `rejection_base` es el valor de `rejections` en la última decisión humana (D9): el límite de 3 se cuenta como `rejections - rejection_base`.
- Camino directo: `stages` vacío, `review.batch` y `review.stages` en `null` y los veredictos con `stage` = `null`.
- Las rutas de archivos son relativas a `.harness/`, para que el tablero las pida al mismo servidor.

**D5 · Interfaz de `board.py`** (fija aquí para que las etapas de prompts no dependan de las de código):
```
python3 <plugin>/board/board.py [--root <proyecto>] <subcomando>
  job-start    --id ID --title T --path completo|directo --branch B [--plan RUTA] [--stage "N|nombre|tanda" ...]
  stage-set    --id ID --stage N --status <status>
  review-start --id ID --iteration K --base-sha SHA --reviewer R [--reviewer R2] [--batch T --stage N ...]
  verdict-path --id ID --iteration K --reviewer R [--batch T]      # imprime la ruta absoluta donde escribir el archivo
  verdict      --id ID --reviewer R --result <resultado> --confidence C --file RUTA --reviewed-sha SHA [--stage N]
  pause        --id ID --reason <reason> --detail TEXTO [--stage N ...]
  close        --id ID --result approved|stopped|escalated
  dashboard    [--port P]                                          # etapa 5
  note-path    --id ID                                             # etapa 7
  resume       --id ID --decision approve|return [--note-file RUTA] # etapa 7
```
`--root` por defecto es `git rev-parse --show-toplevel` del directorio actual y, si falla, el directorio actual. `job-start` sobre un `id` existente actualiza `path`, `plan` y `stages` conservando lo demás (escalamiento del camino directo). Códigos de salida: `0` bien, `2` error de uso o de datos (mensaje en español a `stderr`), y el `board.json` queda intacto ante cualquier error. El orquestador ubica el script como `commands/statusline.md` (`${CLAUDE_PLUGIN_ROOT}` o, si no está reemplazado, `installPath` de `installed_plugins.json`).

**D6 · El tablero es un HTML autocontenido que se copia al proyecto y se sirve solo desde `.harness/`.** El plugin trae `board/dashboard.html` (HTML, CSS y JS en un archivo, sin CDN ni fuentes externas). El comando `/harness:tablero` lo copia a `.harness/index.html` (siempre, para tomar la versión del plugin) y levanta `python3 -m http.server <puerto> --bind 127.0.0.1 --directory .harness` en segundo plano. El tablero pide `board.json` cada 3 s con `cache: "no-store"`, muestra los trabajos en columnas por `phase`, una ficha por revisor esperado (gris hasta que llega su veredicto, luego con color por resultado y la confianza), destaca los de `waiting_human` y, al hacer clic, carga los archivos de veredicto y notas del trabajo. El contenido de esos archivos se pinta con `textContent`, nunca con `innerHTML`. Por qué `--directory .harness` y `127.0.0.1`: servir la raíz del proyecto expondría `.env` y código por HTTP, saltándose `S-01`. Textos visibles en español neutro formal (`R-02`, frontend). *Descartada:* servir el HTML desde la carpeta del plugin, porque el navegador no podría leer `board.json` del proyecto sin un servidor propio.

**D7 · Los comandos nuevos son comandos del plugin (`commands/*.md`) y la lógica de decisión vive en el orquestador.** `/harness:tablero`, `/harness:siguiente` y `/harness:retomar` son archivos cortos que dicen qué script correr y remiten a la sección del orquestador. Por qué: los escribe una persona, así que valen como su decisión explícita (aprobar o devolver no puede salir de un agente). *Descartada:* skills, porque se activan por descripción y un agente podría cargarlas por su cuenta.

**D8 · Qué dato vive dónde (sin duplicar la telemetría).**

| Dato | Dónde | Para qué |
|---|---|---|
| Estado actual de trabajos, etapas, ronda en curso y pausas | `.harness/board.json` | Tablero y retomar en otra sesión |
| Texto completo de cada veredicto, por tanda e iteración | `.harness/trabajos/<id>/veredictos/` | Auditoría y retomar con las observaciones |
| Tiempos, tokens, rechazos históricos, fricciones | `eventos.jsonl` y el reporte `.md` (fuera del repo) | Optimizar el harness con datos |
| Estado aprobado y bitácora | El plan en `docs/plans/` | Registro commiteado; manda sobre `board.json` |

`board.json` no lleva segundos ni tokens; `eventos.jsonl` no cambia salvo el campo `reanudado` de la etapa 8. Si `board.json` se pierde, el orquestador lo vuelve a crear desde el plan. Si `board.py` falla, el orquestador anota la fricción y **sigue el flujo** (como con la telemetría): el tablero es visibilidad, no un control.

**D9 · Retomar un trabajo pausado.** `/harness:retomar <id> aprobar` y `/harness:retomar <id> devolver <nota>`:
- `aprobar`: las etapas de la pausa quedan `approved` con `approved_by: "human"`, se anota en la bitácora "aprobada por una persona (<fecha>)" y, si toda la tanda está aprobada, el orquestador cierra la tanda como siempre (telemetría y commit de aprobación). Vale para `manual_review`, `low_confidence` y `decision`; también para `three_rejections` (P2 resuelta).
- `devolver <nota>`: la nota se guarda en `notas/`, las etapas pasan a `returned` sin contar como rechazo y `rejection_base` toma el valor de `rejections` (el límite de 3 vuelve a contar desde aquí). El orquestador entrega al `implementer` la nota y las observaciones bloqueantes del último archivo de veredicto de cada revisor; `<k>` sigue la numeración (`revisión 4:` tras tres rechazos).
- En otra sesión, el orquestador reconstruye el contexto con `board.json` (SHA base, tanda, iteración, `reviewed_sha` por revisor, rechazos), el plan, los archivos de veredicto y `git log`. La espera de usuario para la telemetría es `ahora - pause.since`; lo que se perdió del registro temporal va como `no medido`.

**D10 · Reanudar al mismo `implementer` solo dentro de la misma tanda y la misma sesión.** El orquestador guarda el identificador del agente `implementer` en su registro temporal (scratchpad, no en `board.json`: los identificadores no sirven entre sesiones). Tras un rechazo, si lo tiene, le escribe con `SendMessage` solo las etapas devueltas, las observaciones y `<k>`; si el agente ya no existe o la herramienta falla, crea uno nuevo con el encargo completo de hoy (plan B). Una tanda nueva siempre empieza con un `implementer` nuevo, para no arrastrar contexto. *Descartada:* guardar el identificador en `board.json`, porque en otra sesión nunca es válido.

**D11 · La cola se ejecuta de a un ítem por invocación.** `/harness:siguiente` toma la primera línea `- [ ]` de `.harness/backlog.md`, la marca `- [~]` con el `<id>` y la trata como un pedido nuevo (elige camino como siempre). Al cerrar (PR abierto o cambio directo aprobado) la marca `- [x]`; si queda pausada o detenida, sigue en `- [~]`. *Descartada:* encadenar ítems solos, porque abriría una serie de PR sin nadie mirando; quien quiera puede usar `/loop`.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola por tamaño: base del script (~350 líneas con pruebas); con la etapa 2 superaría el tope de 400. |
| 2 | 2, 3 | La etapa 3 aplica en prompts la interfaz fijada en D5, sin depender del código de la etapa 2; juntas dejan el primer incremento usable (veredictos en archivos y `board.json` en uso). 7 archivos, ~420 líneas. |
| 3 | 4 | Va sola: necesita una prueba manual del tablero en el navegador. |
| 4 | 5 | Va sola: necesita una prueba manual del comando en una sesión real; con la etapa 6 serían 10 archivos. |
| 5 | 6 | Va sola: con la etapa 5 superaría el tope de 8 archivos; necesita una prueba manual en sesión real. |
| 6 | 7 | Va sola: es crítica (`T-11`), tiene una prueba manual en otra sesión. |
| 7 | 8 | Va sola: necesita una prueba manual de `SendMessage` en una sesión real. |

## Etapas

### Etapa 1 — `board.py`: carpeta `.harness/`, trabajos y etapas
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** creamos `board/board.py` con la base del estado durable: resolver la raíz, crear `.harness/` y la línea en `.git/info/exclude`, leer y escribir `board.json` de forma atómica, y los subcomandos `job-start`, `stage-set` y `close`, con la fase derivada (D3, D4, D5).

**Archivos que se tocan:**
- `board/board.py` — nuevo: constantes de estados y fases, carga y guardado atómico, `job-start`, `stage-set`, `close`, cálculo de `phase`, `main()` con `argparse`. Compatible con Python 3.9.
- `tests/test_board_jobs.py` — nuevo: pruebas unitarias.
- `pytest.ini` — agrega `board` a `pythonpath` (configuración solo de pruebas: va en el commit rojo).

**Documentación (R-09):**
- `README.md` — "Estructura propuesta": carpeta `board/`; "Pruebas": el comando de cobertura suma `--cov=board`.
- `AGENTS.md` — se crea la sección "Estado de trabajos (`board.json`)" con la estructura de `.harness/` (D1), el esquema de trabajos y etapas (D4), las fases y que el único escritor es el orquestador a través de `board.py`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`pytest`, sobre `tmp_path`, sin git real salvo un caso que crea `.git/info/` a mano).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `job-start` en un proyecto sin `.harness/` → crea `.harness/board.json` con `schema_version` 1 y un trabajo sin etapas en `phase` `planning`.
  - `job-start` con `--stage "1|Nombre|1" --stage "2|Otra|1"` → dos etapas `pending` con su tanda, y `phase` `implementing`.
  - `job-start` con un `id` existente y `--path completo` → actualiza `path`, `plan` y `stages`, conserva `created_at` (escalamiento).
  - `job-start` con `--path` inválido → código 2, mensaje en español en `stderr` y `board.json` sin cambios.
  - `--stage` mal formado (`"1|Nombre"`) → código 2, sin cambios.
  - `stage-set` a `reviewing` → `phase` `reviewing`; todas `approved` sin `close` → `phase` sigue `reviewing` hasta `close`.
  - `stage-set` de `reviewing` a `returned` → `rejections` sube a 1; de `implementing` a `returned` → no sube.
  - `stage-set` con `id` o etapa inexistente → código 2, sin cambios.
  - `close --result approved` → `phase` `done`; `stopped` y `escalated` → `phase` `stopped`.
  - Primera escritura con `.git/` presente → agrega `.harness/` a `.git/info/exclude` una sola vez (segunda llamada no duplica la línea); sin `.git/` → no falla.
  - `board.json` existente con JSON inválido → código 2 y el archivo queda igual (no se pisa).
  - Escritura atómica → tras guardar no queda ningún archivo temporal en `.harness/`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `.venv/bin/python -m pytest --cov=hooks/scripts --cov=statusline --cov=board --cov-branch --cov-report=xml`
- `.venv/bin/diff-cover coverage.xml --compare-branch=<base> --fail-under=80`
- A mano: `python3 board/board.py --root <scratchpad>/demo job-start --id demo --title Demo --path directo --branch feature/demo` y leer `<scratchpad>/demo/.harness/board.json`.

**Lista para aprobar cuando:**
- `board/board.py` implementa `job-start`, `stage-set` y `close` con la interfaz de D5 y el esquema de D4 (claves en inglés, `phase` derivada, `rejections` solo sube de `reviewing` a `returned`).
- Ante cualquier error devuelve código 2 con mensaje en español y deja `board.json` byte a byte igual.
- La escritura es atómica (temporal en `.harness/` + `os.replace`) y no deja temporales.
- `.harness/` queda en `.git/info/exclude` sin duplicados y el script no toca `.gitignore`.
- El código corre en Python 3.9 (sin sintaxis de versiones posteriores) y cumple `R-01` a `R-10` y `PY-01` a `PY-03`.
- Hay commit 🔴 con solo pruebas (y `pytest.ini`) antes del 🟢; la suite completa pasa y la cobertura sobre el diff es ≥ 80 %.
- Documentación al día: `AGENTS.md` tiene la sección "Estado de trabajos (`board.json`)" con D1 y el esquema de trabajos y etapas; `README.md` lista `board/` y el comando de cobertura con `--cov=board`.

### Etapa 2 — `board.py`: rondas de revisión, veredictos y pausas
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** completamos el script con lo que hace falta para la revisión: `review-start`, `verdict-path`, `verdict` y `pause` (D2, D4, D5). `verdict-path` es el único lugar que arma el nombre `t<T>-i<k>-<revisor>.md` (o `directo-i<k>-<revisor>.md`), así el orquestador no lo repite (`R-10`).

**Archivos que se tocan:**
- `board/board.py` — subcomandos `review-start`, `verdict-path`, `verdict`, `pause`; `review` y `pause` en el esquema; `phase` `waiting_human` cuando hay pausa.
- `tests/test_board_reviews.py` — nuevo: pruebas unitarias.

**Documentación (R-09):**
- `AGENTS.md` — sección "Estado de trabajos (`board.json`)": agrega `review`, `verdicts`, `pause` y la regla de que `review` guarda solo la ronda actual (las anteriores, en `veredictos/`).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no (el script registra; la combinación de veredictos sigue en el orquestador).
- Casos de prueba (se escriben primero):
  - `review-start` con dos revisores y etapas 2 y 3 → `review` con `batch`, `iteration`, `stages`, `expected_reviewers` y `verdicts` vacío; reemplaza la ronda anterior.
  - `verdict-path --batch 2 --iteration 1 --reviewer reviewer` → imprime `<root>/.harness/trabajos/<id>/veredictos/t2-i1-reviewer.md` y crea la carpeta; sin `--batch` → `directo-i1-reviewer.md`.
  - `verdict` con `--result APROBADA --confidence 0.9 --stage 2` → agrega el veredicto a `review.verdicts` con `file` relativo a `.harness/` y `reviewed_sha`.
  - `verdict` con `REVISIÓN MANUAL` (con tilde y espacio) → se acepta tal cual.
  - `verdict` con resultado fuera del contrato, confianza fuera de 0–1 o no numérica → código 2, sin cambios.
  - `verdict` de un revisor que no está en `expected_reviewers` → código 2, sin cambios.
  - `verdict` sin `review-start` previo → código 2.
  - `verdict` repetido para el mismo revisor y etapa → reemplaza el anterior (no duplica).
  - `verdict` con `--file` que no existe → código 2 (el archivo se escribe antes de registrar).
  - `pause --reason low_confidence --stage 2` → `pause` con `since` en ISO UTC, etapa 2 en `waiting_human` y `phase` `waiting_human`; `reason` inválido → código 2.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Los mismos comandos de pytest y `diff-cover` de la etapa 1.
- A mano, en `<scratchpad>/demo`: `review-start`, `verdict-path`, escribir un archivo de prueba en esa ruta, `verdict`, `pause` y leer `board.json`.

**Lista para aprobar cuando:**
- Los cuatro subcomandos siguen la interfaz de D5 y el esquema de D4; `verdict` acepta solo `APROBADA`, `RECHAZADA` y `REVISIÓN MANUAL` y confianzas entre 0 y 1.
- `verdict-path` es el único lugar del código que arma el nombre del archivo de veredicto.
- Toda validación fallida devuelve código 2 y deja `board.json` igual.
- Hay 🔴 antes del 🟢, la suite pasa y la cobertura sobre el diff es ≥ 80 %; cumple `R-01` a `R-10` y `PY-01` a `PY-03`.
- Documentación al día: la sección de `AGENTS.md` describe `review`, `verdicts` y `pause`.

### Etapa 3 — El orquestador guarda veredictos y mantiene `board.json`
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** enseñamos al orquestador a usar `board.py` en los mismos momentos en que hoy marca el plan, y a guardar cada respuesta de revisor como archivo (D2, D5, D8). Sin cambiar la combinación de veredictos ni a los revisores.

**Archivos que se tocan:**
- `agents/orchestrator.md` — sección nueva "Estado del trabajo (`board.json` y veredictos)": cómo ubicar el script (D5); `job-start` al presentar el plan o al empezar un camino directo (y de nuevo al escalar); `stage-set` cada vez que marca una etapa en el plan; `review-start` antes de lanzar revisores; por cada respuesta, `verdict-path` → guardar la respuesta completa sin editar con `Write` → `verdict` por etapa; `pause` al pausar; `close` al cerrar. Si `board.py` falla, anota la fricción y sigue. Referencias cortas desde los pasos 4.2, 4.4, 4.5 y desde "Camino directo" (sin reescribirlos).
- `skills/self-evaluation/SKILL.md` — sección 1: una línea con la tabla de D8 resumida (qué vive en `board.json` y qué en `eventos.jsonl`) y que la telemetría no cambia.

**Documentación (R-09):**
- `AGENTS.md` — sección "Estado de trabajos (`board.json`)": tabla "qué dato vive dónde" (D8) y que los veredictos los escribe el orquestador (D2); fila del `orchestrator` en el catálogo: mantiene `board.json` y guarda los veredictos.
- `README.md` — "Cómo trabaja el harness": un párrafo sobre `.harness/` (estado y veredictos por trabajo, ignorado por git localmente).
- `CHANGELOG.md` — `[Sin publicar]`, "Agregado": estado durable en `.harness/` con `board.py` y veredictos en archivos (etapas 1 a 3).

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Tipos exigidos: ninguno nuevo; `pytest` sigue verde.
- Crítica: no.

**Cómo lo comprobamos:**
- `grep -n "board.py" agents/orchestrator.md AGENTS.md skills/self-evaluation/SKILL.md`.
- Leer la sección nueva y comprobar que cada subcomando de D5 (`job-start` a `close`) tiene su momento.
- `.venv/bin/python -m pytest -q` en verde.

**Lista para aprobar cuando:**
- `agents/orchestrator.md` dice cuándo se llama cada subcomando de las etapas 1 y 2, que el archivo de veredicto es la respuesta completa del revisor sin editar y que un fallo de `board.py` no detiene el flujo.
- Los revisores (`agents/reviewer.md`, `agents/test-reviewer.md`) no cambian y siguen sin herramientas de escritura; la combinación de veredictos, el árbol limpio y el commit "solo del plan" quedan como estaban.
- `skills/self-evaluation/SKILL.md` deja claro que `board.json` no lleva tiempos ni tokens y que `eventos.jsonl` no cambia.
- Nada contradice D1, D2, D4, D5 ni D8.
- Documentación al día: `AGENTS.md` tiene la tabla de D8 y la fila del orquestador actualizada; `README.md` explica `.harness/`; `CHANGELOG.md` registra el cambio.
- Un commit `docs(fabrica-visual-E3): …` por iteración.

### Etapa 4 — Tablero HTML autocontenido
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** creamos `board/dashboard.html` según D6: columnas por fase, tarjetas por trabajo con su rama, camino, tanda e iteración, fichas por revisor, trabajos en espera destacados y un panel que muestra los archivos del trabajo al hacer clic.

**Archivos que se tocan:**
- `board/dashboard.html` — nuevo: HTML, CSS y JS en un solo archivo, sin recursos externos; textos en español neutro formal; etiquetas para cada `phase` y cada `status` de `board.py`.
- `tests/test_dashboard_html.py` — nuevo: pruebas estructurales que leen el archivo con un helper que devuelve texto vacío si no existe (así el rojo es un fallo de aserción, `T-12`).

**Documentación (R-09):**
- `README.md` — "Estructura propuesta": `board/dashboard.html`. Cómo se abre se documenta en la etapa 5, junto con el comando.
- `AGENTS.md` — sin cambios de documentación — el tablero aún no tiene forma de usarse; su entrada llega con el comando en la etapa 5.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias estructurales (`pytest`) + prueba manual en el navegador (no hay infraestructura de pruebas de JS en el repo y no se agrega una dependencia por esto).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - El archivo no referencia recursos externos → ningún `src=`, `href=`, `@import` ni `fetch(` apunta a `http://`, `https://` o `//`.
  - Pide `board.json` → contiene un `fetch` de `board.json` con `no-store`.
  - Cada valor de las constantes de fases y estados de `board.py` (importadas, no copiadas) tiene una etiqueta en el HTML → falla si se agrega un estado sin etiqueta.
  - No usa `innerHTML` ni `insertAdjacentHTML` (el contenido de los archivos se pinta con `textContent`).
  - Tiene `lang="es"` y no contiene textos de interfaz en inglés de una lista de control (`Loading`, `Error`, `Waiting`).
- Cobertura mínima sobre lo cambiado: no aplica a HTML (no hay cobertura de JS); se justifica aquí (`T-09`).

**Cómo lo comprobamos:**
- `.venv/bin/python -m pytest tests/test_dashboard_html.py`.
- Prueba manual: copiar el HTML como `index.html` a `<scratchpad>/demo/.harness/` junto con un `board.json` de ejemplo (un trabajo en `reviewing` con una ficha completa y otra pendiente, uno en `waiting_human`, uno `done`), servir con `python3 -m http.server 8765 --bind 127.0.0.1 --directory <scratchpad>/demo/.harness` y abrirlo; cambiar `board.json` y ver que el tablero se actualiza en menos de 5 s sin recargar; hacer clic en una tarjeta y ver el texto de su archivo de veredicto; con `board.json` ausente o inválido, el tablero muestra un aviso en español y sigue consultando.

**Lista para aprobar cuando:**
- El archivo es uno solo, sin dependencias externas, y las pruebas estructurales pasan.
- La prueba manual muestra: columnas por fase, fichas por revisor (gris hasta su veredicto, luego resultado y confianza), trabajos en espera destacados, actualización sola cada 3 s y lectura de archivos al hacer clic.
- Los archivos del trabajo se pintan como texto, nunca como HTML.
- Textos visibles en español neutro formal (`R-02`); el JS cumple `R-03` a `R-06` y `R-10`.
- Hay 🔴 antes del 🟢; la suite pasa.
- Documentación al día: `README.md` lista `board/dashboard.html`; `AGENTS.md` sin cambios — el tablero se documenta con su comando en la etapa 5.

### Etapa 5 — Comando `/harness:tablero`
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** agregamos el subcomando `dashboard` a `board.py` (crea `.harness/` si falta, copia `dashboard.html` a `.harness/index.html` e imprime el comando del servidor y la URL) y el comando del plugin que lo ejecuta y levanta el servidor en segundo plano (D6, D7).

**Archivos que se tocan:**
- `board/board.py` — subcomando `dashboard [--port P]` (por defecto 8765; puerto fuera de 1024–65535 → código 2).
- `tests/test_board_dashboard.py` — nuevo: pruebas unitarias.
- `commands/tablero.md` — nuevo: corre `board.py dashboard` (ubicando el script como `commands/statusline.md`), levanta el servidor que imprime con `run_in_background`, informa la URL en una línea; si el puerto está ocupado, propone otro con `--port`.

**Documentación (R-09):**
- `README.md` — sección nueva "Tablero en vivo (opcional)": `/harness:tablero`, la URL, que solo sirve `.harness/` en `127.0.0.1` y cómo detenerlo.
- `AGENTS.md` — "Estado de trabajos": una línea sobre el tablero y el comando.
- `CHANGELOG.md` — `[Sin publicar]`: tablero HTML y comando `/harness:tablero` (etapas 4 y 5).

**Pruebas:**
- TDD: sí (el subcomando); `commands/tablero.md` es prompt.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `dashboard` en un proyecto sin `.harness/` → crea la carpeta, copia `index.html` idéntico a `board/dashboard.html` y agrega la línea a `.git/info/exclude` si hay `.git/`.
  - `dashboard` con un `index.html` viejo → lo reemplaza por la versión del plugin.
  - La salida incluye `--bind 127.0.0.1`, `--directory` con la ruta de `.harness` y la URL con el puerto.
  - `--port 9000` → la salida usa 9000; `--port 80` o `--port abc` → código 2.
  - No crea ni modifica `board.json`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Los comandos de pytest y `diff-cover` de la etapa 1.
- Prueba manual en una sesión real con `claude --plugin-dir /Users/kuroro/dev/harness` sobre un proyecto de prueba: ejecutar `/harness:tablero`, abrir la URL y ver el tablero con el `board.json` del proyecto.

**Lista para aprobar cuando:**
- `/harness:tablero` deja el tablero abierto en `http://127.0.0.1:<puerto>/` sirviendo solo `.harness/`.
- El subcomando cumple los casos de arriba, con 🔴 antes del 🟢 y cobertura sobre el diff ≥ 80 %.
- Documentación al día: `README.md` tiene "Tablero en vivo (opcional)"; `AGENTS.md` menciona el comando; `CHANGELOG.md` registra tablero y comando.

### Etapa 6 — Cola de trabajo y `/harness:siguiente`
**Estado:** ✅ Aprobada
**Tanda:** 5

**Qué vamos a hacer:** agregamos `board/backlog.py`, que lee y marca `.harness/backlog.md`, y el comando que toma el siguiente ítem sin marcar y lo procesa como un pedido nuevo (D11).

**Archivos que se tocan:**
- `board/backlog.py` — nuevo: `next` (imprime el número de línea y el texto del primer `- [ ]`; código 3 si no hay ninguno; si falta el archivo, lo crea con un encabezado y una línea de ejemplo comentada en Markdown y devuelve 3) y `mark --line N --status in_progress|done --id ID` (cambia `[ ]` → `[~]` o `[~]` → `[x]` y agrega `— <id>`). Reutiliza la escritura atómica y la resolución de raíz de `board.py` (`R-10`).
- `tests/test_backlog.py` — nuevo: pruebas unitarias.
- `commands/siguiente.md` — nuevo: corre `next`; si no hay ítems, lo dice en una línea; si hay, `mark … in_progress` y remite a la sección del orquestador.
- `agents/orchestrator.md` — sección corta "Cola de trabajo": el ítem es un pedido nuevo (elige camino, toma el ticket si el texto lo trae); `mark … done` al cerrar; si se pausa o se detiene, queda `[~]`; un ítem por invocación.

**Documentación (R-09):**
- `README.md` — sección "Cola de trabajo": formato de `backlog.md` y `/harness:siguiente`.
- `AGENTS.md` — "Estado de trabajos": `backlog.md` en la estructura y el comando.
- `CHANGELOG.md` — `[Sin publicar]`: cola de trabajo.

**Pruebas:**
- TDD: sí (`backlog.py`); el comando y el orquestador son prompts.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Backlog con `[x]`, `[~]` y dos `[ ]` → `next` devuelve el primer `[ ]` con su número de línea.
  - Backlog sin `[ ]` → código 3 y mensaje "no hay ítems pendientes".
  - Backlog inexistente → lo crea con encabezado y devuelve 3.
  - Ítems con sangría o con `*` en vez de `-` → se reconocen; texto con `[ ]` en medio de la línea no se confunde con una casilla.
  - `mark --line N --status in_progress` sobre `[ ]` → `[~] … — <id>`; `done` sobre `[~]` → `[x]`.
  - `mark` sobre una línea que no es un ítem, sobre `[x]` o con línea fuera de rango → código 2 y archivo sin cambios.
  - El resto del archivo (otras líneas, final de línea) queda igual byte a byte.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Los comandos de pytest y `diff-cover` de la etapa 1.
- Prueba manual en una sesión real: un `backlog.md` con dos ítems chicos; `/harness:siguiente` toma el primero, lo marca `[~]`, lo resuelve por el camino que corresponda y lo marca `[x]`; el segundo queda `[ ]`.

**Lista para aprobar cuando:**
- `backlog.py` cumple los casos de arriba, reutiliza la escritura atómica de `board.py` y no duplica lógica.
- `/harness:siguiente` procesa un solo ítem y respeta la elección de camino y todos los controles actuales.
- Hay 🔴 antes del 🟢 y cobertura sobre el diff ≥ 80 %.
- Documentación al día: `README.md` explica el formato y el comando; `AGENTS.md` lo lista; `CHANGELOG.md` lo registra.

### Etapa 7 — Retomar un trabajo pausado: `/harness:retomar`
**Estado:** ✅ Aprobada
**Tanda:** 6

**Qué vamos a hacer:** agregamos a `board.py` los subcomandos `note-path` y `resume`, el comando `/harness:retomar <id> aprobar|devolver <nota>` y la sección del orquestador que reconstruye el contexto en otra sesión (D9).

**Archivos que se tocan:**
- `board/board.py` — `note-path` (ruta en `notas/` con fecha y hora UTC) y `resume --decision approve|return [--note-file RUTA]`.
- `tests/test_board_resume.py` — nuevo: pruebas unitarias.
- `commands/retomar.md` — nuevo: valida argumentos; para `devolver`, guarda la nota en la ruta de `note-path`; llama a `resume` y remite a la sección del orquestador.
- `agents/orchestrator.md` — sección "Retomar un trabajo pausado": qué lee (board, plan, archivos de veredicto, `git log`), qué hace con `aprobar` y con `devolver`, cómo fija `<k>`, la bitácora ("aprobada por una persona") y la espera de usuario desde `pause.since`. Solo se retoma con el comando escrito por una persona.

**Documentación (R-09):**
- `README.md` — sección "Retomar un trabajo pausado".
- `AGENTS.md` — "Contrato de veredicto": en la tabla de combinación, la acción de pausa remite a `/harness:retomar` y aclara que una aprobación humana queda registrada con `approved_by: "human"`; "Estado de trabajos": `notas/`.
- `CHANGELOG.md` — `[Sin publicar]`: comando `/harness:retomar`.

**Pruebas:**
- TDD: sí (subcomandos); comando y orquestador son prompts.
- Tipos exigidos: unitarias + mutación.
- Crítica: **sí** — en otra sesión, lo que `resume` deja en `board.json` decide qué etapas cuentan como aprobadas. Mutación (`T-11`, `PY-07`) sobre las funciones de `resume`, en una copia en el scratchpad, con puntaje ≥ 70 %.
- Casos de prueba (se escriben primero):
  - Trabajo con `pause` `low_confidence` en etapa 2 + `approve` → etapa 2 `approved`, `approved_by` `human`, `pause` en `null`, `phase` según las demás etapas.
  - Lo mismo con `manual_review` y `decision` → mismo resultado.
  - `return` con nota → etapas de la pausa en `returned`, `rejections` igual, `rejection_base` = `rejections`, `notes` incluye la ruta relativa, `pause` en `null`.
  - `return` sin `--note-file` o con un archivo inexistente → código 2, sin cambios.
  - `resume` sobre un trabajo sin pausa o inexistente → código 2, sin cambios.
  - `approve` solo toca las etapas listadas en la pausa; las demás conservan su estado.
  - `three_rejections` + `approve` → se acepta y se registra `approved_by` `human` (P2 resuelta).
  - `note-path` → ruta dentro de `trabajos/<id>/notas/` con marca de tiempo UTC (reloj inyectado, `T-06`) y carpeta creada.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas; mutación ≥ 70 % sobre `resume`.

**Cómo lo comprobamos:**
- Los comandos de pytest y `diff-cover` de la etapa 1; mutación con `mutmut` sobre la copia, según `PY-07`.
- Prueba manual: en un proyecto de prueba, provocar una pausa (por ejemplo, pedir a un revisor una confianza baja), cerrar la sesión, abrir otra y ejecutar `/harness:retomar <id> devolver <nota>`; el orquestador entrega al `implementer` la nota y las observaciones del último veredicto con `revisión <k>:` correcta. Repetir con `aprobar` y ver el commit de aprobación de la tanda.

**Lista para aprobar cuando:**
- `resume` y `note-path` cumplen los casos de arriba; mutación ≥ 70 % sobre `resume`.
- El orquestador solo retoma con el comando escrito por una persona; el límite de 3 rechazos cuenta desde `rejection_base`; la aprobación humana queda en `board.json` y en la bitácora.
- La prueba manual en otra sesión funciona con `aprobar` y con `devolver`.
- Hay 🔴 antes del 🟢; la suite pasa; cobertura sobre el diff ≥ 80 %.
- Documentación al día: `README.md` tiene "Retomar un trabajo pausado"; `AGENTS.md` actualiza la tabla de combinación y la carpeta `notas/`; `CHANGELOG.md` lo registra.

### Etapa 8 — Reanudar al mismo `implementer` tras un rechazo
**Estado:** ✅ Aprobada
**Tanda:** 7

**Qué vamos a hacer:** el orquestador reanuda con `SendMessage` al `implementer` que hizo la tanda cuando una etapa vuelve rechazada, con plan B si ya no existe (D10), y la telemetría lo distingue para medir el ahorro.

**Archivos que se tocan:**
- `agents/orchestrator.md` — paso 4.2 y rama "RECHAZADA" del 4.5: guardar el identificador del `implementer` en el registro temporal; tras un rechazo, `SendMessage` con las etapas devueltas, sus observaciones bloqueantes y `<k>`; plan B si falla; tanda nueva → `implementer` nuevo. Igual en "Camino directo", paso 6.
- `agents/implementer.md` — "Si las etapas vuelven de revisión": si te reanudan, ya tienes el plan y las skills; relee solo los archivos que cambiaron y las observaciones.
- `skills/self-evaluation/SKILL.md` — campo `reanudado` (`true` | `false`) en las líneas del `implementer` de `eventos.jsonl`; las líneas sin el campo se leen como `false`; cómo anotar los tokens de un agente reanudado (según lo que muestre la prueba manual: si la herramienta informa tokens acumulados, se anota la diferencia y se dice en el reporte).

**Documentación (R-09):**
- `AGENTS.md` — fila del `orchestrator` en el catálogo (reanuda al `implementer` tras un rechazo); fila de `self-evaluation` (campo `reanudado`).
- `README.md` — sin cambios de documentación — es un detalle interno del flujo sin efecto visible para quien usa el harness, salvo el ahorro de tokens.
- `CHANGELOG.md` — `[Sin publicar]`, "Cambiado".

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Tipos exigidos: ninguno nuevo; `pytest` sigue verde. Prueba manual en sesión real.
- Crítica: no.

**Cómo lo comprobamos:**
- Prueba manual con `claude --plugin-dir /Users/kuroro/dev/harness` sobre un proyecto de prueba: forzar un rechazo y verificar (1) que el orquestador usa `SendMessage` con el mismo agente, (2) que el `implementer` corrige sin releer todo el plan, (3) qué tokens informa la herramienta para el agente reanudado (por iteración o acumulados), y (4) el plan B abriendo otra sesión.
- `.venv/bin/python -m pytest -q` en verde.

**Lista para aprobar cuando:**
- `agents/orchestrator.md` describe la reanudación, el plan B y que una tanda nueva usa un `implementer` nuevo; el identificador no se guarda en `board.json`.
- `agents/implementer.md` explica qué hacer al ser reanudado sin aflojar `T-12` (`revisión <k>:`, sin `--amend` ni `rebase`).
- `skills/self-evaluation/SKILL.md` define `reanudado` y cómo se anotan los tokens según lo que mostró la prueba manual, con el resultado anotado en el reporte del `implementer`.
- La prueba manual confirma la reanudación y el plan B.
- Documentación al día: `AGENTS.md` actualiza las filas del orquestador y de `self-evaluation`; `CHANGELOG.md` lo registra; `README.md` sin cambios por el motivo indicado.
- Un commit `docs(fabrica-visual-E8): …` por iteración.

## Riesgos y cosas a vigilar
- **`${CLAUDE_PLUGIN_ROOT}` no siempre llega a la Bash del orquestador** → mismo respaldo que `commands/statusline.md` (`installPath` en `installed_plugins.json`), escrito una sola vez en la sección del orquestador (etapa 3) y reutilizado por los comandos.
- **Servir archivos del proyecto por HTTP** → solo `.harness/` y solo `127.0.0.1` (D6); `.harness/` no contiene secretos, y los veredictos no deben copiar contenido de archivos protegidos por `S-01` (los revisores no pueden leerlos).
- **`board.json` y el plan se desincronizan** → manda el plan (D8); un fallo de `board.py` se anota como fricción y no frena el flujo.
- **`.git/info/exclude` en worktrees y submódulos** (`.git` es un archivo) → resuelto en la etapa 1: `board.py` pide la ruta a `git rev-parse --git-path info/exclude`, con respaldo a `.git/info/` si no hay `git`.
- **Más trabajo para el orquestador en cada ronda** → son llamadas cortas a un script; si la telemetría muestra que pesan, se agrupan en la retrospectiva.
- **`SendMessage` puede no estar disponible o informar tokens acumulados** → la etapa 8 lo verifica a mano antes de fijar la regla de telemetría; el plan B mantiene el comportamiento de hoy.
- **El tablero no tiene pruebas de JS** → pruebas estructurales en Python y prueba manual en la etapa 4 (justificado en `T-09`).
- **Varias etapas tocan `agents/orchestrator.md` y `AGENTS.md`** → secciones distintas y nuevas, en tandas distintas.

## Fuera de alcance
- Merge automático a ramas protegidas (sigue siendo de una persona).
- Cambiar qué revisores participan, el contrato de veredicto o su combinación (sigue en el orquestador; no hay agente "approver").
- Veredictos sin confianza.
- Cambiar `agents/reviewer.md` o `agents/test-reviewer.md`.
- Encadenar ítems de la cola sin intervención (D11).
- Reanudar a los revisores con `SendMessage`.
- Subir la versión del plugin o publicar.
- Un tablero con varios proyectos a la vez (es por proyecto).

## Decisiones resueltas por el usuario (2026-11-29)
- **P1 · `.harness/` queda local e ignorado** (D1). No se commitea ni `backlog.md` ni los veredictos.
- **P2 · Con 3 rechazos, `aprobar` está permitido**: es la decisión explícita de una persona, queda registrada con `approved_by: "human"` en `board.json` y en la bitácora, y después igual hay revisión humana en el PR.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/harness/20261129_fabrica-visual.md`.
- Decisiones P1 y P2 resueltas por el usuario (2026-11-29); SHA base de la tanda 1: `9ce2ec1`.
- Tanda 1 (etapa 1) aprobada. SHA base `9ce2ec1`. E1: reviewer 0.90, test-reviewer 0.95, 1 rechazo (`.harness/` no quedaba ignorada en worktrees). Cobertura global: 78 % (base 70 %). Tiempos y tokens en el reporte. Menores anotados: [menor] E1 `board.py:115`: el detalle de los errores de `argparse` sale en inglés y no tiene prueba. [menor] E1: `load_board` solo valida que `jobs` sea lista; un trabajo con estructura incompleta termina en `KeyError` (código 1). [menor] E1 · PY-03: `find_job` no documenta `Raises:`. [menor] E1 · T-06: la prueba del worktree no aísla `commit.gpgsign` ni la configuración global de git. [menor] E1 · T-02: `approved_by` y `rejection_base` solo se comprueban en su valor inicial (lo cubre la etapa 2 si los modifica). [menor] E1: rutas de `OSError` al escribir sin prueba. [menor] E1: `git_exclude_path` hereda `GIT_DIR` del entorno. [menor] fuera de alcance: carpeta vacía `nonexistent/` en la raíz del repo.
- SHA base de la tanda 2: `24257cd`.
- Tanda 2 (etapas 2 y 3) aprobada. SHA base `24257cd`. E2: reviewer 0.88, test-reviewer 0.92, 0 rechazos. E3: reviewer 0.85, 0 rechazos. Incluye los menores de la etapa 1 (commits `b06eb38`, `358db25`). Cobertura global: 83,3 % de líneas y 73,0 % de ramas (la referencia anterior, 78 %, era el total combinado de coverage.py). Tiempos y tokens en el reporte. Menores anotados: [menor] E2 · T-04: faltan pruebas de `review-start` con revisor inválido o trabajo inexistente y de `verdict` con trabajo inexistente. [menor] E2 · T-01: `board.py:557-558` (`OSError` al crear la carpeta de veredictos) sin prueba. [menor] E2 · R-10: helpers de prueba duplicados entre `test_board_reviews.py` y `test_board_jobs.py`; moverlos a `tests/conftest.py`. [menor] E2 · PY-03: docstrings parciales en `check_reviewer_name`, `parse_confidence` y `find_stage`. [menor] E2: `review-start --stage N` sin `--batch` descarta las etapas sin aviso, y `--batch` sin `--stage` deja `stages` vacío. [menor] E2: `verdict --file` acepta cualquier archivo dentro de `.harness/`. [menor] E1: `--id` no se valida con un patrón; un `id` con `../` sacaría la carpeta de veredictos de `.harness/` (validar en `job_start`). [menor] E3: `agents/orchestrator.md:116` queda como continuación del último sub-ítem del paso 5; separar con líneas en blanco. [menor] E3: aclarar en `agents/orchestrator.md:157-163` qué es `--iteration`, que en el camino directo `verdict-path` va sin `--batch` y que `pause` lleva `--stage`. [menor] E3/plan: tras `pause` no hay forma de quitar la pausa hasta `resume` (etapa 7); si la persona responde en el chat, `phase` queda en `waiting_human` hasta el `close`: tenerlo presente en la etapa 7.
- SHA base de la tanda 3: `6b76422`.
- Tanda 3 (etapa 4) aprobada. SHA base `6b76422`. E4: reviewer 0.85, test-reviewer 0.90, 2 rechazos (foco del teclado y pruebas estructurales débiles; luego `R-05` en el JS de la corrección). Cobertura global: 83,31 % de líneas y 73,01 % de ramas. Tiempos y tokens en el reporte. La prueba manual en navegador (Safari/Firefox, teclado, lector de pantalla, tema oscuro, 360 px, `file://`) queda pedida al usuario. Menores anotados: [menor] E4: `lastSignature` se actualiza antes de pintar, así que el aviso de fallo de pintado dura una sola consulta (`dashboard.html:466`). [menor] E4: `RESULT_APPROVED_VERDICT` y `RESULT_REJECTED_VERDICT` declaradas y sin uso; `PHASE_ORDER` repite valores. [menor] E4: `selectJob` llama a `renderBoard` sin la protección de `poll`. [menor] E4 · T-02: la prueba del aviso de pintado no exige que `renderBoard` quede dentro del `try`; los valores de `PARENT_SEGMENT` y `CARD_CLASS` no tienen prueba. [menor] E4: sin `AbortController` con tiempo límite en el `fetch`; `aria-live` relee todo el panel. [menor] E4: `test_fetches_board_json_without_cache` verifica las piezas por separado; `HTML_INJECTION_APIS` no cubre `insertAdjacentElement`. [menor] E1/E2 (de `board.py`): un trabajo del camino directo con `review-start` queda en fase `planning` porque `derive_phase` mira solo las etapas; el tablero lo muestra en "En planificación".
- SHA base de la tanda 4: `6feb7b3`.
- Tanda 4 (etapa 5) aprobada. SHA base `6feb7b3`. E5: reviewer 0.85, test-reviewer 0.93, 0 rechazos. Incluye los menores de la etapa 4 (commits `8089931`, `c9554ac`). Cobertura global: 83,83 % de líneas y 73,25 % de ramas. Tiempos y tokens en el reporte. Queda pedida al usuario la prueba manual de `/harness:tablero` en una sesión real. Menores anotados: [menor] E5: el servidor en segundo plano no imprime nada al arrancar (stdout en búfer): agregar `-u` al comando y aclararlo en `commands/tablero.md:16`. [menor] E5: `python3 -m http.server` corre con la raíz del proyecto en `sys.path[0]`; usar `python3 -I`. [menor] E5 · R-09: falta una coma en `AGENTS.md:109`. [menor] E5: si `copyfile` falla tras `makedirs`, "No se modificó nada" no es exacto. [menor] E5 · T-04: faltan los límites exactos del puerto (1024 y 65535). [menor] E5 · T-12: tres pruebas fallan en rojo con `IndexError`/`FileNotFoundError` indirectos; afirmar antes el código de salida. [menor] E4 · T-02: las pruebas estructurales por regex son guardias de forma, no de comportamiento.
- SHA base de la tanda 5: `6481f8d`.
- Tanda 5 (etapa 6) aprobada. SHA base `6481f8d`. E6: reviewer 0.88, test-reviewer 0.93, 2 rechazos (`mark --status done` podía cerrar el ítem de otro trabajo; luego pruebas insuficientes sobre el código de la corrección, `T-02`). Incluye los menores de la etapa 5 (commits `4b5a10d`, `0108071`). Cobertura global: 85,84 % de líneas y 76,34 % de ramas. Tiempos y tokens en el reporte. Cambio respecto al plan: `mark --status done --id ID` funciona sin `--line` (busca la única línea `[~]` que termina en `— <id>`) y `done` exige ese sufijo; `--line` sigue siendo obligatorio con `in_progress`. Queda pedida al usuario la prueba manual de `/harness:siguiente` en una sesión real. Menores anotados: [menor] E6: líneas de más de 120 caracteres en `board/backlog.py:60-64,174` y en `tests/test_backlog.py:126,147,268`. [menor] E6: `has_job_suffix` se evalúa dos veces (`backlog.py:212-214`). [menor] E6: el mensaje de fallo de `ensure_git_exclude` nombra `backlog.md` (`backlog.py:161`). [menor] E6: `mark_done_either_way` al final del archivo de pruebas y textos armados con `%`. [menor] E6: `os.replace` cambia el modo del `backlog.md` de la persona a `0o644` y reemplaza un symlink. [menor] E6: `allowed-tools: Bash(python3:*)` de `commands/siguiente.md` cubre todo el turno en que se procesa el ítem; evaluar si se puede acotar. [menor] E6: `[X]` en mayúscula no se reconoce como casilla; `backlog.py:260` sin cobertura. [menor] fuera de alcance: carpeta vacía `nonexistent/` en la raíz del repo.
- SHA base de la tanda 6: `6d14aa4`.
- Tanda 6 (etapa 7, crítica) aprobada. SHA base `6d14aa4`. E7: reviewer 0.92, test-reviewer 0.93 (mutación 87 de 87 sobre las funciones de `resume`, notas y rutas), 2 rechazos (huecos en los prompts sobre autoridad humana, etapas de la pausa y `pause.since`; luego `<k>` incoherente entre agentes, `R-09`). Incluye menores de E1 (`917d2d9`, `1f9a9fc`), E2 (`fbf116e`, `ab3cc71`) y E6 (`5d9a0b1`, `a4e3623`, `7f6f6fe`). Cobertura global: 87,14 % de líneas y 78,47 % de ramas. Tiempos y tokens en el reporte. Cambios respecto al plan: `commands/retomar.md` lleva `disable-model-invocation: true`; `resume` imprime en stdout una línea JSON con la pausa que quitó; `pause --stage` lista solo las etapas que esperan decisión; `<k>` pasa a ser el número de ronda de corrección de la etapa (rechazos más devoluciones de una persona); `--id` se valida en todos los subcomandos. Queda pedida al usuario la prueba manual de `/harness:retomar` en otra sesión (incluido comprobar que el modelo no puede invocarlo). Menores anotados: [menor] E7: `relative_verdict_file` acota a toda `.harness/` y no a `trabajos/<id>/veredictos/`. [menor] E7: `note-path` repite nombre dentro del mismo segundo y no comprueba si la ruta ya existe o es un enlace. [menor] E2: un directo con todos los veredictos queda en fase `implementing` hasta el `close`. [menor] E7 · R-09: la definición de `<k>` está en `AGENTS.md:89` y en `testing-standards:196`; la advertencia sobre `/loop` en tres archivos (mantenerlas alineadas). [menor] E7 · T-12: tres pruebas de la salida de `resume` fallan en rojo con `JSONDecodeError` en vez de una aserción. [menor] fuera de alcance: carpeta vacía `nonexistent/` en la raíz del repo.
- SHA base de la tanda 7: `7b0e004`.
- Tanda 7 (etapa 8) aprobada. SHA base `7b0e004`. E8: reviewer REVISIÓN MANUAL (0.90) tras 1 rechazo (regla de tokens contradictoria, `R-09`); **aprobada por una persona (2026-11-29)**, que eligió cerrar la etapa con la prueba manual pendiente. Incluye los menores de código de la etapa 7 (commits `de28c8f`, `308bf0f`, `d34dcb8`, `9c505b8`, `a80537d`), aprobados por el test-reviewer (0.93, mutación 17 de 17). Cobertura global: 87,21 % de líneas y 78,47 % de ramas. Tiempos y tokens en el reporte. Medición del orquestador (dos casos): al reanudar un `implementer` con `SendMessage`, `subagent_tokens` informa el tamaño del contexto y no el consumo de la vuelta. Menores anotados: [menor] E8: en la sección 3 de `self-evaluation` el paréntesis que explica el plan B quedó detrás de la advertencia de tokens (`SKILL.md:43`). [menor] E7 · T-12: `9c505b8` está rotulado como caracterización pero falla en su propio commit (es un rojo válido con mensaje inexacto; no se reescribe la historia). [menor] E7: `OTHER_JOB_ID` declarada en mitad de `tests/test_board_reviews.py`.
- **Pruebas manuales pendientes de una persona (antes de mergear el PR):** `/harness:tablero` en una sesión real (etapa 5); `/harness:siguiente` con un `backlog.md` de dos ítems (etapa 6); `/harness:retomar <id> aprobar|devolver <nota>` en otra sesión, incluido comprobar que el modelo no puede invocarlo (etapa 7); reanudación del `implementer` observada por una persona y plan B en otra sesión (etapa 8). El tablero (etapa 4) ya fue visto por el usuario.
