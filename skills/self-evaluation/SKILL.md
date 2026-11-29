---
name: self-evaluation
description: Reglas de medición y plantilla del reporte de autoevaluación de un plan (carpeta global de telemetría, fuera del repo) con tiempos, tokens por agente, rechazos y fricciones de cada tanda de etapas. Cargar al aprobar una tanda o al detenerse por 3 rechazos de una etapa, cuando el orquestador ejecuta un plan por tandas (un plan sin tandas es una tanda por etapa). También registra el camino directo (cambios chicos sin plan), solo en `eventos.jsonl`. La usa el orquestador.
---

# Autoevaluación del plan

Cada plan ejecutado por tandas deja un reporte con lo que tardó y lo que costó cada tanda (grupo de 1 a 3 etapas consecutivas que se implementan y revisan juntas; ver "Ejecución por tandas" en `AGENTS.md`), para optimizar el harness con datos y no con impresiones. Lo crea y edita **solo el orquestador**; los sub-agentes no lo tocan. El reporte vive fuera del repo, en una carpeta global separada por proyecto, para analizar los datos de todos los proyectos juntos.

## 1. Ubicación

- **Carpeta raíz `<dir>`:** la variable de entorno `HARNESS_TELEMETRY_DIR`; si no está definida o está vacía, `~/.harness/telemetria`. El orquestador la resuelve con `echo "${HARNESS_TELEMETRY_DIR:-$HOME/.harness/telemetria}"` (nunca `printenv` ni `env`, prohibidos por `S-02`).
- **Proyecto `<proyecto>`:** el `basename` de `git rev-parse --show-toplevel`.
- **Reporte legible:** `<dir>/<proyecto>/<yyyymmdd>_<id>.md`. `<yyyymmdd>` es la fecha en que se crea el reporte (al medir el `planner`) y se mantiene durante todo el plan; `<id>` es el identificador del plan: la rama sin `feature/` ni `fix/`, es decir, el nombre del archivo del plan en `.harness/planes/` sin la fecha ni la extensión (con ticket `LLT-101-descripcion`, sin ticket la descripción; ver "Identificador de trabajo" en `AGENTS.md`). La fecha va una sola vez, en el nombre del reporte; el campo `plan` de `eventos.jsonl` vale `<id>`, igual que en el camino directo. Si ya existe un archivo con ese nombre de otro plan o ejecución, se agrega el sufijo `_2`, `_3`… El orquestador anota la ruta elegida en la bitácora del plan para reusarla en cada tanda, relativa a `<dir>` (por ejemplo `<dir>/harness/20261119_auto-evaluacion.md`), nunca expandida con el nombre de usuario local.
- **Datos para análisis:** `<dir>/<proyecto>/eventos.jsonl` (ver la sección 5).
- El reporte **no se commitea** ni vive en el repo. La primera escritura fuera del proyecto puede pedir permiso al usuario.
- **Qué vive dónde:** el estado actual de los trabajos y los veredictos viven en `.harness/` del proyecto (`board.json` y `veredictos/`, ver `AGENTS.md`); aquí, en el reporte y en `eventos.jsonl`, viven tiempos, tokens, rechazos históricos y fricciones. `board.json` no lleva tiempos ni tokens y la telemetría no cambia.

## 2. Qué se mide

Con `date +%s` antes y después de cada delegación, anotado en un registro **fuera del repo** (scratchpad de la sesión o `$TMPDIR`). Guarda primero el valor en una variable (`NOW=$(date +%s)`) y escríbelo desde ahí, comprobando que la línea quedó con un número: un inicio perdido deja la tanda sin total. El registro también lleva la **lista de pendientes**: cada valor escrito como `no medido` / `null` a la espera del aviso de una delegación se anota ahí (qué línea, qué agente, qué iteración) y se tacha al completarlo.

