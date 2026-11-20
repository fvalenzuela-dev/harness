---
name: self-evaluation
description: Reglas de medición y plantilla del reporte de autoevaluación de un plan (carpeta global de telemetría, fuera del repo) con tiempos, tokens por agente, rechazos y fricciones de cada etapa. Cargar al aprobar una etapa o al detenerse por 3 rechazos, cuando el orquestador ejecuta un plan por etapas. La usa el orquestador.
---

# Autoevaluación del plan

Cada plan ejecutado por etapas deja un reporte con lo que tardó y lo que costó cada etapa, para optimizar el harness con datos y no con impresiones. Lo crea y edita **solo el orquestador**; los sub-agentes no lo tocan. El reporte vive fuera del repo, en una carpeta global separada por proyecto, para analizar los datos de todos los proyectos juntos.

## 1. Ubicación

- **Carpeta raíz `<dir>`:** la variable de entorno `HARNESS_TELEMETRY_DIR`; si no está definida o está vacía, `~/.harness/telemetria`. El orquestador la resuelve con `echo "${HARNESS_TELEMETRY_DIR:-$HOME/.harness/telemetria}"` (nunca `printenv` ni `env`, prohibidos por `S-02`).
- **Proyecto `<proyecto>`:** el `basename` de `git rev-parse --show-toplevel`.
- **Reporte legible:** `<dir>/<proyecto>/<yyyymmdd>_<plan>.md`. `<yyyymmdd>` es la fecha en que se crea el reporte (al medir el `planner`) y se mantiene durante todo el plan; `<plan>` es el **mismo nombre de archivo que el plan**, sin la extensión (con ticket `<TICKET>_<descripcion>`, sin ticket `<descripcion>`; ver "Identificador de trabajo" en `AGENTS.md`). Si ya existe un archivo con ese nombre de otro plan o ejecución, se agrega el sufijo `_2`, `_3`… El orquestador anota la ruta elegida en la bitácora del plan para reusarla en cada etapa, relativa a `<dir>` (por ejemplo `<dir>/harness/20261119_auto-evaluacion.md`), nunca expandida con el nombre de usuario local.
- **Datos para análisis:** `<dir>/<proyecto>/eventos.jsonl` (ver la sección 5).
- El reporte **no se commitea** ni vive en el repo. La primera escritura fuera del proyecto puede pedir permiso al usuario.

## 2. Qué se mide

Con `date +%s` antes y después de cada delegación, anotado en un registro **fuera del repo** (scratchpad de la sesión o `$TMPDIR`):

- `architect-howard`: una vez por delegación, solo en soluciones nuevas (antes del `planner`). Va en la cabecera del reporte.
- `planner`: una vez, al crear el plan. Va en la cabecera del reporte.
- Por etapa e iteración: el `implementer` y la **fase de revisión** completa.
- Por revisor: sus tokens y duración (ver "Tokens por agente") y, si participó, el total que informa el `test-reviewer` en `## Tiempos`.
- Total de la etapa: desde que se anota el SHA base hasta el commit de aprobación, **menos la espera de usuario**.
- **Tokens por agente:** en cada delegación (`architect-howard`, `planner`, `implementer`, cada revisor y cada iteración) se anotan los tokens y la duración que informa la herramienta de delegación al terminar el sub-agente (en Claude Code, el bloque `usage` de la notificación de la tarea: `subagent_tokens` y `duration_ms`). Se copian tal cual, sin estimar ni desglosar entrada y salida si la herramienta no lo hace. Los tokens del propio orquestador no se ven desde la sesión: se escriben `no medido`.

Reglas de medición:

- **Revisión en paralelo:** con `date +%s` solo se mide el **tiempo de pared** de la fase. El desglose por revisor se anota solo cuando hay datos fiables (el `## Tiempos` del `test-reviewer` o los datos de la herramienta); no se inventa.
- **Espera de usuario:** el tiempo que el plan espera a una persona (pausas por confianza baja, decisiones) se anota aparte y **no cuenta** como tiempo del harness.
- **Sin datos inventados:** lo que no se midió se escribe `no medido`, nunca se estima.

## 3. Qué se anota por etapa

- Tabla de tiempos por agente e iteración.
- Nº de rechazos, cada uno con su causa en una línea y la regla citada (`R-XX`, `T-XX`), o `sin regla` si el revisor no citó ninguna.
- Fricciones: hook que bloqueó y su código `S-XX`, comando fallido, revisor fuera de formato o con confianza < 0.7, pausas al usuario.
- La línea `## Tiempos` del `test-reviewer`, si participó. La bitácora del plan conserva solo la cobertura global (referencia de la etapa siguiente) y remite a este reporte.

