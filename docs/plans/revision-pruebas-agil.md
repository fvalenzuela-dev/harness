# revision-pruebas-agil — Revisión de pruebas más rápida, con el mismo rigor

**Rama sugerida:** `feature/revision-pruebas-agil` (ya creada desde `main` `15b3687`)
**Fecha:** 2026-11-15
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Que la revisión de una etapa no tarde 20 minutos o más. En un proyecto Python real, el `reviewer` tardó 3 min y el `test-reviewer` 23 min en la misma etapa, y pasa igual en TS, .NET, Java y Go. Queremos ejecutar la suite completa **una sola vez** por revisión, dejar de reinstalar dependencias en cada carpeta extraída, que el `reviewer` no repita las pruebas y que, tras un rechazo, se revise solo lo corregido. Las verificaciones siguen siendo las mismas: rojo válido, verde, cobertura sobre el diff, calidad, mutación y carga.

## Lo que sabemos hoy
- **La suite corre hasta cinco veces por etapa.** El `test-reviewer` la corre completa en el 🟢 y en `HEAD`, cada uno en su carpeta extraída (`agents/test-reviewer.md:55`), y otra vez con cobertura (`agents/test-reviewer.md:76`). Además, "compara la cobertura global con la de la rama base si es posible" (`agents/test-reviewer.md:78`), lo que en la práctica suma otra corrida en la base. El `reviewer` también "ejecuta los tests" (`agents/reviewer.md:36`, `:52`). Ambos se lanzan en paralelo (`agents/orchestrator.md:104`) y compiten por CPU.
- **Cada carpeta extraída reinstala dependencias** en lenguajes no-Python: `npm ci`, `dotnet restore`, `go mod download`, `mvn -o` (`agents/test-reviewer.md:54`). Python ya reutiliza el `.venv` del repo por ruta absoluta (`agents/test-reviewer.md:42-48`).
- **Tras un rechazo se revisa todo desde cero.** El orquestador vuelve a lanzar a los revisores solo con el SHA base (`agents/orchestrator.md:88`, `:91`); no les pasa sus observaciones anteriores ni el último commit que revisaron.
- **`T-12` define qué se exige, no cuántas veces se corre.** `skills/testing-standards/SKILL.md:156-157` dice que en el 🟢 y en el 🔵 "toda la suite queda en verde" (obligación del `implementer`, que no cambia). La verificación del revisor está en "Cómo se verifica" (`SKILL.md:200-202`), que remite a `agents/test-reviewer.md`. El "refactor puro" exige que "la suite pasa antes y después" (`SKILL.md:198`): el "antes" es la base, que ya aprobó la etapa anterior.
- **Correr en el repo del usuario ya está permitido en parte:** "Los reportes de cobertura que generen las herramientas son aceptables" (`agents/test-reviewer.md:102`). Lo que está prohibido es tocar árbol, índice o `.git` (`stash`, `checkout`, `switch`, `reset`).
- **Al terminar el 🟢, el árbol de `HEAD` está limpio** salvo `docs/plans/` (`agents/test-reviewer.md:24`, `agents/reviewer.md:23`). Ese es el árbol que se quiere aprobar, así que se puede probar en el sitio sin extraerlo.
- **Contrato de veredicto y re-revisión:** `AGENTS.md` ("Contrato de veredicto") dice que el orquestador entrega el SHA base y que el veredicto cubre `<base>..HEAD`. Eso se mantiene.
- **Versionado:** `.claude-plugin/plugin.json` está en `0.6.0`; `CHANGELOG.md` tiene `## [Sin publicar]` vacío. Como en `documentacion-viva`, las primeras etapas llenan `[Sin publicar]` y la última sube la versión. Cambiar el comportamiento de los agentes es MENOR: `0.7.0`.
- **Todo el trabajo es Markdown** (prompts y skills). No hay scripts que cambiar: todas las etapas son `TDD: no`, con commits `docs(revision-pruebas-agil-E<N>): …`, y en cada una solo participa el `reviewer`, que corre `pytest` para confirmar que nada se rompió.
- Historial útil para recorrer los procedimientos a mano: `statusline-E1` tiene 🔴 `440cd4d`, 🟢 `130a0b1` y luego una revisión con 🔴 `0ef5531` y 🟢 `99d1bce`.