- `architect-howard`: una vez por delegación, solo en soluciones nuevas (antes del `planner`). Si el orquestador lo vuelve a delegar (por ejemplo, con las respuestas del usuario), cada delegación es una iteración nueva (1, 2…). Va en la cabecera del reporte.
- `planner`: una vez, al crear el plan. Va en la cabecera del reporte.
- Por tanda e iteración: el `implementer` y la **fase de revisión** completa.
- Por revisor: sus tokens y duración (ver "Tokens por agente") y, si participó, el total que informa el `test-reviewer` en `## Tiempos`.
- Total de la tanda: desde que se anota el SHA base de la tanda hasta la aprobación de la tanda, **menos la espera de usuario**.
- **Tokens por agente:** en cada delegación (`architect-howard`, `planner`, `implementer`, cada revisor y cada iteración) se anotan los tokens y la duración que informa la herramienta de delegación al terminar el sub-agente (en Claude Code, el bloque `usage` de la notificación de la tarea: `subagent_tokens` y `duration_ms`). Se copian tal cual, sin estimar ni desglosar entrada y salida si la herramienta no lo hace. Los tokens del propio orquestador no se ven desde la sesión: se escriben `no medido`.
- **Herramientas de una vuelta reanudada:** del `implementer`, el `tool_uses` que informa la herramienta se anota **solo en el reporte `.md`** (columna `Herramientas` de la tabla de la tanda), sin campo en `eventos.jsonl`; en el camino directo, que no tiene reporte, no se anota y el ahorro se mide solo con `segundos`.

Reglas de medición:

- **Revisión en paralelo:** con `date +%s` solo se mide el **tiempo de pared** de la fase. El desglose por revisor se anota solo cuando hay datos fiables (el `## Tiempos` del `test-reviewer` o los datos de la herramienta); no se inventa.
- **Espera de usuario:** el tiempo que el plan espera a una persona (pausas por confianza baja, decisiones) se anota aparte y **no cuenta** como tiempo del harness.
- **Control de cordura de `segundos`:** antes de escribir cualquier `segundos` (reporte o `eventos.jsonl`, incluidas `tanda_total`, `etapa_total` y `directo_total`), se comprueba que el inicio y el fin son números y que `fin - inicio` es mayor que 0 y menor que 86 400 s (un día). Si el inicio falta o el valor queda fuera de rango (por ejemplo, restar contra una variable vacía da un valor enorme), se escribe `no medido` en el reporte y `null` en `eventos.jsonl`, nunca la resta ni un valor estimado, y se anota como fricción ("tiempo no medido").
- **Sin datos inventados:** lo que no se midió se escribe `no medido`, nunca se estima.
- **No frenar el flujo por la telemetría:** si al aprobar la tanda todavía no llegó el aviso con los tokens y la duración de un revisor, se escribe `no medido` en el reporte y `null` en `eventos.jsonl`, se anota en la lista de pendientes, se cierra la tanda y se sigue con la tanda siguiente. Cuando llega el aviso, se completan esos valores (y el total de la tanda) en el reporte y se **reescribe la línea** correspondiente de `eventos.jsonl` (no se agrega una línea de corrección); ambos están fuera del repo, así que no hay commit.
- **Puntos de control de pendientes (obligatorios):** se repasa la lista de pendientes y se completa lo que ya llegó (reporte, línea reescrita de `eventos.jsonl` y total de la tanda) al aprobar la tanda siguiente, antes de escribir la retrospectiva al cerrar el plan (sección 6), al detenerse por 3 rechazos y al cerrar un cambio directo (sección 7). Lo que en el último punto de control siga sin dato queda `no medido` / `null` y se anota como fricción ("tokens no recuperados"), sin inventar valores.

## 3. Qué se anota por tanda

- Tabla de tiempos por agente e iteración, y el total de la tanda.
- Por cada etapa de la tanda: su resultado final y su nº de rechazos (los rechazos se cuentan por etapa).
- Cada rechazo, con su etapa, su causa en una línea y la regla citada (`R-XX`, `T-XX`), o `sin regla` si el revisor no citó ninguna.
- Fricciones: plan B de la reanudación y la advertencia sobre los tokens de una vuelta reanudada (sección 5) (el `implementer` ya no existía o `SendMessage` falló), tanda que superó 600 líneas u 8 archivos al medir el diff antes de revisar (dato para ajustar al `planner`), hook que bloqueó y su código `S-XX`, comando fallido, revisor fuera de formato o con confianza < 0.7, pausas al usuario, "tiempo no medido" (un `segundos` que no pasó el control de cordura) y "tokens no recuperados" (un `tokens` que siguió en `null` tras los puntos de control).
- La línea `## Tiempos` del `test-reviewer`, si participó. La bitácora del plan conserva solo la cobertura global (referencia de la tanda siguiente) y remite a este reporte.

## 4. Cuándo se escribe

- **Durante la tanda:** los datos viven en un registro temporal fuera del repo, para que el árbol siga limpio (`git status` vacío, sin excepciones) y los revisores no cambien su condición de árbol limpio.
- **Al aprobar cada tanda:** en cuanto todas sus etapas quedan aprobadas (no hay commit de aprobación: el plan es local). En ese momento se escribe la sección de la tanda en el reporte global y se agregan las líneas de `eventos.jsonl`.
- **Si una etapa se detiene por 3 rechazos:** se escribe igual al pedir intervención, con lo medido de la tanda, en el reporte global. No hay commit; las etapas ya aprobadas conservan su marca.
- Si la sesión se cortó y el registro se perdió, la sección se escribe con `no medido`.

