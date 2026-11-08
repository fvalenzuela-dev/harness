# FV_02 — Avisar al usuario cuando hay una versión nueva del harness

**Rama sugerida:** `fv_02` (ya creada; equivale a `feature/FV_02-aviso-actualizacion-plugin`)
**Fecha:** 2026-11-07
**Estado:** ✅ Completado (pendiente de commit y publicación)

## ¿Qué queremos lograr?
Al abrir Claude Code, el harness revisa (como máximo una vez al día) si en GitHub hay una versión más nueva del plugin. Si la hay, le muestra al usuario un aviso con los dos comandos para actualizar. El usuario decide; nunca actualizamos solos y nunca bloqueamos ni ensuciamos la sesión si algo falla.

## Lo que sabemos hoy
- La versión instalada vive en `.claude-plugin/plugin.json:3` (`"version": "0.1.0"`). Claude Code solo detecta actualizaciones si este campo sube.
- `.claude-plugin/marketplace.json` no declara versión; el plugin usa `"source": "./"`. La versión manda solo desde `plugin.json`.
- `hooks/hooks.json` solo registra `PreToolUse` (dos scripts de seguridad, `timeout: 10`). No hay hooks `SessionStart`.
- Estilo de referencia: `hooks/scripts/protect_secrets.py` — Python 3.9+, solo librería estándar, docstring de módulo y de cada función, constantes de salida con nombre (`ALLOW_EXIT_CODE`), identificadores en inglés.
- El entorno de quien mantiene el harness tiene **Python 3.9.6** (nada de `X | Y` en tipos ni `match`) y **no tiene pytest instalado**: no existe infraestructura de pruebas en el repo todavía.
- La instalación real deja:
  - Un clon del marketplace en `~/.claude/plugins/marketplaces/harness-marketplace` (**clon superficial**, `origin` = `https://github.com/kuroroluzbell/harness.git`, rama por defecto `main`).
  - `~/.claude/plugins/known_marketplaces.json` con la entrada `harness-marketplace` → `source.repo` y `installLocation`. Es un archivo interno de Claude Code, sin contrato documentado.
  - El plugin en `~/.claude/plugins/cache/harness-marketplace/harness/<version>/` y una carpeta de datos en `~/.claude/plugins/data/` (allí apunta `CLAUDE_PLUGIN_DATA`).
- Variables disponibles en hooks: `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA`, `CLAUDE_PROJECT_DIR`.
- En `SessionStart`, el stdout y `hookSpecificOutput.additionalContext` llegan al contexto de Claude, no necesariamente a la pantalla. `systemMessage` se documenta como "Warning message shown to the user", pero no hay ejemplo confirmado en `SessionStart`. Por eso emitimos **ambos** y lo verificamos a mano (etapa 4).
- Los hooks de seguridad (`S-01`, `S-03`) no afectan a este hook: no toca archivos de secretos ni bases de datos. Igual, no usamos rutas como `.netrc` ni leemos configuración de credenciales: delegamos la autenticación en `git`.

### Decisión: cómo obtenemos la versión remota
**Recomendación: `git fetch` superficial del `HEAD` remoto hacia un repositorio *bare* propio dentro de `${CLAUDE_PLUGIN_DATA}`, y luego `git show FETCH_HEAD:.claude-plugin/plugin.json`.**

Pasos del script:
1. Obtiene la URL del repositorio: `git -C <clon del marketplace> remote get-url origin`. El clon se ubica con `installLocation` de `known_marketplaces.json` y, si falta, con la ruta por defecto `<config>/plugins/marketplaces/harness-marketplace` (`<config>` = `CLAUDE_CONFIG_DIR` o `~/.claude`).
2. Crea una sola vez `${CLAUDE_PLUGIN_DATA}/update-check-repo` con `git init --bare --quiet`.
3. Ejecuta `git fetch --quiet --depth=1 <url> HEAD` dentro de ese repo, con `timeout` de 5 s y entorno no interactivo (`GIT_TERMINAL_PROMPT=0`; `GIT_SSH_COMMAND="ssh -o BatchMode=yes"` solo si el usuario no lo tiene definido).
4. Lee `git show FETCH_HEAD:.claude-plugin/plugin.json` y extrae `version`.

