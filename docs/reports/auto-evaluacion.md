# Reporte — auto-evaluacion

- **Plan:** `docs/plans/auto-evaluacion.md`
- **Rama:** `feature/auto-evaluacion`
- **Planner:** 138 s · 63 596 tokens
- **Fricciones al crear el plan:** el hook `S-04` bloqueó el commit del plan inicial porque el comando tenía varias líneas y un heredoc sin comillas. Se reescribió con `-m` y pasó. Se repitió dos veces al aprobar la etapa 1, con un script de edición de varias líneas en el mismo comando que el commit. En una de ellas, la edición quedó bloqueada pero el commit siguiente se hizo igual, sin ella, y hubo que corregirlo con un amend.

## Etapa 1 — Medición por etapa y reporte del plan

| Iteración | Agente | Tiempo | Tokens | Resultado |
|---|---|---|---|---|
| 1 | implementer | 57 s | 50 106 | — |
| 1 | reviewer | 81 s | 51 967 | APROBADA (0.88) |
| 1 | Revisión (pared) | 91 s | — | — |

- **Total de la etapa:** 161 s · 102 073 tokens de sub-agentes (sin espera de usuario).
- **Espera de usuario:** ninguna.
- **Rechazos:** 0.
- **Fricciones:** ninguna.
- **Tiempos del test-reviewer:** no participó.

## Etapa 2 — Retrospectiva al cerrar el plan; versión 0.8.0

| Iteración | Agente | Tiempo | Tokens | Resultado |
|---|---|---|---|---|
| 1 | implementer | 67 s | 51 642 | — |
| 1 | reviewer | 67 s | 49 546 | APROBADA (0.92) |
| 1 | Revisión (pared) | 70 s | — | — |

- **Total de la etapa:** 155 s · 101 188 tokens de sub-agentes (sin espera de usuario).
- **Espera de usuario:** ninguna.
- **Rechazos:** 0.
- **Fricciones:** ninguna. El `implementer` corrigió además, en un commit aparte, los tres menores de la etapa 1.
- **Tiempos del test-reviewer:** no participó.

## Retrospectiva

### Resumen numérico
- **Tiempo del harness:** 454 s (~7,5 min) = planner 138 s + etapa 1 161 s + etapa 2 155 s.
- **Espera de usuario:** `no medido`. Las cuatro decisiones del plan se tomaron antes de anotar el SHA base de la etapa 1.
- **Por tipo de agente:** planner 138 s (30 %), revisión 161 s (35 %), implementer 124 s (27 %). El resto (~31 s, 7 %) es trabajo del orquestador entre delegaciones: estados, bitácora, reporte y commits.
- **Tokens de sub-agentes:** 266 857 en total = planner 63 596 (24 %), implementer 101 748 (38 %), reviewer 101 513 (38 %). Tokens del orquestador: `no medido`. (Los tokens se agregaron al reporte después de cerrar el plan, copiados de los datos de la herramienta de delegación).
- **Iteraciones:** 1 por etapa, 0 rechazos. Confianza del reviewer: 0.88 y 0.92.
- **Alcance de los datos:** las dos etapas eran solo de Markdown, así que el `test-reviewer` no participó. Este reporte no dice nada sobre el costo de revisar etapas con código (la referencia previa era de 23 min por etapa).

### Cuello de botella
- No hay un cuello claro: los tres tipos de agente están entre 27 % y 35 %. La revisión con `opus` es lo más caro (67–91 s por etapa) en etapas sin código que no tuvieron rechazos.
- El costo más grande no fue de tiempo sino de **integridad**. El hook `S-04` bloqueó tres comandos del orquestador que combinaban una edición de varias líneas con `git commit`. En uno de los casos el commit se lanzó en paralelo con la edición bloqueada y quedó **sin la edición**; hubo que corregirlo con un amend.

- **Tokens: el costo fijo domina.** Cada sub-agente gastó ~50 000 tokens (entre 49 546 y 63 596) sin importar cuánto hizo: el `implementer` de la etapa 1 usó 6 herramientas y el de la etapa 2, 16, con casi los mismos tokens. La mayor parte es el contexto de arranque (prompt del agente, skills, `AGENTS.md` y archivos leídos), no el trabajo de la etapa.

### Causas raíz de los rechazos
- Sin rechazos. Los tres menores de la etapa 1 fueron casos borde de la plantilla (ruta con ticket, reporte sin commit al detenerse, rechazo sin regla). Se resolvieron en la etapa 2.

### Propuestas de mejora (priorizadas, sin aplicar)
1. **`agents/orchestrator.md`, pasos de commit:** editar el plan y el reporte con la herramienta de edición, nunca con scripts de varias líneas en el mismo comando que git, y **no lanzar el commit en paralelo con una edición**; el commit va después de confirmar que la edición se aplicó. Dato: 3 bloqueos de `S-04` y 1 commit incompleto en este plan.
2. **`hooks/scripts/protect_git_branches.py` (`S-04`):** evaluar si se puede dejar pasar un comando de varias líneas cuando la llamada a git ocupa una sola línea y apunta a una rama de trabajo. Hoy es un bloqueo de más aceptado. Dato: los 3 bloqueos ocurrieron en `feature/auto-evaluacion`, nunca en una protegida.
3. **`agents/orchestrator.md` / `agents/reviewer.md`, revisor en etapas sin código:** probar el `reviewer` con `sonnet` en etapas solo de documentación y comparar confianza y rechazos. Dato: 2 de 2 etapas sin código se aprobaron sin rechazos, con confianza ≥ 0.88, en 67–81 s con `opus`. La muestra es chica; conviene más datos antes de decidir.
4. **Prompts más livianos (`agents/*.md`, `skills/*/SKILL.md`):** recortar lo que cada sub-agente carga y no usa, y medir el ahorro con este mismo reporte. Dato: ~50 000 tokens por delegación casi sin variar con la cantidad de trabajo.
5. **Siguiente medición:** ejecutar un plan con etapas de código con la 0.8.0 para medir el `test-reviewer` contra la referencia de 23 min. Dato: este plan no tuvo etapas de código. En esa medición, anotar también la espera por las decisiones del plan antes de la etapa 1 (`skills/self-evaluation/SKILL.md`), que aquí quedó `no medido`.