## Etapas

### Etapa 1 — Una sola corrida completa de la suite, en `HEAD` y con cobertura
**Estado:** ✅ Aprobada

**Qué vamos a hacer:** cambiamos el procedimiento del `test-reviewer` para que corra la suite completa **una sola vez**, en `HEAD`, con cobertura. Esa corrida sirve para tres cosas: confirmar que la suite está verde, medir la cobertura sobre el diff y medir la cobertura global. El rojo se sigue verificando igual (solo los archivos de prueba nuevos, en una carpeta extraída y con la comprobación del origen del código). El verde de cada 🟢 se comprueba con lo mínimo suficiente. Agregamos además la medición del tiempo de cada paso.

Reglas nuevas del procedimiento:
1. **Rojo (sin cambios de fondo):** se extrae el 🔴 y se corren solo sus archivos de prueba nuevos o modificados, con la comprobación de origen del código.
2. **Suite completa con cobertura en `HEAD`, en el repo del usuario.** Antes se comprueba que `git status --porcelain` solo muestra `docs/plans/`. Si muestra cualquier otra cosa (archivos sin commit, sin seguimiento o en conflicto), se extrae `HEAD` al scratchpad y se corre ahí, como antes. En el repo solo se ejecutan pruebas y cobertura. Los reportes y las cachés que generen las herramientas en rutas ignoradas por git (`coverage.xml`, `.pytest_cache`, `bin/`, `obj/`, `target/`) son aceptables.
3. **Verde de cada 🟢, verificación mínima:**
   - Si `git diff --name-only <verde> HEAD` está vacío o solo trae documentación (`*.md`, `docs/`), la corrida de `HEAD` vale como verde de ese 🟢 y no se extrae nada.
   - Si después del 🟢 hay commits que cambian código o pruebas (🔵, o `revisión <k>:`), se extrae el 🟢 y se corren **solo las pruebas de su 🔴** (las que debían pasar a verde). La suite completa ya quedó cubierta por la corrida de `HEAD`.
   - Vale igual para cada par 🔴/🟢 de las revisiones.
   - Por qué basta: lo que el 🟢 debe demostrar es que hizo pasar sus pruebas. Que no rompió nada lo demuestra la suite completa en el estado final, que es el que se aprueba.
4. **Refactor puro:** el "antes" es la base de la etapa, que ya pasó la suite al aprobarse la etapa anterior. No se vuelve a correr.
5. **Cobertura global de referencia:** se toma la que anotó el orquestador en la bitácora al aprobar la etapa anterior. No se corre la suite en la base (ver ❓ decisión 1).
6. **Tiempos:** se mide cada paso (por ejemplo, con `date +%s` antes y después) y se informan en una sección nueva `## Tiempos` de la respuesta: rojo, verde mínimo (si aplicó), suite+cobertura en `HEAD`, cobertura sobre el diff, mutación y carga (si aplican) y total. El orquestador copia esa línea en la bitácora al aprobar la etapa, para medir la mejora.

**Archivos que se tocan:**
- `agents/test-reviewer.md`:
  - Sección 0, paso 4 ("Verde"): se reemplaza por las reglas 2 a 4.
  - Bloqueantes de la sección 0: "La suite no pasa en el verde o en `HEAD`" pasa a "La suite no pasa en `HEAD`, o las pruebas de un 🔴 no pasan en su 🟢".
  - Sección 2: "Ejecuta la suite con cobertura" pasa a "usa la corrida única de `HEAD`". La comparación global usa la referencia de la bitácora (regla 5).
  - "Reglas de uso de herramientas": permite correr pruebas y cobertura en el repo del usuario con la condición de la regla 2, y mantiene las prohibiciones (`stash`, `checkout`, `switch`, `reset`, commits).
  - "Formato de respuesta": nueva sección `## Tiempos`. La línea de "Evidencia TDD" dice cómo se verificó cada verde (por la corrida de `HEAD` o por las pruebas del 🔴).
  - La tabla de calibración no cambia de umbrales; donde dice "la suite", se entiende la corrida de `HEAD`.
