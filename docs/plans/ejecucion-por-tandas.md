# ejecucion-por-tandas — Ejecución de planes por tandas de etapas

**Rama sugerida:** `feature/skill-python-y-arquitecto` (rama existente, decisión del usuario; PR #10 abierto con la versión 0.10.0 sin publicar)
**Fecha:** 2026-11-20
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Hoy el orquestador avanza una etapa a la vez: implementer, revisores y commit de aprobación por cada etapa. Es lento y caro: en el último plan cada revisión del `reviewer` costó ~45–60k tokens, casi todo en releer plan, skills y contexto. Agregamos la **tanda**: hasta 3 etapas consecutivas que se implementan juntas y se revisan en una sola ronda, con un veredicto por etapa. El `planner` decide las tandas; un plan sin tandas se ejecuta igual que hoy.

## Lo que sabemos hoy
- `agents/orchestrator.md:72-101` ("4. Ejecutar por etapas") define el ciclo de una etapa: SHA base, `implementer`, revisores en paralelo, combinación de veredictos, commit `docs(<TICKET>): plan — etapa N aprobada`, límite de 3 rechazos. `:103-109` ("Revisión") dice quién revisa.
- `agents/planner.md:33-63` ("Cómo divides en etapas") y `:61` describen el flujo "etapa a etapa"; la plantilla del plan está en `:75-135` y la respuesta al orquestador en `:144-157`. No existe el concepto de tanda.
- `agents/implementer.md` recibe "UNA etapa" (frontmatter `:3`, `:11`, `:29`) y su respuesta (`:70-104`) es por etapa.
- `agents/reviewer.md:19-25` usa el SHA base de la etapa; `:59-67` re-revisión tras rechazo; `:95-123` formato de respuesta con un solo `Resultado`/`Confianza`.
- `agents/test-reviewer.md:28-76` verifica la evidencia TDD buscando un par 🔴/🟢 en `<base>..HEAD`; `:75` dice que el "antes" del refactor puro es la base de la etapa; `:122-131` re-revisión; `:155-196` formato de respuesta.
- `skills/testing-standards/SKILL.md:176-208` (`T-12`): ámbito `<TICKET>-E<N>` por etapa; `:201` refactor puro con "antes" = base de la etapa; `:204-208` "Cómo se verifica".
- `skills/self-evaluation/SKILL.md:18-48` mide y escribe "por etapa"; `:49-80` plantilla con `## Etapa <N>` y esquema de `eventos.jsonl` con `etapa`, `iteracion` y `agente` (`etapa_total`).
- `AGENTS.md:56-65` ("Desarrollo guiado por pruebas") describe el flujo por etapa; `:101-130` ("Contrato de veredicto") con un solo resultado y la tabla de combinación ("3 rechazos en la misma etapa"); `:26-36` catálogo con descripciones por etapa.
- `README.md:25-31` ("Cómo trabaja el harness") menciona el ámbito `<TICKET>-E<N>` por etapa y el reporte por etapa.
- `CHANGELOG.md:9` tiene `## [0.10.0] - 2026-11-20` sin publicar; los cambios de este plan entran ahí, sin subir versión (`.claude-plugin/plugin.json:3` sigue en `0.10.0`).
- Todo el plan es documentación y prompts: `TDD: no`, sin `test-reviewer`, un commit `docs(ejecucion-por-tandas-E<N>): …` por iteración. La suite `pytest` (`tests/`) no lee estos Markdown y debe seguir verde.
- Los agentes del plugin corren en otros proyectos, donde `AGENTS.md` del harness no está cargado: las reglas que un agente debe aplicar viven en su propio prompt; `AGENTS.md` las resume para personas y define el contrato.

## Decisiones tomadas
Este es el diseño completo. Cada etapa lo lleva al archivo que le toca; los revisores juzgan cada etapa contra esta sección, no contra el texto de otra etapa.

**D1 · Tanda.** Grupo de 1 a 3 etapas **consecutivas** que se implementan en una sola delegación al `implementer` y se revisan en una sola ronda. La declara el `planner` en una sección `## Tandas` del plan (tabla `| Tanda | Etapas | Por qué juntas |`, una línea de justificación por tanda) y en cada etapa con el campo `**Tanda:** <T>`. **Un plan sin `## Tandas` se ejecuta como hoy:** cada etapa es su propia tanda.

**D2 · Una etapa va sola** (tanda de 1) si cumple cualquiera:
- Necesita una decisión del usuario (❓ abierta) o una prueba manual (por ejemplo, una prueba de humo en una sesión real).
- Es crítica (`T-11`, mutación).
- Su revisión depende de que la anterior esté aprobada (modifica lo que crea la anterior de un modo que solo se puede juzgar si aquella ya pasó). Cuando el plan fija el diseño en "Decisiones tomadas", las etapas que lo aplican en archivos distintos **no** cuentan como dependientes.
- Es un refactor puro y no sería la primera de su tanda (su "antes" debe ser la base de la tanda, ya verificada; ver D8).

**D3 · Tope de tamaño.** Por qué: la efectividad de una revisión cae cuando el diff pasa de ~400 líneas (cifra habitual en estudios de revisión de código, como el de SmartBear/Cisco), y lo que se ahorra con la tanda es releer contexto, no revisar menos.
- Al planificar: como máximo **8 archivos distintos** por tanda (sin contar `docs/plans/`, contando pruebas) y un estimado de **≤ 400 líneas cambiadas**. Si no cabe, se parte en dos tandas.
- Al ejecutar: el orquestador mide `git diff --shortstat <base>..HEAD -- . ':(exclude)docs/plans'` antes de lanzar la revisión. Si supera **600 líneas** (1,5 × el tope) o 8 archivos, lo anota como fricción en la telemetría (dato para ajustar al `planner`) y revisa igual en una sola ronda (D11).

**D4 · Commits.** Cada etapa conserva sus commits con ámbito `<TICKET>-E<N>` (🔴/🟢/🔵, o `docs`/`chore` en etapas sin código), en orden de etapa. El `implementer` termina una etapa (sus commits) antes de empezar la siguiente. El orquestador hace **un commit de aprobación por tanda**, solo del plan:
- Tanda de 1: `docs(<TICKET>): plan — etapa N aprobada` (igual que hoy).
- Tanda de 2: `docs(<TICKET>): plan — etapas N y M aprobadas`.
- Tanda de 3: `docs(<TICKET>): plan — etapas N a M aprobadas`.
Ese SHA es el **SHA base de la tanda siguiente**.

**D5 · Revisión.** Un `reviewer` por tanda y un `test-reviewer` si alguna etapa de la tanda tiene código, en paralelo, con el SHA base de la tanda y la lista de etapas a revisar. Cada revisor entrega **un resultado y una confianza por cada etapa que revisa**; el `test-reviewer` solo por las etapas con código. Las observaciones llevan el prefijo de su etapa (`E<N>`). El `test-reviewer` verifica la evidencia TDD de cada etapa con código, identificando sus commits por el ámbito `<TICKET>-E<N>`, y corre la suite completa una sola vez, en `HEAD`.

**D6 · Contrato de veredicto extendido (compatible).** Con una etapa, el bloque es idéntico al de hoy. Con varias:

```
## Veredicto
- Revisor: <nombre>
### Etapa <N>
- Resultado: APROBADA | RECHAZADA | REVISIÓN MANUAL
- Confianza: 0.0 – 1.0
### Etapa <M>
- Resultado: …
- Confianza: …

## Observaciones
- [bloqueante] E<N> · R-XX: descripción — `archivo:línea`
- [menor] E<M>: descripción — `archivo:línea`

## Dudas (si alguna confianza es < 0.7)
- E<N>: qué no pudo verificar.
```

Un revisor que omite una etapa que le tocaba revisar cuenta como confianza < 0.7 en esa etapa.

**D7 · Combinación y rechazos.** El orquestador combina **por etapa**, considerando solo los revisores que emitieron veredicto sobre ella, y aplica las reglas en este orden sobre la tanda:
1. Si **alguna** etapa tiene un revisor con confianza < 0.7 o `REVISIÓN MANUAL` → **pausa toda la tanda** y pregunta al usuario antes de devolver nada al `implementer` (así el usuario decide con la foto completa).
2. Las etapas con algún `RECHAZADA` → vuelven al `implementer` (estado `🔁 Devuelta`), solo ellas, con todas sus observaciones bloqueantes. Las correcciones van encima con `revisión <k>:`, donde `k` cuenta los rechazos **de esa etapa**.
3. Las etapas con todos `APROBADA` y confianza ≥ 0.7 → `✅ Aprobada` en el plan (sin commit todavía). No se re-revisan, salvo que la corrección toque sus archivos: el orquestador compara `git diff --name-only <ultimo>..HEAD` con los archivos de los commits de la etapa aprobada (`git log --name-only --format= --grep '<TICKET>-E<N>)' <base>..<ultimo>`); si se cruzan, la etapa vuelve a `🔍 En revisión` y entra en la ronda siguiente, sin contar como rechazo.
4. Cuando todas las etapas de la tanda están `✅ Aprobada` → telemetría y commit de aprobación de la tanda (D4).
- El límite de **3 rechazos se cuenta por etapa**. Al llegar a 3, el orquestador detiene la tanda y pide intervención, como hoy; las marcas ✅ de las demás etapas quedan en el plan y se commitean con la siguiente aprobación.
- En la ronda siguiente cada revisor recibe, como hoy, el último SHA revisado, sus observaciones y las combinadas, más la lista de etapas a revisar en esa ronda.

**D8 · Ajustes de TDD (`T-12`).** El "antes" de un refactor puro es la **base de la tanda** (por eso D2 lo deja primero en su tanda o solo). La cobertura sobre el diff (`T-01`) se mide una vez, contra la base de la tanda, y se atribuye por archivo a las etapas que lo tocan: si un archivo no alcanza el 80 %, se observa en cada etapa con código que lo modificó. El verde de cada 🟢 ya se verifica con las pruebas de su 🔴 cuando hay commits de código posteriores (`agents/test-reviewer.md:70-74`), y eso cubre las etapas siguientes de la tanda.

**D9 · Implementer por tanda.** Una delegación por tanda: recibe la lista de etapas, las implementa en orden, con sus commits, y responde con un bloque por etapa (cambios, verificación, evidencia TDD, documentación). Si encuentra un obstáculo en la etapa N, se detiene ahí y lo informa; el orquestador decide si revisa las etapas ya terminadas como una tanda más corta. Tras un rechazo recibe solo las etapas devueltas.

**D10 · Telemetría.** El reporte pasa de `## Etapa <N>` a `## Tanda <T> — etapas <lista>`, con la tabla por iteración y agente, el total de la tanda y, por etapa, su resultado final y sus rechazos. En `eventos.jsonl` se agregan dos campos a **todas** las líneas: `tanda` (número) y `etapas` (lista de números de la iteración). Las líneas viejas sin esos campos se leen como `tanda = etapa` y `etapas = [etapa]`.
- Líneas de delegación (`implementer`, `reviewer`, `test-reviewer`, `revision_pared`) y el nuevo `tanda_total`: llevan segundos y tokens; `etapa` es el número de etapa si la tanda tiene una sola, y `null` si tiene varias; en tandas de varias etapas los revisores llevan `resultado` y `confianza` en `null` en esta línea.
- Veredictos por etapa (solo en tandas de varias etapas): una línea por revisor y etapa, con `agente` igual al revisor, `etapa` = N, `segundos` y `tokens` en `null`, y su `resultado` y `confianza`.
- `etapa_total`: una línea por etapa con su resultado final; `segundos` y `tokens` en `null` si la tanda tiene varias etapas (no se pueden separar; el costo está en `tanda_total`).
- Así, una tanda de una etapa produce las mismas líneas que hoy más `tanda`, `etapas` y una línea `tanda_total`, y las sumas de tokens por agente siguen siendo comparables (los `null` no suman).

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2, 3 | Las tres pasan a la definición de tanda (planner, contrato con su `reviewer`, `test-reviewer` con `T-12`) en archivos distintos, aplicando el diseño fijado en "Decisiones tomadas"; ninguna pide decisión del usuario ni prueba manual. ~5 archivos. |
| 2 | 4, 5, 6 | Implementer, telemetría y orquestador cierran el flujo y se juzgan mejor juntos (el orquestador cita lo que define `self-evaluation`); dependen de la tanda 1, que ya estará aprobada. ~6 archivos. |

El orquestador puede ejecutar este plan por tandas desde ya, siguiendo "Decisiones tomadas", aunque sus propios prompts todavía describan el flujo por etapa.

**D11 · Tanda más grande que el tope (decidida por el usuario, 2026-11-20).** Si una tanda ya implementada supera 600 líneas u 8 archivos, se revisa igual en una sola ronda y se anota como fricción en la telemetría; la retrospectiva ajusta al `planner` con esos datos.

## Etapas

### Etapa 1 — El `planner` agrupa en tandas
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** enseñamos al `planner` a agrupar etapas en tandas con D1, D2 y D3, y lo reflejamos en su plantilla y su respuesta. Agregamos en `AGENTS.md` una sección breve que define la tanda para personas.

**Archivos que se tocan:**
- `agents/planner.md` — frontmatter `description` (agrupa en tandas); nueva subsección "Cómo agrupas en tandas" dentro de "Cómo divides en etapas" con: hasta 3 etapas consecutivas, las cuatro condiciones de D2 para ir sola, el tope de D3 (8 archivos, ≤ 400 líneas estimadas) y una línea de justificación por tanda; el párrafo del flujo (`:61`) pasa a "se implementa la tanda → los revisores dan un veredicto por etapa → …"; la plantilla suma la sección `## Tandas` (tabla) y el campo `**Tanda:** <T>` en cada etapa; la respuesta al orquestador lista las tandas con sus etapas.
- `AGENTS.md` — nueva sección `## Ejecución por tandas` (después de "Identificador de trabajo"): qué es una tanda, quién la decide, cuándo una etapa va sola, el tope y que un plan sin `## Tandas` se ejecuta etapa por etapa. Corta, sin copiar el detalle del prompt. Fila del `planner` en el catálogo: menciona que agrupa las etapas en tandas.

**Documentación (R-09):**
- `AGENTS.md` — se crea la sección "Ejecución por tandas"; cambia la fila `planner` del catálogo.
- `README.md` — sin cambios en esta etapa: "Cómo trabaja el harness" se actualiza en la etapa 6, junto con el flujo del orquestador.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Crítica: no.

**Cómo lo comprobamos:**
- `grep -n "Tanda" agents/planner.md` muestra la subsección, la sección de la plantilla y el campo por etapa.
- Leer la subsección y compararla con D1–D3.
- `python -m pytest -q` sigue verde.

**Lista para aprobar cuando:**
- `agents/planner.md` dice que una tanda agrupa de 1 a 3 etapas **consecutivas** y que el `planner` justifica cada tanda en una línea.
- Están las cuatro condiciones de D2 para que una etapa vaya sola, incluida la aclaración de que aplicar un diseño fijado en archivos distintos no es dependencia, y la del refactor puro.
- Está el tope de D3 con sus cifras (8 archivos sin contar `docs/plans/`, ≤ 400 líneas estimadas) y su porqué en una línea.
- La plantilla tiene la sección `## Tandas` con la tabla `| Tanda | Etapas | Por qué juntas |` y el campo `**Tanda:**` en la etapa de ejemplo; el formato de respuesta lista tandas.
- El prompt dice que un plan sin `## Tandas` se ejecuta etapa por etapa.
- El párrafo del flujo ya no dice "se pasa a la etapa 2" sino que describe la tanda.
- Documentación al día: `AGENTS.md` tiene la sección "Ejecución por tandas" coherente con D1–D3, y la fila `planner` del catálogo menciona las tandas. Sin contradicción con el prompt.
- Un único commit `docs(ejecucion-por-tandas-E1): …` por iteración.

### Etapa 2 — Contrato de veredicto por etapa y `reviewer` por tanda
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** extendemos el contrato de veredicto con D6 y la tabla de combinación con D7 en `AGENTS.md`, y adaptamos el `reviewer` para revisar una tanda: SHA base de la tanda, lista de etapas, un resultado y una confianza por etapa, y observaciones con prefijo `E<N>`.

**Archivos que se tocan:**
- `AGENTS.md` — "Contrato de veredicto (revisores)": el bloque actual queda como forma de una etapa y se agrega la forma de varias (D6); la tabla de combinación pasa a evaluarse por etapa (D7: pausa de toda la tanda ante cualquier confianza < 0.7 o `REVISIÓN MANUAL`, vuelve solo la etapa rechazada, aprobadas quedan aprobadas, 3 rechazos por etapa, omitir una etapa = confianza < 0.7). El párrafo del SHA base dice "de la tanda" y suma la lista de etapas a revisar. Fila del `reviewer` en el catálogo.
- `agents/reviewer.md` — frontmatter `description` (etapa o tanda); "Antes de empezar" recibe SHA base de la tanda y lista de etapas; "Qué revisas" se aplica a cada etapa, con sus criterios y su ámbito de commits `<TICKET>-E<N>`; "Re-revisión" revisa solo las etapas de la lista de la ronda; "Formato de respuesta" con la sección "Criterios" por etapa y el bloque de veredicto de D6.

**Documentación (R-09):**
- `AGENTS.md` — cambian "Contrato de veredicto (revisores)" y la fila `reviewer` del catálogo.
- `README.md` — sin cambios: no describe el contrato de veredicto.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Crítica: no.

**Cómo lo comprobamos:**
- Leer el contrato en `AGENTS.md` y el formato de `agents/reviewer.md` y comprobar que una tanda de una etapa produce exactamente el bloque de hoy.
- `python -m pytest -q` sigue verde.

**Lista para aprobar cuando:**
- `AGENTS.md` muestra las dos formas del bloque de veredicto (una etapa: idéntica a la actual; varias: `### Etapa <N>` con `Resultado` y `Confianza` cada una) y el prefijo `E<N>` en observaciones y dudas.
- La tabla de combinación incluye las reglas de D7: pausa de toda la tanda primero, rechazo solo de la etapa, aprobadas sin re-revisión salvo que la corrección toque sus archivos, 3 rechazos contados por etapa, etapa omitida = confianza < 0.7.
- `agents/reviewer.md` pide el SHA base de la tanda y la lista de etapas, verifica los criterios de cada etapa por separado y su historia por ámbito `<TICKET>-E<N>`, y su formato de respuesta coincide con el contrato de `AGENTS.md`.
- La re-revisión del `reviewer` revisa solo las etapas que el orquestador lista en esa ronda.
- Documentación al día: `AGENTS.md` (contrato y fila `reviewer`) es coherente con el prompt; `README.md` sin cambios — no describe el contrato.
- Un único commit `docs(ejecucion-por-tandas-E2): …` por iteración.

### Etapa 3 — `test-reviewer` por tanda y ajustes de `T-12`
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** el `test-reviewer` revisa una tanda: evidencia TDD por etapa con código dentro del rango, una sola corrida de la suite en `HEAD`, cobertura sobre el diff atribuida por archivo (D8) y un veredicto por etapa con código (D6). Ajustamos `T-12` para el refactor puro y la verificación por tanda.

**Archivos que se tocan:**
- `agents/test-reviewer.md` — frontmatter `description`; "Antes de empezar" (SHA base de la tanda, lista de etapas; solo emite veredicto por las que tienen código); sección 0 paso 1 (orden 🔴/🟢 por cada etapa con código, identificada por su ámbito); paso 6 (el "antes" del refactor puro es la base de la tanda); sección 2 (cobertura sobre el diff de la tanda, atribuida por archivo a las etapas con código que lo tocan); sección 4 (mutación por etapa crítica, que siempre va sola); re-revisión con lista de etapas; formato de respuesta con `## Evidencia TDD` por etapa y el bloque de veredicto de D6.
- `skills/testing-standards/SKILL.md` — `T-12`: "Refactor puro" (`:201`) dice "base de la tanda (o de la etapa si va sola)"; "Cómo se verifica" (`:204-208`) aclara que la suite completa se corre una vez por ronda de revisión de la tanda.
- `AGENTS.md` — fila `test-reviewer` del catálogo (veredicto por etapa con código de la tanda).

**Documentación (R-09):**
- `AGENTS.md` — cambia la fila `test-reviewer` del catálogo.
- `README.md` — sin cambios: no detalla el procedimiento del `test-reviewer`.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Crítica: no.

**Cómo lo comprobamos:**
- `grep -n "tanda" agents/test-reviewer.md skills/testing-standards/SKILL.md`.
- Leer las secciones 0, 2 y el formato contra D5, D6 y D8.
- `python -m pytest -q` sigue verde.

**Lista para aprobar cuando:**
- `agents/test-reviewer.md` verifica el orden 🔴→🟢 y el rojo válido **por cada etapa con código** de la tanda, encontrando sus commits por el ámbito `<TICKET>-E<N>`.
- Sigue corriendo la suite completa una sola vez por ronda, en `HEAD`.
- La cobertura sobre el diff se mide contra la base de la tanda y se atribuye por archivo a las etapas con código que lo tocan (D8).
- El paso del refactor puro dice que el "antes" es la base de la tanda.
- El formato de respuesta tiene la evidencia TDD por etapa y el bloque de veredicto de D6, solo con las etapas con código.
- `T-12` en `testing-standards` dice lo mismo sobre el refactor puro y la corrida única por ronda, sin contradecir al prompt.
- Documentación al día: la fila `test-reviewer` de `AGENTS.md` menciona el veredicto por etapa; `README.md` sin cambios — no detalla el procedimiento.
- Un único commit `docs(ejecucion-por-tandas-E3): …` por iteración.

### Etapa 4 — El `implementer` implementa una tanda
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** el `implementer` recibe una lista de etapas (D9), las implementa en orden con sus commits por etapa (D4), responde con un bloque por etapa y, tras un rechazo, corrige solo las etapas devueltas con `revisión <k>:` por etapa.

**Archivos que se tocan:**
- `agents/implementer.md` — frontmatter `description` (una tanda: una o más etapas consecutivas); "Rol"; "Cómo trabajas" (termina los commits de una etapa antes de la siguiente; ante un obstáculo se detiene en esa etapa y lo informa); "Si la etapa vuelve de revisión" (solo las etapas devueltas, `k` por etapa, no toca las aprobadas salvo que la corrección lo exija, y lo avisa); "Respuesta al orquestador" con un bloque por etapa.
- `AGENTS.md` — fila `implementer` del catálogo.

**Documentación (R-09):**
- `AGENTS.md` — cambia la fila `implementer` del catálogo.
- `README.md` — sin cambios: el flujo general se actualiza en la etapa 6.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Crítica: no.

**Cómo lo comprobamos:**
- Leer `agents/implementer.md` contra D4 y D9.
- `python -m pytest -q` sigue verde.

**Lista para aprobar cuando:**
- El prompt dice que recibe una o más etapas consecutivas y las implementa en orden, cerrando los commits de cada una (ámbito `<TICKET>-E<N>`) antes de empezar la siguiente.
- Ante un obstáculo en una etapa se detiene ahí y lo informa, sin seguir con las siguientes.
- Tras un rechazo corrige solo las etapas devueltas; `k` en `revisión <k>:` cuenta los rechazos de esa etapa; si la corrección toca archivos de una etapa aprobada, lo dice en su respuesta.
- La respuesta tiene un bloque por etapa con cambios, verificación, evidencia TDD y documentación.
- Con una sola etapa, el comportamiento y la respuesta son los de hoy.
- Documentación al día: la fila `implementer` de `AGENTS.md` habla de tanda; `README.md` sin cambios — se actualiza en la etapa 6.
- Un único commit `docs(ejecucion-por-tandas-E4): …` por iteración.

### Etapa 5 — Telemetría por tanda
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** adaptamos `self-evaluation` a D10: medición, plantilla y `eventos.jsonl` por tanda, sin romper la comparación con los datos existentes.

**Archivos que se tocan:**
- `skills/self-evaluation/SKILL.md` — frontmatter `description` (al aprobar una tanda); sección 2 (se mide por tanda e iteración; total de la tanda); sección 3 (qué se anota por tanda, con resultado y rechazos por etapa); sección 4 (se escribe al aprobar cada tanda, antes de su commit de aprobación; y al detenerse por 3 rechazos de una etapa); sección 5 (plantilla `## Tanda <T> — etapas <lista>`; campos `tanda` y `etapas` en todas las líneas; reglas de `etapa`, veredictos por etapa, `etapa_total` y el nuevo agente `tanda_total`; regla de lectura de líneas viejas; un ejemplo de tanda de varias etapas); sección 6 (iteraciones por etapa y por tanda en el resumen numérico).
- `AGENTS.md` — fila `self-evaluation` de "Skills compartidas" (por tanda).

**Documentación (R-09):**
- `AGENTS.md` — cambia la fila `self-evaluation` de "Skills compartidas".
- `README.md` — la línea del reporte (`:29`) se actualiza en la etapa 6, junto con el flujo.

**Pruebas:**
- TDD: no (solo documentación de la skill).
- Crítica: no.

**Cómo lo comprobamos:**
- Leer la sección 5 y construir a mano las líneas de una tanda de 1 etapa y de una de 3: la de 1 debe coincidir con el esquema actual más `tanda`, `etapas` y `tanda_total`.
- Validar que los ejemplos JSON de la skill son JSON válido (`python -c "import json,sys; json.loads(sys.argv[1])" '<línea>'`).
- `python -m pytest -q` sigue verde.

**Lista para aprobar cuando:**
- La plantilla del reporte usa `## Tanda <T> — etapas <lista>` con tabla por iteración y agente, total de la tanda y resultado y rechazos por etapa.
- El esquema de `eventos.jsonl` agrega `tanda` y `etapas` a todas las líneas y dice cómo leer las líneas viejas sin esos campos.
- Están las reglas de D10: `etapa` es `null` en líneas de delegación de tandas de varias etapas; una línea de veredicto por revisor y etapa con `segundos` y `tokens` en `null`; `etapa_total` por etapa; `tanda_total` con el costo de la tanda.
- Hay un ejemplo de línea de una tanda de varias etapas y es JSON válido.
- El momento de escritura es la aprobación de la tanda (antes de su commit) o la detención por 3 rechazos de una etapa.
- Documentación al día: la fila `self-evaluation` de `AGENTS.md` habla de tandas; `README.md` sin cambios en esta etapa — su línea del reporte se actualiza en la etapa 6.
- Un único commit `docs(ejecucion-por-tandas-E5): …` por iteración.

### Etapa 6 — El orquestador ejecuta por tandas, flujo documentado y CHANGELOG
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** reescribimos el ciclo de ejecución del orquestador para que avance tanda por tanda (D1, D3–D7), actualizamos el flujo en `AGENTS.md` y `README.md`, y registramos el cambio en el `[0.10.0]` del CHANGELOG.

**Archivos que se tocan:**
- `agents/orchestrator.md` — "4. Ejecutar por etapas" pasa a "Ejecutar por tandas": lee `## Tandas` (si no hay, cada etapa es su tanda); diagrama y pasos con SHA base por tanda; una delegación al `implementer` por tanda; medición del tamaño del diff antes de revisar (D3); encargo a los revisores con SHA base y lista de etapas; combinación por etapa (D7); commit de aprobación por tanda (D4); límite de 3 rechazos por etapa; aviso al usuario en una línea por tanda aprobada; bitácora con una línea por tanda (SHA base, resultado y confianza por etapa, cobertura global). "Revisión": `test-reviewer` si alguna etapa de la tanda tiene código. Convenciones de commits: los menores de una tanda anterior se corrigen en la siguiente con el ámbito de su etapa original.
- `AGENTS.md` — "Desarrollo guiado por pruebas (TDD)" (`:56-65`): pasos 1–4 por tanda (SHA base de la tanda, commits por etapa, revisores con la lista de etapas, commit de aprobación por tanda con los mensajes de D4). Fila del `orchestrator` en el catálogo.
- `README.md` — "Cómo trabaja el harness" (`:25-31`): una frase sobre la ejecución por tandas (enlace a la sección de `AGENTS.md`) y la línea del reporte de telemetría pasa a "por tanda".
- `CHANGELOG.md` — en `## [0.10.0] - 2026-11-20`, bajo "Agregado": la ejecución por tandas (qué es, quién decide, tope, commit de aprobación por tanda); bajo "Cambiado": contrato de veredicto por etapa, `implementer`/`reviewer`/`test-reviewer` por tanda, `T-12` (refactor puro), telemetría por tanda con `tanda` y `etapas` en `eventos.jsonl`. Sin tocar la versión.

**Documentación (R-09):**
- `AGENTS.md` — cambian "Desarrollo guiado por pruebas (TDD)" y la fila `orchestrator`.
- `README.md` — cambia "Cómo trabaja el harness".

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Crítica: no.

**Cómo lo comprobamos:**
- Leer `agents/orchestrator.md` sección 4 contra D1, D3–D7 y simular dos casos: un plan sin `## Tandas` (debe comportarse como hoy) y una tanda de 3 con la etapa 2 rechazada (vuelve solo la 2; la 1 y la 3 quedan aprobadas; un solo commit de aprobación al final).
- `grep -n "0.10.0" CHANGELOG.md .claude-plugin/plugin.json` — la versión no cambia.
- `python -m pytest -q` sigue verde.

**Lista para aprobar cuando:**
- El orquestador avanza tanda por tanda y, si el plan no tiene `## Tandas`, cada etapa es su propia tanda.
- Hace una delegación al `implementer` por tanda y lanza un `reviewer` (y un `test-reviewer` si alguna etapa tiene código) con el SHA base de la tanda y la lista de etapas.
- Mide el tamaño del diff antes de revisar y anota como fricción si supera 600 líneas u 8 archivos (D11: se revisa igual en una ronda).
- Combina por etapa con el orden de D7 (pausa de toda la tanda primero) y cuenta los 3 rechazos por etapa.
- Hace un commit de aprobación por tanda, con los tres formatos de mensaje de D4, solo del plan; su SHA es la base de la tanda siguiente.
- Informa una línea por tanda aprobada y escribe una línea por tanda en la bitácora.
- `AGENTS.md` "Desarrollo guiado por pruebas (TDD)" describe el mismo flujo con los mismos mensajes de commit.
- Documentación al día: `README.md` "Cómo trabaja el harness" menciona la ejecución por tandas y el reporte por tanda; la fila `orchestrator` del catálogo menciona las tandas; `CHANGELOG.md` `[0.10.0]` tiene las entradas de este plan y la versión sigue en `0.10.0` en `CHANGELOG.md` y `.claude-plugin/plugin.json`.
- Un único commit `docs(ejecucion-por-tandas-E6): …` por iteración.

## Riesgos y cosas a vigilar
- **Revisiones más largas que pierden detalle** → tope de D3 y veredicto por etapa: el revisor no puede aprobar "la tanda" en bloque.
- **Una corrección rompe una etapa ya aprobada** → D7 paso 3: si toca sus archivos, esa etapa vuelve a revisión.
- **Incoherencia entre `AGENTS.md` y los prompts** (`R-09`, duplicación) → `AGENTS.md` resume y remite; el detalle operativo vive en cada prompt, porque en otros proyectos `AGENTS.md` del harness no está cargado.
- **Telemetría no comparable** → las líneas de una tanda de 1 son las de hoy más dos campos; las viejas se leen con la regla de D10.
- **Este plan se ejecuta por tandas antes de que los prompts lo digan** → el orquestador sigue "Decisiones tomadas"; los revisores reciben la lista de etapas en el encargo y entregan el bloque de D6.
- **Las tres etapas de una tanda tocan `AGENTS.md`** → cada una toca secciones distintas (sección nueva, contrato, filas del catálogo, TDD); el `implementer` las hace en orden y con commits separados.

## Fuera de alcance
- Paralelizar la implementación de etapas de una tanda (se implementan en secuencia).
- Subir la versión del plugin o publicar 0.10.0.
- Reorganizar en tandas los planes ya existentes en `docs/plans/`.
- Partir automáticamente la revisión de una tanda que excede el tope (ver ❓ 1).
- La incoherencia previa entre `CHANGELOG.md` 0.9.0 (hook `S-04` eliminado) y `AGENTS.md`, que aún documenta `S-04`.

## ❓ Decisiones pendientes
Ninguna.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/harness/20261120_ejecucion-por-tandas.md`.
- SHA base de la tanda 1: `1e4ae99`.
- Tanda 1 (etapas 1, 2 y 3) aprobada (reviewer: E1 0.92, E2 0.90, E3 0.90; sin rechazos; 251 s). Cobertura global: no aplica. [menor] E1 planner.md:83: el paso 5 debe decir que después se agrupan en tandas. [menor] E2 reviewer.md:42: decidir por tanda si corre pruebas (si alguna etapa tiene código, asume test-reviewer). [menor] E2/E3 reviewer.md:28, test-reviewer.md:30,98 y D7 del plan: cerrar el patrón de grep con el paréntesis del ámbito ('<TICKET>-E<N>)') para no confundir E1 con E10–E19. [menor] E3 test-reviewer.md:99-100,161,181: formato por etapa siempre que la tanda tenga varias etapas, y cobertura de referencia 'de la tanda anterior'.
- SHA base de la tanda 2: `e56ec66`.
- Tanda 2 (etapas 4, 5 y 6) aprobada (reviewer: E4 0.92, E5 0.90, E6 0.90; sin rechazos; 293 s). Incluye los menores de la tanda 1 (4a5628e, a792400, b288ba7); el patrón cerrado de D7 lo corrigió el orquestador en el plan. Cobertura global: no aplica. [menor] E6: commit extra d01d180 por una errata sin rechazo; T-12 no dice cómo nombrarlo. [menor] E5 self-evaluation:14,41,45: restos 'etapa' → 'tanda'. [menor] E5/E6: en un plan sin ## Tandas, el número de tanda es el de la etapa (decirlo en self-evaluation y orchestrator). [menor] T-12 (testing-standards:194): decir que k se cuenta por etapa.
