# AGENTS.md

Catálogo y convenciones de los agentes del harness. Este archivo también sirve como guía para cualquier agente de IA que trabaje sobre este repositorio.

> Estado: **en diseño**. Los agentes listados abajo son una propuesta inicial y se irán ajustando.

## Modelo de orquestación

```
                 ┌──────────────────────┐
  Usuario ─────▶ │  Orquestador (main)  │
                 └──────────┬───────────┘
                            │ delega
        ┌───────────────┬───┴───────────┬───────────────┬───────────────┐
        ▼               ▼               ▼               ▼               ▼
   Sub-agente A    Sub-agente B    Sub-agente C    Sub-agente D        ...
   (explorar)     (arquitectura,   (planificar)    (implementar)
                   opcional, solo
                   solución nueva)
```

- El **orquestador** recibe la petición, la clasifica en uno de dos caminos (**directo** para cambios chicos y claros, **completo** con plan, un solo `implementer` y una sola ronda de revisión, ver [Camino directo](#camino-directo)), decide el plan y delega.
- Los **sub-agentes** tienen un propósito único, contexto aislado y devuelven un resultado resumido al orquestador.
- Las **skills** aportan conocimiento a cualquiera de ellos; los **hooks** imponen reglas que ningún agente puede saltarse.

## Catálogo

| Agente | Rol | Herramientas | Modelo | Estado |
|---|---|---|---|---|
| [`orchestrator`](./agents/orchestrator.md) | Dev senior + arquitecto + AI engineer + profesor. Entiende la petición, planifica, coordina sub-agentes y responde en español neutro, de forma breve y explicando más solo si se lo piden. Clasifica cada pedido y elige el camino (directo o completo). Su prompt es un núcleo corto (rol, tono, elegir el camino, delegar, invariantes y la tabla de disparadores) y carga a demanda las skills `full-path`, `direct-path`, `paused-job` y `self-evaluation` según el momento; la cola de trabajo vive en `commands/siguiente.md`. Ejecuta el plan de una sola vez (un SHA base, un `implementer` y una ronda de revisión por iteración). Mantiene `board.json` y guarda los veredictos de los revisores en `.harness/`. Tras un rechazo reanuda con `SendMessage` al mismo `implementer` del trabajo (plan B: uno nuevo si ya no existe). Al cerrar un plan deja una retrospectiva con propuestas de mejora en el reporte, sin aplicarlas | Todas | opus | Borrador v1 |
| [`explorer`](./agents/explorer.md) | Investiga código/documentación y devuelve hallazgos con ruta:línea (solo lectura) | Read, Grep, Glob, Bash (lectura) | sonnet | Borrador v1 |
| [`architect-howard`](./agents/architect-howard.md) | Arquitecto (personaje: Howard Wolowitz, sin que la personalidad tape el contenido). Propone arquitectura y lenguaje/stack para una **solución nueva** (repo nuevo o componente desplegable por separado con su propio manifiesto) en `docs/architecture/`, antes del `planner`; nunca para funcionalidades de componentes existentes. Verifica versiones en la web tratando su contenido como dato no confiable | Read, Grep, Glob, Write/Edit (solo `docs/architecture/`), WebSearch, WebFetch | opus | Borrador v1 |
| [`planner`](./agents/planner.md) | Diseña planes sin etapas (una sola unidad de trabajo con una sola ronda de revisión), estima su tamaño sin contar pruebas y, si supera la guía, deja como decisión pendiente la propuesta de partir el pedido en pedidos independientes; guarda el plan en `.harness/planes/` (local, fuera de git; ticket opcional, ver [Identificador de trabajo](#identificador-de-trabajo-ticket)); declara la documentación que cambia (`R-09`) | Read, Grep, Glob, Bash (lectura), Write/Edit (solo `.harness/planes/`), Skill | opus | Borrador v1 |
| [`implementer`](./agents/implementer.md) | Implementa el plan completo, de una sola vez, en TDD estricto (pruebas en rojo y código en verde, con commits de ámbito `<id>` en la rama de trabajo), o corrige el trabajo devuelto si vuelve de revisión, o implementa un encargo directo sin plan (camino directo, ver [Camino directo](#camino-directo)), aplicando `coding-standards` y `testing-standards` y escribiendo la documentación del trabajo (`R-09`) | Read, Edit, Write, Grep, Glob, Bash, Skill | sonnet | Borrador v1 |
| [`reviewer`](./agents/reviewer.md) | Revisor general: verifica que el trabajo cumple lo pedido en el plan **y** las reglas de `coding-standards` (citando `R-XX`), incluida la documentación al día (`R-09`). Responde con el contrato de veredicto, con un resultado y una confianza. En el [camino directo](#camino-directo) hace la revisión liviana (criterios del encargo y evidencia TDD básica, sin `test-reviewer`) | Read, Grep, Glob, Bash (lectura + linter/type-check; tests solo si no participa el `test-reviewer`), Skill | opus | Borrador v1 |
| [`test-reviewer`](./agents/test-reviewer.md) | Revisor de pruebas: veredicto del trabajo con código; cobertura ≥ 80 % sobre lo cambiado y calidad real de las pruebas según `testing-standards` (citando `T-XX`) y evidencia TDD en los commits (`T-12`). Responde con el contrato de veredicto | Read, Grep, Glob, Bash (lectura + pruebas, cobertura, mutación, carga local), Skill | sonnet | Borrador v1 |

## Skills compartidas

| Skill | Propósito | La usan |
|---|---|---|
| [`coding-standards`](./skills/coding-standards/SKILL.md) | Reglas de código y de documentación obligatorias (`R-01` a `R-10`, ampliable) y la tabla "Lenguaje del proyecto" (manifiesto → skill de lenguaje), único lugar de la detección | `planner` (define y detecta el lenguaje), `implementer` (aplica), `reviewer` (verifica); `test-reviewer` la usa solo para la tabla de detección |
| [`testing-standards`](./skills/testing-standards/SKILL.md) | Reglas de pruebas obligatorias (`T-01` a `T-12`, ampliable): cobertura ≥ 80 % sobre el diff, tipo de prueba según el cambio, calidad, carga, mutación y TDD estricto | `planner` (define), `implementer` (aplica), `test-reviewer` (verifica) |
| [`lang-python`](./skills/lang-python/SKILL.md) | Reglas específicas de Python (`PY-01` a `PY-08`, ampliable): nombres, type hints, docstrings estilo Google, versión mínima y comandos de pruebas, cobertura, mutación, linter y tipos. Complementa a `coding-standards` y `testing-standards` | `planner`, `implementer`, `reviewer` y `test-reviewer`, a demanda con la herramienta `Skill`, cuando la detección de `coding-standards` encuentra un proyecto Python |
| [`full-path`](./skills/full-path/SKILL.md) | Procedimiento del camino completo: solución nueva y arquitecto, rama y `plan-path`, PR abiertos, pedido grande, ciclo único de implementación y revisión (`diff-check --mode complete`, `review-start`, `combine`, `next-k`), rechazo y reanudación con `SendMessage`, y cierre del trabajo. Se carga a demanda al elegir el camino completo | `orchestrator` |
| [`direct-path`](./skills/direct-path/SKILL.md) | Procedimiento del camino directo: rama, SHA base, encargo, `diff-check --mode direct`, revisión liviana, `status-set`, `combine` (que decide el tope de 3 rechazos), `next-k`, escalamiento a `full-path` (los commits `(<id>)` ya son los del plan), telemetría y cierre. Se carga a demanda al elegir el camino directo | `orchestrator` |
| [`paused-job`](./skills/paused-job/SKILL.md) | Procedimiento para retomar un trabajo en `waiting_human` solo por decisión de una persona: registro con `resume`, contexto en otra sesión, `aprobar` y `devolver`. Se carga a demanda cuando una persona responde a una pausa | `orchestrator` |
| [`self-evaluation`](./skills/self-evaluation/SKILL.md) | Medición de tiempos, tokens por agente, rechazos y fricciones del trabajo y plantilla del reporte por trabajo, guardado fuera del repo en `$HARNESS_TELEMETRY_DIR/<proyecto>/<yyyymmdd>_<id>.md` (por defecto `~/.harness/telemetria`), y datos en `eventos.jsonl` (los escribe `board/telemetry_export.py` desde las trazas; con `fuente` y `camino` en cada línea, sin `etapa`, y `reanudado` en las del `implementer`, ver la skill: sus tokens miden contexto y no sirven para calcular el ahorro). Registra también el camino directo, con una línea por medición y sin reporte `.md` | `orchestrator` |

## Identificador de trabajo (`<TICKET>`)

El ticket es **opcional**. En las plantillas, `<TICKET>` vale:

- **Con ticket:** el código tal como lo dio el usuario (por ejemplo `LLT-101`). Plan: `.harness/planes/<id>-<yyyymmdd>.md`, con `<id>` = `<TICKET>-<descripcion>` (la rama sin `feature/` ni `fix/`). Rama: `feature/<TICKET>-<descripcion>`.
- **Sin ticket:** la descripción corta de la tarea en kebab-case (por ejemplo `orquestador-conciso`). Plan: `.harness/planes/<id>-<yyyymmdd>.md`, con `<id>` = `<descripcion>`. Rama: `feature/<descripcion>`.

Nunca se inventa un código de ticket ni se detiene el trabajo por no tenerlo.

## Ejecución de un trabajo

Cada pedido se resuelve **de una sola vez**: un solo `implementer` implementa el trabajo completo desde un SHA base, lo revisan sus revisores en **una sola ronda** sobre `<base>..HEAD` (cada revisor da un solo resultado y una sola confianza; el `test-reviewer` participa solo si hay código) y, si algo se rechaza, el mismo `implementer` corrige con commits `revisión <k>:` y se abre otra iteración de revisión, hasta aprobar, pausar o llegar al tercer rechazo (lo decide `board.py combine`). El estado, los rechazos y las pausas son del trabajo, no de partes de él.

- Tamaño: el `planner` estima el tamaño del plan sin contar las pruebas (la efectividad de una revisión cae con diffs más grandes) y, si supera su guía, deja como decisión pendiente la propuesta de partir el pedido en pedidos independientes (cada uno su propio trabajo, plan y ronda); si la persona elige una sola vez, el orquestador mide el diff real con `board.py diff-check --mode complete` y un exceso es solo una fricción que se anota y se avisa a los revisores.

El detalle de la estimación y de la guía de tamaño vive en [`agents/planner.md`](./agents/planner.md); el procedimiento del trabajo (un solo ciclo con su rechazo y reanudación y un solo cierre), en la skill [`full-path`](./skills/full-path/SKILL.md).

## Camino directo

Los cambios chicos y claros no necesitan plan: el orquestador clasifica cada pedido antes de tocar el repo y, si cumple **todas** las condiciones, delega en un solo `implementer` sin plan. Si falla una o hay duda, va por el **camino completo** (plan, un solo `implementer` y revisores). Los pedidos que no cambian el repo (preguntas, explicaciones, git) no son de ningún camino.

Los criterios (un solo objetivo, tamaño, requisitos claros, sin decisiones de diseño, fuera de zonas sensibles y sin plan pedido), el aviso y el caso de los cambios de comportamiento de agentes o skills de este repo están en la sección "Elegir el camino" de [`agents/orchestrator.md`](./agents/orchestrator.md), junto con los umbrales (constantes de [`board/board.py`](./board/board.py), que `diff-check` mide). El procedimiento (rama, controles, revisión liviana de un solo `reviewer` sin `test-reviewer`, combinación de veredictos con 3 rechazos como tope, escalamiento al flujo completo y telemetría) está en la skill [`direct-path`](./skills/direct-path/SKILL.md). Con código, TDD estricto con el mismo ámbito `<id>` del camino completo (`T-12`); solo documentación o configuración, sin revisor.

## Desarrollo guiado por pruebas (TDD)

Todo código se desarrolla con la regla `T-12` de [`testing-standards`](./skills/testing-standards/SKILL.md): la prueba se escribe primero y debe fallar por la razón correcta.

1. El orquestador asegura la rama de trabajo y anota el SHA base del trabajo.
2. El `implementer` implementa el trabajo completo: hace un commit 🔴 rojo con solo pruebas y un commit 🟢 verde con el código (🔵 refactor opcional).
3. Los revisores reciben el SHA base del trabajo y verifican el rango `<base>..HEAD`; el `test-reviewer` (solo si el trabajo tiene código) comprueba la evidencia TDD y corre la suite completa una sola vez, en `HEAD` y con cobertura (`T-12`).
4. Cuando el trabajo se aprueba, el orquestador corre `telemetry_export.py --complete` (los hooks ya midieron tiempos y tokens), pega su tabla en el reporte de telemetría, fuera del repo, y escribe solo lo cualitativo (rechazos y fricciones, ver [`self-evaluation`](./skills/self-evaluation/SKILL.md)) y anota en la bitácora del plan una línea por ronda de revisión. **No hay commit de aprobación** (el plan es local): el trabajo se cierra con el push de la rama y el PR.

Convención de commits (la misma en ambos caminos; `<id>` es el ticket con su descripción, o la descripción corta si no hay ticket): `test(<id>): 🔴 …`, `feat(<id>): 🟢 …` (o `fix`), `refactor(<id>): 🔵 …`; las correcciones tras un rechazo o una devolución de una persona empiezan por `revisión <k>:` (`<k>` es el número de ronda de corrección del trabajo, que fija el orquestador; no es el `i<k>` de los archivos de veredicto). Detalle y casos especiales en `T-12`.

## Documentación viva

Todo cambio documentable actualiza `README.md` y `AGENTS.md` en el mismo trabajo, según la regla `R-09` de [`coding-standards`](./skills/coding-standards/SKILL.md). `AGENTS.md` es la fuente única de instrucciones para agentes de IA; `CLAUDE.md` y `GEMINI.md`, si existen, solo lo referencian.

## Estado de trabajos (`board.json`)

Cada proyecto donde corre el harness guarda el estado de sus trabajos en `.harness/` (raíz del proyecto, local: `board.py` agrega `.harness/` a `.git/info/exclude` la primera vez y nunca toca `.gitignore`, así `git status` y los diffs de revisión no cambian):

```
.harness/
├── board.json                       # estado de los trabajos
├── backlog.md                       # cola de trabajo
├── traces.db                        # trazas SQLite (WAL): sesiones, agentes, herramientas y eventos
├── planes/                          # <id>-<yyyymmdd>.md: planes locales (ruta: plan-path)
└── trabajos/<id>/
    ├── veredictos/                  # completo-i<k>-<revisor>.md (directo: directo-i<k>-<revisor>.md)
    └── notas/                       # notas de una persona al devolver
```

- **Único escritor:** el orquestador, siempre a través de [`board/board.py`](./board/board.py) (`python3 board/board.py [--root <proyecto>] <subcomando>`), nunca editando el JSON a mano. El script valida, escribe de forma atómica (temporal + `os.replace`) y ante cualquier error sale con código `2`, un mensaje en español en `stderr` y `board.json` intacto. Compatible con Python 3.9.
- **Subcomandos hoy:** `job-start --id --title --path completo|directo --branch [--plan]` (sobre un `id` existente actualiza `path` y `plan`, conserva `status` y, si cambia el `path` (escalamiento), fija `rejection_base` = `rejections`: el tope de 3 vuelve a contar desde el plan), `status-set --id --status <estado>` (un trabajo es una sola unidad: no hay etapas; `reviewing` → `returned` suma un rechazo), `review-start --id --iteration K --base-sha SHA --reviewer R [--reviewer R2]` (abre la ronda del trabajo), `verdict-path --id --iteration K --reviewer R` (arma `completo-i<k>-<revisor>.md` en el camino completo y `directo-i<k>-<revisor>.md` en el directo; imprime la ruta absoluta donde escribir el archivo y crea la carpeta; es el único lugar que arma el nombre), `verdict --id --reviewer R --result APROBADA|RECHAZADA|"REVISIÓN MANUAL" --confidence 0-1 --file RUTA --reviewed-sha SHA`, `pause --id --reason manual_review|low_confidence|three_rejections|decision --detail TEXTO`, `note-path --id ID` (imprime la ruta absoluta de una nota nueva en `notas/`, con la hora UTC en el nombre, y crea la carpeta), `resume --id ID --decision approve|return [--note-file RUTA]`, `plan-path --branch RAMA --date yyyymmdd` (imprime la ruta absoluta del plan `.harness/planes/<id>-<yyyymmdd>.md`, con `<id>` = la rama sin `feature/` ni `fix/`; si ya hay un plan de esa rama imprime el más reciente para conservar su fecha; rechaza ramas protegidas y fechas inválidas, crea `planes/` y deja `.harness/` en `.git/info/exclude`, sin crear el archivo ni tocar `board.json`; es el único lugar que arma el nombre), `next-k --id ID` (imprime una línea JSON `{id, k, previous}` con el número `revisión <k>:` de la próxima corrección: el mayor `revisión <n>:` del asunto de los commits del ámbito exacto `(<id>)`, igual en ambos caminos, más 1, o `1`; los ámbitos `(<id>-E<N>)` de 0.14, con etapas, no cuentan). `diff-check` y `next-k` son de solo lectura: no escriben `board.json`, no crean `.harness/` ni dejan evento, llaman a git solo con `run_git` —lista de argumentos sin shell, `--fixed-strings`, `--no-ext-diff --no-textconv` y SHA validados con un patrón hexadecimal—, y ante un error salen con `2`. Opciones de `diff-check`: `diff-check --base SHA --mode direct|complete` (mide `<base>..HEAD` con `numstat` sin renombrados y lo compara con los umbrales; `direct` imprime `{mode, change_files, change_lines, test_lines, doc_lines, total_lines, limits, exceeded}`, donde las pruebas son la lista de `T-12`, la documentación es `README.md`, `AGENTS.md` y `CHANGELOG.md` en cualquier carpeta y el resto son archivos de cambio, con los umbrales del camino directo (constantes `MAX_DIRECT_*` de `board.py`); `complete` imprime `{mode, files, lines, test_lines, limits, exceeded}` con los umbrales del trabajo completo (`MAX_COMPLETE_*`, medida informativa: un exceso es una fricción que se anota, no un bloqueo) y no cuenta las pruebas en `files` ni `lines` (la documentación sí cuenta; las líneas de pruebas van en `test_lines`); `exceeded` vacío significa dentro de los umbrales; un binario cuenta como archivo con 0 líneas), `combine --id ID` (solo lectura: aplica la tabla de "Contrato de veredicto" al trabajo en su ronda actual y imprime una línea JSON `{id, path, iteration, action, reasons, rejections_so_far, pause}`; cuentan los revisores de `expected_reviewers` y uno sin veredicto cuenta como omisión, o sea confianza baja; `action` es `approve`, `return` o `pause`; `pause` es `null` o `{reason, detail}`, el `reason` por precedencia `manual_review` > `low_confidence` (`three_rejections` es excluyente con ellos) y todos los motivos en `detail`; un trabajo con algún `RECHAZADA` siempre se devuelve y nunca pausa por las dudas de otro revisor (confianza baja, `REVISIÓN MANUAL`, omisión), que quedan en `reasons` como contexto de la corrección; el único motivo de pausa de un trabajo rechazado es el tercer rechazo desde `rejection_base`, que cuenta `rejections - rejection_base` del trabajo en **ambos caminos** (`rejections_so_far`); 0.7 exacto aprueba; sin ronda o con un trabajo inexistente sale con `2`), `close --id --result approved|stopped|escalated` y `dashboard [--port P]` (puerto 1024–65535, por defecto 8765; crea `.harness/` si falta e imprime el comando del servidor (`python3 -I -u <plugin>/board/trace_server.py --root <proyecto> --port P`) y la URL, sin copiar ningún archivo ni tocar `board.json`).
- **Eventos en `traces.db`:** después de guardar `board.json`, cada subcomando que cambia estado agrega **un** evento a `.harness/traces.db` (`append_event` de [`board/traces_store.py`](./board/traces_store.py)): `job-start` → `job_start`, `status-set` → `status_set` (`detail.status`), `review-start` → `review_start` (`iteration`, `detail.reviewers`), `verdict` → `verdict` (`detail.result`/`confidence`), `pause` → `pause` (`detail.reason`), `resume` → `resume` (`detail.decision`), `close` → `close` (`detail.result`) y `plan-path` → `plan_path`; los eventos nuevos dejan `stage` en `NULL` y `stage_set` (histórico, de versiones con etapas) solo se lee en trazas viejas. Cada evento lleva `actor`: `orchestrator` por defecto, `reviewer:<nombre>` en `verdict` (quien decidió es el revisor) y `human` en `resume`; un futuro árbitro solo agrega otro valor. Un subcomando que falla no deja evento. La traza es visibilidad, no un control: si la base falta, está corrupta o bloqueada, el subcomando termina igual (código `0`, `board.json` intacto). Solo `plan-path` crea la base (si `.harness/` existe o lo acaba de crear); los demás subcomandos escriben solo si ya existe.
- **Consultas de trazas:** [`board/traces_query.py`](./board/traces_query.py) lee `traces.db` (solo lectura) y arma la cascada de un trabajo; las duraciones se derivan (`fin − inicio`, o "ahora" si sigue en curso), nunca se guardan. La iteración se atribuye por tiempo: `architect-howard` y `planner` van a la etapa 0 (planificación); un `implementer` va a la última fila de estado del trabajo (`status_set` o, en datos viejos, `stage_set`, con `implementing`/`returned`) anterior a su primer inicio (el `subagent_start` más antiguo del agente, porque una reanudación sobrescribe `started_at`), con iteración = 1 + los `review_start` previos del trabajo; un revisor va al último `review_start` anterior a su inicio (iteración de esa ronda). Los carriles nuevos llevan `stage: null`; los eventos viejos con etapa conservan la atribución por etapa. Cada carril lleva `stage`, `iteration` y `batch`; `round_stage(event)` es la única función que decide la etapa de una ronda vieja (la usa `traces_query` para los carriles): la columna `stage` o, en un evento viejo, el único elemento de `detail.stages`. `traces.db` no se migra: los datos viejos conservan `batch` (un carril de una ronda vieja de varias etapas queda con `stage: null` y su `batch`, que el tablero muestra como histórico) y los nuevos lo dejan en `NULL`. `/api/jobs/<id>/stats` devuelve `rounds` y `rejections` como enteros del trabajo (las rondas y rechazos viejos de cada etapa se suman) y `/api/stats` devuelve `avg_rejections_per_job` (rechazos sobre trabajos; `null` sin trabajos). Las esperas de una persona son `pause` → `resume` (formal) y `turn_end` → siguiente prompt humano (informal; un resultado de sub-agente `<agent-message …>` no cuenta como persona). Los agentes fantasma (sin inicio ni herramientas) se ignoran. Detalle en el código.
- **Tablero:** `/harness:tablero` ([`commands/tablero.md`](./commands/tablero.md)) corre `dashboard` y levanta en segundo plano [`board/trace_server.py`](./board/trace_server.py) (solo biblioteca estándar, solo `GET`). Escucha solo en `127.0.0.1`, comprueba la cabecera `Host` (`127.0.0.1:<puerto>` o `localhost:<puerto>`, si no `403`) y sirve **solo una lista blanca**: `/` (`board/dashboard.html`), `/traces.js`, `/stats.js`, `/board.json` y `/trabajos/<id>/(veredictos|notas)/<archivo>.md`; cualquier otra ruta (`traces.db*`, `planes/`, `..` también codificado, enlaces simbólicos que salen de `.harness/trabajos`, o `trabajos/` o `board.json` mismos enlazados fuera) da `404` (`S-01`). La API JSON (toda con `"traces": false` y datos vacíos si no hay `traces.db`, que se abre en solo lectura): `GET /api/jobs`, `/api/jobs/<id>/timeline`, `/api/jobs/<id>/events?after=<n>`, `/api/jobs/<id>/stats`, `/api/agents/<agent_id>/tools?after=<n>` y `/api/stats` (`after` no numérico o negativo da `400`; un error interno, `500` sin traza de pila). Reutiliza `traces_query` y `traces_stats`.
- **Cola de trabajo:** `backlog.md` es Markdown que edita una persona (`- [ ]` pendiente, `- [~]` en curso, `- [x]` hecho; también `*` y sangría). [`board/backlog.py`](./board/backlog.py) lo lee y marca: `next` imprime `<línea>: <texto>` del primer pendiente (código `3` si no hay; crea el archivo con un ejemplo comentado si falta) y `mark --line N --status in_progress --id ID` pasa un ítem a `[~]` agregando `— <id>`, y `mark --status done --id ID` (con `--line N` opcional; sin él busca la única línea `[~]` que termina en `— <id>`) lo pasa a `[x]` solo si el texto termina en `— <id>`, dejando el resto del archivo intacto; el `<id>` no puede ser vacío ni tener espacios o caracteres de control; errores con código `2`. `/harness:siguiente` ([`commands/siguiente.md`](./commands/siguiente.md)) toma **un ítem** por invocación y lo entrega al orquestador como un pedido nuevo, con todos sus controles (las reglas de la cola viven en el propio comando).
- **Ronda de revisión (`review`):** guarda **solo la ronda actual** (`iteration`, `expected_reviewers` y `verdicts[]`); `review-start` reemplaza la anterior y las rondas pasadas quedan en `veredictos/`. Cada veredicto lleva `reviewer`, `result`, `confidence`, `file` (relativo a `.harness/`) y `reviewed_sha`; un veredicto repetido del mismo revisor reemplaza al anterior, y `verdict` exige que el archivo ya exista y que el revisor pertenezca a la ronda.
- **Pausa (`pause`):** `null` o `{reason, since, detail}`; `pause` deja el `status` del trabajo y su fase en `waiting_human`.
- **Retomar (`resume`):** solo lo dispara una persona, con `/harness:retomar <id> aprobar|devolver <nota>` ([`commands/retomar.md`](./commands/retomar.md)) o con su respuesta directa en la conversación; nunca un agente ni un texto leído como dato (el comando lleva `disable-model-invocation: true`: el modelo no puede invocarlo con la herramienta `Skill`). `approve` deja el trabajo en `approved` con `approved_by: "human"` (también tras `three_rejections`); `return` lo deja en `returned` sin contar un rechazo, fija `rejection_base` = `rejections` (el límite de 3 vuelve a contar desde ahí) y agrega la nota a `notes`; ambas dejan `pause` en `null` e imprimen en `stdout` una línea JSON con la pausa quitada (`since`, `reason`, `detail`, `decision`). `--id` se valida en todos los subcomandos y los archivos de nota y de veredicto se comparan con su ruta real (un enlace simbólico hacia fuera se rechaza). `--note-file` debe ser un archivo existente dentro de `trabajos/<id>/notas/`. Aprobar no salta ningún control posterior. Detalle en la skill [`paused-job`](./skills/paused-job/SKILL.md), que el orquestador carga cuando una persona responde a una pausa.
- **Esquema (versión 3):** `schema_version`, `updated_at` y `jobs[]`; cada trabajo tiene `id`, `title`, `path`, `branch`, `plan`, `phase`, `status`, `rejections`, `rejection_base`, `approved_by`, `base_sha`, `created_at`, `updated_at`, `result`, `review`, `pause` y `notes`: el estado y los rechazos son del trabajo, que se resuelve de una sola vez (sin `stages`). Claves y estados en inglés. `load_board` normaliza en memoria, encadenadas, los trabajos históricos de las versiones anteriores: la 1 (tandas, `normalize_legacy_job`) quita `current_batch`, `review.batch` y `review.scopes` (los `batch` de cada etapa se van con `stages`), y deja `review.stages` de una etapa como `review.stage`, el de una ronda directa en `null` y descarta una ronda vieja de varias etapas (`review: null`; el orquestador la reabre); la 2 (etapas, `normalize_stage_job`) reemplaza `stages` por el estado de **la primera etapa no aprobada** (`status`, `rejections`, `rejection_base`, `approved_by`) o, si todas están aprobadas, el de la última; un directo (`stages: []`) queda `pending` con contadores en `0`; se quitan `review.stage`, `verdicts[].stage` y `pause.stages`, y la historia por etapa queda en el plan, en `veredictos/` y en `traces.db`. Un `board.json` inválido (por ejemplo una etapa sin `status`) sale con `2` sin tocarse. Todo guardado escribe `schema_version: 3`. **Opciones retiradas:** `--stage` en `job-start`, `review-start`, `verdict-path`, `verdict` y `pause`, y el subcomando `stage-set` salen con código `2`, un mensaje en español que dice qué usar (`status-set`; el trabajo se revisa de una sola vez), sin tocar `board.json` ni dejar evento; así un prompt viejo no trabaja por etapas sin que nadie lo note (`next-k --stage` sale igual, y `diff-check --mode stage` sale con `2` y remite a `--mode complete`).
- **Estados del trabajo:** `pending`, `implementing`, `reviewing`, `returned`, `waiting_human`, `approved` (equivalen a ⬜ 🔨 🔍 🔁 ✋ ✅ del plan). `rejections` sube solo cuando el trabajo pasa de `reviewing` a `returned`, en ambos caminos.
- **Fase del trabajo (derivada por el script, nunca escrita a mano):** `planning` (`pending` sin ronda de revisión), `implementing` (`implementing`, `returned`), `reviewing` (`reviewing` o `approved` hasta el `close`; mientras el trabajo siga `pending` —nadie llamó `status-set`, como en un directo—, `reviewing` si la ronda tiene un revisor esperado sin veredicto e `implementing` cuando ya respondieron todos), `waiting_human` (hay `pause`), `done` (`result` = `approved`) y `stopped` (`stopped` o `escalated`).
- **Qué dato vive dónde:**

  | Dato | Dónde |
  |---|---|
  | Estado actual de trabajos, ronda en curso y pausas | `.harness/board.json` |
  | Texto completo de cada veredicto, por iteración (`completo-i<k>-…` o `directo-i<k>-…`; los históricos, de versiones con etapas, conservan su nombre `e<N>-i<k>-…`) | `.harness/trabajos/<id>/veredictos/` |
  | Historia de eventos, herramientas, tiempos y tokens | `.harness/traces.db` (esquema y escritor en [`board/traces_store.py`](./board/traces_store.py); local, nunca se commitea; el tablero nunca la sirve: solo responde lo de la lista blanca y la consulta por la API) |
  | Tiempos y tokens | Salen de `.harness/traces.db`; `board/telemetry_export.py --id <id> (--planner \| --complete \| --direct)` los deriva a `eventos.jsonl` (mismo esquema de `self-evaluation` más `fuente: "hooks"` y `tokens_entrada`, `tokens_salida`, `tokens_cache_lectura`, `tokens_cache_escritura`; `tokens` sigue siendo la ocupación de contexto). `--complete` exporta el trabajo entero una sola vez al aprobarlo (o al pausar por tres rechazos): una línea por vuelta de `implementer` y de revisor con su iteración (un `implementer` reanudado cuenta cada vuelta como una iteración, atribuida desde su primer inicio), `revision_pared` por iteración y `trabajo_total` (el directo sigue con `directo_total`). Las líneas nuevas no llevan `etapa`, `tanda`, `etapas`, `tanda_total` ni `etapa_total`. Reemplaza las líneas `hooks` del mismo plan y camino que le corresponden (las del `architect-howard` y el `planner` solo las reemplaza `--planner`, el resto `--complete`), y las `hooks+manual` y `manual` de la misma clave (agente, iteración) conservando los valores manuales en los campos que el nuevo cálculo deja en `null` (`fuente` vuelve a `hooks` si no queda ninguno; una de ellas sin contraparte se conserva), sin tocar las de otros planes, las viejas sin `fuente` ni las históricas con `tanda` o con `etapa` numérica (0.14); `--stage` sale con código 2 y remite a `--complete`; imprime la tabla Markdown del reporte (`## Trabajo`, "Total del trabajo"); lo que falta va `null`, nunca estimado. Código 2 si no hay base o datos del trabajo |
  | Rechazos históricos y fricciones | `eventos.jsonl` y el reporte `.md` (fuera del repo; los escribe el orquestador) |
  | Estado aprobado y bitácora | El plan en `.harness/planes/` (manda sobre `board.json`) |

- **Planes locales:** los planes viven en `.harness/planes/<id>-<yyyymmdd>.md`, locales y fuera de git, y no viajan con la rama: para seguir un trabajo en otra máquina o clon hay que copiar `.harness/` a mano; sin plan, el orquestador se detiene y pregunta, nunca lo reconstruye desde `board.json`. Los planes que versiones anteriores del harness dejaron versionados en el repo se ignoran: un trabajo en curso se termina con la versión anterior o se mueve su plan a mano. El orquestador pide la ruta con `plan-path` antes de delegar en el `planner` y, si falla, arma la ruta con la misma regla y comprueba `git check-ignore -q <ruta>`.
- **Veredictos:** los escribe el **orquestador**, tal cual los respondió el revisor, en la ruta que da `verdict-path` y luego los registra con `verdict`; los revisores siguen sin herramientas de escritura. Si `board.py` falla, el orquestador anota la fricción y sigue: es visibilidad, no un control.
- **Pruebas:** `tests/test_board_jobs.py`, `tests/test_board_reviews.py`, `tests/test_board_resume.py`, `tests/test_board_plan_path.py`, `tests/test_board_git_queries.py`, `tests/test_board_diff_check.py`, `tests/test_board_combine.py`, `tests/test_board_traces.py`, `tests/test_board_dashboard.py`, `tests/test_trace_server.py`, `tests/test_dashboard_html.py`, `tests/test_traces_web.py`, `tests/test_telemetry_export.py` y `tests/test_orchestrator_modules.py` (estructura de las skills del orquestador; helpers compartidos en `tests/board_support.py`).

## Reglas de seguridad (obligatorias, aplicadas por hooks)

Estas reglas no dependen de que el agente "se porte bien": las hace cumplir el harness con hooks `PreToolUse` antes de cada herramienta. Si un agente lo intenta, la llamada se bloquea y recibe una explicación.

| Código | Regla | Hook |
|---|---|---|
| **S-01** | Ningún agente puede leer, buscar, editar ni ejecutar comandos sobre archivos que puedan contener secretos: `.env*` (salvo `.env.example`, `.sample`, `.template`, `.dist`), `web.config`, `app.config`, `appsettings*.json`, `local.settings.json`, `application*.properties/yml`, `secrets.*`, `credentials*`, `.npmrc`, `.pypirc`, `.netrc`, `.pgpass`, `.git-credentials`, llaves y certificados (`*.pem`, `*.key`, `*.pfx`, `id_rsa`…), `*.tfvars`, `*.tfstate`, y carpetas como `.ssh/`, `.aws/`, `.kube/`, `secrets/` | [`protect_secrets.py`](./hooks/scripts/protect_secrets.py) |
| **S-02** | Prohibido volcar las variables de entorno (`printenv`, `env` sin argumentos, `export -p`) | [`protect_secrets.py`](./hooks/scripts/protect_secrets.py) |
| **S-03** | Prohibido acceder a bases de datos con credenciales o remotas: clientes (`psql`, `mysql`, `mongosh`, `sqlcmd`, `redis-cli`, `bq`…), cadenas de conexión (`postgresql://`, `jdbc:`…, `Server=…;Password=`), CLIs de nube (`aws rds`, `gcloud sql`, `az sql`…) y herramientas MCP de bases de datos. **Solo se permite SQLite local.** Excepción: las bases **temporales** que levantan las pruebas de integración con **Testcontainers** (locales, desechables y con credenciales de prueba), siempre a través de la suite de pruebas y nunca con un cliente directo | [`block_remote_databases.py`](./hooks/scripts/block_remote_databases.py) |

Para ampliar la lista, agrega el patrón en el script correspondiente y documéntalo en esta tabla.

**Trazas (`S-01`):** nada llega a `.harness/traces.db` sin pasar por [`board/traces_redact.py`](./board/traces_redact.py): nunca se guarda el contenido de `Write`/`Edit`/`MultiEdit`/`NotebookEdit` (solo ruta y tamaño) ni el resultado de `Read` (solo nº de líneas); las entradas se recortan a 1 000 caracteres por campo y, en total, a unos 20 000 caracteres por `tool_input` (lo que excede queda como `[omitido por tamaño]`), los resultados a 2 000 y los prompts a 300 (con marca `…[recortado N]`); y se enmascaran por contenido las claves de API, los tokens de GitHub/Anthropic/OpenAI/AWS, `Bearer`, `password=` (también con prefijo, como `DB_PASSWORD=`, y en JSON), los valores de claves de diccionario con nombre secreto, las cadenas de conexión con clave y los bloques `PRIVATE KEY`.

**Límites conocidos** (los hooks son una barrera fuerte, no perfecta):
- Una búsqueda amplia con `Grep` sobre una carpeta podría incluir un `.env` si no está en `.gitignore`. Complemento recomendado en cada proyecto: reglas `deny` en `.claude/settings.json` (por ejemplo `Read(**/.env*)`).
- Un script del proyecto que se conecte por su cuenta a una base (por ejemplo, ejecutando la aplicación) no se puede detectar desde el comando.

## Variables de entorno

| Variable | Uso | Por defecto |
|---|---|---|
| `HARNESS_TELEMETRY_DIR` | Carpeta global donde el orquestador guarda los reportes de autoevaluación y `eventos.jsonl`, separados por proyecto (skill `self-evaluation`); `board/telemetry_export.py` la usa si no se pasa `--telemetry-dir` | `~/.harness/telemetria` |
| `HARNESS_TRACES` | Con el valor `off`, el hook `capture_trace.py` no escribe nada en `.harness/traces.db` | sin definir (captura activa si el proyecto tiene `.harness/`) |

## Hooks informativos

Hooks que ayudan a la persona usuaria pero **no son reglas de seguridad** (por eso no llevan código `S-XX`). Nunca bloquean la sesión: ante cualquier falla terminan con código 0 y sin salida.

| Hook | Evento | Qué hace |
|---|---|---|
| [`check_plugin_update.py`](./hooks/scripts/check_plugin_update.py) | `SessionStart` (matcher `startup`) | Una vez al día como máximo consulta en GitHub la versión publicada del plugin y, si es mayor que la instalada, muestra un aviso (`systemMessage`) con los comandos para actualizar. Nunca actualiza por sí solo. Caché en `${CLAUDE_PLUGIN_DATA}/update-check.json` |
| [`capture_trace.py`](./hooks/scripts/capture_trace.py) | `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `SubagentStart`, `SubagentStop`, `Stop`, `SessionEnd` | Un solo script, despacha por `hook_event_name`. Solo si el proyecto ya tiene `.harness/` (crea `traces.db` si falta) y `HARNESS_TRACES` no es `off`, guarda sesiones, agentes (con tokens leídos de su transcript), herramientas con inicio y fin, y eventos `session_start`, `prompt`, `turn_end`, `subagent_start`, `subagent_stop` y `session_end`. Todo pasa por `traces_redact` (nunca guarda el contenido de `Write`/`Edit`/`Read`; recorta y enmascara secretos). Fija el trabajo de la sesión al ver un `board.py ... --id <id>` (o `plan-path --branch`) en un `Bash`, con respaldo en la rama de `.git/HEAD` y `board.json`. Nunca imprime, siempre sale con 0, se ejecuta con `python3 -I -S`; `PreToolUse`, `SessionStart`, `UserPromptSubmit` y `SubagentStart` son síncronos (`timeout` 5 s) y el resto `async` |

## Contrato de veredicto (revisores)

Todo agente o skill de revisión debe terminar su respuesta con este bloque, para que el orquestador pueda combinar veredictos de varios revisores sobre el trabajo:

```
## Veredicto
- Resultado: APROBADA | RECHAZADA | REVISIÓN MANUAL
- Confianza: 0.0 – 1.0
- Revisor: <nombre del agente o skill>

## Observaciones
- [bloqueante] Algo que impide aprobar — `archivo:línea`
- [menor] Sugerencia que no impide aprobar — `archivo:línea`

## Dudas (si la confianza es < 0.7)
- Qué no pudo verificar y qué necesitaría decidir una persona.
```

Regla de omisión: un revisor que no responde o no entrega el bloque de veredicto cuenta como confianza < 0.7 en el trabajo.

Al invocar a los revisores, el orquestador les entrega el **SHA base del trabajo** (el `HEAD` antes de empezarlo): revisan `git diff <base>..HEAD`, no el árbol de trabajo. Tras un rechazo, cada revisor recibe además sus observaciones anteriores, las observaciones combinadas de todos y el **último SHA revisado**: revisa el diff incremental `<ultimo>..HEAD` y verifica sus observaciones, y solo amplía si se tocan archivos no observados o el encargo informa `Plan cambió: sí` (lo informa el orquestador; si la línea falta, el revisor asume que no cambió y lo anota como `[menor]`). El veredicto sigue cubriendo `<base>..HEAD`.

Reglas de combinación (las implementa `board.py combine`, pero manda esta tabla; las aplica el orquestador al trabajo, considerando los revisores esperados de la ronda):

| Situación | Acción |
|---|---|
| Algún revisor `RECHAZADA` (gana aunque otro revisor dude; sus dudas van como contexto), salvo que sea el tercer rechazo desde `rejection_base` | El trabajo vuelve al `implementer` con todas sus observaciones bloqueantes |
| 3 rechazos del trabajo desde `rejection_base` (en el camino completo y en el directo) | Se detiene y pide intervención del usuario (pausa `three_rejections`) |
| Sin rechazos y algún revisor con `REVISIÓN MANUAL` | Pausa (`manual_review`) y pregunta al usuario antes de devolver nada al `implementer`; la pausa solo se quita con `/harness:retomar` (decisión de una persona), y una aprobación humana queda registrada con `approved_by: "human"` |
| Sin rechazos y algún revisor con confianza < 0.7, que omitió la revisión, o ningún revisor esperado | Pausa (`low_confidence`), igual que la fila anterior |
| Todos `APROBADA` con confianza ≥ 0.7 (0.7 exacto aprueba) | Trabajo aprobado (`approve`) |

Las observaciones `[menor]` no bloquean: se anotan en la bitácora del plan.

## Formato de un agente

Cada agente vive en `agents/<nombre>.md`, con frontmatter YAML y el prompt de sistema en el cuerpo:

```markdown
---
name: explorer
description: Investiga el código y devuelve hallazgos concisos. Usar cuando haya que buscar en varios archivos antes de decidir.
tools: Read, Grep, Glob
model: sonnet
---

Eres un agente de exploración de solo lectura. Tu objetivo es...

## Entrada esperada
...

## Salida
Devuelve un resumen con: hallazgos, archivos relevantes (ruta:línea) y dudas abiertas.
```

### Campos

- **name**: kebab-case, único. Los agentes nuevos se nombran `<rol>-<persona>`: el rol completo en inglés (`architect`, no `arch`) y el nombre de pila del personaje en minúsculas (`architect-howard`); el nombre completo del personaje va en el prompt. Los agentes existentes conservan su nombre.
- **description**: cuándo usarlo. Es lo que el orquestador lee para decidir si delegar, así que debe ser específica.
- **tools**: lista mínima necesaria (principio de menor privilegio). Omitir = hereda todas. Para cargar una skill a demanda el agente necesita `Skill` en `tools`.
- **skills**: skills que se **precargan** completas al iniciar el agente (nombres sin prefijo de plugin). No limita el acceso a otras skills; las condicionales, como las de lenguaje, no van aquí y se cargan a demanda con `Skill`.
- **model**: opcional (`opus`, `sonnet`, `haiku`, `inherit`).

## Convenciones

1. **Un propósito por agente.** Si la descripción necesita un "y además…", probablemente son dos agentes.
2. **Contrato explícito.** Cada agente documenta qué recibe y qué devuelve.
3. **Salida resumida.** Los sub-agentes devuelven conclusiones, no volcados de archivos.
4. **Menor privilegio.** Agentes de análisis no tienen herramientas de escritura.
5. **Sin efectos externos sin confirmación.** Push de ramas de trabajo y PR/MR permitidos sin confirmación; merge hacia ramas protegidas (`main`, `master`, `develop`, `qa`) prohibido, por convención y sin hook que lo imponga; deploy y envíos a servicios externos siguen requiriendo aprobación.
6. **Registrar aquí.** Todo agente nuevo se añade al catálogo con su estado. Documentación al día: ver `R-09`.

## Para agentes de IA trabajando en este repo

- Este repo contiene la **definición** del harness (Markdown, JSON, scripts), no una aplicación.
- Al crear un componente, respeta la estructura de carpetas descrita en [README.md](./README.md).
- Al añadir o modificar un agente, actualiza el catálogo de este archivo.
- Mantén la documentación al día según `R-09`.
- Idioma de la documentación y los prompts: **español**.
