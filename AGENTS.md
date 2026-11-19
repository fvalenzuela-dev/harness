# AGENTS.md

Catálogo y convenciones de los agentes del harness. Este archivo también sirve como guía para cualquier agente de IA que trabaje sobre este repositorio.

> Estado: **en diseño**. Los agentes listados abajo son una propuesta inicial y se irán ajustando.

## Modelo de orquestación

```
                 ┌──────────────────────┐
  Usuario ─────▶ │  Orquestador (main)  │
                 └──────────┬───────────┘
                            │ delega
        ┌───────────────┬───┴───────────┬───────────────┐
        ▼               ▼               ▼               ▼
   Sub-agente A    Sub-agente B    Sub-agente C        ...
   (explorar)      (planificar)    (implementar)
```

- El **orquestador** recibe la petición, decide el plan y delega.
- Los **sub-agentes** tienen un propósito único, contexto aislado y devuelven un resultado resumido al orquestador.
- Las **skills** aportan conocimiento a cualquiera de ellos; los **hooks** imponen reglas que ningún agente puede saltarse.

## Catálogo

| Agente | Rol | Herramientas | Modelo | Estado |
|---|---|---|---|---|
| [`orchestrator`](./agents/orchestrator.md) | Dev senior + arquitecto + AI engineer + profesor. Entiende la petición, planifica, coordina sub-agentes y responde en español neutro, de forma breve y explicando más solo si se lo piden. Al cerrar un plan deja una retrospectiva con propuestas de mejora en el reporte, sin aplicarlas | Todas | opus | Borrador v1 |
| [`explorer`](./agents/explorer.md) | Investiga código/documentación y devuelve hallazgos con ruta:línea (solo lectura) | Read, Grep, Glob, Bash (lectura) | sonnet | Borrador v1 |
| [`planner`](./agents/planner.md) | Diseña planes por etapas y los guarda en `docs/plans/` (ticket opcional, ver [Identificador de trabajo](#identificador-de-trabajo-ticket)); en cada etapa declara la documentación que cambia (`R-09`) | Read, Grep, Glob, Bash (lectura), Write/Edit (solo `docs/plans/`) | opus | Borrador v1 |
| [`implementer`](./agents/implementer.md) | Implementa una etapa del plan en TDD estricto (pruebas en rojo y código en verde, con commits en la rama de trabajo) o la corrige si vuelve de revisión, aplicando `coding-standards` y `testing-standards` y escribiendo la documentación de la etapa (`R-09`) | Read, Edit, Write, Grep, Glob, Bash | sonnet | Borrador v1 |
| [`reviewer`](./agents/reviewer.md) | Revisor general: verifica que la etapa cumple lo pedido en el plan **y** las reglas de `coding-standards` (citando `R-XX`), incluida la documentación al día (`R-09`). Responde con el contrato de veredicto | Read, Grep, Glob, Bash (lectura + linter/type-check; tests solo si no participa el `test-reviewer`) | opus | Borrador v1 |
| [`test-reviewer`](./agents/test-reviewer.md) | Revisor de pruebas: cobertura ≥ 80 % sobre lo cambiado y calidad real de las pruebas según `testing-standards` (citando `T-XX`) y evidencia TDD en los commits (`T-12`). Responde con el contrato de veredicto | Read, Grep, Glob, Bash (lectura + pruebas, cobertura, mutación, carga local) | sonnet | Borrador v1 |

## Skills compartidas

| Skill | Propósito | La usan |
|---|---|---|
| [`coding-standards`](./skills/coding-standards/SKILL.md) | Reglas de código y de documentación obligatorias (`R-01` a `R-09`, ampliable) | `planner` (define), `implementer` (aplica), `reviewer` (verifica) |
| [`testing-standards`](./skills/testing-standards/SKILL.md) | Reglas de pruebas obligatorias (`T-01` a `T-12`, ampliable): cobertura ≥ 80 % sobre el diff, tipo de prueba según el cambio, calidad, carga, mutación y TDD estricto | `planner` (define), `implementer` (aplica), `test-reviewer` (verifica) |
| [`self-evaluation`](./skills/self-evaluation/SKILL.md) | Medición de tiempos, tokens por agente, rechazos y fricciones de cada etapa y plantilla del reporte, guardado fuera del repo en `$HARNESS_TELEMETRY_DIR/<proyecto>/<yyyymmdd>_<plan>.md` (por defecto `~/.harness/telemetria`), y datos en `eventos.jsonl` | `orchestrator` |

## Identificador de trabajo (`<TICKET>`)

El ticket es **opcional**. En las plantillas, `<TICKET>` vale:

- **Con ticket:** el código tal como lo dio el usuario (por ejemplo `LLT-101`). Plan: `docs/plans/<TICKET>_<descripcion>.md`. Rama: `feature/<TICKET>-<descripcion>`.
- **Sin ticket:** la descripción corta de la tarea en kebab-case (por ejemplo `orquestador-conciso`). Plan: `docs/plans/<descripcion>.md`. Rama: `feature/<descripcion>`.

Nunca se inventa un código de ticket ni se detiene el trabajo por no tenerlo.

## Desarrollo guiado por pruebas (TDD)

Todo código se desarrolla con la regla `T-12` de [`testing-standards`](./skills/testing-standards/SKILL.md): la prueba se escribe primero y debe fallar por la razón correcta.

1. El orquestador asegura la rama de trabajo y anota el SHA base de la etapa. Si la carpeta no es un repo git, propone al usuario crear uno local que nace en la rama de trabajo (`git init -b <rama>`); la falta de git nunca es motivo para saltarse el flujo.
2. El `implementer` hace un commit 🔴 rojo con solo pruebas y un commit 🟢 verde con el código (🔵 refactor opcional).
3. Los revisores reciben el SHA base y verifican el rango `<base>..HEAD`; el `test-reviewer` comprueba la evidencia TDD y corre la suite completa una sola vez, en `HEAD` y con cobertura (`T-12`).
4. Si la etapa se aprueba, el orquestador escribe la sección de la etapa en el reporte de telemetría, fuera del repo (tiempos, tokens, rechazos y fricciones, ver [`self-evaluation`](./skills/self-evaluation/SKILL.md)) y hace commit solo del plan (`docs(<TICKET>): plan — etapa N aprobada`); ese SHA es la base de la etapa siguiente.

Convención de commits: `test(<TICKET>-E<N>): 🔴 …`, `feat(<TICKET>-E<N>): 🟢 …` (o `fix`), `refactor(<TICKET>-E<N>): 🔵 …`; las correcciones tras un rechazo empiezan por `revisión <k>:`. Detalle y casos especiales en `T-12`.

## Documentación viva

Todo cambio documentable actualiza `README.md` y `AGENTS.md` en la misma etapa, según la regla `R-09` de [`coding-standards`](./skills/coding-standards/SKILL.md). `AGENTS.md` es la fuente única de instrucciones para agentes de IA; `CLAUDE.md` y `GEMINI.md`, si existen, solo lo referencian.

## Reglas de seguridad (obligatorias, aplicadas por hooks)

Estas reglas no dependen de que el agente "se porte bien": las hace cumplir el harness con hooks `PreToolUse` antes de cada herramienta. Si un agente lo intenta, la llamada se bloquea y recibe una explicación.

| Código | Regla | Hook |
|---|---|---|
| **S-01** | Ningún agente puede leer, buscar, editar ni ejecutar comandos sobre archivos que puedan contener secretos: `.env*` (salvo `.env.example`, `.sample`, `.template`, `.dist`), `web.config`, `app.config`, `appsettings*.json`, `local.settings.json`, `application*.properties/yml`, `secrets.*`, `credentials*`, `.npmrc`, `.pypirc`, `.netrc`, `.pgpass`, `.git-credentials`, llaves y certificados (`*.pem`, `*.key`, `*.pfx`, `id_rsa`…), `*.tfvars`, `*.tfstate`, y carpetas como `.ssh/`, `.aws/`, `.kube/`, `secrets/` | [`protect_secrets.py`](./hooks/scripts/protect_secrets.py) |
| **S-02** | Prohibido volcar las variables de entorno (`printenv`, `env` sin argumentos, `export -p`) | [`protect_secrets.py`](./hooks/scripts/protect_secrets.py) |
| **S-03** | Prohibido acceder a bases de datos con credenciales o remotas: clientes (`psql`, `mysql`, `mongosh`, `sqlcmd`, `redis-cli`, `bq`…), cadenas de conexión (`postgresql://`, `jdbc:`…, `Server=…;Password=`), CLIs de nube (`aws rds`, `gcloud sql`, `az sql`…) y herramientas MCP de bases de datos. **Solo se permite SQLite local.** Excepción: las bases **temporales** que levantan las pruebas de integración con **Testcontainers** (locales, desechables y con credenciales de prueba), siempre a través de la suite de pruebas y nunca con un cliente directo | [`block_remote_databases.py`](./hooks/scripts/block_remote_databases.py) |
| **S-04** | Ningún agente mergea hacia una rama protegida. Por defecto son `main`, `master`, `develop` y `qa`; la variable de entorno `HARNESS_PROTECTED_BRANCHES` (nombres separados por comas, admite patrones como `release/*`) **reemplaza** esa lista, y si viene vacía se usa la lista por defecto. Estando en una rama protegida se bloquean `git merge` y `git pull` que traigan otra rama (se permite actualizarla desde su propia copia remota: `git pull`, `git pull origin main`, `git merge origin/main`), `git rebase <otra-rama>`, `git cherry-pick`, `git reset` con modo hacia otra rama (se permiten `HEAD`, `HEAD~N`, `@{u}` y `<remoto>/<misma>`) y `git commit`/`revert`/`am`. Desde cualquier rama se bloquea mover el puntero de una protegida (`git branch -f`, `branch -m`, `checkout -B`, `switch -C`, `update-ref`, `fetch origin x:main`) y hacer `git push` hacia una protegida (también `--all`, `--mirror`, `+main`, `:main` y los push options de auto-merge). Se bloquea siempre, sin mirar la rama destino, el merge y el auto-merge de PR/MR por CLI (`gh pr merge`, `glab mr merge`, `az repos pr update --auto-complete`), por API (endpoints `/merge`) y por herramientas MCP cuyo nombre contenga `merge`. Si el hook no puede determinar la rama actual, falla cerrado (salvo que la carpeta no sea un repo o `git` no esté instalado). Se permiten el push de ramas de trabajo y crear PR/MR. Es una red contra accidentes, no una barrera contra evasiones deliberadas (ver los límites conocidos) | [`protect_git_branches.py`](./hooks/scripts/protect_git_branches.py) |

Para ampliar la lista, agrega el patrón en el script correspondiente y documéntalo en esta tabla.

**Límites conocidos** (los hooks son una barrera fuerte, no perfecta):
- Una búsqueda amplia con `Grep` sobre una carpeta podría incluir un `.env` si no está en `.gitignore`. Complemento recomendado en cada proyecto: reglas `deny` en `.claude/settings.json` (por ejemplo `Read(**/.env*)`).
- Un script del proyecto que se conecte por su cuenta a una base (por ejemplo, ejecutando la aplicación) no se puede detectar desde el comando.

**Límites conocidos de `S-04`.** `S-04` lee el texto del comando de shell; no ejecuta ni interpreta la shell. Detecta las formas naturales en que un agente haría un merge, push o pull (comandos directos, con `-C`, con `cd … &&`, tuberías y redirecciones comunes, `gh pr merge`, MCP). **La defensa fuerte es activar la protección de ramas en el servidor** (GitHub o GitLab: exigir PR y revisión, y prohibir el push directo a las protegidas). Se recomienda hacerlo siempre, y que los agentes usen una cuenta o token sin permiso de merge.

- **Evasiones (no se detectan):**
  - Palabra `git` armada dinámicamente, que no aparece literal en el texto (`$GIT` con la variable definida fuera del comando, `${x}t`, `eval "$(… | base64 -d)"`), también dentro de `bash -c '…'`, `eval` o `env -S`.
  - Flags combinados en los atajos de puntero (`git checkout -fB main x`, `git switch -fC main x`, `git branch -fM x main`) y `git update-ref --stdin`: mueven una protegida sin que el hook lo detecte.
  - `git reset <ref>` sin modo explícito (por ejemplo `git reset feature` estando en `main`): git lo trata como `--mixed` y mueve la protegida, pero el hook no lo bloquea porque es ambiguo entre un commit y una ruta. En una protegida, use siempre un modo explícito.
  - Scripts o Makefiles del proyecto que hagan merge por dentro, y scripts externos.
  - Alias de git en la configuración (`git config alias.m merge`) y alias o funciones de la shell de la persona (Claude Code usa su shell, por ejemplo zsh).
  - `CDPATH` y `git -C enlace/..` (el hook normaliza la ruta de forma lógica, no física).
- **Bloqueos de más aceptados** (falsos positivos; se prefiere fallar cerrado). El mensaje de bloqueo dice cómo reescribir el comando:
  - Comandos de varias líneas, asignaciones previas (`GIT_EDITOR=true git rebase --continue`), `@{u}` sin comillas y heredoc sin comillas (`<<EOF`): el hook no puede leer esa llamada a git y la bloquea aunque la rama sea de trabajo.
  - `git commit -F - <<'EOF'` y `gh issue create --body "…git merge…"` (texto que menciona git en un comando que no crea el mensaje con `-m`/`--body` de un PR).
  - `git checkout -B main origin/main`, `switch -C` y `branch -f main origin/main`: equivalen a un `reset --hard` al remoto, pero se bloquean.
  - Una herramienta MCP legítima cuyo nombre contenga `merge` (por ejemplo `mcp__pdf__merge_files`) y un `GET` a un endpoint `/merge`.
  - En un flujo triangular, `git push fork` sin rama se bloquea si el upstream de la rama actual es una protegida (`origin/main`), aunque el push iría a `fork/<rama>`. Use `git push fork <rama>`.
  - `git pull origin main:main` estando en `main` se bloquea (desde una rama de trabajo se permite).
- **Configuraciones no cubiertas:**
  - `push.default=matching` o `upstream`, que hacen que `git push` o `git push origin feature` terminen en `main`.
  - Remotos con `/` en el nombre (el upstream se separa por la primera `/`).
  - `git push origin :` (sin ramas).
  - `git branch -d/-D main` borra la rama protegida local (no afecta al remoto) y no se bloquea.
- **Envoltorios:**
  - `sudo -u usuario gh …` y `nice -n 5 gh pr merge`.
  - Alias o funciones de `gh` y de git en la shell.
  - `curl -d @archivo` (el cuerpo de la petición no se lee) y `hub`.
- **Merge desde la web:** el merge que alguien haga en la interfaz de GitHub o GitLab no pasa por el agente ni por ningún hook.

## Variables de entorno

| Variable | Uso | Por defecto |
|---|---|---|
| `HARNESS_PROTECTED_BRANCHES` | Ramas protegidas para `S-04` (ver arriba) | `main,master,develop,qa` |
| `HARNESS_TELEMETRY_DIR` | Carpeta global donde el orquestador guarda los reportes de autoevaluación y `eventos.jsonl`, separados por proyecto (skill `self-evaluation`) | `~/.harness/telemetria` |

## Hooks informativos

Hooks que ayudan a la persona usuaria pero **no son reglas de seguridad** (por eso no llevan código `S-XX`). Nunca bloquean la sesión: ante cualquier falla terminan con código 0 y sin salida.

| Hook | Evento | Qué hace |
|---|---|---|
| [`check_plugin_update.py`](./hooks/scripts/check_plugin_update.py) | `SessionStart` (matcher `startup`) | Una vez al día como máximo consulta en GitHub la versión publicada del plugin y, si es mayor que la instalada, muestra un aviso (`systemMessage`) con los comandos para actualizar. Nunca actualiza por sí solo. Caché en `${CLAUDE_PLUGIN_DATA}/update-check.json` |

## Contrato de veredicto (revisores)

Todo agente o skill de revisión debe terminar su respuesta con este bloque, para que el orquestador pueda combinar veredictos de varios revisores:

```
## Veredicto
- Resultado: APROBADA | RECHAZADA | REVISIÓN MANUAL
- Confianza: 0.0 – 1.0
- Revisor: <nombre del agente o skill>

## Observaciones
- [bloqueante] Algo que impide aprobar — `archivo:línea`
- [menor] Sugerencia que no impide aprobar — `archivo:línea`

## Dudas (si la confianza es < 0.7)
- Qué no pudo verificar y qué necesitaría decidir una persona.
```

Al invocar a los revisores, el orquestador les entrega el **SHA base** de la etapa (el `HEAD` antes de empezarla): revisan `git diff <base>..HEAD`, no el árbol de trabajo. Tras un rechazo, cada revisor recibe además sus observaciones anteriores, las observaciones combinadas de todos y el **último SHA revisado**: revisa el diff incremental `<ultimo>..HEAD` y verifica sus observaciones, y solo amplía si se tocan archivos no observados o cambió el plan. El veredicto sigue cubriendo `<base>..HEAD`.

Reglas de combinación (las aplica el orquestador):

| Situación | Acción |
|---|---|
| Algún revisor con confianza < 0.7 o `REVISIÓN MANUAL` | Pausa y pregunta al usuario |
| Algún revisor `RECHAZADA` | Vuelve al `implementer` con todas las observaciones bloqueantes |
| Todos `APROBADA` con confianza ≥ 0.7 | Etapa aprobada, sigue con la siguiente |
| 3 rechazos en la misma etapa | Se detiene y pide intervención del usuario |

Las observaciones `[menor]` no bloquean: se anotan en la bitácora del plan.

## Formato de un agente

Cada agente vive en `agents/<nombre>.md`, con frontmatter YAML y el prompt de sistema en el cuerpo:

```markdown
---
name: explorer
description: Investiga el código y devuelve hallazgos concisos. Usar cuando haya que buscar en varios archivos antes de decidir.
tools: Read, Grep, Glob
model: sonnet
---

Eres un agente de exploración de solo lectura. Tu objetivo es...

## Entrada esperada
...

## Salida
Devuelve un resumen con: hallazgos, archivos relevantes (ruta:línea) y dudas abiertas.
```

### Campos

- **name**: kebab-case, único.
- **description**: cuándo usarlo. Es lo que el orquestador lee para decidir si delegar, así que debe ser específica.
- **tools**: lista mínima necesaria (principio de menor privilegio). Omitir = hereda todas.
- **model**: opcional (`opus`, `sonnet`, `haiku`, `inherit`).

## Convenciones

1. **Un propósito por agente.** Si la descripción necesita un "y además…", probablemente son dos agentes.
2. **Contrato explícito.** Cada agente documenta qué recibe y qué devuelve.
3. **Salida resumida.** Los sub-agentes devuelven conclusiones, no volcados de archivos.
4. **Menor privilegio.** Agentes de análisis no tienen herramientas de escritura.
5. **Sin efectos externos sin confirmación.** Push de ramas de trabajo y PR/MR permitidos sin confirmación; merge hacia ramas protegidas prohibido (`S-04`); deploy y envíos a servicios externos siguen requiriendo aprobación.
6. **Registrar aquí.** Todo agente nuevo se añade al catálogo con su estado. Documentación al día: ver `R-09`.

## Para agentes de IA trabajando en este repo

- Este repo contiene la **definición** del harness (Markdown, JSON, scripts), no una aplicación.
- Al crear un componente, respeta la estructura de carpetas descrita en [README.md](./README.md).
- Al añadir o modificar un agente, actualiza el catálogo de este archivo.
- Mantén la documentación al día según `R-09`.
- Idioma de la documentación y los prompts: **español**.
