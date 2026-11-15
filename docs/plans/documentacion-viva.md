# documentacion-viva — README y AGENTS.md al día en cada cambio

**Rama sugerida:** `feature/documentacion-viva` (ya creada desde `main` 7e3c6c5)
**Fecha:** 2026-11-15
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Que cada cambio hecho con el harness deje `README.md` y `AGENTS.md` al día, en la misma etapa del cambio. Aplica en dos ámbitos: los proyectos donde se usa el harness (si los archivos no existen, se crean) y este mismo repo. No agregamos un agente documentador ni un hook: la regla nueva `R-09` vive en `coding-standards` y la reparten los agentes que ya existen (el `planner` la planifica, el `implementer` la aplica y el `reviewer` la verifica).

## Lo que sabemos hoy
- `skills/coding-standards/SKILL.md` tiene `R-01` a `R-08`. La sección "Cómo agregar una regla" (al final del archivo) fija el siguiente identificador libre (`R-09`), la estructura (título `## R-XX · Título`, explicación, ejemplo Mal/Bien, excepciones) y prohíbe renumerar.
- La skill está pensada solo para código: su `description` del frontmatter (`SKILL.md:3`) habla de "reglas de código" y la sección "Alcance" (`SKILL.md:16-19`) dice "código nuevo o modificado". Hay que ampliar ambas para que `R-09` cuente, sin cambiar el sentido de `R-01` a `R-08`.
- `agents/planner.md`: la plantilla del plan (`planner.md:76-121`) tiene "Archivos que se tocan", "Pruebas", "Cómo lo comprobamos" y "Lista para aprobar cuando". No hay campo para documentación.
- `agents/implementer.md:34-36`: el commit rojo lleva solo pruebas, el verde el código y las etapas sin código usan un commit `docs`/`chore`. No menciona documentación.
- `agents/reviewer.md:38-42`: verifica "cada regla (`R-01` en adelante) sobre el código nuevo o modificado". Si `R-09` está en la skill, la verificaría por arrastre, pero conviene decirlo explícito, porque `R-09` mira lo que **falta** (un README sin actualizar no aparece en el diff).
- `agents/orchestrator.md:56`: el orquestador hace él mismo las tareas cortas, sin plan. Esos cambios hoy no pasarían por `R-09`.
- `agents/test-reviewer.md`: solo revisa pruebas y no participa en etapas sin código. No necesita cambios.
- `AGENTS.md:39` dice "`R-01` a `R-08`"; `AGENTS.md:180` y `AGENTS.md:186` piden actualizar el catálogo solo al tocar agentes. `README.md:183` (Contribuir) dice lo mismo. Esto se generaliza con `R-09`.
- Versionado: el último cambio de comportamiento de agentes subió la versión menor (`167c9f6`, v0.4.0) y la statusline también (`3cdac06`, v0.5.0). La versión vive en `.claude-plugin/plugin.json:3` (`0.5.0`); `CHANGELOG.md` sigue Keep a Changelog con la sección `## [Sin publicar]`. Este cambio es `0.6.0`.
- En `tests/` no hay pruebas que validen el contenido de estos Markdown (numeración de reglas o catálogo). La suite (`pytest`) solo cubre los scripts de hooks y la statusline; debe seguir verde.
- Todas las etapas son de documentación y prompts: `TDD: no`, sin `test-reviewer`.

## Etapas

### Etapa 1 — Regla `R-09 · Documentación viva`
**Estado:** ✅ Aprobada

**Qué vamos a hacer:** agregamos `R-09` a `coding-standards`, con el formato de las demás reglas, y ajustamos la skill para que no hable solo de código. Reflejamos la regla en la documentación del harness (aplicándola desde ya a este mismo cambio).

Contenido que debe tener `R-09`:
- **Cuándo aplica (cambios documentables):** comportamiento visible para quien usa el proyecto, comandos o scripts nuevos o cambiados, configuración y variables de entorno, instalación y dependencias, estructura de carpetas, convenciones de código o de trabajo, comandos de build/test/lint, y (en el harness) agentes, skills, hooks y comandos.
- **Cuándo no aplica:** refactor interno sin efecto visible, cambios solo en pruebas, correcciones que no alteran lo documentado, formato. En ese caso la etapa lo declara como "sin cambios de documentación" con una línea de justificación.
- **Qué va en cada archivo:**
  - `README.md` (para personas): qué es el proyecto, cómo instalarlo, configurarlo y usarlo, y cómo correr lo básico.
  - `AGENTS.md` (para agentes de IA): convenciones, estructura y dónde está cada cosa, comandos de build/test/lint, reglas y restricciones del proyecto.