- `skills/testing-standards/SKILL.md`: en `T-12`, "Cómo se verifica" resume en dos o tres líneas el principio: rojo con solo las pruebas nuevas, verde de cada 🟢 con las pruebas de su 🔴, y suite completa una sola vez en el estado final. En "Refactor puro" se aclara que el "antes" es la base aprobada. **No cambia** la obligación del `implementer` de dejar toda la suite verde en el 🟢 y en el 🔵.
- `agents/orchestrator.md`:
  - En el paso 3 del ciclo ("lanzas en paralelo los revisores"), el encargo al `test-reviewer` incluye la cobertura global de referencia tomada de la bitácora.
  - En el paso 4 (aprobación), la línea de bitácora incluye la cobertura global y los tiempos que informó el `test-reviewer`.
- `CHANGELOG.md`: entrada en `## [Sin publicar]` → `### Cambiado`.

**Documentación (R-09):**
- `AGENTS.md`, sección "Desarrollo guiado por pruebas (TDD)", paso 3: una frase que diga que el `test-reviewer` corre la suite completa una sola vez, en `HEAD` y con cobertura. Se cita `T-12` sin copiar el procedimiento.
- `README.md`: sin cambios de documentación. El README no describe el procedimiento interno de los revisores; "Cómo trabaja el harness" ya remite a `AGENTS.md`.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Tipos exigidos: ninguno. Se corre la suite existente (`.venv/bin/python -m pytest`) para confirmar que nada se rompió.
- Crítica: no.

**Cómo lo comprobamos:**
- Leer `agents/test-reviewer.md` y contar las corridas de la suite completa en una etapa normal (🔴, 🟢, sin 🔵): debe haber exactamente una, en `HEAD`.
- Recorrer a mano el caso `statusline-E1` con revisión: el 🟢 `130a0b1` tiene commits de código después, así que se verifica con las pruebas de `440cd4d`. El 🟢 `99d1bce` es el último, así que lo cubre la corrida de `HEAD`.
- `grep -n "Tiempos" agents/test-reviewer.md` → aparece en el formato de respuesta.
- `grep -n "toda la suite" skills/testing-standards/SKILL.md` → la obligación del 🟢 y del 🔵 sigue escrita.
- `.venv/bin/python -m pytest` → todo verde.

**Lista para aprobar cuando:**
- `agents/test-reviewer.md` exige **una sola** corrida completa de la suite por revisión, en `HEAD` y con cobertura. Esa misma corrida da el verde de `HEAD`, la cobertura sobre el diff y la cobertura global. No queda ninguna instrucción de correr la suite completa en el 🟢 ni en la base.
- Dice que esa corrida se hace en el repo del usuario solo si `git status --porcelain` muestra únicamente `docs/plans/`; si no, se hace sobre `HEAD` extraído al scratchpad.
- Dice cuándo la corrida de `HEAD` vale como verde de un 🟢 (sin cambios de código ni de pruebas después) y, si no, que se corren solo las pruebas de su 🔴 en el 🟢 extraído.
- El paso del rojo sigue igual: solo las pruebas nuevas, en carpeta extraída y con la comprobación del origen del código.
- La cobertura global de referencia sale de la bitácora y no se corre la suite en la base (o lo que decida el usuario en ❓ 1).
- El formato de respuesta tiene la sección `## Tiempos`, con un tiempo por paso y el total.
- `T-12` ("Cómo se verifica" y "Refactor puro") es coherente con el agente, y la obligación del `implementer` de dejar la suite verde en el 🟢 y en el 🔵 no cambió.
- `agents/orchestrator.md` pasa la cobertura de referencia al `test-reviewer` y anota cobertura y tiempos en la bitácora.
- Documentación al día: `AGENTS.md` (sección TDD, paso 3) menciona la corrida única. `README.md` queda sin cambios, con el motivo de arriba.
- `CHANGELOG.md` tiene la entrada en `[Sin publicar]`; `plugin.json` no cambia.
- Un único commit `docs(revision-pruebas-agil-E1): …` por iteración; `pytest` sigue verde.

