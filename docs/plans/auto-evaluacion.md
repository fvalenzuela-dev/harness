# auto-evaluacion — El harness mide cada plan y propone cómo mejorar

**Rama sugerida:** `feature/auto-evaluacion` (ya creada desde `main` `e01c57b`)
**Fecha:** 2026-11-19
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Que cada plan que ejecuta el harness deje un reporte con tiempos, rechazos y fricciones de cada etapa, y al final una retrospectiva con propuestas concretas de mejora. Así optimizamos el harness con datos y no con impresiones. Hoy solo el `test-reviewer` informa tiempos; no sabemos cuánto tardan el `implementer`, el `reviewer`, el `planner` ni el ciclo completo de una etapa.

## Lo que sabemos hoy
- **Única medición actual:** el `test-reviewer` mide cada paso con `date +%s` y lo informa en `## Tiempos` (`agents/test-reviewer.md:157`, `:182-183`); "el orquestador copia esa línea en la bitácora" (`agents/test-reviewer.md:157`, `agents/orchestrator.md:92`).
- **Ciclo de una etapa** (`agents/orchestrator.md:77-93`): SHA base (`:86`) → `implementer` (`:87`) → revisores en paralelo (`:88`) → combinación de veredictos, rechazo o pausa (`:89-91`) → aprobación y commit del plan (`:92`). Límite de 3 rechazos (`:93`). Cierre del plan, push y PR (`:99`).
- **El commit de aprobación incluye "solo el archivo del plan"** (`agents/orchestrator.md:92`) y su SHA es la base de la etapa siguiente (`:92`, `AGENTS.md:58`).
- **Los agentes exigen el árbol limpio salvo `docs/plans/`:** `implementer` (`agents/implementer.md:40-41`), `reviewer` (`agents/reviewer.md:23`) y `test-reviewer` (`agents/test-reviewer.md:24`). El `test-reviewer` solo corre la suite en el repo si `git status --porcelain` muestra únicamente `docs/plans/`; si no, extrae `HEAD` al scratchpad (`agents/test-reviewer.md:68`, `:134`), que es más lento. **Por eso un reporte sin commitear en `docs/reports/` durante la revisión rompería esa condición** (ver ❓ 1).
- **El orquestador es el agente principal** de cada sesión (`settings.json`, `README.md:88`): su prompt está siempre en contexto. Una skill solo carga su cuerpo cuando se invoca; en contexto queda la descripción (`skills/testing-standards/SKILL.md:1-4`). Las skills viven en `skills/<nombre>/SKILL.md` (`README.md:19`) y se listan en `AGENTS.md:35-40`.
- **Documentación:** `README.md:25-29` ("Cómo trabaja el harness") resume el flujo y remite a `AGENTS.md`; `README.md:46` describe `docs/` en la estructura del repo del harness. `R-09` considera documentable la estructura de carpetas y las skills (`skills/coding-standards/SKILL.md:167`).
- **Versionado:** `.claude-plugin/plugin.json` está en `0.7.0`; `CHANGELOG.md:5` tiene `[Sin publicar]` vacío. Agregar comportamiento sin romper nada es MENOR: `0.8.0`.
- **Todo el trabajo es Markdown.** No hay scripts: etapas `TDD: no`, commits `docs(auto-evaluacion-E<N>): …`, revisa solo el `reviewer`, que corre `.venv/bin/python -m pytest` para confirmar que nada se rompió.

## Ajustes al diseño propuesto
Se mantiene el diseño del encargo, con cuatro ajustes:

1. **El reporte se escribe en el repo solo al aprobar una etapa** (y al cerrar el plan), no durante la etapa. Mientras la etapa avanza, el orquestador acumula las marcas de tiempo y fricciones **fuera del repo** (scratchpad de la sesión o `$TMPDIR`). Así el árbol sigue limpio salvo `docs/plans/` y no hay que tocar la condición de los tres agentes ni hacer más lenta la corrida del `test-reviewer`. Alternativa en ❓ 1.
2. **El reporte va en el mismo commit de aprobación**, con el mismo mensaje `docs(<TICKET>): plan — etapa N aprobada`. Cambia solo "(solo el archivo del plan)" por "(solo el plan y su reporte)". El SHA base de la etapa siguiente sigue siendo ese commit y el diff `<base>..HEAD` de los revisores no incluye el reporte. Al cerrar el plan hay un commit más: `docs(<TICKET>): reporte — autoevaluación final`.
3. **Tiempos por revisor en paralelo:** con `date +%s` el orquestador solo mide el tiempo de pared de la fase de revisión completa, no el de cada revisor por separado. Por revisor anota lo que sí es fiable: el total que informa el `test-reviewer` en `## Tiempos` y, si la herramienta de delegación muestra duración o tokens de cada sub-agente, esos datos. No se inventa un desglose.
4. **Los tiempos del `test-reviewer` pasan de la bitácora al reporte.** La bitácora conserva la cobertura global (es la referencia de la etapa siguiente, `agents/orchestrator.md:88`) y una línea que remite al reporte. Así un dato vive en un solo lugar (`R-09`, "Breve y sin duplicar").