- **Si el archivo no existe, se crea**, con lo mínimo que exige el cambio (no se escribe la documentación completa del proyecto de una vez).
- **Breve y sin duplicar:** un dato vive en un solo archivo; el otro enlaza. Se actualiza la sección afectada, no se reescribe el archivo.
- **Ubicación:** en la raíz del repositorio; si el cambio cae en un subproyecto que ya tiene su propio `README.md` o `AGENTS.md`, se actualiza ese.
- **Idioma:** el que ya use la documentación del proyecto; si no hay ninguna, español neutro.
- **`AGENTS.md` es la fuente única para agentes de IA** (estándar abierto que leen Codex, Gemini CLI, Claude y otros). Los archivos propios de cada herramienta (`CLAUDE.md`, `GEMINI.md`, …) no repiten su contenido: solo lo referencian (en `CLAUDE.md`, la línea `@AGENTS.md`) y, como mucho, agregan lo exclusivo de esa herramienta. Si un proyecto tiene instrucciones generales en `CLAUDE.md` y no tiene `AGENTS.md`, se crea `AGENTS.md`, se mueven ahí esas instrucciones y `CLAUDE.md` queda apuntando a él. No se crea un `CLAUDE.md` o `GEMINI.md` si el proyecto no lo tiene.
- Ejemplo Mal/Bien en Markdown (por ejemplo: se agrega un comando `npm run seed` y el README no lo menciona → Mal; se agrega una línea en la sección de uso del README y el comando en la lista de comandos de `AGENTS.md` → Bien).

**Archivos que se tocan:**
- `skills/coding-standards/SKILL.md` — nueva sección `R-09` después de `R-08` y antes de "Cómo agregar una regla"; la `description` del frontmatter menciona la documentación (para que la skill se cargue también al documentar); "Alcance" aclara que `R-01` a `R-08` aplican al código y `R-09` al cambio completo de la etapa. La línea 1 de "Cómo agregar una regla" pasa a sugerir `R-10`, `R-11`, ….
- `AGENTS.md` — tabla de skills: `R-01` a `R-09` y propósito "reglas de código y de documentación"; nueva subsección breve "Documentación viva" (2–4 líneas, después de "Desarrollo guiado por pruebas") que remite a `R-09` sin copiarla; "Convenciones" punto 6 y "Para agentes de IA" (línea 186) generalizados: todo cambio documentable actualiza `README.md` y `AGENTS.md` según `R-09`.
- `README.md` — "Cómo trabaja el harness": una o dos frases sobre la documentación viva con enlace a `AGENTS.md`; "Contribuir" punto 1 generalizado a `R-09`.
- `CHANGELOG.md` — entrada en `## [Sin publicar]` → `### Agregado`: regla `R-09`.

**Documentación:** esta etapa es en sí documentación del harness; las secciones de `AGENTS.md` y `README.md` que cambian están listadas arriba.

**Pruebas:**
- TDD: no (solo documentación y prompts).
- Tipos exigidos: ninguno. Se ejecuta la suite existente para confirmar que nada se rompió.
- Crítica: no.

**Cómo lo comprobamos:**
- Leer `R-09` y confirmar que cubre los seis puntos de arriba con la estructura de la plantilla de la skill.
- `grep -n "^## R-" skills/coding-standards/SKILL.md` → `R-01` a `R-09`, en orden y sin repetidos.
- `grep -n "R-08" AGENTS.md README.md` → no quedan menciones a "`R-01` a `R-08`".
- `.venv/bin/python -m pytest` (o `python3 -m pytest`) → todo verde.

**Lista para aprobar cuando:**
- `skills/coding-standards/SKILL.md` tiene la sección `## R-09 · Documentación viva` entre `R-08` y "Cómo agregar una regla", con explicación, ejemplo Mal/Bien y excepciones, y ningún identificador existente cambió.
- `R-09` dice explícitamente: qué cambios son documentables y cuáles no, qué va en `README.md` y qué en `AGENTS.md`, que el archivo se crea si no existe, que no se duplica contenido entre ambos, dónde se ubica en subproyectos, cómo se declara "sin cambios de documentación", el idioma de un archivo nuevo y que `AGENTS.md` es la fuente única para agentes (`CLAUDE.md`/`GEMINI.md` solo lo referencian).
- La `description` del frontmatter y la sección "Alcance" de la skill mencionan la documentación; `R-01` a `R-08` siguen aplicando solo a código.
- `AGENTS.md` muestra "`R-01` a `R-09`" en la tabla de skills, tiene la subsección "Documentación viva" que enlaza a `R-09` sin repetir su contenido, y las líneas de "Convenciones" y "Para agentes de IA" ya no se limitan a agentes.
- `README.md` menciona la documentación viva en "Cómo trabaja el harness" y en "Contribuir".
- `CHANGELOG.md` tiene la entrada en `[Sin publicar]`; `plugin.json` no cambia todavía.
- Un único commit `docs(documentacion-viva-E1): ...` por iteración; `pytest` sigue verde.

