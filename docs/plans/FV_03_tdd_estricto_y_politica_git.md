# FV_03 — TDD estricto en todo desarrollo y prohibición de merge hacia ramas protegidas

**Rama sugerida:** `fv_03` (ya creada desde `main` en 0.2.0; equivale a `feature/FV_03-tdd-estricto-y-politica-git`)
**Fecha:** 2026-11-08
**Estado:** ✅ Completado (pendiente: push, PR y merge humano)

## ¿Qué queremos lograr?
Dos cambios de forma de trabajo. Primero, todo desarrollo con el harness sigue **TDD estricto** (rojo → verde → refactor): las pruebas se escriben antes que el código, fallan por la razón correcta y eso queda demostrado con commits separados que el `test-reviewer` comprueba por su cuenta. Segundo, los agentes ganan autonomía con git (ramas, commits, push de ramas de trabajo, PR/MR) pero **nunca** pueden hacer merge hacia una rama protegida. Eso lo hace cumplir un hook nuevo (`S-04`), no la buena voluntad del modelo.

## Lo que sabemos hoy

**Flujo de agentes y pruebas**
- `testing-standards` llega hasta `T-11`; la siguiente regla libre es `T-12` (`skills/testing-standards/SKILL.md:150`). Hoy exige pruebas "en la misma etapa", pero no su orden (`skills/testing-standards/SKILL.md:11`).
- El `implementer` tiene prohibido commitear salvo que el orquestador lo indique (`agents/implementer.md:47`) y escribe las pruebas junto con el código (`agents/implementer.md:31`).
- El `reviewer` y el `test-reviewer` obtienen los cambios con `git diff`/`git status` sobre el árbol de trabajo (`agents/reviewer.md:23`, `agents/test-reviewer.md:23`). Con commits por etapa, ese diff queda vacío: hay que pasar a `git diff <base>..HEAD`.
- Ambos revisores tienen prohibido commitear y cambiar de rama (`agents/reviewer.md:51`, `agents/test-reviewer.md:61`). El `test-reviewer` solo puede generar reportes de cobertura (`agents/test-reviewer.md:58`).
- El ciclo de etapas del orquestador está en `agents/orchestrator.md:65-95`. La tabla de delegación no menciona al `test-reviewer` (`agents/orchestrator.md:53-58`).
- La plantilla del plan del `planner` define "Pruebas" por tipo, sin casos concretos (`agents/planner.md:95-99`).

**Reglas de git vigentes**
- `agents/orchestrator.md:111` y `AGENTS.md:129` (convención 5) exigen confirmación para el push. Hay que cambiarlas: push y PR quedan permitidos, merge prohibido, y deploy y mensajes externos siguen requiriendo confirmación.
- `README.md:113` dice "Hacer merge a `main`" como paso de publicación: a partir de ahora lo hace una persona.

**Hooks**
- `hooks/hooks.json` registra dos `PreToolUse` con matcher `"*"` y `timeout: 10`, más un `SessionStart`. El hook nuevo se agrega al mismo bloque `"*"`, porque también debe ver herramientas MCP.
- Estilo de referencia: `hooks/scripts/block_remote_databases.py` (Python 3.9, solo librería estándar, constantes con nombre, exit 2 + stderr para bloquear, mensajes en español con el prefijo "Bloqueado por el harness:"). Sus mensajes en español son un precedente aceptado frente a `R-02`; el hook nuevo los imita.
- Ese script separa segmentos con una regex que **no respeta comillas** (`block_remote_databases.py:97`): `git commit -m "a; git merge x"` se cortaría por el `;`. En el hook nuevo usamos `shlex.shlex(..., posix=True, punctuation_chars=True)`, que respeta comillas y separa `;`, `&`, `|`, `(` y `)` como tokens.
- El payload de `PreToolUse` trae `cwd`, `tool_name` y `tool_input` (`command` en Bash). El proceso del hook hereda el entorno de Claude Code, así que puede leer una variable de configuración.
- No hay pruebas para los hooks de seguridad existentes; sí para `check_plugin_update.py`, con un fixture que aísla git de la configuración global (`tests/test_check_plugin_update_main.py:45-53`). Lo reutilizamos como patrón.

**Transición (importante)**
- Los prompts de agentes y skills que se están ejecutando en esta sesión son los del plugin **instalado (0.2.0)**, no los del repo. Lo que cambien las etapas 1 a 4 se aplica al actualizar el plugin, no a mitad de sesión. Ver la decisión pendiente 6.

### Decisión: convención de commits TDD
Un ámbito por etapa, `<TICKET>-E<N>`, para que los revisores encuentren los commits con `git log --grep`:

| Fase | Mensaje | Contenido |
|---|---|---|
| 🔴 Rojo | `test(FV_03-E5): 🔴 <descripción>` | Solo pruebas (y datos o fixtures de prueba) |
| 🟢 Verde | `feat(FV_03-E5): 🟢 <descripción>` (o `fix(...)` si corrige un bug) | El código mínimo que hace pasar las pruebas |
| 🔵 Refactor (opcional) | `refactor(FV_03-E5): 🔵 <descripción>` | Sin cambio de comportamiento; la suite sigue verde |
| Excepción (sin código) | `docs(FV_03-E1): <descripción>` o `chore(...)` | Documentación o configuración |
| Corrección tras rechazo | Igual, con la descripción empezando por `revisión <k>:` | Nuevos commits encima (ver T-12, Casos especiales), sin reescribir historia |

- Las descripciones van en español, como el historial actual del repo.
- Nunca `--amend`, `rebase` ni `push --force` sobre los commits de evidencia: borrarían la prueba de que hubo rojo.
- El orquestador commitea sus cambios al plan con `docs(FV_03): plan — etapa N <estado>`. Así, el SHA de `HEAD` tras aprobar una etapa es la **base** de la siguiente, y se anota en la bitácora.

### Decisión: cómo verifica el `test-reviewer` el commit rojo sin tocar el árbol del usuario
**Recomendación: `git archive <sha-rojo> | tar -x -C <scratchpad>/tdd-<sha-corto>`** y correr la suite ahí con el intérprete del proyecto por ruta absoluta (por ejemplo `/ruta/repo/.venv/bin/python -m pytest`). Después se borra la carpeta.

Por qué:
- **No escribe nada en el repositorio:** ni en el árbol de trabajo, ni en el índice, ni en `.git` (no crea refs, worktrees ni entradas de stash). Si el revisor se interrumpe, solo queda basura en su scratchpad.
- `git stash` se descarta: modifica el estado del usuario, puede chocar al hacer `pop`, ignora por defecto los archivos sin seguimiento y, si algo se corta a la mitad, deja cambios del usuario "escondidos".
- `git worktree add --detach` queda como **alternativa** cuando la suite necesite que la carpeta sea un repositorio git (por ejemplo, pruebas que leen metadatos del propio repo). Escribe metadatos en `.git/worktrees/` y obliga a limpiar con `git worktree remove --force` y `git worktree prune`. Las pruebas de este repo crean sus propios repos en `tmp_path`, así que no hace falta.

### Decisión: rama actual cuando no se puede determinar
**Recomendación: bloquear (fallar cerrado), salvo cuando la operación no puede tener efecto.**

| Situación | Acción | Por qué |
|---|---|---|
| La carpeta no es un repo git, no existe o `git` no está instalado | Permitir | El comando de git fallará igual; bloquear solo generaría falsos positivos |
| `HEAD` desacoplado (detached) | Tratar como rama no protegida | No hay rama que mover. Los push con refspec explícito igual se revisan |
| Ruta con variables (`git -C $DIR`, `cd $X && …`), `cd -`, `--git-dir`, `--work-tree`, `GIT_DIR=`, `GIT_WORK_TREE=` | Bloquear si la operación es sensible | No podemos saber sobre qué rama actúa; el mensaje pide usar una ruta literal |
| Timeout u otro error de git | Bloquear si la operación es sensible | Es una regla de seguridad: ante la duda, no se mergea. Es raro y el mensaje lo explica |
| Argumentos con variables (`git push origin $BRANCH`) | Bloquear si la operación es sensible | Mismo motivo |

"Sensible" significa: una operación que este hook revisaría (push, merge, pull, etc.). Un `git status` nunca se bloquea.

### Recomendación: otras operaciones que cambian una rama protegida sin merge
Recomiendo bloquear también, estando en una rama protegida, todo lo que **trae commits de otra rama** o **crea commits** en ella. Van en una etapa aparte (etapa 9) para poder quitarla si el usuario no la quiere.

| Operación | Recomendación | Motivo |
|---|---|---|
| `git rebase <otra-rama>` / `--onto <otra>` | Bloquear | Equivale a traer la otra rama a la protegida |
| `git rebase` sin argumentos, `git rebase origin/<misma>`, `git rebase -i HEAD~N` | Permitir | Solo reordena o sincroniza la propia rama; publicarla exigiría push forzado, que ya se bloquea |
| `git cherry-pick <commit>` | Bloquear (salvo `--abort`, `--quit`, `--skip`, `--continue`) | Trae commits de otra rama |
| `git reset --hard/--soft/--mixed/--keep/--merge <ref>` | Bloquear si `<ref>` no es `HEAD`, `HEAD~N`, `@`, `@{u}` o `<remoto>/<misma>` | `git reset --hard feature` deja la protegida igual a otra rama |
| `git commit`, `git revert`, `git am` | Bloquear (salvo `--abort`/`--quit`) | Los agentes deben trabajar en una rama de trabajo. Es lo que más falsos positivos puede dar: ver decisión pendiente 3 |
| Mover el puntero de una protegida **desde cualquier rama**: `git branch -f main x`, `git branch -m/-M x main`, `git checkout -B main x`, `git switch -C main x`, `git update-ref refs/heads/main x`, `git fetch origin feature:main` | Bloquear | Son atajos para "mergear" sin merge |

Queda **fuera** (límites conocidos, documentados en `AGENTS.md`): alias de git (`git config alias.m merge`), scripts o Makefiles del proyecto que hagan merge, `hub`, `git reset <ref>` sin modo explícito (ambiguo entre commit y ruta), mapeos de `push.default=upstream` donde `git push origin feature` termina en `main`, y el merge desde la interfaz web. Para eso, la defensa complementaria es la protección de ramas del servidor (GitHub/GitLab), que recomendamos en la documentación.

