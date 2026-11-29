---
description: Toma el siguiente ítem pendiente de la cola de trabajo (.harness/backlog.md) y lo entrega al orquestador como un pedido nuevo
allowed-tools: Bash(python3:*)
---

Toma **un solo ítem** de la cola del proyecto actual con `backlog.py`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/board/backlog.py" next
```

Si `${CLAUDE_PLUGIN_ROOT}` no aparece reemplazado por una ruta, busca el `installPath` de `harness@harness-marketplace` en `~/.claude/plugins/installed_plugins.json` y usa `<installPath>/board/backlog.py`.

Según el código de salida:

- **3:** no hay ítems pendientes (si faltaba `.harness/backlog.md`, el script lo creó con un ejemplo comentado). Dilo en una línea, sin tomar nada más.
- **2:** la cola no se pudo leer. Muestra el mensaje del script y no edites `backlog.md` por tu cuenta.
- **0:** imprimió una línea `<número>: <texto>`. Sigue estos pasos, sin encadenar más ítems (solo uno por invocación):
  1. Define el `<id>` del trabajo: el ticket si el texto lo trae; si no, una descripción corta en kebab-case (ver `AGENTS.md`, "Identificador de trabajo").
  2. Márcalo en curso: `python3 "${CLAUDE_PLUGIN_ROOT}/board/backlog.py" mark --line <número> --status in_progress --id <id>`. Si falla (código 2), muestra el mensaje y **no** tomes el ítem: otra invocación podría tomar el mismo.
  3. Entrega el texto al orquestador siguiendo su sección "Cola de trabajo" (`agents/orchestrator.md`). Este comando no ejecuta el trabajo por sí mismo.