## 5. Plantilla y esquema de `eventos.jsonl`

```markdown
# Reporte — <id>

- **Plan:** `.harness/planes/<id>-<yyyymmdd>.md`
- **Rama:** `<rama de trabajo>`
- **Arquitecto:** <N> s · <N> tokens por delegación (o `no medido`; o `no aplica` si no es una solución nueva)
- **Planner:** <N> s · <N> tokens (o `no medido`)

## Tanda <T> — etapas <lista>

| Iteración | Agente | Tiempo | Tokens | Herramientas | Resultado |
|---|---|---|---|---|---|
| 1 | implementer | <N> s | <N> | <N> | — |
| 1 | reviewer | <N> s | <N> | — | APROBADA / RECHAZADA (<confianza>) |
| 1 | test-reviewer | <N> s | <N> | — | APROBADA / RECHAZADA (<confianza>) (o fila omitida si no participó) |
| 1 | Revisión (pared) | <N> s | — | — | — |
| 2 | implementer (reanudado) | <N> s | <N> (contexto, no consumo) | <N> | — |

Con varias etapas, la columna Resultado de cada revisor lista el resultado de cada etapa (por ejemplo `E2 APROBADA (0.9) · E3 RECHAZADA (0.8)`).

- **Total de la tanda:** <N> s · <N> tokens de sub-agentes (sin espera de usuario).
- **Etapas:** una línea por etapa con su resultado final y sus rechazos (`E<N>: APROBADA, <k> rechazos`).
- **Espera de usuario:** <N> s (o "ninguna").
- **Rechazos:** <N> en total. <etapa> · <causa en una línea> (`R-XX` / `T-XX`).
- **Fricciones:** <hook `S-XX`, comando fallido, revisor fuera de formato, pausa, plan B de una reanudación del `implementer` y, si hubo vueltas reanudadas, la advertencia de que sus tokens miden contexto y no se usan para calcular el ahorro> o "ninguna".
- **Tiempos del test-reviewer:** <línea `## Tiempos` copiada> o "no participó".

## Retrospectiva

(Se completa al cerrar el plan; ver la sección 6.)
```

`eventos.jsonl` recibe, en el mismo momento en que se escribe el reporte, una línea JSON por medición (append). Campos: `fecha` (ISO 8601 UTC), `proyecto`, `plan`, `reporte` (nombre de archivo del reporte sin extensión), `tanda` (número; `0` para el `architect-howard` y el `planner`), `etapas` (lista de números de etapa de la iteración; `[0]` para ambos), `etapa` (ver reglas abajo; `0` para el `architect-howard` y el `planner`), `iteracion` (`1` para el `planner`; para el `architect-howard`, el número de su delegación: 1, 2…), `agente` (`architect-howard` | `planner` | `implementer` | `reviewer` | `test-reviewer` | `revision_pared` | `tanda_total` | `etapa_total` | `directo_total`), `camino` (`"directo"` | `"completo"`; ver la sección 7), `segundos`, `tokens`, `resultado` (`APROBADA` | `RECHAZADA` | `REVISIÓN MANUAL`; en `directo_total` también `ESCALADO`) y `confianza`. Lo no medido va como `null`, nunca estimado. Lo que no aplica también va como `null`: `resultado` y `confianza` solo los llevan los revisores, y `etapa_total` lleva el `resultado` final de la etapa. `tanda`, `etapas` y `camino` van en **todas** las líneas. Reglas por tipo de línea:

- **Delegación** (`implementer`, `reviewer`, `test-reviewer`, `revision_pared`) y `tanda_total`: llevan `segundos` y `tokens` (el costo de la tanda va en `tanda_total`). `etapa` es el número de etapa si la tanda tiene una sola y `null` si tiene varias; en tandas de varias etapas, los revisores llevan `resultado` y `confianza` en `null` en esta línea.
- **Veredicto por etapa** (solo en tandas de varias etapas): una línea por revisor y etapa, con `agente` igual al revisor, `etapa` = N, `segundos` y `tokens` en `null`, y su `resultado` y `confianza`. El `test-reviewer` solo aparece en las etapas con código.
- **`etapa_total`:** una línea por etapa con su `resultado` final; `segundos` y `tokens` en `null` si la tanda tiene varias etapas (no se pueden separar; el costo está en `tanda_total`).
- **Plan sin `## Tandas`:** cada etapa es su propia tanda y el número de tanda es el número de etapa (`tanda` = N, `etapas` = [N]).
- **`reanudado` (solo en las líneas del `implementer`):** `true` si esa vuelta fue una reanudación del mismo agente con `SendMessage` tras un rechazo (ver `agents/orchestrator.md`, paso 5 de "Ejecutar por tandas"), `false` si fue una delegación nueva (incluido el plan B, cuando el agente ya no existía y se creó uno nuevo). Las líneas sin el campo se leen como `false`; el resto del esquema no cambia. Cada vuelta reanudada es una iteración con su propia línea.
  - **Cómo se anotan sus tokens:** tal cual los informa la herramienta, sin estimar ni restar (regla de "Tokens por agente"). Medición única que hizo el orquestador en una sesión real (no una prueba manual de una persona; no generalizar): la primera vuelta de un `implementer` informó `subagent_tokens` 54003 con `tool_uses` 4 y 38128 ms; la vuelta reanudada, una respuesta corta sin herramientas, informó 54625 con `tool_uses` 0 y 3847 ms. `tool_uses` y `duration_ms` son **por vuelta**; `subagent_tokens` no es el consumo de la vuelta ni un acumulado: parece el **tamaño del contexto del agente al terminar la vuelta**.
  - **Una sola regla para los totales:** en `tanda_total` y `directo_total` los tokens se suman como siempre, por convención, pero la cifra mide contexto y no consumo, así que **no sirve para calcular el ahorro de la reanudación** ni se resta entre vueltas; no se sabe si la suma sobrestima o subestima el costo real. El ahorro se compara con `segundos` y con el `tool_uses` de cada vuelta (solo en el reporte `.md`, ver sección 2); en el camino directo, solo con `segundos`.
  - **Pendiente de verificación por una persona:** la reanudación observada por una persona, qué ocurre al reanudar desde **otra sesión** (por eso existe el plan B) y si un agente reanudado relee el plan por su cuenta.