Por qué esta opción:
- **Funciona con repo privado:** usa las mismas credenciales git del usuario (llavero, helper de credenciales o llave SSH) que Claude Code ya usó para clonar el marketplace. Si no hay acceso, falla en silencio.
- **No tocamos el clon de Claude Code:** solo leemos su URL. Hacer `fetch` dentro de él cambiaría sus refs y podría chocar con la actualización automática que Claude Code hace al arrancar (bloqueos `*.lock`).
- **`HEAD` remoto** sigue a la rama por defecto sin escribir `main` a fuego.
- **Barato:** `--depth=1` descarga un solo commit; el repo es pequeño.
- **Persiste entre actualizaciones** porque vive en `CLAUDE_PLUGIN_DATA`.

Descartadas:
- (b) `raw.githubusercontent.com`: falla con repo privado, salvo que manejemos un token, y eso nos mete en terreno de secretos.
- (c) `git ls-remote`: solo devuelve SHAs, no la versión. `git archive --remote` no lo soporta GitHub.
- `gh api`: exige `gh` instalado y autenticado; no está garantizado en cada persona del equipo.
- `git fetch` dentro del clon del marketplace: más simple, pero modifica un directorio que administra Claude Code (ver arriba).

### Otras decisiones de diseño (tomadas en este plan)
- **Caché:** `${CLAUDE_PLUGIN_DATA}/update-check.json` con `{"checked_at": <epoch s>, "remote_version": "0.2.0" | null}`. Registramos también los intentos fallidos (`remote_version: null`) para que, sin red, no reintentemos en cada sesión. Si `checked_at` está en el futuro o el archivo está corrupto, lo tratamos como vencido. Escritura atómica (archivo temporal + `os.replace`).
- **El aviso se repite en cada sesión** mientras la versión remota en caché sea mayor que la instalada, sin volver a consultar la red. Al actualizar, desaparece solo, porque la versión instalada cambia.
- **Sin `CLAUDE_PLUGIN_DATA`** (no debería pasar): silencio, no consultamos. Así respetamos "máximo una vez al día".
- **Matcher `startup`** en `SessionStart`: el aviso aparece al abrir Claude Code, no en cada `/clear`, `resume` o compactación.
- **Formato de versión aceptado:** `MAYOR.MENOR.PARCHE` de enteros. Cualquier otro formato (incluidas pre-releases) se considera inválido → silencio. Mantiene la comparación simple y predecible.

## Etapas

### Etapa 1 — Infraestructura de pruebas y comparación de versiones
**Estado:** ✅ Aprobada

**Qué vamos a hacer:** creamos el script nuevo con la parte pura y sin efectos: leer la versión instalada desde `plugin.json`, convertir una versión `X.Y.Z` en tupla de enteros y decidir si la remota es más nueva. Además dejamos lista la infraestructura de pruebas, que hoy no existe. Todavía no se registra en `hooks.json`, así que nada cambia para el usuario.

**Archivos que se tocan:**
- `hooks/scripts/check_plugin_update.py` (nuevo) — docstring de módulo, constantes y funciones `parse_version(text)` (devuelve tupla o `None`), `is_newer(remote, installed)` y `read_installed_version(plugin_root)` (devuelve `None` si el archivo falta, no es JSON o no trae `version` válida).
- `tests/test_check_plugin_update_version.py` (nuevo) — pruebas unitarias.
- `pytest.ini` (nuevo) — `testpaths = tests` y `pythonpath = hooks/scripts`.
- `requirements-dev.txt` (nuevo) — `pytest`, `pytest-cov`, `diff-cover`. Solo para desarrollo; el hook sigue usando solo librería estándar.
- `.gitignore` — agregamos `.pytest_cache/`, `.coverage`, `coverage.xml`.

**Pruebas:**
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos mínimos: `0.10.0 > 0.9.0`; `1.0.0 > 0.99.99`; iguales → no es más nueva; remota menor → no; entradas inválidas (`""`, `None`, `"1.0"`, `"1.0.0.0"`, `"v1.0.0"`, `"1.a.0"`, `"1.0.0-beta"`, número en vez de texto) → `None`; `plugin.json` inexistente, con JSON roto o sin `version` → `None`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `python3 -m pip install -r requirements-dev.txt` (en un entorno virtual).
- `python3 -m pytest --cov=hooks/scripts --cov-branch --cov-report=xml`
- `diff-cover coverage.xml --compare-branch=main --fail-under=80`

