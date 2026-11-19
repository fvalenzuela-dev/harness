# Harness

Harness para Claude Code: un conjunto de **agentes, sub-agentes, skills y hooks** que se montan sobre Claude para darle flujos de trabajo propios, reproducibles y compartibles con el equipo.

> Estado: **en diseño**. Este documento se irá actualizando a medida que definamos las piezas.

## Objetivo

- Encapsular conocimiento y procesos del equipo en componentes reutilizables.
- Orquestar tareas complejas mediante un agente principal que delega en sub-agentes especializados.
- Automatizar controles (validaciones, formato, seguridad, trazabilidad) con hooks que ejecuta el harness, no el modelo.
- Distribuirlo como plugin de Claude Code para instalarlo en cualquier proyecto.

## Componentes

| Componente | Qué es | Dónde vive |
|---|---|---|
| **Agentes** | Roles con prompt de sistema, herramientas y modelo propios. Pueden invocarse como sub-agentes desde el agente principal. | `agents/*.md` |
| **Skills** | Paquetes de instrucciones (+ scripts/recursos opcionales) que Claude carga cuando la tarea lo requiere. | `skills/<nombre>/SKILL.md` |
| **Hooks** | Comandos que el harness ejecuta en eventos del ciclo de vida (`PreToolUse`, `PostToolUse`, `Stop`, `SessionStart`, …). | `hooks/hooks.json` + `hooks/scripts/` |
| **Comandos** | Slash commands (`/algo`) que disparan flujos concretos. | `commands/*.md` |

Ver [AGENTS.md](./AGENTS.md) para el catálogo y las convenciones de agentes.

## Cómo trabaja el harness