### Etapa 2 — Los agentes planifican, aplican y verifican `R-09`
**Estado:** ✅ Aprobada

**Depende de:** etapa 1 (los agentes citan `R-09`).

**Qué vamos a hacer:** conectamos la regla al flujo. El `planner` declara en cada etapa qué documentación cambia, el `implementer` la escribe en la misma etapa y el `reviewer` rechaza si falta. Cerramos con la versión `0.6.0`.

**Archivos que se tocan:**
- `agents/planner.md` — en "Cómo divides en etapas", nuevo punto "**Deja la documentación al día (`R-09`)**". En la plantilla, nuevo bloque `**Documentación (R-09):**` después de "Archivos que se tocan", con dos formas: lista de `README.md`/`AGENTS.md` y la sección que cambia (o "se crea"), o "sin cambios de documentación — <motivo>". En "Lista para aprobar cuando" de la plantilla, un ejemplo de criterio de documentación. Carga `coding-standards` para conocer `R-09` (o la cita sin cargarla; ver decisiones pendientes).
- `agents/implementer.md` — en "Cómo trabajas": la documentación de la etapa va en el **commit verde** junto al código (nunca en el rojo, que lleva solo pruebas); en etapas sin código, en el commit `docs`. Si el archivo no existe, se crea. En la respuesta, una línea "Documentación: archivos y secciones actualizadas, o sin cambios y por qué".
- `agents/reviewer.md` — en "2. Reglas de código", un punto explícito para `R-09`: comparar lo que cambió en el diff con `README.md`/`AGENTS.md` y con el bloque "Documentación" del plan; falta de documentación, documentación que contradice el cambio o contenido duplicado entre ambos archivos es `[bloqueante] R-09`. Aplica también en etapas sin código. Ajustar la `description` del frontmatter si hace falta mencionar documentación.
- `agents/orchestrator.md` — una línea en "3. Delegar" o "5. Verificar": cuando hace él mismo un cambio corto sin plan, también aplica `R-09`. Por qué: si no, los cambios rápidos quedan fuera de la regla (ver decisiones pendientes).
- `AGENTS.md` — catálogo: descripciones de `planner`, `implementer` y `reviewer` mencionan la documentación (una frase cada una, sin alargar la tabla); tabla de skills: `coding-standards` la usa también el `planner` (define).
- `CHANGELOG.md` — mueve lo de `[Sin publicar]` a `## [0.6.0] - <fecha>`, con `### Agregado` (`R-09`) y `### Cambiado` (planner, implementer, reviewer y orquestador aplican la documentación viva).
- `.claude-plugin/plugin.json` — `version` `0.5.0` → `0.6.0`.

**Documentación (R-09):**
- `AGENTS.md` — catálogo de agentes y tabla de skills (columna "La usan").
- `README.md` — sin cambios de documentación: la etapa 1 ya explica la regla y el README no describe los agentes uno a uno.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Tipos exigidos: ninguno. Se ejecuta la suite existente.
- Crítica: no.

**Cómo lo comprobamos:**
- Leer la plantilla de `agents/planner.md` y confirmar que el bloque "Documentación (R-09)" está y admite "sin cambios de documentación — <motivo>".
- Recorrer mentalmente una etapa de ejemplo ("agregar el comando `npm run seed`"): el planner pide README/AGENTS, el implementer los toca en el commit verde, el reviewer rechazaría si faltan.
- `grep -n "R-09" agents/*.md AGENTS.md` → aparece en planner, implementer, reviewer y orchestrator.
- `grep -n '"version"' .claude-plugin/plugin.json` → `0.6.0`; `CHANGELOG.md` tiene `## [0.6.0]` y `[Sin publicar]` quedó vacío.
- `pytest` sigue verde.