### Etapa 2 — Reutilizar dependencias en las carpetas extraídas
**Estado:** ✅ Aprobada

**Depende de:** etapa 1 (después de ella, las carpetas extraídas que quedan son el 🔴, el 🟢 cuando hace falta y la copia de mutación).

**Qué vamos a hacer:** reemplazamos "restaura las dependencias con el gestor del proyecto" por una regla agnóstica al lenguaje: **reutilizar antes que reinstalar**, sin modificar el repo del usuario.

1. **Condición para reutilizar:** los manifiestos y lockfiles del commit extraído son iguales a los de `HEAD`. Se comprueba con `git diff --quiet <sha> HEAD -- <lockfiles>`. Si cambiaron (el 🔴 agregó una dependencia de pruebas, por ejemplo), no se reutiliza: se instala dentro del scratchpad en modo offline primero.
2. **Dependencias que viven dentro del repo** (`node_modules`, `.venv`, `vendor/` sin versionar):
   - Python, como hoy: se usa el `.venv` del repo por ruta absoluta.
   - Node: se crea un enlace simbólico `ln -s <repo>/node_modules <WORK>/node_modules`. En monorepos, uno por paquete que lo tenga.
   - Por el enlace nunca se instala, borra ni actualiza nada: nada de `npm install`/`ci` en una carpeta con enlace. Las escrituras de caché de las herramientas (`node_modules/.cache`, `node_modules/.vite`) se aceptan, igual que los reportes de cobertura. Cuando la herramienta lo permite, la caché se manda al scratchpad (por ejemplo, `jest --cacheDirectory`).
3. **Dependencias en cachés globales del usuario**, fuera del repo. Se restaura en el scratchpad en modo offline, lo que toma segundos:
   - .NET: `dotnet restore` sobre `~/.nuget/packages`. No se enlazan `bin/` ni `obj/`, porque guardan rutas absolutas.
   - Maven: `mvn -o`. Gradle: `--offline`.
   - Go: caché de módulos con `GOFLAGS=-mod=mod GOPROXY=off`.
   - Node con lockfile distinto: `npm ci --prefer-offline --no-audit --no-fund`, o `pnpm install --offline --frozen-lockfile`.
   - Solo si falla el modo offline, se permite la restauración normal dentro del scratchpad.
4. **La comprobación del origen del código sigue siendo obligatoria:** el código bajo prueba debe resolverse dentro de `$WORK`, no a través del enlace. Si el enlace hace que el código se resuelva fuera de `$WORK`, se descarta el enlace y se usa el paso 3.
5. Si nada de lo anterior funciona, se aplica la regla actual: la confianza baja de 0.7.

**Archivos que se tocan:**
- `agents/test-reviewer.md`, sección 0, viñeta "Otros lenguajes (TS, Java, Go, C#)": se reemplaza por la regla de reutilización, con una tabla corta por ecosistema (Python, Node, .NET, Java, Go). "Limpieza" aclara que se borra el **enlace**, nunca su destino: `rm <WORK>/node_modules`, sin `-r`, o `unlink`.
- `skills/testing-standards/SKILL.md`, `T-11`: una línea en "Nunca sobre el archivo real del repo" dice que la copia de mutación reutiliza las dependencias con el mismo procedimiento (remite a `agents/test-reviewer.md`).
- `CHANGELOG.md`: entrada en `[Sin publicar]` → `### Cambiado`.

**Documentación (R-09):**
- `AGENTS.md`: sin cambios de documentación. Es un detalle del procedimiento interno del `test-reviewer`, que ya está en su prompt, y `AGENTS.md` no lo describe.
- `README.md`: sin cambios de documentación, por el mismo motivo.