**Lista para aprobar cuando:**
- `python3 -m pytest` pasa en Python 3.9 sin acceso a red.
- `is_newer("0.10.0", "0.9.0")` es verdadero y `is_newer("0.1.0", "0.1.0")` es falso, ambos cubiertos por pruebas.
- Toda versión que no sea `X.Y.Z` de enteros produce `None` y nunca una excepción.
- `check_plugin_update.py` solo importa módulos de la librería estándar y cumple `R-01` a `R-08` (docstrings en inglés, sin literales en comparaciones).
- `hooks/hooks.json` no cambió.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

### Etapa 2 — Caché diaria con reloj inyectable
**Estado:** ✅ Aprobada
**Depende de:** etapa 1 (usa el mismo módulo e infraestructura de pruebas).

**Qué vamos a hacer:** agregamos la lógica que decide si toca consultar la red. Leemos y escribimos `update-check.json` en la carpeta de datos, y decidimos con una función que recibe el "ahora" como parámetro. Así las pruebas controlan el tiempo sin esperar ni depender del reloj real.

**Archivos que se tocan:**
- `hooks/scripts/check_plugin_update.py` — constantes `CACHE_FILE_NAME`, `CHECK_INTERVAL_SECONDS = 86400`; funciones `load_cache(data_dir)`, `save_cache(data_dir, checked_at, remote_version)` (crea la carpeta si no existe, escritura atómica) y `is_check_due(cache, now)`.
- `tests/test_check_plugin_update_cache.py` (nuevo).