**Lista para aprobar cuando:**
- La plantilla del plan en `agents/planner.md` incluye el bloque `**Documentación (R-09):**` en cada etapa, y las instrucciones del planner exigen listar los archivos y secciones que cambian o justificar "sin cambios de documentación", y convertirlo en un criterio de "Lista para aprobar cuando".
- `agents/implementer.md` dice que la documentación va en el commit verde (o en el `docs` si la etapa no tiene código), que nunca va en el rojo, que se crea el archivo si no existe, y su respuesta incluye una línea de documentación.
- `agents/reviewer.md` verifica `R-09` de forma explícita, también en etapas sin código, y marca como bloqueante la documentación faltante, contradictoria o duplicada.
- `agents/orchestrator.md` indica que sus cambios directos sin plan también cumplen `R-09` (o, si el usuario decide lo contrario, no se toca y queda anotado en la bitácora).
- `agents/test-reviewer.md` no cambia.
- `AGENTS.md` refleja los nuevos roles en el catálogo y en la tabla de skills.
- `.claude-plugin/plugin.json` dice `0.6.0` y `CHANGELOG.md` tiene la sección `[0.6.0]` con fecha.
- Un único commit `docs(documentacion-viva-E2): ...` (o `chore` para la versión) por iteración; `pytest` sigue verde.

## Riesgos y cosas a vigilar
- **Documentación inflada o duplicada en los proyectos** → `R-09` exige brevedad, "sección afectada" y un solo lugar por dato; el reviewer marca la duplicación como bloqueante.
- **Ruido en etapas que no lo necesitan** (refactor, pruebas) → la salida "sin cambios de documentación — <motivo>" evita tocar los archivos sin razón.
- **Choque con `CLAUDE.md` en proyectos que ya lo usan** → puede terminar con instrucciones repetidas entre `CLAUDE.md` y `AGENTS.md`. Ver decisión pendiente.
- **El reviewer no ve lo que falta en el diff** → por eso el plan declara la documentación esperada por etapa y el reviewer compara contra ese bloque, no solo contra el diff.
- **Prompts más largos** → cada agente gana pocas líneas; el detalle vive en `R-09` y los agentes la citan.
- **Coherencia del propio cambio** → la etapa 1 ya aplica `R-09` sobre el harness, así el repo no queda con la regla publicada y su documentación desfasada.

## Decisiones tomadas
1. **`AGENTS.md` es la fuente única para agentes** (decisión del usuario: el proyecto debe servir también a Codex, Gemini y otros, no solo a Claude). `CLAUDE.md`/`GEMINI.md` solo referencian `AGENTS.md` (`@AGENTS.md`) y agregan lo exclusivo de su herramienta; si `CLAUDE.md` tiene instrucciones generales, se mueven a `AGENTS.md`. Ver el punto correspondiente en `R-09`.
2. **Idioma de un archivo nuevo:** el de la documentación existente del proyecto; si no hay, español neutro.
3. **Orquestador:** sí se agrega la línea en `agents/orchestrator.md`.
4. **Planner:** solo cita `R-09`, sin cargar `coding-standards`.

## Fuera de alcance
- Un agente documentador o un hook que obligue a tocar la documentación (decisión ya tomada).
- Reescribir o completar la documentación existente del harness más allá de lo que exige este cambio.
- Cambiar `testing-standards`, `T-12` o el `test-reviewer`.
- Pruebas automáticas que validen el contenido de los Markdown.
- Documentación de otros archivos (`CONTRIBUTING.md`, `docs/`, wikis).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- SHA base de la etapa 1: `23da223` (commit del plan inicial; antes se había anotado `7e3c6c5`).
- 2026-11-15 · Etapa 1 aprobada (`e9c7cd3`): reviewer APROBADA, confianza 0.88. Menores:
  - `AGENTS.md:64,184,191` menciona la regla en tres lugares; las líneas 184 y 191 podrían solo citar `R-09`.
  - `SKILL.md:168` no dice dónde va la línea "sin cambios de documentación"; la etapa 2 la fija en el bloque `**Documentación (R-09):**` del plan, con esa frase literal.
  - `SKILL.md:177-178` las excepciones solo remiten a "No lo es" (redundante, se deja por uniformidad).
- SHA base de la etapa 2: `ac7d57b`.
- 2026-11-15 · Menores de la etapa 1 corregidos en `23d9848` (`AGENTS.md` solo cita `R-09` en Convenciones y Para agentes de IA).
- 2026-11-15 · Etapa 2 aprobada (`68d4d37`): reviewer APROBADA, confianza 0.90. Menores:
  - `AGENTS.md:39` "planner (define)" podría precisarse, ya que el planner solo cita `R-09` sin cargar la skill.
  - `agents/planner.md:51-53` líneas en blanco que separan la lista de criterios (formato).
  - `agents/reviewer.md:3` la `description` no menciona la documentación (el catálogo sí).