**Pruebas:**
- TDD: no (solo prompts y documentación).
- Tipos exigidos: ninguno. Se corre la suite existente.
- Crítica: no.

**Cómo lo comprobamos:**
- Leer la tabla por ecosistema: cada fila dice qué se reutiliza, cómo y qué hacer si el lockfile cambió.
- Recorrer a mano un caso TS: el 🔴 no toca `package-lock.json`, así que se crea el enlace a `node_modules`, se verifica que el módulo bajo prueba resuelve en `$WORK` y se corre el archivo nuevo. En la limpieza se borra solo el enlace.
- `grep -n "npm ci" agents/test-reviewer.md` → solo aparece como alternativa cuando el lockfile cambió.
- `.venv/bin/python -m pytest` → todo verde.

**Lista para aprobar cuando:**
- `agents/test-reviewer.md` exige reutilizar dependencias antes que reinstalarlas, con la condición de lockfiles iguales (`git diff --quiet <sha> HEAD -- <lockfiles>`).
- Hay una instrucción concreta para Python, Node, .NET, Java (Maven y Gradle) y Go.
- Prohíbe instalar, borrar o actualizar paquetes a través de un enlace al repo del usuario, y la limpieza borra solo el enlace.
- Indica el modo offline como primera opción cuando hay que restaurar, y la restauración normal en el scratchpad solo como respaldo.
- La comprobación del origen del código sigue siendo obligatoria e incluye el caso en que un enlace hace que el código se resuelva fuera de `$WORK`.
- `T-11` remite al mismo procedimiento para la copia de mutación.
- Documentación al día: sin cambios en `AGENTS.md` ni en `README.md`, con el motivo anotado arriba.
- `CHANGELOG.md` tiene la entrada en `[Sin publicar]`. Un único commit `docs(revision-pruebas-agil-E2): …` por iteración; `pytest` sigue verde.

### Etapa 3 — El reviewer no repite las pruebas y la re-revisión se acota; versión 0.7.0
**Estado:** ✅ Aprobada

**Depende de:** etapa 1 (el `reviewer` deja las pruebas porque la corrida única del `test-reviewer` las cubre).

**Qué vamos a hacer:** dos cambios en el flujo de revisión y el cierre de versión.

1. **El `reviewer` no corre la suite cuando participa el `test-reviewer`.**
   - Corre solo verificaciones que no escriben salidas de compilación en el repo: linter, formato en modo verificación, type-check sin emitir (`ruff`, `eslint`, `tsc --noEmit`, `mypy`, `go vet`, `dotnet format --verify-no-changes`).
   - No corre `dotnet build`, `mvn compile`, `npm run build` ni nada que escriba en `bin/`, `obj/`, `target/` o `dist/`. Ajustamos así tu propuesta ("linter/type-check/build"): si el `reviewer` compila en el repo mientras el `test-reviewer` corre las pruebas ahí mismo, chocan en las mismas carpetas, sobre todo en .NET y Java. Que las pruebas pasen ya demuestra que el código compila (ver ❓ 2 para los builds que las pruebas no cubren).
   - No bajar la confianza por no haber corrido las pruebas: las cubre el `test-reviewer`.
   - Si la etapa no tiene código y no participa el `test-reviewer`, conserva su comportamiento actual (corre la suite, el linter y el build).
2. **Re-revisión acotada tras un rechazo.**
   - El orquestador guarda, para cada revisor, sus observaciones y el `HEAD` que revisó (el "último SHA revisado").
   - En la siguiente ronda le pasa a cada revisor:
     - el SHA base, como siempre;
     - el último SHA revisado;
     - sus propias observaciones;
     - las observaciones combinadas de todos los revisores, marcadas por autor.
   - El revisor:
     - revisa completo el diff incremental `<ultimo>..HEAD` (todas sus reglas, sobre esas líneas);
     - verifica una por una sus observaciones anteriores;
     - vuelve a comprobar los criterios de "Lista para aprobar" que tocan los archivos cambiados.
   - Amplía a revisión completa de `<base>..HEAD` solo si el diff incremental toca archivos que no aparecen en ninguna de las observaciones combinadas, o si cambió el plan. Ajustamos tu propuesta en esto: usamos las observaciones **combinadas** y no solo las propias, porque si no, el `reviewer` ampliaría la revisión cada vez que se corrige algo que pidió el `test-reviewer`.
   - El `test-reviewer`, en la re-revisión:
     - no repite la evidencia TDD de los commits originales;
     - verifica el rojo de cada commit `revisión <k>:` que lo tenga;
     - hace de nuevo la corrida única de `HEAD` con cobertura, porque el código cambió.
   - Un revisor que había aprobado también recibe el último SHA revisado y verifica solo los commits nuevos.
   - El veredicto final sigue cubriendo `<base>..HEAD`.
   - El límite de 3 rechazos no cambia.