- **Líneas viejas** sin `tanda` ni `etapas` se leen como `tanda = etapa` y `etapas = [etapa]`; las líneas sin `camino` se leen como `"completo"`; las líneas sin `reanudado` se leen como `false`.
- Una tanda de una etapa produce las mismas líneas de antes más `tanda`, `etapas` y una línea `tanda_total`; los `null` no suman, así que las sumas de tokens por agente siguen siendo comparables.

Ejemplo de una tanda de una etapa:

```json
{"fecha":"2026-11-19T14:03:22Z","proyecto":"harness","plan":"auto-evaluacion","reporte":"20261119_auto-evaluacion","tanda":1,"etapas":[1],"etapa":1,"camino":"completo","iteracion":1,"agente":"reviewer","segundos":212,"tokens":48210,"resultado":"APROBADA","confianza":0.9}
```

Ejemplo de una tanda de tres etapas (delegación del revisor, veredicto de la etapa 2, total de etapa y total de tanda):

```json
{"fecha":"2026-11-20T10:15:00Z","proyecto":"harness","plan":"ejecucion-por-tandas","reporte":"20261120_ejecucion-por-tandas","tanda":1,"etapas":[1,2,3],"etapa":null,"camino":"completo","iteracion":1,"agente":"reviewer","segundos":251,"tokens":61000,"resultado":null,"confianza":null}
{"fecha":"2026-11-20T10:15:00Z","proyecto":"harness","plan":"ejecucion-por-tandas","reporte":"20261120_ejecucion-por-tandas","tanda":1,"etapas":[1,2,3],"etapa":2,"camino":"completo","iteracion":1,"agente":"reviewer","segundos":null,"tokens":null,"resultado":"APROBADA","confianza":0.9}
{"fecha":"2026-11-20T10:15:00Z","proyecto":"harness","plan":"ejecucion-por-tandas","reporte":"20261120_ejecucion-por-tandas","tanda":1,"etapas":[1,2,3],"etapa":2,"camino":"completo","iteracion":1,"agente":"etapa_total","segundos":null,"tokens":null,"resultado":"APROBADA","confianza":null}
{"fecha":"2026-11-20T10:15:00Z","proyecto":"harness","plan":"ejecucion-por-tandas","reporte":"20261120_ejecucion-por-tandas","tanda":1,"etapas":[1,2,3],"etapa":null,"camino":"completo","iteracion":1,"agente":"tanda_total","segundos":600,"tokens":180000,"resultado":null,"confianza":null}
```