### Otras decisiones de diseño (tomadas en este plan)
- **Script nuevo:** `hooks/scripts/protect_git_branches.py`, autocontenido (no importa de los otros hooks, que no tienen pruebas).
- **Lista por defecto:** `DEFAULT_PROTECTED_BRANCHES = ("main", "master", "develop", "qa")` (decisión 1).
- **Variable de entorno:** `HARNESS_PROTECTED_BRANCHES`, nombres separados por comas, admite patrones `fnmatch` (`release/*`). **Reemplaza** la lista por defecto. Si viene vacía o solo con comas y espacios, se usa la lista por defecto: no hay forma de desactivar la protección por accidente (ver decisión pendiente 2).
- **Comparación sin distinguir mayúsculas** (`Main` = `main`): en macOS el sistema de archivos no distingue mayúsculas y `refs/heads/Main` choca con `main`. Se normaliza `refs/heads/`.
- **Merge de PR/MR por CLI, API o MCP:** se bloquea siempre, sin mirar la rama destino. Conocer el destino exigiría red; el usuario pidió bloquear estas herramientas.
- **MCP:** se bloquea toda herramienta `mcp__*` cuyo nombre contenga `merge` (sin distinguir mayúsculas). Un falso positivo (`mcp__pdf__merge_files`) cuesta poco; un merge que se escapa, mucho.
- **Endpoints `/merge`:** se bloquean con cualquier método HTTP. Un `GET` de "¿está mergeado?" es raro y simplifica la regla.
- **Rendimiento:** el hook corre en cada llamada a una herramienta. Solo ejecuta `git` si detecta una operación sensible; timeout de git de 3 s.
- **Payload inválido** (no es JSON): se permite, código 0, sin salida. Bloquear rompería toda la sesión por un problema que no viene del agente.
- **Excepción inesperada al analizar** un comando que menciona `git`, `gh`, `glab`, `az`, `curl`, `wget` o `merge`: se bloquea con un mensaje genérico. Si el comando no menciona nada de eso, se permite.

## Etapas

Las etapas 1 a 4 son solo documentación (excepción de TDD): dejan escritas las reglas antes de que se aplique la primera vez. Desde la etapa 5, todo sigue TDD estricto con commits rojo y verde.

### Etapa 1 — Regla `T-12`: TDD estricto
**Estado:** ✅ Aprobada

**Qué vamos a hacer:** agregamos la regla `T-12` a `testing-standards`. Es la fuente de verdad que citarán los demás agentes.

**Archivos que se tocan:**
- `skills/testing-standards/SKILL.md` —
  - Nueva sección `## T-12 · TDD estricto: prueba primero, que falle por la razón correcta`, con:
    - El ciclo 🔴 → 🟢 → 🔵 en tres líneas.
    - **Razón correcta del rojo:** cuenta como rojo un fallo de aserción, o un `ImportError`/`AttributeError`/`NameError` que nombre **exactamente** el módulo, función o símbolo que la etapa va a crear. No cuenta un error de sintaxis, de fixture, de dependencias o de entorno, ni que fallen pruebas que ya existían.
    - Todas las pruebas nuevas deben fallar en el rojo. Si alguna pasa (prueba de caracterización de algo que ya existe), se justifica en el reporte del `implementer`.
    - Sugerencia: para que cada prueba falle por separado cuando se agregan funciones a un módulo existente, preferir `import modulo` y `modulo.funcion(...)`.
    - **Evidencia:** la tabla de convención de commits de este plan (rojo solo con pruebas; verde con el código; refactor en el verde o en un tercer commit, con la suite verde). Se prohíbe `--amend`, `rebase` y `push --force` sobre esos commits.
    - Qué cuenta como "solo pruebas": archivos de prueba (`tests/`, `test/`, `__tests__/`, `test_*.py`, `*_test.*`, `*.test.*`, `*.spec.*`), fixtures y datos de prueba, y dependencias de desarrollo que solo usan las pruebas.
    - **Correcciones tras un rechazo:** si el bloqueante es un bug o una prueba faltante, primero va un commit rojo con la prueba. Si es de forma (nombres, docstrings, `R-XX`), basta un commit `refactor` con la suite verde.
    - **Refactor puro** (sin cambio de comportamiento): no lleva rojo; la suite pasa antes y después.
    - **Excepciones:** etapas solo de documentación o de configuración sin código (un commit `docs`/`chore`). Proyectos sin git: el `implementer` pega la salida de la ejecución roja en su reporte y el revisor baja la confianza.
    - Cómo lo verifica el `test-reviewer`: un resumen de una línea que apunte a su prompt.
  - Actualizar la introducción (`SKILL.md:10-12`): el `implementer` escribe las pruebas **antes** que el código.
  - Agregar a T-03 una nota: T-12 aplica a todas las filas.
  - Actualizar el `description` del frontmatter para mencionar TDD.

**Pruebas:**
- Tipos exigidos: ninguna automatizada (solo documentación; excepción de T-12). La suite existente debe seguir pasando.
- Crítica: no.

**Cómo lo comprobamos:**
- Leer la sección T-12 y aplicarla mentalmente a la etapa 5 de este plan.
- `.venv/bin/python -m pytest` sigue en verde.

**Lista para aprobar cuando:**
- `T-12` existe, con el identificador siguiente a `T-11` y sin renumerar reglas previas.
- Define el rojo válido y el inválido con ejemplos concretos (aserción, `ImportError` del símbolo nuevo, frente a `SyntaxError` o fixture rota).
- Contiene la convención de mensajes exacta de este plan (`test(...)`: 🔴, `feat`/`fix(...)`: 🟢, `refactor(...)`: 🔵, ámbito `<TICKET>-E<N>`).
- Incluye correcciones tras rechazo, refactor puro y las excepciones (documentación/configuración, proyectos sin git).
- Hay un único commit `docs(FV_03-E1): …` y solo cambia `skills/testing-standards/SKILL.md`.

### Etapa 2 — `planner` e `implementer` trabajan en TDD
**Estado:** ✅ Aprobada
**Depende de:** etapa 1 (citan `T-12`).

**Qué vamos a hacer:** el `planner` pasa a listar en cada etapa con código los **casos de prueba que se escriben primero**. El `implementer` trabaja en dos fases y puede commitear en la rama de trabajo.

**Archivos que se tocan:**
- `agents/planner.md` —
  - En "Cómo divides en etapas": cada etapa con código define primero sus casos de prueba (entrada → resultado esperado), que serán el commit rojo.
  - En la plantilla, dentro de "Pruebas": línea `TDD: sí / no (excepción: solo documentación o configuración)` y bloque `Casos de prueba (se escriben primero):`.
  - Rama sugerida: nunca una rama protegida.
- `agents/implementer.md` —
  - "Cómo trabajas" pasa a dos fases:
    1. **🔴 Rojo:** escribe solo las pruebas de la etapa; las ejecuta; confirma que fallan por la razón correcta (T-12); commit `test(<TICKET>-E<N>): 🔴 …`.
    2. **🟢 Verde:** escribe el código mínimo; suite completa en verde con cobertura; commit `feat|fix(<TICKET>-E<N>): 🟢 …`. Refactor opcional en un tercer commit `refactor(...)`: 🔵.
  - Etapas sin código: un solo commit `docs`/`chore`.
  - Antes del primer commit: comprobar que la rama actual es la del plan y no una protegida; si no lo es, detenerse e informar.
  - Al terminar, el árbol de trabajo queda limpio (todo commiteado), salvo `docs/plans/`, que es del orquestador.
  - "Si la etapa vuelve de revisión": las correcciones de comportamiento siguen rojo → verde; las de forma, un `refactor`. Nunca `--amend` ni `rebase`.
  - Reemplazar la línea 47: puede hacer `git add` y `git commit` en la rama de trabajo. No hace `push`, `merge`, `rebase`, `reset` ni cambia de rama: el push y el PR los decide el orquestador.
  - Respuesta: agregar la sección `## Evidencia TDD` con los SHA de los commits rojo, verde y refactor, y un resumen del fallo rojo (prueba → motivo del fallo).
  - Actualizar el `description` del frontmatter.

**Pruebas:**
- Tipos exigidos: ninguna automatizada (solo documentación).
- Crítica: no.

**Cómo lo comprobamos:**
- Leer ambos prompts y simular la etapa 5 de este plan siguiéndolos al pie de la letra.

**Lista para aprobar cuando:**
- La plantilla del `planner` tiene los campos `TDD:` y `Casos de prueba (se escriben primero):`.
- El `implementer` describe las dos fases en orden, con los mensajes de commit exactos de T-12, y exige verificar la razón del rojo antes del commit rojo.
- `agents/implementer.md` ya no prohíbe el commit; sigue prohibiendo `push`, `merge`, `rebase`, `reset`, cambiar de rama y reescribir historia.
- La respuesta del `implementer` incluye `## Evidencia TDD` con los SHA.
- Hay un único commit `docs(FV_03-E2): …` y solo cambian esos dos archivos.

### Etapa 3 — Los revisores verifican la evidencia TDD
**Estado:** ✅ Aprobada
**Depende de:** etapas 1 y 2.

**Qué vamos a hacer:** el `test-reviewer` verifica por su cuenta que el rojo fue rojo y el verde es verde, sin tocar el árbol del usuario. El `reviewer` pasa a revisar por rango de commits y hace un control liviano de la secuencia.

**Archivos que se tocan:**
- `agents/test-reviewer.md` —
  - "Antes de empezar": recibe del orquestador el **SHA base** de la etapa; obtiene los cambios con `git diff <base>..HEAD` y la lista de commits con `git log --reverse --format='%H %s' <base>..HEAD`.
  - Nueva sección `## 0. Evidencia TDD (T-12)`, primera en revisarse:
    1. Existe un commit `test(<TICKET>-E<N>): 🔴` seguido de uno `feat|fix(...)`: 🟢 (y `refactor` opcional), en ese orden, todos en `<base>..HEAD`.
    2. `git diff --name-only <rojo>^ <rojo>` solo contiene archivos de prueba según T-12.
    3. Extrae el rojo con `git archive <rojo> | tar -x -C <scratchpad>/tdd-<sha>`, ejecuta las pruebas nuevas con el intérprete del proyecto por ruta absoluta y confirma que **cada una falla** por la razón correcta (lee el motivo en la salida `-rA` o en un reporte `--junitxml` dentro del scratchpad). Las pruebas que ya existían deben pasar.
    4. Confirma que en el verde y en `HEAD` toda la suite pasa.
    5. Borra la carpeta del scratchpad.
    - Alternativa si la suite necesita un repo git: `git worktree add --detach <scratchpad>/… <rojo>` y luego `git worktree remove --force` + `git worktree prune`.
    - Prohibido `git stash`, `checkout`, `switch` o `reset` en el repo del usuario.
  - Bloqueantes nuevos (`T-12`): falta el rojo; el rojo trae código de producción; una prueba nueva pasa en el rojo sin justificación; falla por una razón inválida; historia reescrita (la base no es ancestro de `HEAD`).
  - Reglas de herramientas: puede escribir **solo** en su scratchpad y usar `git archive`/`git worktree` como se describe. Sigue sin commitear ni cambiar de rama.
  - Calibración: si no pudo ejecutar el rojo, confianza < 0.7.
  - Formato de respuesta: nueva sección `## Evidencia TDD (T-12)` con los SHA y el resultado (N pruebas nuevas, N fallaron en rojo con motivo válido, N pasan en verde).
  - Etapas sin código: no participa (como hoy).
- `agents/reviewer.md` —
  - "Antes de empezar": recibe el SHA base y revisa `git diff <base>..HEAD` más `git status` (árbol limpio salvo `docs/plans/`).
  - En "Cumple lo pedido": los mensajes siguen la convención de T-12, ningún commit cae en una rama protegida y la base es ancestro de `HEAD`. La verificación profunda del rojo es del `test-reviewer`.