**Pruebas:**
- Tipos exigidos: unitarias (con `tmp_path` para el archivo real; sin mocks del sistema de archivos).
- Crítica: no.
- Casos mínimos: sin caché → toca consultar; consulta hace 23 h 59 min → no toca; exactamente 24 h → toca; `checked_at` en el futuro → toca; JSON corrupto, tipo incorrecto o claves faltantes → se trata como sin caché; guardar y volver a leer conserva `remote_version` (incluido `null`); `save_cache` crea la carpeta si no existe; error de escritura (carpeta de solo lectura) → no lanza excepción.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover` de la etapa 1.

**Lista para aprobar cuando:**
- `is_check_due` recibe el tiempo como argumento; ninguna prueba usa `time.sleep` ni el reloj real para decidir (`T-06`).
- Con una consulta registrada hace menos de 24 h, `is_check_due` devuelve falso; con 24 h o más, verdadero.
- Un archivo de caché corrupto nunca provoca una excepción hacia afuera.
- La escritura usa archivo temporal + `os.replace`.
- `hooks/hooks.json` no cambió.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

### Etapa 3 — Consulta de la versión remota vía git
**Estado:** ✅ Aprobada
**Depende de:** etapa 1.

**Qué vamos a hacer:** implementamos la obtención de la versión remota según la decisión de arriba: ubicar el clon del marketplace, leer su URL, hacer `fetch` superficial a un repo *bare* propio en `CLAUDE_PLUGIN_DATA` y leer `plugin.json` desde `FETCH_HEAD`. Cualquier falla (sin `git`, sin red, sin permisos, timeout, JSON inválido) devuelve `None`. El ejecutor de comandos se recibe como parámetro, con `subprocess.run` como valor por defecto, para poder simular el timeout en las pruebas.

**Archivos que se tocan:**
- `hooks/scripts/check_plugin_update.py` — constantes `MARKETPLACE_NAME = "harness-marketplace"`, `GIT_TIMEOUT_SECONDS = 5`, nombre del repo *bare*; funciones `find_marketplace_dir(config_dir)`, `get_repository_url(marketplace_dir, runner)`, `fetch_remote_version(repository_url, data_dir, runner)`.
- `tests/test_check_plugin_update_remote.py` (nuevo).

**Pruebas:**
- Tipos exigidos: unitarias + integración con `git` real contra un repositorio **local** creado en `tmp_path` (un repo con `plugin.json`, clonado como "marketplace" y servido por URL `file://`). Sin red real (`T-06`).
- Crítica: no.
- Casos mínimos:
  - Camino feliz: el repo local tiene versión `0.2.0` → devuelve `"0.2.0"`; una segunda llamada reutiliza el repo *bare* existente.
  - `known_marketplaces.json` ausente, corrupto o sin la entrada → usa la ruta por defecto; si tampoco existe → `None`.
  - Repo remoto sin `plugin.json`, con JSON roto o con versión inválida → `None`.
  - URL inaccesible (`file://` a una ruta inexistente) → `None`.
  - Ejecutor que lanza `subprocess.TimeoutExpired` → `None`.
  - Ejecutor que lanza `FileNotFoundError` (no hay `git`) → `None`.
  - El ejecutor recibe `timeout=5` y un entorno con `GIT_TERMINAL_PROMPT=0`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover`.
- Prueba manual opcional (con red): llamar a `fetch_remote_version` con la URL real y una carpeta temporal; debe devolver la versión publicada en `main`.

**Lista para aprobar cuando:**
- Ningún comando git se ejecuta dentro del clon del marketplace salvo `remote get-url` (solo lectura).
- Todo `fetch` usa `--depth=1`, `timeout` de 5 s y entorno no interactivo; no se sobrescribe un `GIT_SSH_COMMAND` que el usuario ya tenga.
- Ninguna falla escapa como excepción: todas terminan en `None`.
- El código no lee ni menciona archivos de credenciales; la autenticación queda en manos de `git`.
- Las pruebas pasan sin conexión a internet.
- `hooks/hooks.json` no cambió.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

### Etapa 4 — Hook `SessionStart`: unir piezas, emitir el aviso y registrarlo
**Estado:** ✅ Aprobada
**Depende de:** etapas 1, 2 y 3.

**Qué vamos a hacer:** escribimos `main()`, que une todo: lee la versión instalada, decide con la caché si consulta la red, guarda el resultado y, si la remota es mayor, imprime en stdout un JSON con **solo** `systemMessage` (el aviso para el usuario). Se descartó `hookSpecificOutput.additionalContext` porque duplicaba el aviso (ver la Bitácora, decisión del 2026-11-07). Termina **siempre** con código 0, incluso ante una excepción inesperada. Registramos el hook en `hooks.json` sin tocar los `PreToolUse`.

Salida esperada cuando hay actualización:
```json
{
  "systemMessage": "Hay una actualización del harness disponible: 0.1.0 → 0.2.0. Para instalarla: /plugin marketplace update harness-marketplace y luego /plugin update harness@harness-marketplace. Luego ejecute /reload-plugins o reinicie Claude Code."
}
```
Sin actualización o ante cualquier falla: stdout vacío, stderr vacío, código 0.

**Archivos que se tocan:**
- `hooks/scripts/check_plugin_update.py` — plantillas de mensaje como constantes (`R-06`), `build_output(installed, remote)`, `main()` con dependencias inyectables (reloj, ejecutor, variables de entorno) y bloque `if __name__ == "__main__"`. Ignora el JSON de stdin (lo consume sin fallar si viene vacío o inválido).
- `hooks/hooks.json` — nueva clave `SessionStart` con `matcher: "startup"`, comando `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/check_plugin_update.py"` y `timeout: 10` (5 s de git + margen). Actualizamos `description` para mencionar el aviso de actualización.
- `tests/test_check_plugin_update_main.py` (nuevo).

**Pruebas:**
- Tipos exigidos: unitarias de `main()` con dependencias inyectadas + **end-to-end** ejecutando el script con `subprocess` y variables de entorno apuntando a carpetas temporales (`CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA`, `CLAUDE_CONFIG_DIR`) y un marketplace local `file://`. Más una prueba que valida `hooks/hooks.json`.
- Crítica: no.
- Casos mínimos:
  - Remota mayor → stdout es JSON válido con `systemMessage` exactamente igual al texto acordado (con las versiones reales) y sin ninguna otra clave (en particular, sin `hookSpecificOutput`); código 0.
  - Remota igual o menor → stdout vacío; código 0.
  - Caché vigente con versión mayor → avisa **sin** llamar al ejecutor de git.
  - Caché vigente con versión igual a la instalada (el usuario ya actualizó) → no avisa.
  - Caché vencida → consulta y actualiza `checked_at`; consulta fallida → guarda `remote_version: null`, no avisa.
  - Sin `CLAUDE_PLUGIN_DATA` o sin `CLAUDE_PLUGIN_ROOT` → silencio, sin consultar.
  - Excepción inesperada en cualquier paso → silencio, código 0.
  - `hooks.json`: es JSON válido, conserva los dos `PreToolUse` idénticos y registra `SessionStart` con matcher `startup` y `timeout` ≤ 10.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Mismos comandos de pytest y `diff-cover`.
