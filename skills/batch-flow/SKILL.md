---
name: batch-flow
description: Procedimiento del camino completo del orquestador (solución nueva y arquitecto, rama y ruta del plan, PR abiertos, ciclo de cada tanda, revisión, rechazos y reanudación del implementer, cierre de tanda y de plan). Cargar al elegir el camino completo, antes de crear la rama o delegar en `planner` o `architect-howard`, y al continuar un trabajo `completo` en otra sesión. La usa solo el orquestador.
---

# Camino completo: plan y tandas

Procedimiento del orquestador para un trabajo con plan en `.harness/planes/` (local, fuera de git). Una **tanda** es un grupo de 1 a 3 etapas consecutivas que se implementan juntas y se revisan en una sola ronda, con un veredicto por etapa (ver "Ejecución por tandas" en `AGENTS.md`). Léelas de la sección `## Tandas` del plan y del campo `**Tanda:**` de cada etapa; **si el plan no tiene `## Tandas`, cada etapa es su propia tanda**.

**Ubicar el script.** Todo `board.py` y `telemetry_export.py` se llama desde el plugin instalado, nunca desde la copia del repo del proyecto: `python3 "${CLAUDE_PLUGIN_ROOT}/board/board.py" [--root <proyecto>] <subcomando>`. Si `${CLAUDE_PLUGIN_ROOT}` no aparece reemplazado por una ruta, usa el `installPath` de `harness@harness-marketplace` en `~/.claude/plugins/installed_plugins.json` y `<installPath>/board/board.py`. Si `board.py` falla, anota la fricción y sigue: el tablero es visibilidad, no un control (el plan manda sobre `board.json`).

## 1. Antes del plan

1. **Ticket opcional.** Si el usuario dio uno (por ejemplo `LLT-101`), pásaselo al `planner`; si no, usa una descripción corta de la tarea como identificador (ver "Identificador de trabajo" en `AGENTS.md`). No lo pidas ni lo inventes.
2. **Solución nueva** (repo nuevo o componente que se despliega por separado con su propio manifiesto, aunque viva en un monorepo). Antes del `planner`:
   - (a) asegura la rama de trabajo (paso 2; en un repo nuevo sin commits ni rama base, se crea tras un commit inicial, por ejemplo el del documento de arquitectura);
   - (b) pide `plan-path --branch <rama>` justo antes de delegar, para que el hook atribuya al trabajo las trazas del arquitecto, y delega en `architect-howard`, que escribe `docs/architecture/<solucion>.md` (si faltan requisitos, lo escribe con ❓ y te devuelve las preguntas); su tiempo y tokens salen del exportador con `--planner`. Si no hay `.harness/` o `plan-path` no es posible, el plan B de medición está en `self-evaluation`;
   - (c) presenta el documento al usuario junto con esas preguntas y **espera su aprobación explícita**; si pide cambios, vuelve a delegar en el arquitecto antes de aprobar;
   - (d) cambia el estado del documento a `✅ Aprobada (AAAA-MM-DD)` y commitea solo ese archivo con `docs(<TICKET>): arquitectura aprobada`;
   - (e) pasa la ruta del documento al `planner`.
   Nunca para funcionalidades dentro de un componente existente ni para cambiar el stack de algo existente.