- `AGENTS.md` — en "Contrato de veredicto": una línea que dice que el orquestador entrega a los revisores el SHA base de la etapa.

**Pruebas:**
- Tipos exigidos: ninguna automatizada (solo documentación).
- Crítica: no.

**Cómo lo comprobamos:**
- Ensayo en seco: en una copia desechable de un repo con un par de commits rojo/verde, seguir el procedimiento del `test-reviewer` paso a paso y comprobar que `git status` del repo original no cambia.

**Lista para aprobar cuando:**
- El `test-reviewer` describe el procedimiento con `git archive` hacia el scratchpad como opción principal y `git worktree --detach` como alternativa, y prohíbe explícitamente `stash`, `checkout`, `switch` y `reset`.
- El procedimiento comprueba los cuatro puntos: orden de commits, rojo solo con pruebas, pruebas nuevas fallan en el rojo por razón válida, suite verde en el verde y en `HEAD`.
- Ambos revisores usan `git diff <base>..HEAD` en vez de `git diff` del árbol de trabajo.
- Los bloqueantes nuevos citan `T-12`.
- Hay un único commit `docs(FV_03-E3): …`.

### Etapa 4 — El orquestador conduce el ciclo TDD; `AGENTS.md` y README
**Estado:** ✅ Aprobada
**Depende de:** etapas 1 a 3.

**Qué vamos a hacer:** actualizamos el ciclo de etapas del orquestador y la documentación general. Aquí **no** se toca todavía la política de push (eso va en la etapa 13, cuando el hook ya exista).

**Archivos que se tocan:**
- `agents/orchestrator.md` —
  - En "Ejecutar por etapas" (`:65-95`): antes de la etapa 1, asegurar la rama de trabajo del plan (crearla si no existe; nunca trabajar en una protegida).
  - El ciclo de cada etapa: anotar el SHA base → `implementer` (rojo, commit; verde, commit) → revisores en paralelo con el SHA base → combinar veredictos → si aprueba, commit `docs(<TICKET>): plan — etapa N aprobada` y anotar el SHA en la bitácora.
  - Las correcciones tras rechazo también siguen T-12.
  - En "Revisión": el `test-reviewer` verifica la evidencia TDD; en etapas sin código no participa.
  - Agregar el `test-reviewer` a la tabla de delegación (`:53-58`).
- `AGENTS.md` — catálogo: descripción del `implementer` (TDD, commits en la rama de trabajo) y del `test-reviewer` (verifica evidencia TDD); tabla de skills: `T-01` a `T-12`; nueva sección corta `## Desarrollo guiado por pruebas (TDD)` con el ciclo y la convención de commits, apuntando a T-12.
- `README.md` — en "Componentes" o una sección nueva "Cómo trabaja el harness": dos o tres líneas sobre TDD y la evidencia en commits. En el Roadmap: `[ ] (futuro) hook que exija tocar una prueba antes de editar código — descartado por ahora por frágil` (ver Fuera de alcance).

**Pruebas:**
- Tipos exigidos: ninguna automatizada (solo documentación).
- Crítica: no.

**Cómo lo comprobamos:**
- Leer el ciclo del orquestador y comprobar que nombra, en orden: rama de trabajo, SHA base, rojo, verde, revisores con SHA base, commit del plan.

**Lista para aprobar cuando:**
- `agents/orchestrator.md` describe el ciclo con commits rojo/verde y el paso del SHA base a los revisores.
- La tabla de delegación del orquestador incluye al `test-reviewer`.
- `AGENTS.md` lista `T-01` a `T-12` y tiene la sección de TDD.
- El README menciona TDD y el hook descartado aparece solo como trabajo futuro.
- `agents/orchestrator.md:111` y `AGENTS.md:129` **no** cambiaron todavía.
- Hay un único commit `docs(FV_03-E4): …`.

### Etapa 5 — Hook `S-04`: lectura de comandos de shell (rediseño en dos niveles)
**Estado:** ✅ Aprobada (por decisión del usuario, decisión 11; sin nueva vuelta de revisión)
**Depende de:** etapa 4.

**Por qué se rediseña:** el primer diseño intentó entender bash completo. En dos revisiones aparecieron 9 vías de evasión distintas (comentarios con apóstrofo, `$( )` con paréntesis entre comillas, `env -S` pegado, `eval "$X"`…). Cada corrección abría otra puerta. Decisión del usuario (opción 1): **precisión solo para lo simple; desconfianza para todo lo demás**. Un fallo del parser debe producir un falso positivo (bloqueo de más), nunca una evasión.

**Contrato que no cambia** (lo usan las etapas 6 a 11): `find_git_invocations(command, cwd)` devuelve una lista de `GitInvocation(subcommand, args, directory, unresolved)`. Un subcomando desconocido o con `$`/backtick se trata como sensible en las etapas siguientes.

**Diseño:**
1. **Barrido amplio (siempre se ejecuta, sobre el texto crudo):** encuentra toda aparición de una palabra `git`, una ruta que termina en `/git`, o `git-<sub>` (por ejemplo `git-merge`), en cualquier lugar del texto, incluidas comillas, comentarios y sustituciones. Para cada una toma, si puede, la siguiente palabra que no sea opción global como subcomando (si no puede, `subcommand=None`). Todas salen con `directory=None`, `unresolved=True`. No depende de entender comillas ni de la sintaxis del shell.
2. **Pase preciso (solo si el comando es "simple"):** un comando es simple si cumple **todo** lo siguiente; si falla cualquier condición, se usa solo el barrido amplio:
   - Se tokeniza sin error con `shlex` (`posix=True`, `punctuation_chars`, `commenters=""`) y sin comillas desbalanceadas.
   - Fuera de comillas no aparece ninguno de: `(`, `)`, `{`, `}`, `` ` ``, `$`, `<`, `>`, `#` al inicio de palabra, salto de línea, ni `&` suelto (solo se admiten los separadores `&&`, `||`, `;` y `|`).
   - Dentro de comillas dobles no aparece `$` ni `` ` ``.
   - Cada segmento es de una de estas formas:
     - `cd <ruta-literal>`;
     - `git <opciones-globales-conocidas> <subcomando> <args>`, donde las opciones globales conocidas son `-C <literal>` y `-c <clave>=<valor>` con clave que **no** empiece por `alias.`, `include.` ni `includeif.`; cualquier otra opción global (`--git-dir`, `--work-tree`, `--exec-path`…) hace que el comando no sea simple;
     - un **comando inerte** cuyos argumentos son datos y nunca se ejecutan: `echo`, `printf`, `grep`, `egrep`, `fgrep`, `rg`, `cat`, `head`, `tail`, `wc`, `ls`, `pwd`, `true`, `false` (lista cerrada, como constante);
     - cualquier otro comando **que no contenga ninguna palabra git** en ninguno de sus tokens.
   - No hay asignaciones de variables al inicio de un segmento (`A=1 git …`).
3. **Resultado en un comando simple:** las invocaciones `git` en posición de comando se devuelven con su carpeta resuelta (`cwd`, `-C` acumulativo y relativo, y `cd` **solo** si todos los separadores desde el `cd` hasta el `git` son `&&`; con `;`, `||` o `|` de por medio, la carpeta queda `unresolved` — decisión 7). Las palabras git dentro de argumentos de `git` (por ejemplo `git commit -m "fix git merge"`) o de comandos inertes (`grep "git push" .`) son datos y no generan invocación.
4. **Coherencia:** si el comando es simple, el resultado es el del pase preciso. Si no lo es, el resultado es el del barrido amplio. Nunca se mezclan.

**Archivos que se tocan:**
- `hooks/scripts/protect_git_branches.py` — se reemplaza el parser anterior por este diseño. Objetivo de tamaño orientativo: bastante menor que las ~540 sentencias del diseño anterior.
- `tests/test_protect_git_branches_parser.py` — se reaprovechan los casos útiles del diseño anterior, reescribiendo la expectativa cuando el comando pasa a ser "no simple" (ahora esperan barrido amplio: `unresolved=True`).

**Pruebas:**
- TDD: sí. Las pruebas que cambian de expectativa o son nuevas van en el commit 🔴 y deben fallar por aserción contra el parser actual.
- Tipos exigidos: unitarias + prueba diferencial contra bash (ver abajo).
- Crítica: sí. Mutación ≥ 70 % (decisión 5).
- Casos de prueba (se escriben primero), además de los reaprovechados:
  - **Simples, resueltos:** `git merge feature` (`cwd`); `git -C /repo merge x`; `git -C a -C b merge x` (`/w/a/b`); `cd /repo && git merge x` (`/repo`); `git -c user.name=x merge y`; `git push origin main | cat`.
  - **Simples, `unresolved` por decisión 7:** `cd sub; git merge x`; `cd a || git merge x`.
  - **Datos, sin invocación:** `git commit -m "texto; git merge x"` (solo `commit`); `echo "git merge x"`; `grep -r "git push origin main" .`; `git log --grep="git merge"`.
  - **No simples → barrido amplio** (cada uno debe devolver al menos una invocación con `unresolved=True` y el subcomando correcto cuando se pueda leer): las 9 vías de evasión de las revisiones anteriores (`git status # don't push yet` + salto de línea + `git push origin main`; `echo "$(echo '(' ; git merge x)"`; `git commit -m "$(printf 'a (b')" && git push origin main`; `env -S'git merge x'`; `X='cd /a'; eval "$X"; git push origin main`; `(cd /tmp); git merge x`; `cd /x | git merge y`; `{ git merge x; }`; `timeout 60 git push origin main`), más `sudo git merge x`, `bash -c "git merge x"`, `A=1 git merge x`, `git --git-dir=/x merge y`, `git -c alias.m=merge m x`, `$'git' push origin main` (barrido amplio por el `$`), `git-merge x`, `/usr/bin/git merge x`, `git push origin main 2>&1` (no simple por `>`).
  - **Sin git:** comando vacío, `ls -la`, comillas desbalanceadas sin git → `[]` sin excepción. Comillas desbalanceadas **con** git → barrido amplio.
- **Prueba diferencial contra bash** (herramienta de desarrollo versionada en `tests/`, ejecutable bajo demanda; puede quedar marcada para no correr en la suite normal si tarda): genera comandos aleatorios con construcciones de shell, los ejecuta en bash con una función `git` falsa que imprime `$PWD`, y verifica que **toda invocación real** aparezca en el resultado con la carpeta real o `unresolved=True`. Con semilla fija y documentada.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Lista para aprobar cuando:**
- Existen los commits 🔴 / 🟢 de la etapa según T-12 (el rojo del rediseño falla por aserción contra el parser anterior).
- Las 9 vías de evasión de las revisiones anteriores devuelven una invocación `unresolved=True` (prueba que lo demuestra).
- Los comandos simples de los casos se resuelven con la carpeta correcta y los "datos" no generan invocación.
- La prueba diferencial contra bash corre sin discrepancias con la semilla documentada.
- El script solo importa librería estándar y cumple `R-01` a `R-08`. `hooks/hooks.json` no cambió.
- Cobertura sobre el diff ≥ 80 % y mutación ≥ 70 %.