Además, el tiempo que el plan espera a una persona (pausas por confianza baja, decisiones) se anota aparte como **espera de usuario** y no cuenta como tiempo del harness: si no, una pausa de una noche taparía cualquier cuello de botella real.

**Dónde vive la plantilla:** en una skill nueva, `skills/self-evaluation/SKILL.md`. El orquestador está siempre en contexto; una skill solo pesa su descripción hasta que se usa. En `agents/orchestrator.md` quedan dos o tres líneas que dicen cuándo medir y cuándo cargar la skill.

## Etapas

### Etapa 1 — Medición por etapa y reporte del plan
**Estado:** ✅ Aprobada

**Qué vamos a hacer:** creamos la skill `self-evaluation` con la plantilla del reporte y las reglas de medición, y conectamos al orquestador para que mida cada delegación y escriba el reporte al aprobar cada etapa.

Reglas que define la skill:
1. **Ubicación:** `docs/reports/<TICKET>.md`, con el mismo identificador que el plan (con o sin ticket, ver "Identificador de trabajo" en `AGENTS.md`). Lo crea y edita solo el orquestador; los sub-agentes no lo tocan.
2. **Qué se mide** (con `date +%s` antes y después de cada delegación, en el registro fuera del repo):
   - `planner` (una vez, al crear el plan; va en la cabecera del reporte).
   - Por etapa e iteración: `implementer` y la fase de revisión (tiempo de pared). Por revisor: el total del `test-reviewer` y, si la herramienta los da, duración y tokens de cada sub-agente.
   - Total de la etapa: desde que se anota el SHA base hasta el commit de aprobación, menos la espera de usuario, que se informa aparte.
3. **Qué se anota por etapa:** tabla de tiempos por agente e iteración; nº de rechazos con la causa resumida en una línea y la regla citada (`R-XX`, `T-XX`); fricciones (hook que bloqueó y código `S-XX`, comando fallido, revisor fuera de formato o con confianza < 0.7, pausas al usuario); y la línea `## Tiempos` del `test-reviewer` si participó.
4. **Cuándo se escribe:** al aprobar cada etapa, justo antes del commit de aprobación. Si una etapa se detiene por 3 rechazos, se escribe igual al pedir intervención, para no perder los datos.
5. **Plantilla** corta (cabecera, una sección por etapa, sección final reservada para la retrospectiva de la etapa 2).
6. **Sin datos inventados:** lo que no se midió se escribe "no medido", nunca se estima.

**Archivos que se tocan:**
- `skills/self-evaluation/SKILL.md` — se crea: frontmatter (`name`, `description` que diga que la usa el orquestador al ejecutar un plan) y las reglas 1 a 6 con la plantilla.
- `agents/orchestrator.md`:
  - Paso 2 de "Ejecutar por etapas" (`:75`): al delegar en el `planner`, mide su tiempo.
  - Ciclo (`:86-92`): al anotar el SHA base, anota la hora; mide cada delegación; acumula las fricciones fuera del repo; al aprobar, carga `self-evaluation` y escribe la sección de la etapa en `docs/reports/<TICKET>.md`.
  - Paso 4, rama de aprobación (`:92`): "(solo el archivo del plan)" pasa a "(solo el plan y su reporte)"; la bitácora conserva la cobertura global y remite al reporte para los tiempos.
  - Límite de reintentos (`:93`): al detenerse, escribe el reporte con lo medido.
- `agents/test-reviewer.md:157` — "el orquestador copia esa línea en la bitácora" pasa a "en el reporte del plan".
- `CHANGELOG.md` — entrada en `[Sin publicar]` → `### Agregado`.