- **Verificación manual obligatoria** (la hace el usuario; el revisor la pide si no hay evidencia):
  1. Copiar el repo a una carpeta temporal y, **solo en la copia**, bajar `version` a `0.0.1` en `.claude-plugin/plugin.json`.
  2. Borrar `update-check.json` de la carpeta de datos que use `--plugin-dir` (hoy `~/.claude/plugins/data/harness-inline/`).
  3. Ejecutar `claude --plugin-dir <copia>` y comprobar que **el usuario ve en pantalla** el aviso `0.0.1 → 0.1.0` (vía `systemMessage`; ✅ confirmado, ver Bitácora).
  4. Cerrar y abrir de nuevo: el aviso sigue apareciendo y no hay consulta nueva (`checked_at` no cambia).
  5. Sin red (wifi apagado) y con la caché borrada: la sesión abre normal, sin errores ni demoras perceptibles más allá del timeout.
  6. Registrar en la bitácora el resultado de cada paso.

**Lista para aprobar cuando:**
- Con versión remota mayor, el script imprime un único JSON que es exactamente `{"systemMessage": <texto acordado>}`, sin `hookSpecificOutput` (decisión registrada en la Bitácora).
- En todos los escenarios de falla el script termina con código 0 y stdout/stderr vacíos.
- Con caché vigente no se ejecuta ningún comando git (comprobado con un ejecutor espía).
- `hooks/hooks.json` mantiene sin cambios los dos `PreToolUse` y agrega `SessionStart` con matcher `startup` y `timeout: 10`.
- La verificación manual (pasos 1 a 5) está hecha y anotada en la bitácora.
- Cobertura sobre el diff ≥ 80 % de líneas y ramas.

Nota: la línea `sys.exit(main())` del bloque `__main__` se ejecuta en las pruebas E2E por subprocess, pero coverage no la mide.

### Etapa 5 — Documentación y CHANGELOG
**Estado:** ✅ Aprobada
**Depende de:** etapa 4.

**Qué vamos a hacer:** documentamos el aviso para quien usa el harness y el proceso de publicación para quien lo mantiene. Creamos `CHANGELOG.md` con una sección "Sin publicar" que describe esta funcionalidad.

**Archivos que se tocan:**
- `README.md` — en "Actualizar": explicamos el aviso automático (una vez al día, silencioso si falla, el usuario decide). Nueva sección "Publicar una versión" (para quien mantiene): subir `version` en `.claude-plugin/plugin.json` siguiendo SemVer, registrar el cambio en `CHANGELOG.md`, hacer merge a `main`; sin subir la versión no hay aviso ni actualización. Agregamos cómo correr las pruebas (`requirements-dev.txt`, pytest, `diff-cover`). Actualizamos el Roadmap.
- `AGENTS.md` — nueva sección corta "Hooks informativos" (o fila en una tabla) con el hook `check_plugin_update.py`: evento `SessionStart`, qué hace, que no bloquea nunca. Se separa de la tabla de seguridad `S-XX`, porque no es una regla de seguridad.
- `CHANGELOG.md` (nuevo) — formato "Keep a Changelog" en español: `## [Sin publicar]` con "Agregado: aviso de actualización al iniciar sesión" y `## [0.1.0]` como versión inicial.

**Pruebas:**
- Tipos exigidos: ninguna automatizada (solo documentación). Las pruebas existentes deben seguir pasando.
- Crítica: no.

**Cómo lo comprobamos:**
- Leer los tres archivos y seguir los comandos documentados en limpio.
- `python3 -m pytest` sigue en verde.

**Lista para aprobar cuando:**
- El README explica qué ve el usuario, con el mismo texto de comandos que imprime el hook.
- El README tiene la sección "Publicar una versión" con los pasos: subir `version`, actualizar `CHANGELOG.md`, merge a `main`.
- El README indica cómo instalar dependencias de desarrollo y correr pruebas y cobertura.
- `AGENTS.md` menciona el hook `SessionStart` sin mezclarlo con las reglas `S-01` a `S-03`.
- `CHANGELOG.md` existe, con `[Sin publicar]` y `[0.1.0]`.
- Ningún archivo de código cambió en esta etapa.