3. **Versión:** `0.6.0` → `0.7.0`. `[Sin publicar]` pasa a `## [0.7.0] - <fecha>`.

**Archivos que se tocan:**
- `agents/reviewer.md`:
  - Sección 1: la viñeta "El sistema sigue funcionando" pasa a ser condicional (punto 1).
  - "Reglas de uso de herramientas": refleja qué puede ejecutar en cada caso.
  - Calibración, fila 0.90: "los tests o el build corrieron bien" no se exige cuando participa el `test-reviewer`.
  - Nueva sección "Re-revisión tras un rechazo".
- `agents/test-reviewer.md`: nueva sección "Re-revisión tras un rechazo" (punto 2, lo propio del `test-reviewer`) y, después de la corrida única, la regla de la decisión 2: si el plan exige como criterio un build que las pruebas no cubren (por ejemplo, el bundle de un frontend), lo corre el `test-reviewer` en secuencia, justo después de su corrida única.
- `agents/orchestrator.md`:
  - Paso 3 del ciclo: el encargo dice si participa el `test-reviewer`, para que el `reviewer` sepa si corre pruebas.
  - Paso 4, rama "RECHAZADA": guarda las observaciones y el último SHA revisado de cada revisor y los entrega en la siguiente ronda.
  - Sección "Revisión": una línea sobre quién corre las pruebas, y "verde con la suite pasando" se ajusta a la corrida única en `HEAD` (menor de la etapa 1, `agents/orchestrator.md:104`).
- `AGENTS.md`:
  - Catálogo: en la columna "Herramientas" del `reviewer`, "(lectura + tests/linter)" pasa a "(lectura + linter/type-check; tests solo si no participa el `test-reviewer`)".
  - "Contrato de veredicto": la frase "Al invocar a los revisores…" agrega que, tras un rechazo, también reciben sus observaciones anteriores y el último SHA revisado, y que el veredicto sigue cubriendo `<base>..HEAD`.
- `CHANGELOG.md`: mueve `[Sin publicar]` a `## [0.7.0] - <fecha>`, con `### Cambiado` (las tres mejoras).
- `.claude-plugin/plugin.json`: `version` `0.6.0` → `0.7.0`.

**Documentación (R-09):**
- `AGENTS.md`: catálogo (fila del `reviewer`) y "Contrato de veredicto" (re-revisión).
- `README.md`: sin cambios de documentación. El README no describe el ciclo de revisión ni los agentes uno a uno, y la versión vive en `plugin.json` y `CHANGELOG.md`.

**Pruebas:**
- TDD: no (solo prompts, documentación y versión).
- Tipos exigidos: ninguno. Se corre la suite existente (la `0.7.0` sigue el formato que valida `check_plugin_update.py`).
- Crítica: no.

**Cómo lo comprobamos:**
- Recorrer a mano tres casos:
  - Etapa con código: el `reviewer` corre solo linter y type-check, y no baja la confianza por eso.
  - Etapa sin código: el `reviewer` corre `pytest`, como hoy.
  - Re-revisión de `statusline-E1`: con último SHA revisado `130a0b1`, el diff incremental son `0ef5531` y `99d1bce`. Si solo tocan archivos citados en las observaciones, no se amplía la revisión.
