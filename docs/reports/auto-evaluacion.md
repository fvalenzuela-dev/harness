# Reporte — auto-evaluacion

- **Plan:** `docs/plans/auto-evaluacion.md`
- **Rama:** `feature/auto-evaluacion`
- **Planner:** 138 s
- **Fricciones al crear el plan:** el hook `S-04` bloqueó el commit del plan inicial porque el comando tenía varias líneas y un heredoc sin comillas. Se reescribió con `-m` y pasó. Se repitió dos veces al aprobar la etapa 1, con un script de edición de varias líneas en el mismo comando que el commit. En una de ellas, la edición quedó bloqueada pero el commit siguiente se hizo igual, sin ella, y hubo que corregirlo con un amend.

## Etapa 1 — Medición por etapa y reporte del plan

| Iteración | implementer | Revisión (pared) | test-reviewer | Resultado |
|---|---|---|---|---|
| 1 | 57 s | 91 s (reviewer: 81 s según la herramienta) | no participó | APROBADA |

- **Total de la etapa:** 161 s (sin espera de usuario).
- **Espera de usuario:** ninguna.
- **Rechazos:** 0.
- **Fricciones:** ninguna.
- **Tiempos del test-reviewer:** no participó.

## Etapa 2 — Retrospectiva al cerrar el plan; versión 0.8.0

| Iteración | implementer | Revisión (pared) | test-reviewer | Resultado |
|---|---|---|---|---|
| 1 | 67 s | 70 s (reviewer: 67 s según la herramienta) | no participó | APROBADA |

- **Total de la etapa:** 155 s (sin espera de usuario).
- **Espera de usuario:** ninguna.
- **Rechazos:** 0.
- **Fricciones:** ninguna. El `implementer` corrigió además, en un commit aparte, los tres menores de la etapa 1.
- **Tiempos del test-reviewer:** no participó.

## Retrospectiva

### Resumen numérico
- **Tiempo del harness:** 454 s (~7,5 min) = planner 138 s + etapa 1 161 s + etapa 2 155 s.
- **Espera de usuario:** `no medido`. Las cuatro decisiones del plan se tomaron antes de anotar el SHA base de la etapa 1.
- **Por tipo de agente:** planner 138 s (30 %), revisión 161 s (35 %), implementer 124 s (27 %). El resto (~31 s, 7 %) es trabajo del orquestador entre delegaciones: estados, bitácora, reporte y commits.
- **Iteraciones:** 1 por etapa, 0 rechazos. Confianza del reviewer: 0.88 y 0.92.
- **Alcance de los datos:** las dos etapas eran solo de Markdown, así que el `test-reviewer` no participó. Este reporte no dice nada sobre el costo de revisar etapas con código (la referencia previa era de 23 min por etapa).

### Cuello de botella
- No hay un cuello claro: los tres tipos de agente están entre 27 % y 35 %. La revisión con `opus` es lo más caro (67–91 s por etapa) en etapas sin código que no tuvieron rechazos.
- El costo más grande no fue de tiempo sino de **integridad**. El hook `S-04` bloqueó tres comandos del orquestador que combinaban una edición de varias líneas con `git commit`. En uno de los casos el commit se lanzó en paralelo con la edición bloqueada y quedó **sin la edición**; hubo que corregirlo con un amend.

### Causas raíz de los rechazos
- Sin rechazos. Los tres menores de la etapa 1 fueron casos borde de la plantilla (ruta con ticket, reporte sin commit al detenerse, rechazo sin regla). Se resolvieron en la etapa 2.

### Propuestas de mejora (priorizadas, sin aplicar)
1. **`agents/orchestrator.md`, pasos de commit:** editar el plan y el reporte con la herramienta de edición, nunca con scripts de varias líneas en el mismo comando que git, y **no lanzar el commit en paralelo con una edición**; el commit va después de confirmar que la edición se aplicó. Dato: 3 bloqueos de `S-04` y 1 commit incompleto en este plan.
2. **`hooks/scripts/protect_git_branches.py` (`S-04`):** evaluar si se puede dejar pasar un comando de varias líneas cuando la llamada a git ocupa una sola línea y apunta a una rama de trabajo. Hoy es un bloqueo de más aceptado. Dato: los 3 bloqueos ocurrieron en `feature/auto-evaluacion`, nunca en una protegida.
3. **`agents/orchestrator.md` / `agents/reviewer.md`, revisor en etapas sin código:** probar el `reviewer` con `sonnet` en etapas solo de documentación y comparar confianza y rechazos. Dato: 2 de 2 etapas sin código se aprobaron sin rechazos, con confianza ≥ 0.88, en 67–81 s con `opus`. La muestra es chica; conviene más datos antes de decidir.
4. **`skills/self-evaluation/SKILL.md`, espera de usuario:** medir también la espera por decisiones del plan antes de la etapa 1 (entre la entrega del `planner` y la confirmación). Dato: aquí quedó `no medido`.
5. **Siguiente medición:** ejecutar un plan con etapas de código con la 0.8.0 para medir el `test-reviewer` contra la referencia de 23 min. Dato: este plan no tuvo etapas de código.