### Etapa 6 — Publicar la versión 0.2.0
**Estado:** ✅ Aprobada
**Depende de:** etapas 1 a 5 aprobadas.

**Qué vamos a hacer:** subimos la versión a `0.2.0` (funcionalidad nueva → sube MENOR) y cerramos el CHANGELOG. Es la etapa que, una vez en `main`, hará que el equipo reciba el aviso... a partir de la siguiente versión, porque quien tiene 0.1.0 no tiene el hook todavía.

**Archivos que se tocan:**
- `.claude-plugin/plugin.json` — `"version": "0.2.0"`.
- `CHANGELOG.md` — `[Sin publicar]` pasa a `## [0.2.0] - <fecha de la etapa>`.

**Pruebas:**
- Tipos exigidos: ninguna nueva. Toda la suite debe pasar. Opcional: verificar que `read_installed_version` sobre el repo real devuelve `"0.2.0"`.
- Crítica: no.

**Cómo lo comprobamos:**
- `python3 -c "import json; print(json.load(open('.claude-plugin/plugin.json'))['version'])"` imprime `0.2.0`.
- `python3 -m pytest` en verde.

**Lista para aprobar cuando:**
- `plugin.json` tiene `"version": "0.2.0"` y sigue siendo JSON válido.
- `CHANGELOG.md` tiene la entrada `[0.2.0]` con fecha y sin sección `[Sin publicar]` con contenido pendiente.
- No hay otros cambios en la etapa.

## Riesgos y cosas a vigilar
- **`systemMessage` podría no mostrarse en `SessionStart`** → ✅ resuelto: la verificación manual confirmó que se muestra; `additionalContext` se quitó (ver Bitácora).
- **`known_marketplaces.json` es interno de Claude Code y puede cambiar de formato** → si no se puede leer, usamos la ruta por defecto; si tampoco hay clon, silencio.
- **El hook podría alargar el arranque** → timeout de git de 5 s, una consulta por día como máximo, timeout del hook de 10 s y matcher `startup`.
- **Un prompt de credenciales colgaría el hook** → `GIT_TERMINAL_PROMPT=0` y `BatchMode=yes` en SSH; el timeout corta cualquier otro caso.
- **Repo *bare* corrupto en la carpeta de datos** → la falla devuelve `None` y se recrea en la siguiente consulta (decisión 2).
- **Quien tiene 0.1.0 no recibirá aviso de la 0.2.0**, porque el hook llega justamente en 0.2.0 → se comunica al equipo por fuera (una sola vez) que actualice a mano.
- **Python 3.9 en máquinas del equipo** → nada de sintaxis de 3.10+; las pruebas se corren con 3.9.

## Decisiones (resueltas por el orquestador con la opción recomendada)
- ✅ **1. Texto del aviso:** se agrega al final "Luego ejecute /reload-plugins o reinicie Claude Code." (la doc oficial confirma `/reload-plugins`). Aplica en la etapa 4.
- ✅ **2. Recuperación del repo *bare* corrupto:** si `git fetch`/`git show` falla y el repo *bare* no es válido (`git rev-parse --git-dir` falla), se borra y se recrea en la siguiente consulta diaria; mientras tanto, silencio. Aplica en la etapa 3, con su prueba.