El código se desarrolla con **TDD estricto** (`T-12` en `testing-standards`): primero se commitean las pruebas en rojo y luego el código en verde, con un ámbito `<TICKET>-E<N>` por etapa. Los revisores comprueban esa evidencia en el historial de git. Si el proyecto aún no es un repo git, el orquestador propone crear uno local, que nace en la rama de trabajo; no hace falta un remoto para seguir el flujo (sin él no hay push ni PR). Ver [AGENTS.md → TDD](./AGENTS.md#desarrollo-guiado-por-pruebas-tdd).

Cada plan deja un reporte en `~/.harness/telemetria/<proyecto>/<yyyymmdd>_<plan>.md` (fuera del repo, nunca se commitea) con los tiempos, los tokens por agente, los rechazos y las fricciones de cada etapa, y agrega una línea por medición a `eventos.jsonl` de esa carpeta para analizar todos los proyectos juntos. Para cambiar la carpeta, define `HARNESS_TELEMETRY_DIR`, por ejemplo en `env` de `~/.claude/settings.json`: `{"env": {"HARNESS_TELEMETRY_DIR": "/ruta/telemetria"}}`. La primera escritura fuera del proyecto puede pedir permiso. Ver [AGENTS.md → Skills compartidas](./AGENTS.md#skills-compartidas).

Cada cambio deja `README.md` y `AGENTS.md` al día en la misma etapa (regla `R-09`). Ver [AGENTS.md → Documentación viva](./AGENTS.md#documentación-viva).

## Estructura propuesta

```
harness/
├── .claude-plugin/
│   ├── plugin.json        # Manifiesto del plugin (nombre, versión, descripción)
│   └── marketplace.json   # Catálogo para instalarlo desde git
├── settings.json          # Define al orchestrator como agente principal
├── agents/                # Definiciones de agentes y sub-agentes
├── skills/                # Una carpeta por skill, con su SKILL.md
├── hooks/
│   ├── hooks.json         # Registro de hooks por evento
│   └── scripts/           # Scripts que ejecutan los hooks
├── commands/              # Slash commands
├── statusline/            # Status line del harness y su instalador
├── docs/                  # Decisiones de diseño, diagramas, notas
├── AGENTS.md
└── README.md
```

## Seguridad

El harness bloquea, mediante hooks, el acceso de los agentes a archivos con secretos (`.env`, `web.config`, llaves, credenciales…) y a cualquier base de datos que no sea SQLite local. Detalle en [AGENTS.md → Reglas de seguridad](./AGENTS.md#reglas-de-seguridad-obligatorias-aplicadas-por-hooks).

La regla `S-04` impide que los agentes hagan merge hacia una rama protegida (`main`, `master`, `develop` y `qa` por defecto): bloquea el merge y el pull que traigan otra rama hacia ellas (actualizarlas desde su propia copia remota sí se permite), el push hacia ellas y el merge de PR/MR por CLI, API o MCP. Los agentes sí pueden hacer push de ramas de trabajo y abrir PR/MR. Para cambiar la lista, define `HARNESS_PROTECTED_BRANCHES` (nombres separados por comas; reemplaza la lista por defecto), por ejemplo en `.claude/settings.json`:

```json
{
  "env": {
    "HARNESS_PROTECTED_BRANCHES": "main,develop,release/*"
  }
}
```

`S-04` es una red contra accidentes, no una barrera contra evasiones: se recomienda activar también la protección de ramas en GitHub o GitLab. Límites conocidos en [AGENTS.md](./AGENTS.md).

Requisito: `python3` (3.9 o superior) disponible en el `PATH`.

## Instalación

Este repositorio es a la vez el **plugin** (`.claude-plugin/plugin.json`) y su **marketplace** (`.claude-plugin/marketplace.json`). Al instalarlo con scope `user` (el valor por defecto), queda disponible en **todos los proyectos** de esa persona.

### Para cada persona del equipo

Requisitos: Claude Code instalado, `python3` en el `PATH` y acceso de lectura al repositorio git.

```bash
claude plugin install harness --marketplace <url-del-repositorio-git>
```

O desde dentro de Claude Code:

```
/plugin marketplace add <url-del-repositorio-git>
/plugin install harness@harness-marketplace
```

Al abrir Claude Code en cualquier proyecto, el agente principal es el `orchestrator` (lo define el `settings.json` del plugin).

### Status line (opcional)

El harness trae una status line que muestra modelo, carpeta, rama, uso del contexto, gasto de la sesión y los límites de uso de 5 horas y 7 días, con el tiempo que falta para cada reinicio:

```
✨ Opus │ 📁 harness │ 🌿 main │ 🧠 42% │ 💰 $1.50 │ ⏳ 5h 12% ↻ 2h 10m │ 📅 7d 56% ↻ 3d 4h
```

Para activarla, ejecutar en Claude Code:

```
/harness:statusline
```

- Copia el script a `~/.claude/harness-statusline.sh` y apunta `statusLine` de `~/.claude/settings.json` a esa copia, así una actualización del plugin no rompe la configuración.
- Si ya hay otra status line, pregunta antes de reemplazarla.
- Requiere `jq`.
- Al actualizar el plugin, volver a ejecutar `/harness:statusline` para tomar la versión nueva del script.

### Actualizar

```bash
claude plugin marketplace update harness-marketplace
claude plugin update harness@harness-marketplace
```

Ejecutar `/reload-plugins` o reiniciar Claude Code para aplicar los cambios.

#### Aviso de actualización

Al abrir Claude Code (evento `SessionStart`, solo al iniciar la sesión), el harness revisa en GitHub si hay una versión más nueva del plugin. Si la hay, muestra este aviso en pantalla:

```
Hay una actualización del harness disponible: 0.1.0 → 0.2.0. Para instalarla: /plugin marketplace update harness-marketplace y luego /plugin update harness@harness-marketplace. Luego ejecute /reload-plugins o reinicie Claude Code.
```

Cómo funciona:

- Consulta GitHub como máximo **una vez al día**. El resultado se guarda en `${CLAUDE_PLUGIN_DATA}/update-check.json`; mientras haya una versión mayor en la caché, el aviso se repite en cada inicio sin volver a consultar la red.
- Usa las credenciales git que ya tiene la persona, a través del remoto del clon del marketplace. Funciona con repositorios privados y no guarda ni lee tokens.
- Si algo falla (sin red, sin permisos, sin `git`), queda en silencio: no muestra errores ni bloquea la sesión. Tiene un plazo total de 8 segundos.
- **Nunca actualiza por sí solo**: la persona decide si ejecuta los comandos del aviso.

Para forzar una nueva consulta, o si algo no funciona, se puede borrar `update-check.json` y, si hace falta, la carpeta `update-check-repo`, ambos dentro de la carpeta de datos del plugin (`CLAUDE_PLUGIN_DATA`, normalmente bajo `~/.claude/plugins/data/`). Se vuelven a crear solos en la siguiente consulta.

> Quien tenga instalada la **0.1.0** no recibirá el aviso de la **0.2.0**, porque el hook llega justamente en esa versión. Hay que avisarle una sola vez por fuera (chat, correo) para que actualice a mano con los comandos de arriba. Desde la 0.2.0 en adelante el aviso es automático.

### Probar cambios locales (para quien mantiene el harness)

```bash
claude --plugin-dir /ruta/a/harness
```

Carga la versión de la carpeta solo para esa sesión, sin instalarla.

### Publicar una versión (para quien mantiene el harness)

Claude Code solo detecta una actualización si cambia el campo `version` de `.claude-plugin/plugin.json`. Sin subirla no hay aviso ni actualización.

1. Subir `version` en `.claude-plugin/plugin.json` siguiendo [SemVer](https://semver.org/lang/es/): PARCHE para correcciones, MENOR para funcionalidad nueva, MAYOR para cambios incompatibles. El hook solo acepta el formato `MAYOR.MENOR.PARCHE` con enteros (sin pre-releases como `1.0.0-beta`).
2. Registrar el cambio en [CHANGELOG.md](./CHANGELOG.md): pasar lo de `[Sin publicar]` a una sección `[X.Y.Z] - AAAA-MM-DD`.
3. Una persona hace el merge del PR a `main` (los agentes pueden abrir el PR, pero no mergear).

### Pruebas (para quien mantiene el harness)

Las pruebas del hook de actualización usan `pytest`; las dependencias de desarrollo están en `requirements-dev.txt` (el hook en sí solo usa la librería estándar).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest --cov=hooks/scripts --cov-branch --cov-report=xml
.venv/bin/diff-cover coverage.xml --compare-branch=main --fail-under=80
```

El último comando exige al menos 80 % de cobertura sobre las líneas cambiadas respecto a `main`.

## Roadmap

- [x] Definir el agente orquestador y su contrato con los sub-agentes
- [x] Definir el primer set de sub-agentes
- [x] Crear las primeras skills (`coding-standards`, `testing-standards`)
- [x] Hooks de seguridad (secretos y bases de datos)
- [x] Crear `plugin.json`
- [x] Probar la carga local (agentes, skills, hooks y orchestrator como agente principal)
- [x] Aviso de actualización del plugin (FV_02)
- [ ] Publicar el repositorio git e instalarlo en el equipo
- [ ] Prueba de punta a punta con un ticket de ejemplo
- [ ] Hooks para hacer cumplir solo lectura (explorer, reviewers) y escritura solo en `docs/plans/` (planner)
- [ ] Documentar convenciones de contribución
- [x] TDD estricto (`T-12`) y política de git: hook `S-04` de ramas protegidas (FV_03)
- [ ] (futuro) Pulir `S-04`: textos de los mensajes de bloqueo (invocación no resuelta, "ninguno" por "no configurado", "auto-merge" vs. "merge automático"), tono usted/tú unificado entre los hooks y ampliar el detector de inglés de las pruebas
- [ ] (futuro) Cuenta o token de los agentes sin permiso de merge en el servidor (defensa en profundidad para `S-04`)
- [ ] (futuro) hook que exija tocar una prueba antes de editar código — descartado por ahora por frágil

## Contribuir

1. Cada componente nuevo se documenta en su archivo y se registra en el catálogo correspondiente (`AGENTS.md` para agentes). Todo cambio documentable actualiza `README.md` y `AGENTS.md` (`R-09`).
2. Mantener prompts cortos, específicos y con un único propósito.
3. Probar localmente con `--plugin-dir` antes de integrar.