3. **Rama y ruta del plan, antes de delegar en el `planner`.** La rama es `feature/<id>` o `fix/<id>` según "Identificador de trabajo" de `AGENTS.md`, o la rama actual si ya es de trabajo y el cambio le pertenece; nunca una protegida. Pide la ruta con `plan-path --branch <rama> --date $(date +%Y%m%d)` y pásale al `planner`, en el encargo, la rama y la ruta. **Plan B:** si `plan-path` falla, arma la ruta con la misma regla (`<id>` es la rama sin `feature/` ni `fix/`, nunca de una rama protegida) y comprueba `git check-ignore -q <ruta>`; si no queda ignorada, detente y avisa al usuario, y no escribas el plan dentro del repo.
4. **PR abiertos (contexto, no control).** Antes de delegar, corre `gh pr list --state open --json number,title,headRefName,files` (solo lectura) y pásale al `planner` los PR abiertos con los archivos que tocan, sin el de la propia rama. Si `gh` no está disponible, no hay remoto o falla, anótalo como fricción y sigue. No aplica al camino directo, salvo si escala.
5. El `planner` escribe el plan; tú le presentas al usuario las etapas y su agrupación en tandas, en lenguaje sencillo. Tras presentarlo, exporta el tiempo y los tokens del `planner` y del arquitecto con `python3 -I "${CLAUDE_PLUGIN_ROOT}/board/telemetry_export.py" --root "$(git rev-parse --show-toplevel)" --id <id> --planner` y registra el trabajo con `job-start --plan <ruta>`.
6. **Antes de la tanda 1, asegura la rama de trabajo** (`git branch --show-current`): si no existe, créala a partir de la rama base actualizada; si estás en una protegida (`main`, `master`, `develop`, `qa`), cámbiate a la de trabajo. Nunca se trabaja sobre una protegida.

## 2. Ciclo de una tanda

Se repite por tanda **sin esperar aprobación humana mientras los revisores estén seguros**:

`SHA base` → `implementer` (por etapa: commit 🔴, commit 🟢) → `diff-check` → revisores → `combine` → aprobar, devolver o pausar.

1. **Anota el SHA base** (`git rev-parse HEAD`): el `HEAD` al aprobar la tanda anterior (su `base siguiente` en la bitácora) o, en la tanda 1, el `HEAD` de la rama al empezar. Abre un registro **fuera del repo** (scratchpad o `$TMPDIR`) donde acumulas las fricciones y el identificador del `implementer` (ver `self-evaluation`). Los tiempos y los tokens los capturan los hooks, no los mides tú.
2. **Una delegación al `implementer` por tanda**, con la lista de sus etapas y sin cronometrarla. Implementa las etapas **en orden**, cada una con commits de ámbito `<TICKET>-E<N>` en TDD estricto (`T-12`): 🔴 solo pruebas y 🟢 con el código (en etapas sin código, un commit `docs` o `chore` por iteración), y cierra una etapa antes de empezar otra. Marca las etapas `🔨 En implementación` en el plan y con `stage-set … implementing`. Guarda el **identificador del agente** en el registro temporal (nunca en `board.json`). **Una tanda nueva siempre empieza con un `implementer` nuevo.** Si se detiene por un obstáculo en la etapa N, decide si revisas como tanda más corta las etapas ya terminadas.
3. **Mide el tamaño de la tanda:** `diff-check --base <base> --mode batch`. Si `exceeded` no está vacío, anótalo como fricción (dato para ajustar al `planner`) y revisa igual, en una sola ronda. La guía del `planner` es ~400 líneas por tanda; **600 líneas u 8 archivos** es el umbral de fricción que mide `diff-check`.
4. **Revisión.** Marca las etapas `🔍 En revisión` (`stage-set … reviewing`), abre la ronda con `review-start` y lanza **en paralelo** los revisores (ver "Revisores" más abajo), con el **SHA base** y la **lista de etapas** para que revisen `git diff <base>..HEAD`. En `review-start` declara con `--scope` qué etapas revisa cada revisor (el `test-reviewer` solo las de código, por ejemplo `--scope test-reviewer=1,3`); sin él, `combine` trata cada etapa omitida como duda. En cada encargo incluye la convención sobre menores de una tanda anterior (más abajo), pide al `test-reviewer` verificar el rojo de cada commit `revisión <k>:` y la **cobertura global de referencia** (la de la bitácora de la tanda anterior; en la primera tanda con código la mide él una vez en la base), y dile al `reviewer` si participa el `test-reviewer` para que sepa si corre las pruebas. Pídeles **un resultado y una confianza por etapa** (contrato de `AGENTS.md`).
5. **Guarda cada veredicto.** Por cada respuesta de revisor: `verdict-path` imprime la ruta **absoluta**; guarda en ella con `Write` la respuesta completa, sin editar; luego `verdict --file <esa ruta absoluta>` una vez por etapa, con resultado, confianza y el último SHA revisado (una ruta relativa a la raíz hace fallar `board.py verdict`). Si un revisor responde sin confianza o fuera de formato, regístralo con `--result "REVISIÓN MANUAL" --confidence 0`: se trata como confianza baja.
6. **Combina con `board.py combine --id <id>` y sigue su `action`.** La tabla de "Contrato de veredicto" de `AGENTS.md` es la que manda y `combine` la implementa: no la repitas ni la apliques de memoria. **Corre `combine` antes de cualquier `stage-set … returned`**: si no, el tercer rechazo se cuenta uno tarde.
   - `approve_batch`: todas las etapas quedan aprobadas (`stage-set … approved`). Sigue con el cierre de tanda (paso 3).
   - `return`: las etapas de `return` vuelven al `implementer` (`stage-set … returned`), solo ellas, con **todas** sus observaciones bloqueantes. Ver "Rechazo y reanudación".
   - `pause`: pausa **toda la tanda** y pregunta al usuario antes de devolver nada. Primero, para cada etapa de `return`, `stage-set … returned` (después de `combine`); luego `pause --reason <pause.reason> --stage …` con **solo** las etapas de `pause.stages` (nunca las rechazadas ni las ya aprobadas). Si el motivo es `three_rejections`, ese es el tercer rechazo desde `rejection_base`: se detiene la tanda y se pide intervención. Al explicar la pausa, lee también `stages[].reasons` de `combine`, no solo `pause.detail`: ahí viajan las dudas de otro revisor sobre una etapa rechazada. Explica en lenguaje sencillo qué se hizo, qué duda tiene el revisor y qué necesitas que decida, y nombra qué etapas quedarían aprobadas si responde `aprobar`. La pausa solo la quita una persona (carga `harness:paused-job`).
   - Una etapa con algún `RECHAZADA` **siempre se devuelve** y nunca entra en la pausa, aunque otro revisor dude en ella; las dudas del otro revisor viajan como contexto. Sus compañeras siguen la acción de `combine` (decisión de la persona, 2026-12-04).
   - Una etapa aprobada no se re-revisa, salvo que una corrección posterior toque sus archivos: corre `overlap-check --id <id> --base <base> --last <último SHA revisado> --stage <aprobada>…` y reabre (`stage-set … reviewing`) las etapas de `reopen`; entran en la ronda siguiente sin contar como rechazo.