## Fuera de alcance
- Actualizar el plugin automáticamente.
- Pruebas para los hooks de seguridad existentes (`protect_secrets.py`, `block_remote_databases.py`).
- Soporte de versiones pre-release (`1.0.0-beta`).
- Publicar en GitHub, crear tags o releases (requiere confirmación del usuario).
- Integración continua (CI) para correr las pruebas.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- **2026-11-07 · Etapa 1 ✅ Aprobada** (1.ª vuelta) — reviewer 0.90, test-reviewer 0.95. Menores: (a) `int()` con >4300 dígitos lanza `ValueError` en Python ≥3.11 → acotar regex o cubrir con la captura general de `main()` en etapa 4; (b) `read_installed_version(None)` lanza `TypeError` y JSON patológico puede lanzar `RecursionError` → cubrir en etapa 4; (c) faltan pruebas de `plugin.json` no UTF-8, ruta-directorio y dígitos Unicode; (d) `write_manifest` sin docstring.
- **2026-11-07 · Etapa 2 ✅ Aprobada** (3.ª vuelta) — reviewer 0.92, test-reviewer 0.93. Rechazos: v1 `RecursionError` con JSON anidado y `NaN` que apagaba el aviso para siempre; v2 `OverflowError` de `math.isfinite` con int de ≥309 dígitos. En v3 se cerró la clase completa (`isfinite` solo para float; comparación en vez de resta en `is_check_due`). Menores: (a) `load_cache(None)` lanza `TypeError` → validar `CLAUDE_PLUGIN_DATA` en etapa 4; (b) comportamiento con Python ≥3.11 (límite de dígitos) verificado solo leyendo el código; (c) prueba de chmod con `skipif` para Windows/root (justificado, T-09); (d) línea larga en docstring de `load_cache`.
- **2026-11-07 · Etapa 3 ✅ Aprobada** (1.ª vuelta) — reviewer 0.88, test-reviewer 0.93. Menores: (a) peor caso teórico de 25 s encadenando 5 comandos git (realista ≈5 s) → plazo global en etapa 4; (b) `parse_version` con >4300 dígitos en Python ≥3.11 ahora alcanzable desde datos remotos → acotar regex; (c) `data_dir` relativo o vacío opera en el directorio actual → exigir `CLAUDE_PLUGIN_DATA` absoluto y `--` antes de `bare_dir` en `init`; (d) `GIT_TERMINAL_PROMPT=0` no cubre diálogos gráficos de askpass (los corta el timeout); (e) pruebas de "nunca dentro del clon" podrían verificar `cwd` y rutas dentro de `data_dir`.
- **2026-11-07 · Etapa 4 — verificación manual, paso 2** (usuario): con `claude --plugin-dir` sobre una copia en 0.0.1, el aviso `0.0.1 → 0.1.0` apareció por **ambos canales**: `systemMessage` (visible al abrir, antes de escribir) y `additionalContext` (Claude lo repitió al responder). La caché quedó con `remote_version: "0.1.0"`, lo que confirma la consulta real a GitHub. **Decisión del usuario:** dejar solo `systemMessage` y quitar `additionalContext` para no duplicar el aviso.
- **2026-11-07 · Etapa 4 — vuelta 3** (ajuste: solo `systemMessage`) aprobada por reviewer 0.88 y test-reviewer 0.95. Historial: v1 rechazada por test-reviewer (mutación sin `isabs` sobrevivía); v2 aprobada; v3 por decisión del usuario. Menores: (a) `silence_stream` con descriptor ya cerrado (teórico); (b) línea `__main__` no medida por coverage (documentada). Pendiente: verificación manual pasos 4 (memoria) y 5 (sin red).
- **2026-11-07 · Etapa 4 ✅ Aprobada** — verificación manual: paso 4 (memoria) ✅ el usuario reabrió y `checked_at` no cambió (1794103069), el aviso apareció desde la caché. Paso 5 (sin red) **omitido por decisión del usuario**; queda cubierto solo por pruebas automáticas (git colgado → corte a 5 s con salida vacía; origen inexistente → silencio y `remote_version: null`). Riesgo residual: no se observó en Claude Code real la demora de arranque sin red.
- **2026-11-07 · Etapa 5 ✅ Aprobada** (1.ª vuelta) — reviewer 0.92 (solo documentación; sin test-reviewer). Menores: (a) "Estructura propuesta" del README no lista `tests/`, `CHANGELOG.md`, `pytest.ini`, `requirements-dev.txt`; (b) precisar que el aviso desde caché se repite "durante ese día"; (c) comandos de `.venv` solo para macOS/Linux.
- **2026-11-07 · Etapa 6 ✅ Aprobada** (1.ª vuelta) — reviewer 0.95 (implementada por el orquestador por ser de dos líneas; sin test-reviewer, no hay código). `plugin.json` en 0.2.0, versión declarada solo ahí; CHANGELOG con `[0.2.0] - 2026-11-07`. Pendiente fuera de alcance: commit, push/merge a `main` (requiere confirmación del usuario) y avisar una vez al equipo que tenga 0.1.0.
