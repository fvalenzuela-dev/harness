---
description: Abre el tablero en vivo de los trabajos del harness en http://127.0.0.1 (solo sirve la carpeta .harness del proyecto)
allowed-tools: Bash(python3:*)
---

Publica el tablero del proyecto actual ejecutando `board.py`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/board/board.py" dashboard
```

Si `${CLAUDE_PLUGIN_ROOT}` no aparece reemplazado por una ruta, busca el `installPath` de `harness@harness-marketplace` en `~/.claude/plugins/installed_plugins.json` y usa `<installPath>/board/board.py`.

El script copia el tablero a `.harness/index.html` y imprime dos líneas: el comando del servidor y la URL. Según el código de salida:

- **0:** ejecuta la primera línea impresa (el comando `python3 -I -u -m http.server …`) tal cual, con `run_in_background`; ya viene con `--bind 127.0.0.1` y `--directory` apuntando a `.harness`. Nunca sirvas la raíz del proyecto ni otra carpeta: expondría archivos con secretos (`S-01`). Espera unos segundos y revisa la salida del servidor: el arranque puede no imprimir nada, así que, si no aparece un error, el servidor arrancó; responde en una línea con la URL (la segunda línea impresa) y que se detiene terminando esa tarea en segundo plano (`/tasks`) o cerrando la sesión.
- **Puerto ocupado** (el servidor termina con `Address already in use`): dilo en una línea y vuelve a ejecutar el script con `--port <otro>` (entre 1024 y 65535, por ejemplo 8766); no matas procesos ajenos.
- **2:** el puerto no es válido o no se pudo copiar el tablero. Muestra el mensaje del script y no modifiques nada por tu cuenta.
