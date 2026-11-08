# Changelog

Todos los cambios relevantes del harness se registran aquí. El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el versionado sigue [SemVer](https://semver.org/lang/es/).

## [Sin publicar]

## [0.2.0] - 2026-11-07

### Agregado
- Aviso de actualización al iniciar sesión: el hook `SessionStart` (`hooks/scripts/check_plugin_update.py`) consulta GitHub como máximo una vez al día y, si hay una versión más nueva, muestra los comandos para actualizar. Es silencioso ante cualquier falla y nunca actualiza por sí solo.
- Infraestructura de pruebas (`pytest.ini`, `requirements-dev.txt`, `tests/`) con cobertura y `diff-cover`.
- Documentación del aviso, de cómo publicar una versión y de cómo correr las pruebas en el README.

### Nota
- Quien tenga instalada la 0.1.0 no recibirá el aviso de la 0.2.0, porque el hook llega en esa versión. Hay que avisarle una sola vez por fuera para que actualice a mano.

## [0.1.0]

### Agregado
- Versión inicial del harness: agentes (`orchestrator`, `explorer`, `planner`, `implementer`, `reviewer`, `test-reviewer`), skills (`coding-standards`, `testing-standards`) y hooks de seguridad (secretos y bases de datos).