**Documentación (R-09):**
- `AGENTS.md`:
  - "Skills compartidas" (`:35-40`): fila de `self-evaluation` (la usa el `orchestrator`).
  - "Desarrollo guiado por pruebas (TDD)", paso 4 (`:58`): el commit de aprobación incluye el plan y su reporte en `docs/reports/`.
- `README.md`, "Cómo trabaja el harness" (`:25-29`): una frase que diga que cada plan deja un reporte en `docs/reports/<TICKET>.md` con tiempos y fricciones, y remita a `AGENTS.md`. No se toca la estructura de `README.md:31-49`: esa es la del repo del harness y `docs/` ya está descrito.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Tipos exigidos: ninguno. Se corre la suite existente (`.venv/bin/python -m pytest`).
- Crítica: no.

**Cómo lo comprobamos:**
- Recorrer a mano la etapa 2 de `docs/plans/revision-pruebas-agil.md` (un rechazo y luego aprobación, bitácora `:244-246`) con la skill: debe quedar una sección con dos iteraciones, un rechazo con causa y regla, y un total de etapa.
- `grep -n "docs/reports" agents/orchestrator.md AGENTS.md README.md skills/self-evaluation/SKILL.md` → aparece en los cuatro.
- `grep -n "solo el archivo del plan" agents/orchestrator.md` → sin resultados.
- `git status` tras simular una etapa: durante la revisión no hay nada fuera de `docs/plans/`.
- `.venv/bin/python -m pytest` → todo verde.

**Lista para aprobar cuando:**
- `skills/self-evaluation/SKILL.md` existe con frontmatter válido (`name: self-evaluation`, `description` concreta) y define: ubicación `docs/reports/<TICKET>.md`, qué se mide, qué se anota por etapa, cuándo se escribe, la plantilla y "no medido" en vez de estimar.
- La skill dice que el registro durante la etapa vive fuera del repo y que el reporte se escribe solo al aprobar (o al detenerse por 3 rechazos), o lo que decida el usuario en ❓ 1.
- La skill separa la espera de usuario del tiempo del harness y aclara que en la revisión en paralelo se mide el tiempo de pared, con el desglose por revisor solo cuando hay datos fiables.
- `agents/orchestrator.md` mide el `planner`, el `implementer` y la fase de revisión de cada iteración, carga la skill al aprobar y dice "(solo el plan y su reporte)". El mensaje del commit de aprobación no cambia.
- La bitácora sigue recibiendo la cobertura global; los tiempos del `test-reviewer` van al reporte (`agents/orchestrator.md` y `agents/test-reviewer.md:157` coherentes).
- Ningún agente cambió su condición de "árbol limpio salvo `docs/plans/`" (salvo que el usuario elija la alternativa de ❓ 1).
- Documentación al día: `AGENTS.md` tiene la fila de `self-evaluation` y el paso 4 de TDD menciona el reporte; `README.md` ("Cómo trabaja el harness") menciona `docs/reports/`.
- `CHANGELOG.md` tiene la entrada en `[Sin publicar]`; `plugin.json` no cambia.
- Un único commit `docs(auto-evaluacion-E1): …` por iteración; `pytest` sigue verde.

### Etapa 2 — Retrospectiva al cerrar el plan; versión 0.8.0
**Estado:** ✅ Aprobada

**Depende de:** etapa 1 (la retrospectiva se escribe sobre el reporte que ella crea).

**Qué vamos a hacer:** al terminar todas las etapas, antes del push y del PR, el orquestador completa el reporte con una **autoevaluación** y la commitea. Luego subimos la versión.

Contenido de la retrospectiva (en la skill):
1. **Resumen numérico:** tiempo total del harness, espera de usuario, tiempo por tipo de agente y nº de iteraciones por etapa.
2. **Cuello de botella:** dónde se fue la mayor parte del tiempo, con cifras del propio reporte.
3. **Causas raíz de los rechazos:** agrupadas por regla o por tipo (plan ambiguo, regla mal entendida, error de implementación).
4. **Propuestas de mejora**, como máximo cinco, priorizadas por impacto: cada una dice qué archivo o regla del harness cambiar (`agents/…`, `skills/…`, `R-XX`/`T-XX`), qué cambio y qué dato del reporte la justifica.
5. **Solo propuesta:** el orquestador no modifica el harness por su cuenta; las propuestas se le muestran al usuario en el resumen final.