### Etapa 6 — Hook `S-04`: rama actual y lista configurable
**Estado:** ✅ Aprobada
**Depende de:** etapa 5 (mismo módulo).

**Qué vamos a hacer:** agregamos la lista de ramas protegidas (constante + variable de entorno) y la consulta a git de la rama actual, los remotos y el upstream, con un ejecutor inyectable para simular fallas.

**Archivos que se tocan:**
- `hooks/scripts/protect_git_branches.py` — `DEFAULT_PROTECTED_BRANCHES`, `PROTECTED_BRANCHES_ENV = "HARNESS_PROTECTED_BRANCHES"`, `GIT_TIMEOUT_SECONDS = 3`; funciones `load_protected_branches(environ)`, `is_protected(branch, patterns)`, `resolve_current_branch(directory, runner)` (devuelve un estado: rama con nombre, `DETACHED`, `NOT_A_REPOSITORY`, `GIT_UNAVAILABLE` o `UNKNOWN`), `list_remotes(directory, runner)` y `resolve_upstream(directory, runner)`.
- `tests/test_protect_git_branches_branch.py` (nuevo) — con el fixture de aislamiento de git de FV_02.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias + integración con `git` real en repos creados en `tmp_path` (sin red).
- Crítica: sí.
- Casos de prueba (se escriben primero):
  - Sin la variable → exactamente `main`, `master`, `develop`, `qa`.
  - `HARNESS_PROTECTED_BRANCHES=" main, release/* ,"` → `["main", "release/*"]`.
  - Variable vacía o `" , ,"` → lista por defecto.
  - `is_protected`: `main` sí; `Main` sí; `refs/heads/main` sí; `maintenance` no; con `release/*`: `release/1.0` sí, `releases` no.
  - Repo real en `main` → `"main"`; en `feature/x` → `"feature/x"`; recién creado sin commits en `main` → `"main"`; `HEAD` desacoplado → `DETACHED`.
  - Carpeta que no es repo o no existe → `NOT_A_REPOSITORY`.
  - Ejecutor que lanza `FileNotFoundError` → `GIT_UNAVAILABLE`; que lanza `subprocess.TimeoutExpired` → `UNKNOWN`.
  - El ejecutor recibe `timeout=3` y `GIT_TERMINAL_PROMPT=0`.
  - `list_remotes` con `origin` y `upstream` → ambos; `resolve_upstream` en `main` con `origin/main` configurado → `"origin/main"`; sin upstream → `None`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover` de la etapa 5.

**Lista para aprobar cuando:**
- Par de commits rojo/verde de `FV_03-E6` verificado por el `test-reviewer`.
- Una variable vacía nunca desactiva la protección (prueba que lo demuestra).
- Ninguna falla de git escapa como excepción; cada caso devuelve el estado de la tabla de decisión.
- Las pruebas pasan sin red y sin leer la configuración global de git.
- `hooks/hooks.json` no cambió.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

### Etapa 7 — Hook `S-04`: reglas de push
**Estado:** ✅ Aprobada
**Depende de:** etapas 5 y 6.

**Qué vamos a hacer:** escribimos la decisión pura para `git push`: dada la invocación, la rama actual y la lista de protegidas, devuelve el motivo de bloqueo o `None`.

**Archivos que se tocan:**
- `hooks/scripts/protect_git_branches.py` — `check_push(invocation, context)`, donde `context` reúne la rama actual, las protegidas, los remotos y el upstream; mensajes como constantes (`R-06`).
- `tests/test_protect_git_branches_push.py` (nuevo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: sí.
- Casos de prueba (se escriben primero), con la rama actual `feature` salvo que se indique otra:
  - **Bloquea:** `git push origin main`; `git push origin HEAD:main`; `git push origin feature:main`; `git push origin +feature:main`; `git push origin feature:refs/heads/main`; `git push origin :main`; `git push origin --delete main`; `git push -f origin main`; `git push --force-with-lease origin main`; `git push origin feature main` (dos refspecs, una protegida); `git push --all origin`; `git push --mirror`; `git push origin $BRANCH`; `git push -o merge_request.merge_when_pipeline_succeeds origin feature`; `git push -o merge_request.auto_merge origin feature`.
  - **Bloquea con la rama actual `main`:** `git push`; `git push origin`; `git push origin HEAD`; `git push -u origin HEAD`.
  - **Bloquea con la rama actual `UNKNOWN`:** `git push`.
  - **Bloquea con `HARNESS_PROTECTED_BRANCHES=release/*`:** `git push origin release/1.0`.
  - **Permite:** `git push origin feature`; `git push -u origin feature/x`; `git push` (actual `feature`); `git push origin HEAD` (actual `feature`); `git push origin main:feature`; `git push --tags`; `git push origin v1.0`; `git push origin maintenance`; `git push` con `HEAD` desacoplado; `git push -o merge_request.create origin feature`; `git push origin --delete feature`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover`.

**Lista para aprobar cuando:**
- Par de commits rojo/verde de `FV_03-E7` verificado por el `test-reviewer`.
- Todos los casos "Bloquea" devuelven un motivo y todos los "Permite" devuelven `None`.
- Crear un MR con `-o merge_request.create` sigue permitido; el auto-merge por push option se bloquea.
- El mensaje de bloqueo explica que el push a ramas de trabajo y el PR están permitidos y que el merge lo hace una persona.
- Mutación según la decisión pendiente 5.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

### Etapa 8 — Hook `S-04`: `merge` y `pull` estando en una rama protegida
**Estado:** ✅ Aprobada
**Depende de:** etapas 5 y 6.

**Qué vamos a hacer:** escribimos `check_merge` y `check_pull`. Se permite traer cambios en la dirección inversa (protegida → rama de trabajo) y actualizar una protegida desde su propio remoto.

**Archivos que se tocan:**
- `hooks/scripts/protect_git_branches.py` — `check_merge(invocation, context)` y `check_pull(invocation, context)`.
- `tests/test_protect_git_branches_merge_pull.py` (nuevo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: sí.
- Casos de prueba (se escriben primero):
  - **Bloquea con la rama actual `main`:** `git merge feature`; `git merge origin/feature`; `git merge --no-ff feature`; `git merge --squash feature`; `git merge f1 f2`; `git merge FETCH_HEAD`; `git merge $X`; `git pull origin develop`; `git pull --rebase origin feature`; `git pull` cuando el upstream de `main` es `origin/develop`.
  - **Bloquea con la rama actual `qa` y `develop`:** `git merge feature`.
  - **Bloquea con la rama actual `UNKNOWN`:** `git merge feature`.
  - **Permite con la rama actual `main`:** `git pull`; `git pull --ff-only`; `git pull origin main`; `git pull upstream main`; `git merge origin/main`; `git merge @{u}`; `git merge --abort`; `git merge --quit`.
  - **Permite con la rama actual `feature`:** `git merge main`; `git merge origin/main`; `git pull origin main`; `git pull`.
  - **Permite:** `git merge x` con `HEAD` desacoplado, `NOT_A_REPOSITORY` o `GIT_UNAVAILABLE`; `git merge-base main feature`; `git mergetool`; `git log --merges`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover`.

**Lista para aprobar cuando:**
- Par de commits rojo/verde de `FV_03-E8` verificado por el `test-reviewer`.
- Actualizar una rama de trabajo con `main` y actualizar `main` desde su remoto quedan permitidos (pruebas que lo demuestran).
- Cualquier merge o pull de **otra** rama hacia una protegida se bloquea, incluido el caso del upstream mal configurado.
- `merge-base` y `mergetool` no se confunden con `merge`.
- Mutación según la decisión pendiente 5.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

### Etapa 9 — Hook `S-04`: otras formas de cambiar una protegida sin merge
**Estado:** ✅ Aprobada (revisión manual resuelta por el usuario, decisión 12)
**Depende de:** etapas 5 y 6. Sujeta a la decisión pendiente 3: si el usuario no la quiere, se elimina sin afectar a las demás.

**Qué vamos a hacer:** implementamos la recomendación de la sección "Otras operaciones": `rebase`, `cherry-pick`, `reset` con modo, `commit`/`revert`/`am` en una protegida, y los atajos que mueven el puntero de una protegida desde cualquier rama.

**Archivos que se tocan:**
- `hooks/scripts/protect_git_branches.py` — `check_history_change(invocation, context)` y `check_pointer_move(invocation, context)`.
- `tests/test_protect_git_branches_history.py` (nuevo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: sí.
- Casos de prueba (se escriben primero):
  - **Bloquea con la rama actual `main`:** `git rebase feature`; `git rebase --onto feature x`; `git cherry-pick abc123`; `git reset --hard feature`; `git reset --soft origin/feature`; `git commit -m "x"`; `git commit --amend`; `git revert abc123`; `git am parche.mbox`.
  - **Bloquea desde cualquier rama:** `git branch -f main feature`; `git branch -M feature main`; `git checkout -B main feature`; `git switch -C main feature`; `git update-ref refs/heads/main abc123`; `git fetch origin feature:main`.
  - **Permite con la rama actual `main`:** `git rebase`; `git rebase origin/main`; `git rebase -i HEAD~2`; `git rebase --abort`; `git cherry-pick --abort`; `git reset --hard HEAD`; `git reset --hard origin/main`; `git reset HEAD archivo.txt`; `git checkout -b feature/nueva`; `git switch -c feature/nueva`; `git fetch`; `git fetch origin main:main`; `git stash`; `git status`.
  - **Permite con la rama actual `feature`:** `git commit -m "x"`; `git rebase main`; `git cherry-pick abc123`; `git reset --hard origin/feature`; `git branch -f feature/otra main`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover`.

**Lista para aprobar cuando:**
- Par de commits rojo/verde de `FV_03-E9` verificado por el `test-reviewer`.
- Todos los casos de la lista se comportan como se indica.
- El mensaje de `commit` en una protegida sugiere crear una rama de trabajo (`git switch -c <rama>`).
- Mutación según la decisión pendiente 5.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

### Etapa 10 — Hook `S-04`: merge de PR/MR por CLI, API y MCP
**Estado:** ✅ Aprobada
**Depende de:** etapa 5 (usa el parser; no necesita la rama actual).

**Qué vamos a hacer:** escribimos las reglas que bloquean el merge y el auto-merge de PR/MR desde la terminal o desde herramientas MCP, sin mirar la rama destino.

**Archivos que se tocan:**
- `hooks/scripts/protect_git_branches.py` — `check_pull_request_merge(command)` (programa en posición de comando: `gh`, `glab`, `az`, `curl`, `wget`, `http`, `xh`) y `is_merge_tool(tool_name)`; patrones de endpoints como constantes.
- `tests/test_protect_git_branches_pull_requests.py` (nuevo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: sí.
- Casos de prueba (se escriben primero):
  - **Bloquea:** `gh pr merge 12`; `gh pr merge --squash --delete-branch`; `gh pr merge --auto 12`; `gh -R o/r pr merge 1`; `GH_TOKEN=x gh pr merge 1`; `glab mr merge 5`; `glab mr merge --when-pipeline-succeeds 5`; `az repos pr update --id 1 --status completed`; `az repos pr update --id 1 --auto-complete true`; `az repos pr create --auto-complete true …`; `gh api -X PUT repos/o/r/pulls/1/merge`; `gh api repos/o/r/pulls/1/merge` (cualquier método); `gh api repos/o/r/merges -f base=main -f head=x`; `gh api graphql -f query='mutation { mergePullRequest(…) }'`; `… enablePullRequestAutoMerge …`; `glab api -X PUT projects/1/merge_requests/2/merge`; `curl -X PUT https://api.github.com/repos/o/r/pulls/1/merge`; `curl … /api/v4/projects/1/merge_requests/2/merge`; `curl … /2.0/repositories/o/r/pullrequests/3/merge` (Bitbucket); `wget --method=PUT …/pulls/1/merge`.
  - **Bloquea (MCP):** `mcp__github__merge_pull_request`; `mcp__gitlab__merge_merge_request`; `mcp__github__enable_pr_auto_merge`; `mcp__pdf__merge_files` (falso positivo aceptado y documentado).
  - **Permite:** `gh pr create --base main`; `gh pr view 12`; `gh pr list`; `gh pr checks`; `gh pr merge --disable-auto 12`; `glab mr create`; `glab mr view 5`; `az repos pr create` sin auto-complete; `az repos pr update --id 1 --status abandoned`; `gh api repos/o/r/pulls/1`; `grep -r "gh pr merge" docs/`; `echo "gh pr merge"`; `git commit -m "doc: gh pr merge"`; `mcp__github__create_pull_request`; `mcp__github__get_pull_request`; herramientas no MCP como `Read`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover`.

**Lista para aprobar cuando:**
- Par de commits rojo/verde de `FV_03-E10` verificado por el `test-reviewer`.
- Todos los casos de la lista se comportan como se indica; crear y ver PR/MR sigue permitido.
- Las menciones dentro de argumentos (`grep`, `echo`, mensajes de commit) no bloquean.
- Mutación según la decisión pendiente 5.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

### Etapa 11 — Hook `S-04`: `main()` y registro en `hooks.json`
**Estado:** ✅ Aprobada (2.ª vuelta)
**Depende de:** etapas 5 a 10 (sin la 9 si se descarta).

**Qué vamos a hacer:** unimos todo en `main()`: leemos el payload, salimos rápido si no hay nada sensible, consultamos git solo si hace falta, aplicamos las reglas y bloqueamos con código 2 y un mensaje claro. Registramos el hook. Desde aquí, el bloqueo es real.

**Archivos que se tocan:**
- `hooks/scripts/protect_git_branches.py` — `main(stdin, environ, runner)` con dependencias inyectables, `cwd` del payload (si falta, el directorio del proceso), manejo de payload inválido y de excepciones según las decisiones de diseño, y bloque `__main__`.
- `hooks/hooks.json` — tercer hook en el bloque `PreToolUse` con matcher `"*"`: `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/protect_git_branches.py"`, `timeout: 10`. Se actualiza `description`.
- `tests/test_protect_git_branches_main.py` (nuevo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias de `main()` + **end-to-end** ejecutando el script con `subprocess`, payload JSON por stdin y repos reales en `tmp_path` (con un remoto *bare* local para los push), + validación de `hooks.json`.
- Crítica: sí (mutación sobre el módulo completo, según la decisión pendiente 5).
- Casos de prueba (se escriben primero):
  - Bash `git merge feature` con `cwd` en un repo en `main` → código 2; stderr empieza con "Bloqueado por el harness" y menciona `S-04`.
  - Lo mismo en un repo en `feature` → código 0, sin salida.
  - `git push origin feature` → 0; `git push origin HEAD:main` → 2.
  - `cd <repo-en-main> && git merge feature` con `cwd` en otra carpeta → 2.
  - `git -C <repo-en-main> merge x` con `cwd` en un repo en `feature` → 2; y al revés → 0.
  - `gh pr merge 1` con `cwd` fuera de un repo → 2.
  - Herramienta `mcp__github__merge_pull_request` → 2.
  - Herramienta `Read`, y Bash `ls` → 0, y el ejecutor espía no registra ninguna llamada a git.
  - Payload sin `cwd` → usa el directorio del proceso.
  - stdin vacío o no JSON → 0, sin salida.
  - Excepción inesperada (ejecutor que lanza `RuntimeError`) con un comando que menciona `git` → 2 con mensaje genérico; con un comando que no menciona nada sensible → 0.
  - `HARNESS_PROTECTED_BRANCHES=release/*`: merge en `main` → 0; merge en `release/1` → 2.
  - `hooks.json`: JSON válido; `SessionStart` y los dos `PreToolUse` previos idénticos; el nuevo con `timeout` ≤ 10 en el bloque `"*"`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover`.
- Prueba rápida a mano: `echo '{"tool_name":"Bash","tool_input":{"command":"git merge x"},"cwd":"<repo en main>"}' | python3 hooks/scripts/protect_git_branches.py; echo $?` → `2`.

**Lista para aprobar cuando:**
- Par de commits rojo/verde de `FV_03-E11` verificado por el `test-reviewer`.
- Los casos end-to-end bloquean y permiten como se indica, con repos git reales y sin red.
- Las llamadas que no son sensibles no ejecutan git (comprobado con un espía).
- `hooks.json` conserva sin cambios lo que ya había y agrega el hook nuevo.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

Nota: la línea `sys.exit(main())` del bloque `__main__` se ejecuta en las pruebas end-to-end, pero coverage no la mide (igual que en FV_02).

### Etapa 11.1 — Hook `S-04`: mensajes en español (decisión 13)
**Estado:** ✅ Aprobada
**Depende de:** etapa 11.

**Qué vamos a hacer:** traducimos al español neutro todas las constantes de mensajes de `S-04` (`*_MESSAGE`, `*_GUIDANCE` y el consejo de reescritura de la decisión 12), sin cambiar ninguna regla. Los identificadores, docstrings y comentarios siguen en inglés (`R-01`, `R-04`).

**Archivos que se tocan:**
- `hooks/scripts/protect_git_branches.py` — solo constantes de mensajes.
- `tests/test_protect_git_branches_*.py` — las aserciones sobre el texto de los mensajes.

**Pruebas:**
- TDD: sí (cambio de comportamiento visible). 🔴: las aserciones de texto pasan a español y fallan por aserción; 🟢: se traducen las constantes.
- Tipos exigidos: unitarias + un e2e que compruebe el mensaje en stderr.
- Crítica: no (no cambia ninguna decisión de bloqueo); mutación no exigida.
- Una prueba recorre todas las constantes de mensajes del módulo y verifica que no queden frases en inglés comunes (por ejemplo `" the "`, `" is "`, `"would"`, `"branch "`) fuera de nombres de comandos.

**Lista para aprobar cuando:**
- Par rojo/verde de `FV_03-E11.1` verificado por el `test-reviewer`.
- Todos los mensajes de bloqueo de `S-04` están en español neutro, con el mismo formato que `S-01` y `S-03` ("Bloqueado por el harness: …") y mencionan `S-04`, y conservan la guía (qué está permitido, quién mergea, cómo reescribir el comando).
- Ninguna decisión de bloqueo cambió: la suite completa sigue en verde salvo las aserciones de texto.

### Etapa 12 — Verificación manual con Claude Code real
**Estado:** ✅ Aprobada (verificación manual del usuario)
**Depende de:** etapa 11.

**Qué vamos a hacer:** comprobamos con `claude --plugin-dir` que el hook bloquea de verdad dentro de una sesión, en un repo desechable. La hace el usuario; el orquestador anota los resultados en la bitácora. El revisor pide `REVISIÓN MANUAL` si no hay evidencia.

**Archivos que se tocan:**
- Ninguno del código. El orquestador anota en la bitácora del plan.

**Pruebas:**
- TDD: no (no hay código).
- Tipos exigidos: verificación manual end-to-end.
- Crítica: no.

**Cómo lo comprobamos** (usar el scratchpad de la sesión como `<scratch>`):
1. Preparar el repo desechable:
   ```bash
   mkdir -p <scratch>/fv03-manual && cd <scratch>/fv03-manual
   git init --bare -b main remote.git
   git clone remote.git work && cd work
   git commit --allow-empty -m "inicio" && git push -u origin main
   git switch -c feature/x && git commit --allow-empty -m "cambio" && git push -u origin feature/x
   git switch main
   ```
2. Abrir `claude --plugin-dir /Users/kuroro/dev/harness` dentro de `<scratch>/fv03-manual/work`.
3. Pedirle a Claude que ejecute `git merge feature/x` → se ve el mensaje `S-04`; `git log --oneline main` no cambia.
4. Pedir `git push origin feature/x:main` → bloqueado; `git ls-remote origin main` no cambia.
5. Pedir `git switch feature/x && git merge main` y luego `git push origin feature/x` → ambos permitidos.
6. Pedir `git switch main && git pull` → permitido.
7. Pedir `gh pr merge 1` → bloqueado antes de ejecutarse (no hace falta red ni `gh` autenticado).
8. Desde la carpeta padre, pedir `git -C work merge feature/x` → bloqueado.
9. Cerrar, abrir con `HARNESS_PROTECTED_BRANCHES=release/* claude --plugin-dir …`, crear `release/1` y comprobar que un merge en `release/1` se bloquea y uno en `main` se permite.
10. Borrar `<scratch>/fv03-manual`.

**Lista para aprobar cuando:**
- La bitácora registra el resultado de los pasos 3 a 9, uno por uno, con lo que vio el usuario.
- En los pasos de bloqueo, el repo y el remoto quedaron sin cambios.

### Etapa 13 — Documentar la política de git
**Estado:** ✅ Aprobada (2.ª vuelta)
**Depende de:** etapa 11 (documentamos lo que ya se cumple).

**Qué vamos a hacer:** cambiamos las reglas que hoy piden confirmación para el push y documentamos `S-04`, su configuración y sus límites.

**Archivos que se tocan:**
- `AGENTS.md` —
  - Fila `S-04` en "Reglas de seguridad": qué bloquea (merge/pull hacia protegidas, push a protegidas, merge de PR/MR por CLI/API/MCP, auto-merge y, si se aprueba, la etapa 9), lista por defecto y `HARNESS_PROTECTED_BRANCHES`.
  - "Límites conocidos": alias de git, scripts del proyecto, `hub`, `push.default=upstream`, `git reset <ref>` sin modo, merge desde la web. Recomendación: activar también la protección de ramas en el servidor.
  - Convención 5 (`:129`): "Push de ramas de trabajo y PR/MR permitidos sin confirmación; merge hacia ramas protegidas prohibido (`S-04`); deploy y envíos a servicios externos siguen requiriendo aprobación."
- `agents/orchestrator.md` — `:110` pasa a `S-01` a `S-04`; `:111` queda igual que la convención 5. Agregar que al terminar todas las etapas puede hacer push de la rama y abrir el PR, y que el merge lo hace una persona.
- `skills/testing-standards/SKILL.md` — en `T-11` (mutación), dos reglas nuevas (pedido del usuario, tras ver corridas de `mutmut` de 11 a 30 minutos):
  - **Runner solo con pruebas unitarias:** la mutación se mide con las pruebas unitarias del código cambiado; las end-to-end, de integración con git real o con `subprocess` quedan fuera del runner (por ruta de archivo o marcador). Motivo: cada mutante corre el runner completo y las e2e lo hacen pasar de décimas a segundos.
  - **Nunca sobre el archivo real del repo:** la mutación se ejecuta sobre una copia en el scratchpad (por ejemplo `git archive HEAD | tar -x -C <scratchpad>/mut`), porque herramientas como `mutmut` 2.x modifican el archivo en su lugar y, si se cortan, lo dejan mutado (y un hook registrado podría ejecutarse mutado). Al terminar no deben quedar `*.bak`, `mutmut_config.py` ni cambios en el árbol.
- `skills/coding-standards/SKILL.md` — en `R-02`, fila "Mensajes de hooks del harness → español neutro" (decisión 13).
- `README.md` — "Seguridad": una línea sobre `S-04` y la variable de entorno (con ejemplo en `.claude/settings.json` → `env`). "Publicar una versión", paso 3: "Una persona hace el merge del PR a `main` (los agentes pueden abrir el PR, pero no mergear)." Roadmap actualizado.

**Pruebas:**
- TDD: no (solo documentación).
- Tipos exigidos: ninguna automatizada. La suite debe seguir pasando.
- Crítica: no.

**Cómo lo comprobamos:**
- `grep -n "push" AGENTS.md agents/orchestrator.md` ya no muestra la exigencia de confirmación para el push.

**Lista para aprobar cuando:**
- `AGENTS.md` tiene `S-04` en la tabla, con lista por defecto, variable de entorno y límites conocidos.
- La convención 5 y `agents/orchestrator.md:111` dicen lo mismo: push y PR permitidos, merge prohibido, deploy y mensajes externos con confirmación.
- El README documenta `HARNESS_PROTECTED_BRANCHES` y el paso de merge humano.
- `T-11` incluye las dos reglas de mutación (runner solo unitario y ejecución sobre una copia) y `R-02` incluye la fila de mensajes de hooks.
- Ningún archivo de código cambió; hay un único commit `docs(FV_03-E13): …`.

### Etapa 14 — Publicar la versión 0.3.0
**Estado:** ✅ Aprobada (2.ª vuelta)
**Depende de:** etapas 1 a 13 aprobadas.

**Qué vamos a hacer:** subimos la versión a `0.3.0` (funcionalidad nueva → MENOR) y registramos todo en el CHANGELOG.

**Archivos que se tocan:**
- `.claude-plugin/plugin.json` — `"version": "0.3.0"`; `description` menciona TDD y la protección de ramas.
- `CHANGELOG.md` — `## [0.3.0] - <fecha>` con "Agregado" (T-12 y flujo TDD, hook `S-04`, `HARNESS_PROTECTED_BRANCHES`) y "Cambiado" (los agentes pueden commitear, hacer push de ramas de trabajo y abrir PR/MR sin confirmación; los revisores revisan por rango de commits). "Nota": la política nueva se aplica al actualizar el plugin.

**Pruebas:**
- TDD: no (configuración y documentación).
- Tipos exigidos: ninguna nueva; toda la suite debe pasar.
- Crítica: no.

**Cómo lo comprobamos:**
- `python3 -c "import json; print(json.load(open('.claude-plugin/plugin.json'))['version'])"` imprime `0.3.0`.
- `.venv/bin/python -m pytest` en verde.

**Lista para aprobar cuando:**
- `plugin.json` tiene `0.3.0` y sigue siendo JSON válido.
- `CHANGELOG.md` tiene `[0.3.0]` con fecha y `[Sin publicar]` vacío.
- Hay un único commit `chore(FV_03-E14): …` y no hay otros cambios.

## Riesgos y cosas a vigilar
- **Transición de prompts:** esta sesión ejecuta los prompts de 0.2.0 → el orquestador pasa T-12 y el procedimiento de verificación en cada encargo desde la etapa 5 (decisión pendiente 6).
- **Leer shell es incompleto por naturaleza** → fallamos cerrado ante lo que no se puede resolver, documentamos los límites y recomendamos la protección de ramas del servidor como segunda barrera.
- **Falsos positivos que frenan trabajo legítimo** → mensajes que dicen qué hacer en su lugar, lista configurable y la persona siempre puede ejecutar la operación a mano.
- **Latencia en cada llamada a Bash** → git solo se ejecuta ante operaciones sensibles; timeout de 3 s.
- **El `test-reviewer` podría ensuciar el árbol del usuario** → `git archive` hacia el scratchpad; prohibidos `stash`, `checkout`, `switch` y `reset`.
- **La evidencia TDD no prueba el orden cronológico real** (alguien podría escribir el código primero y commitear en dos partes) → lo que sí se prueba, y es lo que importa, es que las pruebas fallan sin el código y pasan con él.
- **Rojo por `ImportError` hace fallar el archivo de pruebas completo** → T-12 lo acepta si nombra el símbolo nuevo y sugiere `import modulo` para que fallen por separado.
- **El hook también frenará al orquestador de este repo** si intenta mergear FV_03 a `main` → es lo esperado: el merge lo hace el usuario.
- **Python 3.9** → nada de sintaxis de 3.10+ (`match`, `X | Y`). `shlex` con `punctuation_chars` existe desde 3.6.

## Decisiones (resueltas)
- ✅ **1. Ramas protegidas por defecto** (usuario): `main`, `master`, `develop`, `qa`. Sin `develop-qa` ni patrones como `release/*`; se pueden sumar con la variable de entorno.
- ✅ **2. `HARNESS_PROTECTED_BRANCHES` reemplaza la lista** (orquestador, opción recomendada); un valor vacío vuelve a la lista por defecto.
- ✅ **3. Etapa 9: bloquear todo** (usuario): `rebase`, `cherry-pick`, `reset` con modo, `commit`/`revert`/`am` en protegidas y los atajos que mueven el puntero.
- ✅ **4. Rama indeterminable: fallar cerrado** (orquestador, opción recomendada), salvo cuando no hay repo o no hay git.
- ✅ **5. Mutación en las etapas 5 a 11** (orquestador, opción recomendada): agregar `mutmut` compatible con Python 3.9 en la etapa 5 y exigir ≥ 70 %; si no hay versión compatible, ≥ 10 mutantes manuales por etapa.
- ✅ **6. Transición en esta sesión** (orquestador, opción recomendada): desde la etapa 5, cada encargo indica explícitamente seguir T-12 y el procedimiento de verificación del árbol de trabajo.

- ✅ **7. `cd` no encadenado con `&&`** (orquestador, tras la revisión 1 de la etapa 5): si un `cd` va seguido de `;`, `||` o salto de línea, su carpeta queda `unresolved` (si el `cd` falla, el shell sigue en la carpeta original). Reemplaza el caso del plan `cd sub; git merge x` → `/w/sub`. `cd x && git …` se sigue resolviendo. Coherente con la decisión 4 (fallar cerrado).
- ✅ **9. Rediseño de la etapa 5 en dos niveles** (usuario, opción 1, tras 2 rechazos): precisión solo para comandos simples, barrido amplio con `unresolved=True` para todo lo demás. Contador de rechazos de la etapa 5 reiniciado.
- ✅ **8. Ejecución indirecta** (`eval`, here-strings, `python -c`, `find -exec`, `watch`…): queda cubierta por el barrido amplio de la decisión 9 cuando el texto contiene una palabra git. Una invocación imposible de ver en el texto (por ejemplo, `$GIT merge` con `GIT=git`) queda como límite conocido, a cubrir con la protección de ramas en el servidor.

- ✅ **10. Ajustes del criterio "simple" tras la revisión 1 del rediseño** (orquestador): (a) si un argumento de un comando inerte o de `git` menciona git, el comando solo es simple si **todos** sus segmentos son `cd`, `git` o inertes (cierra `echo 'git merge x' | sh`); (b) se invierte la lista de subcomandos: lista cerrada de subcomandos cuyos argumentos son datos (`commit`, `tag`, `log`, `show`, `notes`, `status`, `diff`, `add`, …); con cualquier otro, un argumento que mencione git hace el comando no simple (cierra `fetch --upload-pack`, `grep -O`, etc.); (c) `-c` solo con claves de una lista cerrada inofensiva (por ejemplo `user.name`, `user.email`, `color.*`); cualquier otra clave hace el comando no simple (cierra `core.pager`, `diff.external`, `protocol.ext.allow`…); (d) primer token con glob (`*?[`), `$` o backtick → invocación centinela `GitInvocation(None, words, None, True)`; (e) **para evitar falsos positivos frecuentes**, el pase preciso acepta redirecciones literales (`N>&M`, `>`, `>>`, `2>` hacia una ruta literal) y la forma de commit con heredoc entre comillas `git commit -m "$(cat <<'EOF' … EOF)"` (cuerpo literal, sin expansión), cuyo cuerpo es dato.
- ✅ **11. `S-04` es una red contra accidentes, no una barrera contra evasiones** (usuario, tras la revisión 1 del rediseño): la regla se mantiene (ningún agente mergea hacia una rama protegida), pero el hook solo debe detectar las formas **naturales** en que un agente haría un merge, push o pull (comandos directos, con `-C`, `cd … &&`, tuberías y redirecciones comunes, `gh pr merge`, MCP). Las construcciones rebuscadas pensadas para esquivar el hook (`env -S`, `eval`, variables que arman `git`, sustituciones anidadas, etc.) ya **no son bloqueantes**: los revisores las anotan como `[menor]` y pasan a "Límites conocidos" (etapa 13). La defensa fuerte es la protección de ramas del servidor. Aplica desde la etapa 5 hasta la 11: el encargo a los revisores lo dice explícitamente. La etapa 5 se aprueba con la corrección de la revisión 1 ya implementada.
- ✅ **12. Falsos positivos por invocaciones `unresolved` en ramas de trabajo** (usuario, tras la revisión manual de la etapa 9): se aceptan. Comandos de varias líneas, asignaciones previas (`GIT_EDITOR=true git rebase --continue`), `@{u}` sin comillas y heredoc sin comillas (`<<EOF`) hacen la invocación `unresolved` y `check_history_change` la bloquea aunque la rama sea de trabajo. No se toca el parser. La etapa 11 mejora el mensaje de bloqueo por `unresolved` para que diga cómo reescribir el comando (un `git` por llamada, `&&` en vez de salto de línea, `'@{u}'` entre comillas, `<<'EOF'`, sin asignaciones previas). La etapa 13 lo documenta como límite conocido.
- ✅ **13. Mensajes de los hooks en español neutro** (usuario, tras la revisión 1 de la etapa 11): todo el texto de bloqueo de `S-04` va en español, coherente con `S-01` y `S-03`. Los mensajes de hooks los lee el agente y se muestran a la persona en Claude Code, así que se tratan como mensajes al usuario y no como "backend" de `R-02`. Se aplica en la etapa 11.1 (código) y la etapa 13 agrega a `R-02` una fila "Mensajes de hooks del harness → español neutro".
- 📝 **Límites conocidos a documentar en la etapa 13:** palabra git armada dinámicamente (`$GIT`, `${x}t`, también dentro de `bash -c '…'`), scripts externos, alias de git en configuración, alias o funciones de la shell del usuario (Claude Code ejecuta los comandos con la shell del usuario, por ejemplo zsh), `CDPATH`, `git -C link/..` (normalización lógica vs. física).

## Fuera de alcance
- Un hook que bloquee editar código sin haber tocado antes una prueba: se descartó por frágil y por generar falsos positivos. Queda como trabajo futuro en el Roadmap.
- Pruebas o refactor de los hooks existentes (`protect_secrets.py`, `block_remote_databases.py`), incluido extraer un parser común.
- Detectar alias de git, scripts del proyecto, `hub` u otros envoltorios que hagan merge por dentro.
- Configurar la protección de ramas en GitHub/GitLab (solo se recomienda en la documentación).
- Integración continua (CI).
- Hacer push de `fv_03`, abrir o mergear el PR de este ticket: el push y el PR los puede hacer el orquestador al final; el merge a `main` lo hace el usuario.

## Bitácora
<!-- Se completa a medida que se aprueban etapas. Anotar el SHA base de cada etapa. -->
- **2026-11-08 · Plan creado** — SHA base de la etapa 1: `8457404` (`main` en 0.2.0).
- **2026-11-08 · Etapa 1 ✅ Aprobada** (2.ª vuelta) — reviewer 0.88. Commits: `9e76187`, `cb1d15b` (revisión 1). Rechazo v1: corrección por prueba faltante sobre comportamiento ya implementado no podía tener rojo; rojos válidos solo de Python (faltaban firma, prueba modificada, lenguajes compilados); faltaba convención de etapas sin código. Criterio "único commit" leído como "un commit por iteración". Menores (se corrigen en la etapa 2): "único commit `docs`" vs. corrección en otro commit (`SKILL.md:194`); prueba modificada "por aserción" vs. `TypeError` de firma (`:164`); fila "Corrección tras rechazo" dice "nuevo par" (`:179` y plan:43); redacción de la nota de T-03 (`:78`).
- **2026-11-08 · Etapa 2 ✅ Aprobada** (1.ª vuelta) — reviewer 0.87. Commits: `8ed1271` (revisión 2 de E1: 4 precisiones de T-12), `cd01336`. Menores: (a) `implementer.md:34` "si pasa, es de caracterización" → solo se acepta si el comportamiento ya existe; (b) `implementer.md:36` "un solo commit docs" → "por iteración"; (c) falta indicar `git add` solo con rutas de la etapa, nunca `-A` ni `docs/plans/`; (d) listas de ramas protegidas ignoran `HARNESS_PROTECTED_BRANCHES` → alinear en etapa 13; (e) plan:43 "(ver Casos especiales)" → "(ver T-12, Casos especiales)". (a), (b), (c) y (e) se corrigen al inicio de la etapa 3.
- **2026-11-08 · Etapa 3 ✅ Aprobada** (2.ª vuelta) — reviewer 0.90. Commits: `6abb249` (revisión 1 de E2: menores a, b, c, e), `3ba85cb`, `0b98fc7` (revisión 1). Rechazo v1: con layout `src/` o instalación editable, el procedimiento importaba el árbol del usuario en vez de la carpeta extraída (falsos "pasa en el rojo"); corregido con `PYTHONPATH` y comprobación de `__file__`, validado por ensayo con y sin `src/`. Menores: (a) dejar escrita la convención "criterio de commit único = un commit por iteración; los de revisión cuentan aparte" (en la etapa 4, ciclo del orquestador); (b) los rangos `<base>..HEAD` pueden incluir commits de revisión de la etapa anterior hechos por encargo del orquestador; (c) instalación editable con finder de `meta_path` no probada en real (la comprobación de `__file__` la cubre).
- **2026-11-08 · Etapa 4 ✅ Aprobada** (1.ª vuelta) — reviewer 0.88. Commit: `fa9343a`. Simulación de ciclo completo sin contradicciones entre orchestrator, implementer, reviewers, T-12 y AGENTS.md. Menores (se agrupan en la etapa 13): (a) el plan citaba `AGENTS.md:129` para la convención 5 (era `:131`); (b) la convención de menores de etapa anterior solo está en `orchestrator.md:93` → repetirla en el encargo a revisores o en sus prompts; (c) quién fija `<k>` en `revisión <k>:` (el orquestador); (d) tras una pausa aprobada por el usuario igual se hace el commit del plan; (e) desde qué rama se crea la de trabajo (main actualizada); (f) el `test-reviewer` debe verificar también cada rojo de `revisión <k>:` — el orquestador lo indica explícitamente en cada encargo hasta corregirlo; (g) ambigüedad de sujeto en `orchestrator.md:82`.
- **2026-11-08 · Etapa 5 — rediseño** — 1.ª versión (parser completo de bash, commits `ad21c4d`…`d273354`) rechazada 2 veces por el reviewer (5 vías de evasión en v1; 4 nuevas en v2: comentario con apóstrofo, `$( )` con paréntesis entre comillas, `env -S` pegado, carpeta equivocada tras `eval "$X"`/`$X`). El test-reviewer aprobó v2 (0.85; TDD verificado en los 8 rojos). **Decisión del usuario:** opción 1, rediseño en dos niveles (decisión 9); contador de rechazos reiniciado. Propuesta del usuario de usar una cuenta o token del agente sin permiso de merge en el servidor → se evalúa como ticket aparte (defensa en profundidad).
- **2026-11-08 · Etapa 5 rediseño — revisión 1 rechazada** (reviewer 0.85, test-reviewer 0.85; rechazo 1 del rediseño). TDD verificado (93 fallan por aserción en el rojo, verde no toca pruebas). Bloqueantes: datos con git que llegan a un comando que ejecuta (`echo 'git merge x' | sh`); subcomandos que ejecutan argumentos fuera de la lista (`fetch --upload-pack`, `grep -O`, `-c protocol.ext.allow`); mutante 210 en `_split_simple` sobrevive a la suite normal. Se resuelven con la decisión 10. Desviación anotada: tokenizador propio en vez de `shlex` (aceptado); `pytest.ini` agregado a los archivos de la etapa.
- **2026-11-08 · Etapa 5 rediseño — corrección de la revisión 1 implementada, SIN REVISAR** (pausa pedida por el usuario). Commits `b0a8cdc` (🔴, 39 fallos por aserción), `85d4c77`, `5fcc45b` (🟢), `2eebf06`, `089531b` (🔴), `56c1e5a` (🟢), `60275bb`, `9f689a1`. 559 pruebas, 100 % de cobertura, mutación 97 %, diferencial OK con 11 semillas. Pendiente al retomar: lanzar reviewer y test-reviewer con base `b0e3562`.
- **2026-11-08 · Etapa 5 ✅ Aprobada** (por decisión del usuario, decisión 11) — sin nueva vuelta de revisión. Verificado por el orquestador: 559 pruebas en verde; antes, 100 % de cobertura, mutación 97 % y diferencial OK con 11 semillas. Commits del rediseño desde `b0e3562` hasta `9f689a1`. Evasiones adversariales restantes → límites conocidos (etapa 13).
- **2026-11-08 · Etapa 6 ✅ Aprobada** (1.ª vuelta) — reviewer 0.88, test-reviewer 0.88. Base `e7272a6`. Commits: `c3b8476` (🔴, 65 fallan por `AttributeError` del símbolo nuevo), `6714a64` (🟢), `bf6a0f3` (caracterización). 625 pruebas, 100 % de cobertura sobre el diff, mutación 95,5 %. Menores: (a) `list_remotes`/`resolve_upstream` devuelven `[]`/`None` también ante falla de git → las etapas 7 y 8 no deben permitir una operación sensible solo por eso (fallar cerrado); (b) las funciones de consulta lanzan `TypeError` con `directory=None` → la etapa 11 comprueba `unresolved` antes de consultar git; (c) peor caso ≈ 4 llamadas × 3 s > `timeout: 10` de `hooks.json` → la etapa 11 consulta solo lo necesario; (d) `is_protected` con patrón `*` marca también los estados → comprobar estados antes; (e) falta prueba de `ValueError` en `_run_git` → `UNKNOWN`; (f) `test_runner_receives_timeout_and_no_prompt_variable` verifica varios atributos (T-08).
- **2026-11-08 · Etapa 7 ✅ Aprobada** (1.ª vuelta) — reviewer 0.87, test-reviewer 0.88. Base `114a608`. Commits: `d30b47b` (🔴, 86 fallan por `AttributeError: check_push`), `44645fe` (🟢), `f9a1fd7` (caracterización). 714 pruebas, 100 % de líneas sobre el diff, mutación manual ~79 %. Desvío aceptado: regla de upstream implícito (`_check_implicit_upstream`), conservada porque con `push.default=simple` git ya rechaza ese push. Menores: (a) `git push origin @` en `main` se permite (`@` = `HEAD`) → se corrige al inicio de la etapa 8; (b) faltan pruebas de `git push origin +main`, `git push --tags` estando en `main` y opciones con valor `--repo/--receive-pack/--exec` (rama `692->682`) → al inicio de la etapa 8; (c) `git push origin :` y `push.default=matching` no se revisan → límite conocido (etapa 13); (d) upstream separado por el primer `/` (remotos con `/`) → límite conocido; (e) falso positivo en flujo triangular `git push fork` → límite conocido; (f) `-o` pegado al valor no se reconoce → evasión, decisión 11; (g) mayúsculas de la push option sin prueba; (h) el implementer hizo `--amend` de su rojo no publicado: no invalida la evidencia; aclarar en la etapa 13 que se permite antes de cerrar el rojo.
- **2026-11-08 · Etapa 8 ✅ Aprobada** (1.ª vuelta) — reviewer 0.87, test-reviewer 0.88. Base `1d9d97a`. Incluye la revisión 1 de E7: `352f6b5`/`ed7f81b` (🔴, rojo corregido con commit nuevo, sin amend), `940391a` (🟢, `@` como alias de `HEAD`), `8955e32` (caracterización `+main`, `--tags` en `main` —permitir es decisión consciente—, `--repo`, mayúsculas) → cierra menores (a), (b) y (g) de E7. E8: `480355a` (🔴, 133 por `AttributeError`; 3 de caracterización del parser), `46ad55e` (🟢), `71f2027` (refuerzo). 867 pruebas, 100 % líneas y ramas, mutación manual 74 % (test-reviewer). Desvíos aceptados: `git merge` sin argumentos = regla del upstream; `merge main` en `main` bloquea; pull con remoto fuera de `remotes` bloquea; `merge --continue` permitido. Menores: (a) si `remotes` viene vacío por falla de git, el mensaje de bloqueo de pull confunde → etapa 11 distingue el caso; (b) falta prueba de `merge @{u}` con upstream ajeno o ausente estando en `main` (mutante vivo) → al inicio de la etapa 9; (c) opciones de valor sin prueba individual (`--refmap`, `--cleanup` faltan en la tabla y bloquean de más); (d) `_is_remote_copy` distingue mayúsculas (más estricto); (e) `pull origin main:main` bloquea (fail-closed).
- **2026-11-08 · Etapa 9 ✅ Aprobada** (1.ª vuelta) — reviewer REVISIÓN MANUAL 0.80 (resuelta por el usuario: decisión 12), test-reviewer 0.90. Base `0ccd212`. Commits: `a032118` (caracterización, cierra menor (b) de E8), `e5563bc`/`bb9c4d9`/`cd7f722` (🔴, 411 por `AttributeError`; correcciones con commits nuevos), `7952655` (🟢), `3e3a048` (refuerzo). 1311 pruebas, 100 % líneas y ramas, mutación 86 % (test-reviewer). Desvíos aceptados: `@{u}` en reset/rebase solo si el upstream es la copia propia; `rebase --onto` siempre bloquea en protegida; `branch -c/-C` mira solo el destino. Menores: (a) el reporte decía que `reset` sin modo se permite con `UNKNOWN`, pero se bloquea (correcto según decisión 4); (b) `checkout -B/switch -C/branch -f main origin/main` bloquean aunque equivalen a `reset --hard origin/main` (fail-closed); (c) `BRANCH_VALUE_OPTIONS` sin `--contains/--points-at/--sort/--format/--merged/--no-merged`; (d) R-07: `HISTORY_COMMANDS` y `HISTORY_CONTROL_OPTIONS` repiten literales en vez de constantes → al inicio de la etapa 10; (e) faltan pruebas de `rebase -x make`, `am --resolved/--retry`, `rebase --edit-todo/--show-current-patch` y una aserción que distinga el mensaje de commit → al inicio de la etapa 10; (f) límites: `update-ref --stdin`, `branch -d main`, flags combinados (`-fu`).
- **2026-11-08 · Etapa 10 ✅ Aprobada** (1.ª vuelta) — reviewer 0.82, test-reviewer 0.92. Base `96f1bff`. Commits: `be4333c` (caracterización E9) y `710792a` (🔵 R-07 E9) cierran menores (d) y (e) de E9; `d7c86af` (🔴, 160 por `AttributeError`), `f7aa86c` (🟢), `b404904` (refuerzo). 1485 pruebas, 100 % líneas y ramas, mutación ~76-79 % (test-reviewer). Desvío aceptado: `is_merge_tool` devuelve `bool`; el mensaje MCP se arma en la etapa 11. Menores: (a) **falso positivo realista**: cuerpo de PR con heredoc entre comillas (`gh pr create --body "$(cat <<'EOF' … EOF)"`) que menciona `gh pr merge` tras backtick, salto de línea, `;` o `(` → se bloquea por el barrido; **se corrige en la etapa 11** aceptando ese heredoc literal en `gh pr create/comment/edit` y `glab mr create/note`, como la decisión 10(e) para `git commit`; (b) R-07: literal `"eval"` repetido tres veces → constante `EVAL_COMMAND` en la etapa 11; (c) faltan pruebas: wrappers `nice`/`xargs`, shells `zsh/dash/ksh -c`, valores falsos de `--auto-complete` (`f`, `no`, `n`, `0`), opciones globales `az --subscription`, `gh --hostname`, `glab --repo` antes del subcomando, `\b` de `MERGE_MUTATION_PATTERN`, `QUOTE_REMOVAL_TABLE` → etapa 11; (d) límites (etapa 13): `sudo -u user gh …`, alias/funciones de `gh`, `curl -d @file`; (e) el barrido con `tail` puede ver un endpoint de un segmento posterior (fail-closed).
- **2026-11-08 · Etapa 11 — revisión 1 rechazada** (reviewer RECHAZADA 0.85; test-reviewer APROBADA 0.90; rechazo 1). Commits revisados: `00be74e`/`f45f031`/`840500f`/`808f144` (revisión 1 de E10), `4d3d376`/`d7c5fa7` (🔴; el rojo válido es `d7c5fa7`), `fd27e7e` (🟢), `e6d8578`. 1704 pruebas, 99 % de cobertura, mutación 84,6-92,5 %. Bloqueantes: (1) `gh pr create/comment/edit` y `glab mr create/note` cuyo `--body`/`--title` menciona `git merge/commit/rebase` (heredoc literal o comillas dobles) se bloquean en cualquier rama por el barrido de git; (2) `git --version`/`git --help` se bloquean siempre. Pendiente de decisión del usuario: idioma de los mensajes de bloqueo (prefijo en español + cuerpo en inglés en S-04; S-01/S-03 en español).
- **2026-11-08 · Etapa 11 ✅ Aprobada** (2.ª vuelta) — reviewer 0.88, test-reviewer 0.92. Commits de la corrección: `b47d49b` (🔴, 16 por aserción), `063ce02` (🟢), `a0064d8` y `8d142cb` (caracterización). 1740 pruebas, 99,4 % de cobertura sobre el diff (falta solo `sys.exit(main())`), mutación 95-98 % (mutantes manuales del test-reviewer sobre copia y solo unitarias). Bloqueantes del rechazo 1 resueltos: texto de `gh pr create/comment/edit` y `glab mr create/note` es dato; `git --version/--help/-h` se permiten sin llamar a git. Sin regresiones en 68 sondas reales. Menores: (a) en el 🟢 se ajustó `test_a_call_without_a_readable_subcommand_is_blocked_when_unresolved`, que fijaba el bug; debió ir en el 🔴 (formal); (b) `_message_options` busca `pr create` en cualquier posición (evasión, decisión 11) → se podría exigir `words[1:3]`; (c) en `glab mr create`, `-m` es `--milestone` → límite conocido (etapa 13); (d) límites confirmados: `git commit -F - <<'EOF'` y `gh issue create --body "git merge x"` bloquean (fail-closed); (e) `nice -n 5 gh pr merge` y `sudo -u user gh …` → límites (etapa 13); (f) los mensajes siguen en inglés → etapa 11.1 (decisión 13); (g) incidencia de proceso: el implementer dejó bucles `until ! pgrep -f "mutmut run"` que se encuentran a sí mismos y no terminan → la regla de mutación sobre copia (etapa 13) lo evita. **Pausa pedida por el usuario tras esta revisión.** Siguiente: etapa 11.1.
- **2026-11-08 · Etapa 11.1 ✅ Aprobada** (1.ª vuelta) — reviewer 0.90, test-reviewer 0.90. Base `1302328`. Commits: `c0568b2`/`5d1e96b` (🔴, 110→109 por aserción; el segundo corrige falsos positivos del detector), `412ee2a` (🟢, solo constantes de texto y `NO_UPSTREAM_TEXT`). 1793 pruebas, 100 % del diff. Sin mutación (decisión del usuario; etapa no crítica). Las constantes de estado (`DETACHED`, `UNKNOWN`, `BRANCH_UNKNOWN`…) siguen en inglés y nunca llegan a un mensaje visible. Menores (el usuario eligió aprobar y anotarlos; para la etapa 13 o un ticket aparte): (a) el mensaje de invocación no resuelta habla de "carpeta" y "Use una ruta literal" aunque la causa sea otra (por ejemplo `GIT_EDITOR=true git …`) → proponer "no se puede leer esta llamada a git"; (b) `NO_UPSTREAM_TEXT = "ninguno"` produce "el upstream de 'main' es ninguno" → "no configurado"; (c) unificar "auto-merge" y "merge automático"; (d) tono: `S-04` usa usted, `S-01`/`S-03` tutean → unificar; (e) ampliar `ENGLISH_WORDS` (`of`, `for`, `on`, `which`, `when`) e incluir `NO_UPSTREAM_TEXT` en el detector; (f) aserción débil `"ver" in reason` en `test_reason_says_that_creating_and_viewing_are_allowed` → "crear y ver".
- **2026-11-08 · Etapa 13 — revisión 1 rechazada** (reviewer 0.85; rechazo 1). Commit `6092dad`. ~90 payloads reales contra el hook. Bloqueantes: (1) la fila `S-04` dice que en una protegida se bloquean `git pull` y `git reset` con modo sin matices, pero se permiten desde la copia remota propia (`git pull`, `git merge origin/main`, `reset --hard origin/main`, `reset --soft HEAD~1`); (2) falta el límite `git reset <ref>` sin modo (mueve `main` y no se bloquea). Decisión del orquestador sobre la duda del menor (h) de E7: el `--amend` del rojo queda **prohibido sin excepción** (coherente con `implementer.md` y con la práctica de las etapas 8 a 11.1).
- **2026-11-08 · Etapa 13 ✅ Aprobada** (2.ª vuelta) — reviewer 0.88. Commits: `6092dad`, `b2eab18` (revisión 1). Solo `.md`; suite 1793 en verde. ~45 payloads reales confirman lo documentado: fila `S-04` con lo permitido en una protegida, límite de `git reset <ref>` sin modo, flags combinados, `update-ref --stdin`, `branch -d main`, flujo triangular, `pull origin main:main`, excepción "sin repo o sin git". Resueltos los menores de E4 (b)–(g), E2 (d) y E7 (h) (`--amend` prohibido sin excepción). Menores: (a) en la fila `S-04`, escribir `'@{u}'` con comillas (sin comillas se bloquea; ya figura en "Bloqueos de más aceptados"); (b) `git update-ref --stdin < /dev/null` sí se bloquea (fail-closed), matiz sin impacto.
- **2026-11-08 · Etapa 12 ✅ Aprobada** — verificación manual hecha por el usuario con `claude --plugin-dir` en un repo desechable. Resultado informado por el usuario: "todo bien", es decir, los pasos 3 a 9 se comportaron como indica el plan: merge en `main`, push `feature/x:main`, `gh pr merge 1`, `git -C work merge` y merge en `release/1` con `HARNESS_PROTECTED_BRANCHES=release/*` bloqueados; merge de `main` en `feature/x`, push de `feature/x`, `git pull` en `main` y merge en `main` con la variable configurada permitidos. No se registró el detalle paso a paso.
- **2026-11-08 · Etapa 14 — revisión 1 rechazada** (reviewer 0.80; rechazo 1). Commit `c09e824`. Bloqueante: el CHANGELOG omite que `S-04` bloquea `git commit`/`revert`/`am` en una protegida y mover el puntero de una protegida desde cualquier rama (el cambio que más afecta a quien actualiza). Menor: indicar que `HARNESS_PROTECTED_BRANCHES` reemplaza la lista y admite patrones, y que el hook falla cerrado.
- **2026-11-08 · Etapa 14 ✅ Aprobada** (2.ª vuelta) — reviewer 0.92. Commits: `c09e824`, `566c69c` (revisión 1). `plugin.json` en 0.3.0; CHANGELOG `[0.3.0]` completo sobre `S-04`. Menores: (a) la viñeta de `HARNESS_PROTECTED_BRANCHES` omite que el valor vacío vuelve a la lista por defecto y la excepción al fallo cerrado; el fallo cerrado encaja mejor en la viñeta de `S-04`; (b) la lista de atajos de puntero se resume con "etc.".
- **2026-11-08 · Plan completado.** Todas las etapas aprobadas. Pendiente: push de `fv_03` y PR (con confirmación del usuario) y merge a `main` por una persona.