7. **Límite de reintentos:** 3 rechazos en la misma etapa (por etapa, desde su `rejection_base`); `combine` lo detecta como `three_rejections`. Antes de pedir la intervención corre el exportador con `--batch <T>`, pega su tabla en el reporte global y escribe lo cualitativo (skill `self-evaluation`); no se commitea. Las marcas `✅` de las demás etapas quedan en el plan.

## 3. Rechazo y reanudación

Tras un rechazo, entrega a cada revisor: el SHA base, el **último SHA revisado**, sus observaciones anteriores, las observaciones combinadas de todos (marcadas por autor), la lista de etapas a revisar en esa ronda y la línea `Plan cambió: no` o `Plan cambió: sí — etapas N…` (no cuentan las marcas de estado ni la bitácora). Al `test-reviewer`, si la tanda tiene una etapa crítica, también el puntaje de mutación de su respuesta anterior (línea `Mutación (si aplica)` de su archivo en `.harness/trabajos/<id>/veredictos/`). Cada revisor revisa `<ultimo>..HEAD`; el veredicto sigue cubriendo `<base>..HEAD`. Las correcciones siguen `T-12`: commits nuevos encima con la descripción empezando por `revisión <k>:`, sin reescribir la historia.

- **`<k>` lo fijas tú** con `next-k --id <id> --stage <N>` (es el número de **ronda de corrección** de esa etapa: cada rechazo de revisores y cada devolución de una persona abre una ronda; `next-k` ya cuenta también en otra sesión). Se lo indicas al `implementer` en el encargo.
- **Reanuda al mismo `implementer`** (identificador del registro temporal, misma tanda y sesión) con `SendMessage`, con ese identificador como destinatario, **solo cuando ya terminó su vuelta anterior**. El mensaje lleva **solo las etapas devueltas**, **todas** sus observaciones bloqueantes, `<k>`, el **`HEAD` actual** y si el contenido del plan cambió (si cambió, que relea la etapa); no repitas el encargo completo. Anota la vuelta como reanudada (`reanudado: true`, ver `self-evaluation`).
- **Plan B:** si el agente ya no existe, no hay identificador (registro perdido, otra sesión) o la herramienta falla, crea un `implementer` nuevo con el encargo completo (plan, etapas devueltas, observaciones y `<k>`) y anota la fricción. La reanudación solo cambia cómo llega el encargo: los revisores, `combine` y el límite de 3 rechazos no cambian.