- `grep -n "último SHA revisado" agents/*.md AGENTS.md` → aparece en el orquestador, en ambos revisores y en `AGENTS.md`.
- `grep -n '"version"' .claude-plugin/plugin.json` → `0.7.0`. `CHANGELOG.md` tiene `## [0.7.0]` y `[Sin publicar]` quedó vacío.
- `.venv/bin/python -m pytest` → todo verde.

**Lista para aprobar cuando:**
- `agents/reviewer.md` dice que, si participa el `test-reviewer`, no corre la suite de pruebas ni comandos que escriban salidas de compilación en el repo, solo linter, formato o type-check sin emitir, y que eso no baja su confianza.
- Dice también que, si la etapa no tiene código y no participa el `test-reviewer`, se comporta como hoy.
- `agents/orchestrator.md` le indica al `reviewer` si participa el `test-reviewer`, guarda las observaciones y el último SHA revisado de cada revisor tras un rechazo y los entrega en la siguiente ronda, junto con las observaciones combinadas.
- Ambos revisores tienen la sección "Re-revisión tras un rechazo":
  - diff incremental `<ultimo>..HEAD` revisado completo y verificación de cada observación anterior;
  - ampliación a `<base>..HEAD` si se tocan archivos fuera de las observaciones combinadas o cambió el plan;
  - veredicto final sobre `<base>..HEAD`.
- `agents/test-reviewer.md` dice que, si el plan exige un build que las pruebas no cubren, lo corre él en secuencia tras su corrida única (decisión 2).
- En la re-revisión, el `test-reviewer` no repite la evidencia TDD de los commits originales, verifica el rojo de los commits `revisión <k>:` y hace la corrida única de `HEAD` con cobertura.
- Documentación al día: `AGENTS.md` refleja el cambio en la fila del `reviewer` y en "Contrato de veredicto". `README.md` queda sin cambios, con el motivo de arriba.
- `.claude-plugin/plugin.json` dice `0.7.0` y `CHANGELOG.md` tiene `## [0.7.0] - <fecha>` con las tres mejoras; `[Sin publicar]` quedó vacío.
- Un único commit `docs(revision-pruebas-agil-E3): …` por iteración; `pytest` sigue verde.

## Riesgos y cosas a vigilar
- **Correr en el repo del usuario con archivos sin commit:** la corrida no representaría `HEAD`. Para evitarlo, se comprueba antes `git status --porcelain`; si muestra algo fuera de `docs/plans/`, se extrae `HEAD`. Los archivos ignorados (por ejemplo, `bin/` viejo) pueden influir, pero las herramientas de build los regeneran.
- **Un 🟢 intermedio que rompía otras pruebas y una revisión posterior que lo arregló:** con la verificación mínima no se detecta. Lo aceptamos: el estado aprobado es `HEAD` y ahí corre la suite completa. Además, `T-12` sigue obligando al `implementer` a dejar la suite verde en cada 🟢.
- **Enlaces a `node_modules` que hacen que el código se resuelva desde el repo del usuario:** la comprobación del origen del código sigue siendo obligatoria. Si el código se resuelve fuera de `$WORK`, se descarta el enlace.
- **Borrar por error el `node_modules` del usuario al limpiar:** la limpieza borra solo el enlace (`rm` sin `-r` o `unlink`) y el procedimiento lo dice de forma explícita.
- **Re-revisión que deja pasar un efecto lateral:** el diff incremental se revisa completo con todas las reglas, y se amplía la revisión si toca archivos no observados. El `test-reviewer` corre siempre la suite completa en `HEAD`.
- **Que los tiempos no bajen lo esperado:** la sección `## Tiempos` y la línea en la bitácora permiten medirlo en el próximo proyecto real y ajustar.