## 4. Cuándo se escribe

- **Durante la etapa:** los datos viven en un registro temporal fuera del repo, para que el árbol siga limpio salvo `docs/plans/` y los revisores no cambien su condición de árbol limpio.
- **Al aprobar cada etapa:** justo antes del commit de aprobación (`docs(<TICKET>): plan — etapa N aprobada`), que incluye solo el plan. En ese momento se escribe la sección de la etapa en el reporte global y se agregan las líneas de `eventos.jsonl`.
- **Si la etapa se detiene por 3 rechazos:** se escribe igual al pedir intervención, con lo medido, en el reporte global. No hay commit.
- Si la sesión se cortó y el registro se perdió, la sección se escribe con `no medido`.

## 5. Plantilla y esquema de `eventos.jsonl`

```markdown
# Reporte — <plan>

- **Plan:** `docs/plans/<plan>.md`
- **Rama:** `<rama de trabajo>`
- **Planner:** <N> s · <N> tokens (o `no medido`)

## Etapa <N> — <nombre>

| Iteración | Agente | Tiempo | Tokens | Resultado |
|---|---|---|---|---|
| 1 | implementer | <N> s | <N> | — |
| 1 | reviewer | <N> s | <N> | APROBADA / RECHAZADA (<confianza>) |
| 1 | test-reviewer | <N> s | <N> | APROBADA / RECHAZADA (<confianza>) (o fila omitida si no participó) |
| 1 | Revisión (pared) | <N> s | — | — |

- **Total de la etapa:** <N> s · <N> tokens de sub-agentes (sin espera de usuario).
- **Espera de usuario:** <N> s (o "ninguna").
- **Rechazos:** <N>. <causa en una línea> (`R-XX` / `T-XX`).
- **Fricciones:** <hook `S-XX`, comando fallido, revisor fuera de formato, pausa> o "ninguna".
- **Tiempos del test-reviewer:** <línea `## Tiempos` copiada> o "no participó".

## Retrospectiva

(Se completa al cerrar el plan; ver la sección 6.)
```

`eventos.jsonl` recibe, en el mismo momento en que se escribe el reporte, una línea JSON por medición (append). Campos: `fecha` (ISO 8601 UTC), `proyecto`, `plan`, `reporte` (nombre de archivo del reporte sin extensión), `etapa` (número; `0` para el `architect-howard` y el `planner`), `iteracion` (`1` para ambos), `agente` (`architect-howard` | `planner` | `implementer` | `reviewer` | `test-reviewer` | `revision_pared` | `etapa_total`), `segundos`, `tokens`, `resultado` (`APROBADA` | `RECHAZADA` | `REVISIÓN MANUAL`) y `confianza`. Lo no medido va como `null`, nunca estimado. Lo que no aplica también va como `null`: `resultado` y `confianza` solo los llevan los revisores, y `etapa_total` lleva el `resultado` final de la etapa. Ejemplo:

```json
{"fecha":"2026-11-19T14:03:22Z","proyecto":"harness","plan":"auto-evaluacion","reporte":"20261119_auto-evaluacion","etapa":1,"iteracion":1,"agente":"reviewer","segundos":212,"tokens":48210,"resultado":"APROBADA","confianza":0.9}
```

## 6. Retrospectiva al cerrar el plan

Al terminar todas las etapas, antes del push y del PR, el orquestador completa la sección `## Retrospectiva` del reporte global (sin commit: está fuera del repo). Contenido:

1. **Resumen numérico:** tiempo total del harness, espera de usuario, tiempo y tokens por tipo de agente (con su porcentaje) y nº de iteraciones por etapa.
2. **Cuello de botella:** dónde se fue la mayor parte del tiempo y de los tokens, con cifras del propio reporte.
3. **Causas raíz de los rechazos:** agrupadas por regla o por tipo (plan ambiguo, regla mal entendida, error de implementación).
4. **Propuestas de mejora:** como máximo cinco, priorizadas por impacto. Cada una dice qué archivo o regla del harness cambiar (`agents/…`, `skills/…`, `R-XX` / `T-XX`), qué cambio y qué dato del reporte la justifica.
5. **Solo propuesta:** el orquestador **no aplica** las propuestas por su cuenta; las muestra al usuario en el resumen final, una línea cada una, y las incluye en la descripción del PR junto con la ruta del reporte.