## 6. Retrospectiva al cerrar el plan

Al terminar todas las tandas, antes del push y del PR, el orquestador repasa primero la lista de pendientes (punto de control de la sección 2) y luego completa la sección `## Retrospectiva` del reporte global (sin commit: está fuera del repo). Contenido:

1. **Resumen numérico:** tiempo total del harness, espera de usuario, tiempo y tokens por tipo de agente (con su porcentaje) y nº de iteraciones por etapa y por tanda.
2. **Cuello de botella:** dónde se fue la mayor parte del tiempo y de los tokens, con cifras del propio reporte.
3. **Causas raíz de los rechazos:** agrupadas por regla o por tipo (plan ambiguo, regla mal entendida, error de implementación).
4. **Propuestas de mejora:** como máximo cinco, priorizadas por impacto. Cada una dice qué archivo o regla del harness cambiar (`agents/…`, `skills/…`, `R-XX` / `T-XX`), qué cambio y qué dato del reporte la justifica.
5. **Solo propuesta:** el orquestador **no aplica** las propuestas por su cuenta; las muestra al usuario en el resumen final, una línea cada una, y las incluye en la descripción del PR junto con la ruta del reporte.

## 7. Camino directo

Los cambios chicos que el orquestador resuelve por el camino directo (un solo `implementer`, sin plan; ver `AGENTS.md → Camino directo`) se registran **solo en `eventos.jsonl`**: no hay reporte `.md` ni retrospectiva, porque un reporte por cada cambio chico costaría más que el cambio. Sin estos datos no se podría saber cuánto ahorra el camino directo ni ajustar sus umbrales.

- **Qué se mide:** una línea por delegación (`implementer` y `reviewer`, por iteración; sin `reviewer` en cambios solo de documentación o configuración) y una línea `directo_total` al terminar, con `segundos` y `tokens` como en el resto de la skill.
- **Cuándo se escribe:** al terminar el trabajo directo, sea cual sea el final: aprobado, escalado al flujo completo o detenido por 3 rechazos. Sin commit (está fuera del repo).
- **Valores:** `camino` = `"directo"`, `plan` = `<id>` (el ticket o la descripción corta en kebab-case), y `reporte`, `tanda`, `etapas` y `etapa` en `null`. `directo_total` lleva el `resultado` `APROBADA`, `RECHAZADA` (3 rechazos) o `ESCALADO`.
- **`camino` en toda línea nueva**, también las del flujo completo (`"completo"`); así las sumas por agente siguen siendo comparables y se filtran por camino.
- **`directo_total`:** `segundos` va desde la hora de inicio (anotada junto al SHA base) hasta el último commit del encargo cuando no hay revisor, o hasta el veredicto final cuando lo hay, menos la espera de usuario; `iteracion` es la de la última ronda (1 si no hubo rechazos).
- **No frenar el flujo por la telemetría:** también al cerrar un cambio directo; si falta el aviso de tokens de una delegación, va `null`, se anota en la lista de pendientes y se completa después reescribiendo la línea. Cerrar el cambio directo es un punto de control (sección 2): se repasan los pendientes antes de dar por escrita la telemetría, y lo que siga sin dato queda `null`. Aquí no hay reporte `.md` ni campo de fricción en `eventos.jsonl`: las fricciones "tiempo no medido" y "tokens no recuperados" se mencionan en el aviso final al usuario y en `eventos.jsonl` basta el `null`. El control de cordura de `segundos` (sección 2) aplica a `directo_total`.
- **Si se escala:** las líneas ya escritas quedan con `camino: "directo"` y el plan empieza su propio reporte como siempre. El tiempo y los tokens ya registrados como directos **no se vuelven a contar** en el total de la tanda 1: esta mide desde que empieza su propio trabajo.

Ejemplo de la delegación del `implementer` y del cierre de un cambio directo aprobado:

```json
{"fecha":"2026-11-20T16:40:00Z","proyecto":"harness","plan":"camino-directo-ejemplo","reporte":null,"tanda":null,"etapas":null,"etapa":null,"camino":"directo","iteracion":1,"agente":"implementer","segundos":95,"tokens":21400,"resultado":null,"confianza":null}
{"fecha":"2026-11-20T16:40:00Z","proyecto":"harness","plan":"camino-directo-ejemplo","reporte":null,"tanda":null,"etapas":null,"etapa":null,"camino":"directo","iteracion":1,"agente":"directo_total","segundos":240,"tokens":52000,"resultado":"APROBADA","confianza":null}
```