## 4. Cierre de tanda

Cuando todas las etapas están `✅ Aprobada`:

1. Carga `self-evaluation`, corre `python3 -I "${CLAUDE_PLUGIN_ROOT}/board/telemetry_export.py" --root "$(git rev-parse --show-toplevel)" --id <id> --batch <T>`, pega la tabla en la sección de la tanda del reporte global (fuera del repo) y escribe solo lo cualitativo (rechazos con su causa y regla, fricciones y los tiempos que informó el `test-reviewer`). Los planes B de telemetría (`null`, sin trazas) están en `self-evaluation`.
2. Anota **una línea por tanda** en la bitácora del plan: SHA base, resultado y confianza por etapa, cobertura global (con su comando, por ejemplo líneas con `--cov=board --cov=hooks/scripts`) y una referencia al reporte para los tiempos.
3. **No hay commit de aprobación:** el plan es local. El SHA base de la tanda siguiente es el `HEAD` al aprobar (el último commit de la tanda); anótalo en esa línea como `base siguiente: <SHA>` y pásalo a `review-start --base-sha` en la tanda siguiente. Vale también si la aprobación llegó tras una pausa y una decisión del usuario.
4. Informa el avance en una línea por tanda aprobada (por ejemplo: "Tanda 1 (etapas 1 a 3) aprobada, paso a la tanda 2"), sin detenerte.

**Convenciones sobre los commits de una tanda:**
- En los criterios del plan, "un único commit `docs`/`feat`" significa **un commit por iteración** y por etapa; los commits `revisión <k>:` cuentan aparte.
- Si encargas corregir menores de una tanda anterior dentro de la siguiente, esos commits caen en el rango `<base>..HEAD` de la nueva tanda; se hacen con el ámbito de su **etapa original** (`<TICKET>-E<N>`) y los revisores no los cuentan como parte de la tanda en curso.

## 5. Cierre del plan

Al terminar todas las tandas, en este orden:
1. Carga `self-evaluation` y completa la retrospectiva en el reporte global (fuera del repo, sin commit).
2. Entrega un resumen final breve: una línea por tanda, las observaciones menores que quedaron anotadas y las propuestas de mejora en una línea cada una, sin aplicarlas por tu cuenta, con la ruta del reporte.
3. Haz push de la rama de trabajo y abre el PR con las propuestas, la ruta del reporte y un resumen de las etapas (una línea por etapa: qué hace y sus criterios principales, no el plan completo), porque el plan no viaja con la rama. El merge a la rama protegida lo hace una persona. Cierra el trabajo con `close`.

## Revisores

- Siempre participa **un** `reviewer` general por tanda: verifica que cada etapa cumple lo pedido en el plan y sus criterios de "Lista para aprobar".
- Si alguna etapa modifica código, participa también el `test-reviewer`: cobertura (mínimo 80 % sobre lo cambiado), calidad de las pruebas y evidencia TDD (`T-12`). Es quien corre las pruebas; si participa, el `reviewer` no las corre. En tandas sin código no participa. Solo da veredicto por las etapas con código (`--scope`).
- Puedes sumar revisores o skills de revisión especializados (seguridad, base de datos, interfaz) cuando existan.
- Todo revisor responde con el contrato de veredicto de `AGENTS.md`: resultado y confianza por etapa, y observaciones con el prefijo `E<N>`. Detalle de los agentes: `agents/reviewer.md` y `agents/test-reviewer.md`.