**Archivos que se tocan:**
- `skills/self-evaluation/SKILL.md` — sección "Retrospectiva al cerrar el plan" con los puntos 1 a 5 y su lugar en la plantilla.
- `agents/orchestrator.md`, paso 6 (`:99`): antes del push y del PR, carga la skill, completa la retrospectiva, hace commit `docs(<TICKET>): reporte — autoevaluación final` (solo el reporte) y suma al resumen final las propuestas de mejora en una línea cada una.
- `CHANGELOG.md` — `[Sin publicar]` pasa a `## [0.8.0] - <fecha>` con las entradas de ambas etapas; `[Sin publicar]` queda vacío.
- `.claude-plugin/plugin.json` — `version` `0.7.0` → `0.8.0`.

**Documentación (R-09):**
- `AGENTS.md`, "Modelo de orquestación" o la fila del `orchestrator` en el catálogo: una frase que diga que al cerrar un plan deja una retrospectiva con propuestas de mejora en el reporte, sin aplicarlas.
- `README.md`: sin cambios de documentación — la frase de la etapa 1 en "Cómo trabaja el harness" ya cubre el reporte y la versión vive en `plugin.json` y `CHANGELOG.md`.

**Pruebas:**
- TDD: no (solo prompts, documentación y versión).
- Tipos exigidos: ninguno. Se corre la suite existente (la `0.8.0` sigue el formato que valida `check_plugin_update.py`).
- Crítica: no.

**Cómo lo comprobamos:**
- Recorrer a mano la retrospectiva con la bitácora de `docs/plans/revision-pruebas-agil.md` (`:238-253`): el cuello de botella sale de cifras, el rechazo de la etapa 2 aparece como causa raíz y hay al menos una propuesta con archivo y regla.
- `grep -n "autoevaluación final" agents/orchestrator.md skills/self-evaluation/SKILL.md` → aparece en ambos.
- `grep -n '"version"' .claude-plugin/plugin.json` → `0.8.0`. `CHANGELOG.md` tiene `## [0.8.0]` y `[Sin publicar]` vacío.
- `.venv/bin/python -m pytest` → todo verde.

**Lista para aprobar cuando:**
- La skill define la retrospectiva con resumen numérico, cuello de botella con cifras, causas raíz de rechazos y un máximo de cinco propuestas priorizadas, cada una con archivo o regla, cambio y dato que la justifica.
- La skill y `agents/orchestrator.md` dicen explícitamente que el orquestador no aplica las propuestas por su cuenta.
- `agents/orchestrator.md` (paso 6) completa la retrospectiva y hace el commit `docs(<TICKET>): reporte — autoevaluación final` antes del push y del PR, y muestra las propuestas en el resumen final.
- Documentación al día: `AGENTS.md` menciona la retrospectiva; `README.md` sin cambios, con el motivo de arriba.
- `.claude-plugin/plugin.json` dice `0.8.0` y `CHANGELOG.md` tiene `## [0.8.0] - <fecha>` con las entradas de ambas etapas; `[Sin publicar]` quedó vacío.
- Un único commit `docs(auto-evaluacion-E2): …` por iteración; `pytest` sigue verde.

## Riesgos y cosas a vigilar
- **El reporte ensucia el árbol durante la revisión** y el `test-reviewer` se va al camino lento (extraer `HEAD`). Mitigación: el reporte solo se escribe en el momento de aprobar; durante la etapa los datos viven fuera del repo.
- **Se pierden los datos si la sesión se corta** a mitad de una etapa (el registro fuera del repo se puede borrar o compactar). Lo aceptamos: se pierde como mucho una etapa. Si pasa, la sección se escribe con "no medido".
- **Más trabajo para el orquestador en cada etapa** (más tiempo y contexto). Mitigación: plantilla en una skill que solo se carga al aprobar, y una sección por etapa de pocas líneas.
- **Datos poco fiables por revisor** en paralelo. Mitigación: se informa el tiempo de pared de la fase y el desglose solo cuando hay datos reales.
- **Propuestas de mejora vagas.** Mitigación: cada propuesta exige archivo o regla y el dato del reporte que la justifica.
- **Prueba real del mecanismo:** este mismo plan lo ejecuta un orquestador con el prompt anterior. Recomendación: al aprobar la etapa 2, el orquestador puede leer la skill nueva y generar `docs/reports/auto-evaluacion.md` con lo que recuerde de esta ejecución, como primer ejemplo. No es criterio de aprobación.

