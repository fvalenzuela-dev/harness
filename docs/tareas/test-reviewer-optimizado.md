# test-reviewer-optimizado

- Resultado: no aceptada
- Motivo: Una compuerta del coordinador falló.
- Rama: `feature/test-reviewer-optimizado`
- Camino: `directo`
- SHA base: `aac054945f0536041a431a7f5fba88c7f06fccff`
- HEAD: `f544d390f710c86c1d706f0bb5156a5e972c2c1c`
- Rondas de revisión: 0
- Devoluciones: 0

## Qué se pidió
- Título: `Optimizar el prompt del agente test-reviewer`
- Descripción: `Refactorizar agents/test-reviewer.md para reducir el tamaño del prompt y el costo de cada revisión (tokens y tiempo), sin perder nada de lo que verifica: cobertura >= 80 % sobre el código cambiado, calidad de las pruebas según la skill testing-standards (T-XX), evidencia TDD en los commits (T-12) y el contrato de veredicto de AGENTS.md. Quitar duplicación con las skills que ya carga (testing-standards, coding-standards, lang-*), simplificar pasos y evitar trabajo redundante (por ejemplo, correr la suite más de una vez). Mantener AGENTS.md y README.md al día (R-09).`
- Criterio 1: `agents/test-reviewer.md tiene menos líneas que la versión actual (197) y no repite texto que ya está en testing-standards o coding-standards; remite a las reglas por su código (T-XX, R-XX).`
- Criterio 2: `El prompt sigue exigiendo: cobertura >= 80 % sobre lo cambiado en <base>..HEAD, calidad de pruebas según testing-standards, verificación de evidencia TDD (rojo fue rojo y verde es verde) sin tocar el árbol del usuario, y una sola corrida de la suite completa en HEAD con cobertura.`
- Criterio 3: `El prompt sigue terminando con el bloque de veredicto exacto de AGENTS.md (Resultado, Confianza, Revisor, Observaciones, Dudas) y conserva la revisión incremental tras un rechazo (<ultimo>..HEAD).`
- Criterio 4: `El frontmatter (name, description, tools, model) se mantiene compatible: mismo name, herramientas sin escritura.`
- Criterio 5: `Las pruebas existentes del repo (python3 -m pytest tests) siguen pasando.`
- Criterio 6: `La fila de test-reviewer en el catálogo de AGENTS.md y README.md reflejan el cambio si corresponde (R-09).`

## Qué se hizo
- `docs(test-reviewer-optimizado): compactar el prompt del test-reviewer`

## Archivos
- cambiado: `agents/test-reviewer.md`

## Cómo verificarlo
- `agents/test-reviewer.md tiene menos líneas que la versión actual (197) y no repite texto que ya está en testing-standards o coding-standards; remite a las reglas por su código (T-XX, R-XX).`
- `El prompt sigue exigiendo: cobertura >= 80 % sobre lo cambiado en <base>..HEAD, calidad de pruebas según testing-standards, verificación de evidencia TDD (rojo fue rojo y verde es verde) sin tocar el árbol del usuario, y una sola corrida de la suite completa en HEAD con cobertura.`
- `El prompt sigue terminando con el bloque de veredicto exacto de AGENTS.md (Resultado, Confianza, Revisor, Observaciones, Dudas) y conserva la revisión incremental tras un rechazo (<ultimo>..HEAD).`
- `El frontmatter (name, description, tools, model) se mantiene compatible: mismo name, herramientas sin escritura.`
- `Las pruebas existentes del repo (python3 -m pytest tests) siguen pasando.`
- `La fila de test-reviewer en el catálogo de AGENTS.md y README.md reflejan el cambio si corresponde (R-09).`

## Por qué no se aceptó
- Detalle: `Se superó el umbral de: change_lines.`

## Costo
- Gasto: 0.37 USD de 5.00 USD
- Tiempo: 73 s
- Agentes: 1