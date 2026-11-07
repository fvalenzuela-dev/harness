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
├── docs/                  # Decisiones de diseño, diagramas, notas
├── AGENTS.md
└── README.md
```

## Seguridad

El harness bloquea, mediante hooks, el acceso de los agentes a archivos con secretos (`.env`, `web.config`, llaves, credenciales…) y a cualquier base de datos que no sea SQLite local. Detalle en [AGENTS.md → Reglas de seguridad](./AGENTS.md#reglas-de-seguridad-obligatorias-aplicadas-por-hooks).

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

### Actualizar

```bash
claude plugin marketplace update harness-marketplace
claude plugin update harness@harness-marketplace
```

Reiniciar Claude Code para aplicar los cambios.

### Probar cambios locales (para quien mantiene el harness)

```bash
claude --plugin-dir /ruta/a/harness
```

Carga la versión de la carpeta solo para esa sesión, sin instalarla.

## Roadmap

- [x] Definir el agente orquestador y su contrato con los sub-agentes
- [x] Definir el primer set de sub-agentes
- [x] Crear las primeras skills (`coding-standards`, `testing-standards`)
- [x] Hooks de seguridad (secretos y bases de datos)
- [x] Crear `plugin.json`
- [x] Probar la carga local (agentes, skills, hooks y orchestrator como agente principal)
- [ ] Publicar el repositorio git e instalarlo en el equipo
- [ ] Prueba de punta a punta con un ticket de ejemplo
- [ ] Hooks para hacer cumplir solo lectura (explorer, reviewers) y escritura solo en `docs/plans/` (planner)
- [ ] Documentar convenciones de contribución

## Contribuir

1. Cada componente nuevo se documenta en su archivo y se registra en el catálogo correspondiente (`AGENTS.md` para agentes).
2. Mantener prompts cortos, específicos y con un único propósito.
3. Probar localmente con `--plugin-dir` antes de integrar.