## ✅ Decisiones (confirmadas por el usuario el 2026-11-15: se adoptan ambas recomendaciones)
1. **Cobertura global "antes" de la etapa (`T-01`).** Hoy, compararla puede costar una corrida extra de la suite en la base. **Recomendación:** el orquestador anota la cobertura global en la bitácora al aprobar cada etapa, y la etapa siguiente la usa como referencia. En la **primera etapa con código** de un plan no hay número: el `test-reviewer` la mide una vez en la base, extraída al scratchpad. Es una corrida extra por plan, no por etapa. Alternativa más rápida: en esa primera etapa se omite la comparación y se informa como "no medida" sin bajar la confianza. Sería menos rigurosa.
2. **Builds que las pruebas no cubren** (por ejemplo, el bundle de producción de un frontend). Con la etapa 3, nadie los ejecutaría cuando participa el `test-reviewer`. **Recomendación:** si el plan lo exige como criterio, lo corre el `test-reviewer` después de su corrida única, en secuencia. Así todo lo que escribe en el repo lo hace un solo agente y no hay choques. Alternativa: el `reviewer` lo corre sobre una extracción en su scratchpad, pero hoy el `reviewer` no tiene permiso de escritura.

## Fuera de alcance
- Cambiar lo que se exige (umbrales de cobertura, rojo válido, mutación, carga) o las obligaciones del `implementer` en `T-12`.
- Acelerar las corridas propias del `implementer`.
- Paralelizar pasos dentro del `test-reviewer` (por ejemplo, el rojo y `HEAD` en segundo plano).
- Scripts o hooks nuevos que automaticen el procedimiento.
- Pruebas automáticas sobre el contenido de los Markdown.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- SHA base de la etapa 1: `f5cf277` (commit del plan inicial).
- Etapa 1 ✅ aprobada (reviewer APROBADA 0.88; commit `5b1ccd4`). Menores:
  - `agents/test-reviewer.md:55`: "Es la única vez que corres la suite completa" debe decir "salvo la excepción de la sección 2". → se corrige en la etapa 2 (commit con ámbito `revision-pruebas-agil-E1`).
  - `agents/test-reviewer.md:59-60`: el verde mínimo debe tratar como código cualquier cambio posterior que no sea documentación (por ejemplo, `pyproject.toml`). → se corrige en la etapa 2 (ámbito `revision-pruebas-agil-E1`).
  - `agents/orchestrator.md:104`: "verde con la suite pasando" → se ajusta en la etapa 3.
  - Decisión 2 (builds no cubiertos por pruebas) faltaba en la etapa 3 → agregada al plan.
- SHA base de la etapa 2: `539ac51`.
- Etapa 2: rechazo 1 (reviewer RECHAZADA 0.82: comandos offline de pip y .NET inválidos, más 6 menores); corregido en `b4d7406`.
- Etapa 2 ✅ aprobada (reviewer APROBADA 0.85, re-revisión acotada a `ca0e5e7..HEAD`; commits `ca0e5e7`, `b4d7406`; menores E1 corregidos en `c2edf22`). Sin menores pendientes. Duda: comandos de Node, .NET, Java y Go revisados sin ejecutar (no hay proyectos de esos ecosistemas en el repo).
- SHA base de la etapa 3: `7b951d6`.
- Etapa 3 ✅ aprobada (reviewer APROBADA 0.88; commit `71ffd8d`; incluye revisión de coherencia global del plan). Menores pendientes:
  - `agents/reviewer.md:36-38`: falta regla por defecto si el orquestador no indica si participa el `test-reviewer`, o si hay código y no participa.
  - `agents/reviewer.md:62` y `agents/test-reviewer.md:129`: "si cambió el plan" debe referirse al contenido o criterios de la etapa, no a marcas de estado ni bitácora.
  - `agents/test-reviewer.md:101`: si la salida del build no cubierto por pruebas (por ejemplo `dist/`) no está en `.gitignore`, correrlo sobre `HEAD` extraído al scratchpad.
- Menores de la etapa 3 corregidos en `a56341d` (reviewer APROBADA 0.90, re-revisión acotada a `c11b067..HEAD`). Queda un menor de redacción: `agents/reviewer.md:40` podría decir "como en una etapa sin código" en vez de "como en el caso anterior".
- Menor de redacción de `agents/reviewer.md:40` corregido (remite al caso "etapa sin código").