## ✅ Decisiones (confirmadas por el usuario el 2026-11-19: se adoptan las cuatro recomendaciones)
1. **Dónde viven los datos mientras la etapa está en curso.** **Recomendación:** fuera del repo, y el reporte se escribe solo al aprobar (diseño de este plan). Alternativa: escribir el reporte en `docs/reports/` en tiempo real y ampliar la excepción "árbol limpio salvo `docs/plans/`" a `docs/reports/` en `agents/implementer.md:40-41`, `agents/reviewer.md:23` y `agents/test-reviewer.md:24`, `:68`, `:134`. Es más robusta ante cortes de sesión, pero toca tres agentes y su lógica de árbol limpio.
2. **Si el reporte se commitea en el repo del proyecto.** **Recomendación:** sí, en `docs/reports/`, igual que `docs/plans/`: queda en el PR y se puede comparar entre planes. Alternativa: guardarlo fuera del proyecto (por ejemplo en `${CLAUDE_PLUGIN_DATA}`), para no mezclar métricas del harness con el código de un producto; permitiría juntar datos de varios proyectos, pero no se revisa en el PR.
3. **Si el reporte es siempre obligatorio.** **Recomendación:** sí, en todo plan ejecutado por etapas, porque el objetivo es tener datos de todos. Alternativa: activarlo solo si el usuario lo pide, con menos sobrecosto pero con huecos en los datos.
4. **Número de etapas.** **Recomendación:** dos, como en este plan (medición y retrospectiva son dos cosas distintas, y cada etapa queda revisable en pocos minutos). Alternativa: juntarlas en una sola para ahorrar un ciclo de revisión; la etapa queda más grande.

## Fuera de alcance
- Aplicar las propuestas de mejora: eso será un plan aparte, decidido por el usuario.
- Scripts o hooks que midan automáticamente (por ejemplo, un hook `PostToolUse` que registre cada delegación).
- Comparar o agregar reportes de varios planes o proyectos.
- Medir el tiempo interno de cada sub-agente más allá de lo que hoy informa el `test-reviewer`.
- Cambiar el ciclo de revisión, las reglas de combinación o los umbrales.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- SHA base de la etapa 1: commit del plan inicial (`docs(auto-evaluacion): plan inicial`).
- Tiempos (medidos a mano, antes de existir la skill): planner 138 s.
- Etapa 1 ✅ aprobada (reviewer APROBADA 0.88; commit `496173f`). Tiempos en `docs/reports/auto-evaluacion.md`. Menores:
  - `skills/self-evaluation/SKILL.md:12,48`: con ticket, el plan es `<TICKET>_<descripcion>.md`; la plantilla debe usar la ruta real del plan y aclarar el nombre del reporte.
  - `agents/orchestrator.md:93` y `SKILL.md:40`: el reporte escrito al detenerse por 3 rechazos queda sin commitear y ensucia el árbol si se reanuda; commitearlo (`docs(<TICKET>): reporte — etapa N detenida`).
  - `SKILL.md:32`: indicar `sin regla` si el revisor no citó una.
  - → los tres se corrigen en la etapa 2 (commit con ámbito `auto-evaluacion-E1`).
- SHA base de la etapa 2: `cfb7633`.
- Etapa 2 ✅ aprobada (reviewer APROBADA 0.92; commits `92cd7d4` (menores E1, resueltos) y `2e0b177`). Menores pendientes:
  - Este plan sigue diciendo `docs/reports/<TICKET>.md` en la etapa 1; el harness usa ahora `docs/reports/<plan>.md` (ver menor E1 resuelto).
  - `agents/orchestrator.md:99`: redactar el paso 6 en orden cronológico (retrospectiva y commit → resumen con propuestas → push y PR).
  - La comprobación manual de la retrospectiva se hace con este mismo plan (`docs/reports/auto-evaluacion.md`).
- Después del cierre (commits `1d0e90a` y `e63a596`, reviewer APROBADA 0.88): el reporte registra tokens por agente y sale del repo a la telemetría global. El reporte de este plan está ahora en `<dir>/harness/20261119_auto-evaluacion.md` (con `eventos.jsonl`); las rutas `docs/reports/…` de esta bitácora son históricas.
