# camino-directo — Camino directo para cambios chicos

**Rama sugerida:** `feature/skill-python-y-arquitecto` (ya existe, PR #10 abierto; los cambios entran en la 0.10.0 sin publicar)
**Fecha:** 2026-11-20
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Hoy todo pedido que cambia el repo pasa por plan, tandas, `reviewer` y `test-reviewer`, aunque sea corregir una línea. Agregamos un **camino directo**: el orquestador clasifica cada pedido antes de empezar y, si es chico y claro, delega en un solo `implementer` sin plan, con una revisión liviana al final. Todo lo demás sigue por el **camino completo**. Si el cambio crece a mitad de camino, se escala al flujo completo sin perder lo hecho.

## Lo que sabemos hoy
- `agents/orchestrator.md:56` dice "hazlo tú mismo cuando sea una tarea corta" y `:116` pide `R-09` cuando el orquestador hace "un cambio corto, sin plan". No hay criterio para decidir qué es corto ni control de calidad en ese caso.
- `agents/orchestrator.md:71-102` ("4. Ejecutar por tandas") define el flujo completo; `:104-111` ("Revisión") dice que siempre hay un `reviewer` y, con código, también el `test-reviewer`.
- `agents/implementer.md:3` ("Usar solo cuando exista un plan"), `:24` (lee el plan completo) y `:28` (ámbito `<TICKET>-E<N>`) asumen un plan en `docs/plans/`.
- `agents/reviewer.md:22` lee el plan para sacar los criterios; `:37` delega la verificación profunda del rojo y el verde al `test-reviewer`; `:41` ya contempla "etapa con código y el orquestador dice que el `test-reviewer` no participa": corre suite, linter y build.
- `skills/testing-standards/SKILL.md:176-191` (`T-12`, "Evidencia en commits") fija el ámbito `<TICKET>-E<N>`; `:204-208` ("Cómo se verifica") asigna la verificación al `test-reviewer`.
- `skills/self-evaluation/SKILL.md:83-91` define el esquema de `eventos.jsonl` (`plan`, `reporte`, `tanda`, `etapas`, `etapa`, `agente`…), pensado solo para planes.
- `AGENTS.md:7-24` (Modelo de orquestación), `:56-65` (Ejecución por tandas), `:67-76` (TDD), `:195-202` (Convenciones); `README.md:25-33` ("Cómo trabaja el harness"); `CHANGELOG.md:7-20` (`[0.10.0]`, sin publicar). `.claude-plugin/plugin.json:3` ya está en `0.10.0`: no se sube.
- En este repo los prompts y las skills son Markdown: todas las etapas son `TDD: no`, sin `test-reviewer`; un commit `docs(camino-directo-E<N>): …` por iteración. La suite `pytest` no lee estos archivos y debe seguir verde.

## Decisiones tomadas
Diseño acordado con el usuario, con los umbrales concretos que propone el plan. Las tres etapas lo aplican en archivos distintos.

**D1 · Clasificación.** Antes de tocar el repo, el orquestador clasifica el pedido. Va por el **camino directo** solo si se cumplen **todas** estas condiciones; si falla una, o hay duda, va por el **camino completo**:
1. **Un solo objetivo.** Dos pedidos chicos e independientes se tratan como dos caminos directos, uno después del otro.
2. **Tamaño:** hasta **3 archivos de cambio** (código, configuración o prompts) y hasta **100 líneas cambiadas** (agregadas + borradas) en ellos. No cuentan las pruebas (la lista "solo pruebas" de `T-12`) ni la documentación que exige `R-09` (`README.md`, `AGENTS.md`, `CHANGELOG.md`). Tope total con pruebas y documentación: **250 líneas**. Por qué: contar pruebas y documentación sacaría del camino directo casi cualquier cambio de código hecho en TDD; el tope total deja el diff muy por debajo de las 400 líneas de una tanda, revisable por un solo `reviewer` en pocos minutos.
3. **Requisitos claros:** el orquestador puede escribir el objetivo y los criterios de aceptación sin preguntarle nada al usuario.
4. **Sin decisiones de diseño:** no crea agentes, skills, hooks, comandos, módulos ni componentes; no agrega dependencias; no cambia contratos públicos (API, formatos de archivo, contrato de veredicto, esquema de `eventos.jsonl`); no es una solución nueva (`architect-howard`).
5. **Fuera de zonas sensibles:** no toca hooks de seguridad (`S-XX`, `hooks/scripts/`), autenticación, autorización, permisos o credenciales, lógica crítica (`T-11`: dinero, reglas de negocio centrales) ni migraciones de datos. Son los mismos casos en que el `reviewer` pide `REVISIÓN MANUAL`.
6. **El usuario no pidió un plan.**

Los pedidos que no cambian el repo (preguntas, explicaciones, operaciones de git) no son de ningún camino: el orquestador los resuelve como hoy.

**D2 · Aviso.** En el camino directo el orquestador avisa en una línea y sigue sin esperar respuesta: `Lo hago directo: <qué>, en <rama>. Si prefieres el flujo completo, dímelo.` Si el usuario lo pide en cualquier momento, se escala (D3).

**D3 · Escalamiento.** Se escala si el diff supera algún umbral de D1, si aparece una decisión de diseño o una zona sensible, o si el usuario lo pide. El `implementer` se detiene en el último commit completo (🔴 o 🟢), descarta sus cambios sin commitear en las rutas que tocó y los describe en su reporte, e informa `Escalar: <motivo>`. El orquestador también mide el diff al recibir el reporte. Entonces:
- Avisa en una línea (`Esto creció: paso al flujo completo porque <motivo>`) y delega en el `planner` con el mismo identificador y la lista de commits ya hechos.
- **Los commits se conservan** (nunca `reset`, `rebase` ni `--amend`, `T-12`). La **etapa 1 del plan absorbe lo ya hecho**: el SHA base de la tanda 1 es el SHA base del camino directo, y los commits con ámbito `(<id>)` sin `-E<N>` cuentan como commits de la etapa 1. El orquestador lo dice en el encargo a los revisores. Si el plan descarta parte de lo hecho, se deshace con commits nuevos encima.
- Si el escalamiento llega después de una revisión, las observaciones del `reviewer` pasan al `planner` como contexto.

**D4 · Implementer sin plan.** El encargo es autosuficiente: objetivo, archivos previstos, criterios de aceptación (que hacen de "Lista para aprobar cuando"), si hay código (`TDD: sí/no`), casos de prueba si los hay, documentación `R-09` esperada, identificador y rama. El `implementer` no lee `docs/plans/`; aplica igual `coding-standards`, `testing-standards` y la skill del lenguaje detectado. **Ámbito de commits:** `<id>` sin `-E<N>`, donde `<id>` es el ticket o, sin ticket, la descripción corta en kebab-case (igual que "Identificador de trabajo"): `test(<id>): 🔴 …`, `feat|fix(<id>): 🟢 …`, `refactor(<id>): 🔵 …`, `docs|chore(<id>): …`; las correcciones empiezan por `revisión <k>:`. Comprueba la rama como siempre y avisa (`Escalar: …`) si el trabajo va a superar los umbrales que recibe.

**D5 · Rama.** Siempre rama de trabajo. Si la rama actual es de trabajo y el cambio pertenece a ese trabajo, se sigue en ella; si es protegida o el cambio no tiene relación, se crea `feature/<id>` o `fix/<id>` desde la base actualizada. Ante la duda, rama nueva.

**D6 · Controles.**
- **Siempre:** rama de trabajo, `R-09` y suite en verde.
- **Con código:** TDD estricto (`T-12`) y **una revisión liviana**: un solo `reviewer`, al final, sobre `<base>..HEAD`, sin `test-reviewer`. El encargo le dice que el `test-reviewer` no participa (ya cubierto en `reviewer.md:41`: corre suite, linter y build) y le pasa los criterios de aceptación y las líneas "Fallo en rojo" del `implementer`. Además de lo de siempre, verifica la **evidencia TDD básica**: hay al menos un 🔴 antes de su 🟢, el 🔴 contiene solo pruebas (`git show --name-only`), las pruebas del 🔴 ejercitan el comportamiento pedido con aserciones reales (`T-02`) y la suite pasa en `HEAD`. No reejecuta el rojo en su commit ni mide cobertura sobre el diff: confía en la salida del `implementer` y lo dice en el informe.
- **Solo documentación o configuración:** sin revisor. El orquestador comprueba `git status` limpio, rama, que el diff toca solo documentación o configuración y que la suite pasó.
- **Combinación de veredictos igual que en el flujo completo:** confianza < 0.7 o `REVISIÓN MANUAL` → pausa y pregunta; `RECHAZADA` → vuelve al `implementer` con `revisión <k>:`; re-revisión incremental desde el último SHA revisado; 3 rechazos → se detiene y pide intervención.
- **Al aprobar:** no hay plan ni commit de aprobación. El orquestador informa en una línea, hace push de la rama y abre el PR si no existe (convención 5 de `AGENTS.md`).

**D7 · Telemetría.** El camino directo se registra **solo en `eventos.jsonl`**, sin reporte `.md` ni retrospectiva. Por qué: sin datos no se puede saber cuánto ahorra ni ajustar los umbrales de D1; un reporte por cambio chico sería más costo que el cambio.
- Una línea por delegación (`implementer` y `reviewer`, por iteración) y una línea `directo_total` al terminar (aprobado, escalado o detenido), con `segundos` y `tokens` como hoy.
- Campos: los mismos del esquema más **`camino`** (`"directo"` | `"completo"`). En el camino directo: `plan` = `<id>`, `reporte` = `null`, `tanda` = `null`, `etapas` = `null`, `etapa` = `null`. `directo_total` lleva `resultado` `APROBADA`, `RECHAZADA` (3 rechazos) o `ESCALADO`.
- Toda línea nueva lleva `camino`; las líneas sin `camino` se leen como `"completo"`. Así las sumas por agente siguen siendo comparables y se filtran por camino.
- Si se escala, las líneas ya escritas quedan con `camino: "directo"` y el plan empieza su propio reporte como siempre.

**D8 · Cambios de comportamiento de agentes o skills (decidido por el usuario, 2026-11-20).** En este repo, un cambio que modifica cómo se comporta un agente o una skill (no una errata ni documentación pura) cuenta como **código** a efectos de la revisión: puede ir por el camino directo si cumple los umbrales, pero con revisión liviana del `reviewer`. Las erratas y la documentación pura siguen sin revisor. Cambiar un contrato entre agentes sigue siendo decisión de diseño (camino completo).

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2, 3 | Aplican el diseño fijado en "Decisiones tomadas" en archivos distintos (contratos de sub-agentes, telemetría, orquestador); ninguna pide decisión del usuario ni prueba manual, ninguna es crítica. 8 archivos, ~200 líneas estimadas. |
| 2 | 4 | Una sola etapa: aplica las observaciones menores de la tanda 1 y la decisión D8; depende de que la tanda 1 esté aprobada. |

## Etapas

### Etapa 1 — `implementer`, `reviewer` y `T-12` aceptan un encargo sin plan
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** adaptamos los dos sub-agentes que participan en el camino directo y la regla de commits, según D3, D4 y D6.

**Archivos que se tocan:**
- `agents/implementer.md` — `description` (también implementa un encargo directo sin plan); sección nueva "Encargo directo (sin plan)" con D4: qué trae el encargo, que no lee `docs/plans/`, que los criterios del encargo hacen de "Lista para aprobar cuando", ámbito `<id>` sin `-E<N>`, mismas skills (incluida la de lenguaje) y cómo escalar (detenerse en el último commit completo, descartar lo no commiteado en sus rutas, describirlo e informar `Escalar: <motivo>`). En "Respuesta al orquestador", el bloque se titula `## Encargo directo: implementado` (o `## Encargo directo: escalar — <motivo>`).
- `agents/reviewer.md` — en "Antes de empezar", si es un encargo directo, los criterios vienen del encargo y no hay plan que leer; subsección "Revisión liviana (camino directo)" con la evidencia TDD básica de D6 y la aclaración de que no reejecuta el rojo ni mide cobertura sobre el diff; la "Historia" acepta el ámbito `<id>` sin `-E<N>`. El veredicto es el de una etapa.
- `skills/testing-standards/SKILL.md` — en `T-12`: en "Evidencia en commits", una línea para el camino directo (ámbito `<id>` sin `-E<N>`); en "Casos especiales", el escalamiento (los commits se conservan y cuentan como de la etapa 1, D3); en "Cómo se verifica", que en el camino directo verifica el `reviewer` con el alcance básico de D6.

**Documentación (R-09):**
- `AGENTS.md` — catálogo: filas de `implementer` (encargo directo sin plan) y `reviewer` (revisión liviana del camino directo); "Desarrollo guiado por pruebas (TDD)": una línea con la convención de commits del camino directo y el enlace a la sección que crea la etapa 3.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Tipos exigidos: ninguno nuevo; `pytest` sigue verde.
- Crítica: no.

**Cómo lo comprobamos:**
- `grep -n "Encargo directo" agents/implementer.md agents/reviewer.md`.
- `grep -n "camino directo" skills/testing-standards/SKILL.md AGENTS.md`.
- `python -m pytest -q` en verde.

**Lista para aprobar cuando:**
- `agents/implementer.md` tiene la sección "Encargo directo (sin plan)" con los cinco elementos de D4 (contenido del encargo, no leer `docs/plans/`, criterios como "Lista para aprobar", ámbito `<id>` sin `-E<N>`, mismas skills incluida la de lenguaje) y el procedimiento de escalamiento de D3; su `description` ya no dice "solo cuando exista un plan".
- `agents/reviewer.md` describe la revisión liviana: lista los cuatro controles de TDD básica de D6, dice que corre suite, linter y build, y que no reejecuta el rojo ni mide cobertura sobre el diff; la "Historia" acepta `(<id>)` sin `-E<N>`.
- `T-12` documenta el ámbito del camino directo, el escalamiento (commits conservados, cuentan como etapa 1, nada de `reset`/`rebase`/`--amend`) y quién verifica en el camino directo, sin contradecir sus reglas actuales.
- Nada en estos tres archivos contradice D3, D4 o D6.
- Documentación al día: el catálogo de `AGENTS.md` refleja los nuevos alcances de `implementer` y `reviewer`, y la sección TDD tiene la convención de commits del camino directo.
- Un commit `docs(camino-directo-E1): …` por iteración; `pytest` verde.

### Etapa 2 — Telemetría del camino directo
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** sumamos el campo `camino` y las líneas del camino directo a `self-evaluation`, según D7.

**Archivos que se tocan:**
- `skills/self-evaluation/SKILL.md` — `description` (también registra el camino directo, solo en `eventos.jsonl`); sección nueva "Camino directo" con qué se mide (delegaciones y `directo_total`), cuándo se escribe (al terminar: aprobado, escalado o detenido) y que no hay reporte `.md`; en el esquema, el campo `camino`, el agente `directo_total`, el resultado `ESCALADO`, los valores `null` del camino directo y la regla de lectura de líneas viejas; un ejemplo JSON de una línea del camino directo.

**Documentación (R-09):**
- `AGENTS.md` — fila de `self-evaluation` en "Skills compartidas": registra también el camino directo, con una línea por medición y el campo `camino`.
- `README.md` — "Cómo trabaja el harness", párrafo de telemetría: el camino directo solo agrega líneas a `eventos.jsonl`, sin reporte.

**Pruebas:**
- TDD: no (solo documentación).
- Tipos exigidos: ninguno nuevo; `pytest` sigue verde.
- Crítica: no.

**Cómo lo comprobamos:**
- `grep -n "camino" skills/self-evaluation/SKILL.md`.
- El ejemplo JSON nuevo se valida con `python -c "import json,sys; json.loads(sys.argv[1])" '<línea>'`.

**Lista para aprobar cuando:**
- `self-evaluation` define `camino` (`"directo"` | `"completo"`), dice que toda línea nueva lo lleva y que las líneas sin `camino` se leen como `"completo"`.
- Define el agente `directo_total` con `resultado` `APROBADA`, `RECHAZADA` o `ESCALADO`, y los valores del camino directo (`plan` = `<id>`, `reporte`, `tanda`, `etapas` y `etapa` en `null`).
- Dice que el camino directo no crea reporte `.md` ni retrospectiva, y por qué en una línea.
- Hay un ejemplo JSON válido de una línea del camino directo con `camino: "directo"`.
- Las reglas existentes del flujo completo no cambian salvo el campo `camino` agregado.
- Documentación al día: `AGENTS.md` (fila de `self-evaluation`) y `README.md` ("Cómo trabaja el harness") mencionan el registro liviano del camino directo.
- Un commit `docs(camino-directo-E2): …` por iteración; `pytest` verde.

### Etapa 3 — El orquestador clasifica y ejecuta el camino directo
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** el orquestador aplica D1 a D7: clasifica, avisa, delega, revisa en liviano, escala y registra. Documentamos los dos caminos y cerramos con el CHANGELOG.

**Archivos que se tocan:**
- `agents/orchestrator.md` — sección nueva "Elegir el camino" antes de "3. Delegar", con los criterios de D1 ("ante la duda, completo") y el aviso de D2; subsección "Camino directo" (después de "4. Ejecutar por tandas") con: rama (D5), SHA base, encargo autosuficiente al `implementer` (D4), medición del diff con `git diff --numstat <base>..HEAD`, controles y revisión liviana (D6), escalamiento (D3), telemetría (D7, cargando `self-evaluation`) y cierre (push y PR). Cambia `:56` ("hazlo tú mismo…": los cambios en el repo van por uno de los dos caminos; el orquestador hace por sí mismo solo lo que no cambia archivos del repo) y `:116` (remite al camino directo). En "Revisión", una línea que remite a la revisión liviana del camino directo.

**Documentación (R-09):**
- `AGENTS.md` — "Modelo de orquestación": una línea con los dos caminos; sección nueva "Camino directo" (después de "Ejecución por tandas") con un resumen de criterios, aviso, controles, escalamiento y telemetría que remite a `agents/orchestrator.md` para el detalle; fila de `orchestrator` en el catálogo (clasifica cada pedido y elige el camino).
- `README.md` — "Cómo trabaja el harness": un párrafo con los dos caminos y el enlace a `AGENTS.md → Camino directo`.
- `CHANGELOG.md` — en `[0.10.0]`, "Agregado": camino directo (criterios, aviso, `implementer` sin plan, revisión liviana del `reviewer`, escalamiento) y "Cambiado": `T-12` (ámbito del camino directo) y `self-evaluation` (campo `camino`). Sin subir versión.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Tipos exigidos: ninguno nuevo; `pytest` sigue verde.
- Crítica: no.

**Cómo lo comprobamos:**
- `grep -n "Elegir el camino\|Camino directo\|Lo hago directo" agents/orchestrator.md AGENTS.md README.md`.
- `git diff 5099a98..HEAD -- .claude-plugin/plugin.json` vacío (sin cambio de versión).
- `python -m pytest -q` en verde.

**Lista para aprobar cuando:**
- `agents/orchestrator.md` lista las seis condiciones de D1 con los umbrales exactos (3 archivos de cambio, 100 líneas, 250 en total, qué no cuenta) y la regla "ante la duda, completo"; incluye la línea de aviso de D2.
- El camino directo del orquestador cubre, sin contradecir D3 a D7: rama (D5), qué lleva el encargo al `implementer`, cómo mide el diff, revisión liviana solo con código (un `reviewer`, sin `test-reviewer`, avisándole que no participa), sin revisor en documentación o configuración, reglas de combinación iguales (incluidos 3 rechazos), escalamiento con commits conservados y etapa 1 que los absorbe, telemetría solo en `eventos.jsonl` y cierre con push y PR.
- `:56` y `:116` ya no permiten que el orquestador edite el repo por su cuenta fuera de los dos caminos.
- Documentación al día: `AGENTS.md` tiene la sección "Camino directo" (resumen y remisión, sin duplicar el prompt), la línea en "Modelo de orquestación" y la fila del `orchestrator` actualizada; `README.md` explica los dos caminos en "Cómo trabaja el harness".
- `CHANGELOG.md` tiene las entradas en `[0.10.0]` y `.claude-plugin/plugin.json` sigue en `0.10.0`.
- Un commit `docs(camino-directo-E3): …` por iteración; `pytest` verde.

### Etapa 4 — Menores de revisión de la tanda 1 y decisión D8
**Estado:** ✅ Aprobada
**Tanda:** 2
**TDD:** no (prompts y documentación)

**Qué vamos a hacer** (observaciones `[menor]` de la bitácora, tanda 1, y D8):
1. `agents/reviewer.md:~23`: aclarar que en un encargo directo no hay lista de etapas (no la pide).
2. `agents/reviewer.md:~59`: el control "hay al menos un 🔴 antes de su 🟢" de la revisión liviana remite a los "Casos especiales" de `T-12` (refactor puro, prueba de caracterización).
3. `skills/self-evaluation/SKILL.md:~96, ~102-105`: agregar `"camino":"completo"` a los ejemplos JSON del flujo completo.
4. `skills/self-evaluation/SKILL.md:~122-126`: para `directo_total`, definir cómo se miden `segundos` (desde el SHA base hasta el último commit del encargo o el veredicto final, menos espera de usuario), qué `iteracion` lleva (la de la última ronda) y que "No frenar el flujo por la telemetría" también aplica al cierre directo; y en un escalamiento, que el total de la tanda 1 no vuelva a contar el tiempo ya registrado como directo.
5. `skills/self-evaluation/SKILL.md:~34`: precisar que al completar valores `no medido` se **reescribe la línea** correspondiente de `eventos.jsonl` (no se agrega una línea de corrección).
6. `agents/orchestrator.md` ("Elegir el camino" ~64-66 y camino directo ~141): incorporar D8 (cambio de comportamiento de un agente o skill = código → revisión liviana; contrato entre agentes = diseño → completo).
7. `agents/orchestrator.md:~140`: al lanzar la revisión liviana, avisar al `reviewer` que es un encargo directo, con el `<id>`, los criterios del encargo y la documentación `R-09` esperada.
8. `agents/orchestrator.md:~144-145`: en el escalamiento, el commit del plan nuevo y el encargo explícito al `planner` para que la etapa 1 absorba los commits directos ya hechos.
9. `agents/orchestrator.md:~80`: la tabla de delegación dice que el `implementer` ejecuta cambios acotados según un plan **o un encargo directo**; y el paso 2 del camino directo guarda el SHA base y la hora en una variable y los comprueba, como el flujo completo.
10. `README.md:~31`: decir "cambios chicos" y enlazar a los umbrales en `AGENTS.md` (sin repetir las cifras).
- `AGENTS.md` sección "Camino directo" y `CHANGELOG.md` `[0.10.0]`: reflejar D8.

**Lista para aprobar cuando:**
- Los 10 puntos están aplicados en los archivos indicados, sin contradicciones con D1–D8 ni con el resto de los prompts.
- Los umbrales numéricos del camino directo aparecen solo en `agents/orchestrator.md` y `AGENTS.md`.
- Los ejemplos JSON de `self-evaluation` son válidos (`json.loads`) y todos llevan `camino`.
- El frontmatter de los agentes tocados sigue siendo YAML válido.
- `CHANGELOG.md` `[0.10.0]` menciona D8; la versión no cambia.
- Un commit `docs(camino-directo-E4): …`; `.venv/bin/python -m pytest -q` en verde.

**Documentación que cambia (R-09):** `AGENTS.md` (Camino directo), `README.md`, `CHANGELOG.md`.

## Riesgos y cosas a vigilar
- **Clasificar como directo algo que no lo es** → seis condiciones verificables, "ante la duda, completo" y escalamiento automático al medir el diff.
- **Menos control de pruebas sin `test-reviewer`** (no se reejecuta el rojo ni se mide cobertura sobre el diff de forma independiente) → se acepta por el tamaño; el `reviewer` revisa la evidencia TDD básica y corre la suite, y la lógica crítica nunca va por el camino directo.
- **En este repo los prompts cuentan como documentación** → un cambio de prompt va sin revisor; pero cambiar el comportamiento de un agente o un contrato es decisión de diseño (D1.4) y va por el camino completo.
- **Umbrales arbitrarios al principio** → la telemetría con `camino` permite ajustarlos con datos en la retrospectiva.
- **Escalamiento con commits sin `-E<N>`** → `T-12` y el encargo a los revisores dicen que cuentan como de la etapa 1; los revisores los buscan por `(<id>)` además de `(<id>-E1)`.
- **Las tres etapas tocan `AGENTS.md`** → secciones distintas (catálogo y TDD; skills; modelo, sección nueva y fila del orquestador), en orden y con commits separados.
- **Este plan se ejecuta antes de que los prompts lo digan** → el orquestador sigue "Decisiones tomadas"; no afecta, porque este trabajo va por el camino completo.

## Fuera de alcance
- Cambiar el `test-reviewer` o el `planner` (el escalamiento les llega por el encargo del orquestador).
- Un comando o hook que fuerce la clasificación.
- Subir la versión del plugin o publicar 0.10.0.
- Revisar con datos los umbrales de D1 (queda para la retrospectiva cuando haya telemetría).

## ❓ Decisiones pendientes
Ninguna.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/harness/20261120_camino-directo.md`.
- SHA base de la tanda 1: `700ec6b`.
- Tanda 1 (etapas 1, 2 y 3) aprobada (reviewer: E1 0.88, E2 0.88, E3 0.85; también aprobó 5099a98 con 0.85; sin rechazos; 307 s). Cobertura global: no aplica. [menor] E1 reviewer.md:23: aclarar que en encargo directo no hay lista de etapas. [menor] E1 reviewer.md:59: el control 🔴 antes de 🟢 debe remitir a los casos especiales de T-12. [menor] E2 self-evaluation:96,102-105: agregar camino a los ejemplos. [menor] E2 self-evaluation:122-126: definir segundos, iteracion y cierre sin esperar para directo_total, y el escalamiento sin doble conteo. [menor] E3 orchestrator.md:64-66,141: cambios de comportamiento de un agente o contrato en este repo: ¿con revisor? (decisión del usuario). [menor] E3 orchestrator.md:140: avisar al reviewer que es encargo directo con <id> y documentación esperada. [menor] E3 orchestrator.md:144-145: commit del plan al escalar y encargo explícito al planner para absorber los commits. [menor] E3 orchestrator.md:80,135: tabla de delegación del implementer y SHA base guardado en variable. [menor] E3 README.md:31: umbrales repetidos en tres lugares. [menor] ajustes-telemetria self-evaluation:34: precisar si se reescribe la línea de eventos.jsonl o se agrega una de corrección.
- SHA base de la tanda 2: `b29d454`.
- Tanda 2 (etapa 4) aprobada tras 1 rechazo (reviewer 0.88, 259 s). Cobertura global: no aplica. [menor] CHANGELOG.md:15 repite los umbrales (aceptado como histórico). [menor] AGENTS.md:74: 'Solo documentación o configuración: sin revisor' podría remitir a la excepción D8 de la línea 72.
