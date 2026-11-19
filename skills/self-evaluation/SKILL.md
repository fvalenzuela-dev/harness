---
name: self-evaluation
description: Reglas de medición y plantilla del reporte de autoevaluación de un plan (`docs/reports/<plan>.md`) con tiempos, tokens por agente, rechazos y fricciones de cada etapa. Cargar al aprobar una etapa o al detenerse por 3 rechazos, cuando el orquestador ejecuta un plan por etapas. La usa el orquestador.
---

# Autoevaluación del plan

Cada plan ejecutado por etapas deja un reporte con lo que tardó y lo que costó cada etapa, para optimizar el harness con datos y no con impresiones. Lo crea y edita **solo el orquestador**; los sub-agentes no lo tocan.

## 1. Ubicación

`docs/reports/<plan>.md`, donde `<plan>` es el **mismo nombre de archivo que el plan**, sin la extensión (con ticket `<TICKET>_<descripcion>`, sin ticket `<descripcion>`; ver "Identificador de trabajo" en `AGENTS.md`). Se commitea en el repo del proyecto, igual que `docs/plans/`.

## 2. Qué se mide

Con `date +%s` antes y después de cada delegación, anotado en un registro **fuera del repo** (scratchpad de la sesión o `$TMPDIR`):

- `planner`: una vez, al crear el plan. Va en la cabecera del reporte.
- Por etapa e iteración: el `implementer` y la **fase de revisión** completa.
- Por revisor: el total que informa el `test-reviewer` en `## Tiempos` y, si la herramienta de delegación muestra duración o tokens de cada sub-agente, esos datos.
- Total de la etapa: desde que se anota el SHA base hasta el commit de aprobación, **menos la espera de usuario**.
- **Tokens por agente:** en cada delegación (`planner`, `implementer`, cada revisor y cada iteración) se anotan los tokens y la duración que informa la herramienta de delegación al terminar el sub-agente (en Claude Code, el bloque `usage` de la notificación de la tarea: `subagent_tokens` y `duration_ms`). Se copian tal cual, sin estimar ni desglosar entrada y salida si la herramienta no lo hace. Los tokens del propio orquestador no se ven desde la sesión: se escriben `no medido`.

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

- **Durante la etapa:** los datos viven en el registro fuera del repo, para que el árbol siga limpio salvo `docs/plans/` y los revisores no cambien su condición de árbol limpio.
- **Al aprobar cada etapa:** justo antes del commit de aprobación (`docs(<TICKET>): plan — etapa N aprobada`), que incluye el plan y su reporte.
- **Si la etapa se detiene por 3 rechazos:** se escribe igual al pedir intervención, con lo medido, y se commitea (`docs(<TICKET>): reporte — etapa N detenida`, solo el reporte) para no perder los datos ni dejar el árbol sucio si se reanuda.
- Si la sesión se cortó y el registro se perdió, la sección se escribe con `no medido`.

## 5. Plantilla

```markdown
# Reporte — <plan>

- **Plan:** `docs/plans/<plan>.md`
- **Rama:** `<rama de trabajo>`
- **Planner:** <N> s · <N> tokens (o `no medido`)

## Etapa <N> — <nombre>

| Iteración | Agente | Tiempo | Tokens | Resultado |
|---|---|---|---|---|
| 1 | implementer | <N> s | <N> | — |
| 1 | reviewer | <N> s | <N> | APROBADA / RECHAZADA |
| 1 | test-reviewer | <N> s | <N> | APROBADA / RECHAZADA (o fila omitida si no participó) |
| 1 | Revisión (pared) | <N> s | — | — |

- **Total de la etapa:** <N> s · <N> tokens de sub-agentes (sin espera de usuario).
- **Espera de usuario:** <N> s (o "ninguna").
- **Rechazos:** <N>. <causa en una línea> (`R-XX` / `T-XX`).
- **Fricciones:** <hook `S-XX`, comando fallido, revisor fuera de formato, pausa> o "ninguna".
- **Tiempos del test-reviewer:** <línea `## Tiempos` copiada> o "no participó".

## Retrospectiva

(Se completa al cerrar el plan; ver la sección 6.)
```

## 6. Retrospectiva al cerrar el plan

Al terminar todas las etapas, antes del push y del PR, el orquestador completa la sección `## Retrospectiva` del reporte y la commitea (`docs(<TICKET>): reporte — autoevaluación final`, solo el reporte). Contenido:

1. **Resumen numérico:** tiempo total del harness, espera de usuario, tiempo y tokens por tipo de agente (con su porcentaje) y nº de iteraciones por etapa.
2. **Cuello de botella:** dónde se fue la mayor parte del tiempo y de los tokens, con cifras del propio reporte.
3. **Causas raíz de los rechazos:** agrupadas por regla o por tipo (plan ambiguo, regla mal entendida, error de implementación).
4. **Propuestas de mejora:** como máximo cinco, priorizadas por impacto. Cada una dice qué archivo o regla del harness cambiar (`agents/…`, `skills/…`, `R-XX` / `T-XX`), qué cambio y qué dato del reporte la justifica.
5. **Solo propuesta:** el orquestador **no aplica** las propuestas por su cuenta; las muestra al usuario en el resumen final, una línea cada una.
