---
name: coding-standards
description: Reglas de código obligatorias del harness (idioma de identificadores y comentarios, mensajes al usuario, código comentado, literales en comparaciones y retornos, convenciones de nombres por lenguaje). Cargar SIEMPRE antes de escribir, modificar o revisar código. La usan el implementer al programar y los revisores al verificar.
---

# Reglas de código

Estas reglas son **obligatorias** para todo código que se escriba o modifique con el harness.

- El **implementer** las aplica al escribir código.
- Los **revisores** las verifican y citan su identificador (por ejemplo `R-05`) en cada observación.

Cada regla tiene un identificador fijo. Para agregar reglas nuevas, ver la sección [Cómo agregar una regla](#cómo-agregar-una-regla).

## Alcance

- Las reglas aplican al **código nuevo o modificado** en la etapa en curso.
- No se corrige código existente fuera del alcance de la etapa, aunque no cumpla las reglas. Si se detecta, se informa como observación `[menor]`.

---

## R-01 · Identificadores en inglés

Variables, constantes, funciones, métodos, clases, interfaces, tipos, enums, archivos de código, tablas, columnas y endpoints se nombran **siempre en inglés**.

```python
# Mal
def calcular_total(precio_unitario, cantidad): ...

# Bien
def calculate_total(unit_price, quantity): ...
```

## R-02 · Idioma de los mensajes al usuario

| Capa | Idioma | Tono |
|---|---|---|
| **Backend** (respuestas de API, errores, logs, excepciones) | Inglés | Claro y técnico |
| **Frontend** (textos visibles en la interfaz) | Español neutro | Formal (usar "usted" o formas impersonales) |
| **Mensajes de hooks del harness** (texto de bloqueo que devuelve un hook) | Español neutro | Claro y directo; dice qué se bloqueó y cómo reescribir la acción |

Los mensajes de los hooks del harness no son "backend": los lee el agente y se muestran a la persona en Claude Code, por eso se tratan como mensajes al usuario y van en español neutro.

```ts
// Frontend — Mal
const SAVE_SUCCESS_MESSAGE = 'Listo, ya guardamos tus datos 👍';

// Frontend — Bien
const SAVE_SUCCESS_MESSAGE = 'Los datos se guardaron correctamente.';
```

```java
// Backend — Bien
private static final String USER_NOT_FOUND_MESSAGE = "User not found";
```

## R-03 · Prohibido el código comentado

No se deja código comentado (bloques desactivados, versiones anteriores, `console.log` comentados, etc.). Si no se usa, se elimina; el historial queda en git.

```js
// Mal
// const oldTotal = items.reduce((a, b) => a + b.price, 0);
const total = calculateTotal(items);

// Bien
const total = calculateTotal(items);
```

## R-04 · Comentarios solo de documentación y en inglés

- Los comentarios se escriben **en inglés**.
- Deben **documentar** el bloque al que pertenecen, usando el formato estándar del lenguaje: docstrings en Python, JSDoc/TSDoc en JavaScript/TypeScript, Javadoc en Java/Kotlin, XML doc en C#, comentarios de doc en Go, etc.
- Explican **qué hace y por qué**, no repiten línea por línea lo que el código ya dice.
- Nada de comentarios conversacionales, notas personales ni texto en español dentro del código.

```python
# Mal
# aqui sumamos los precios
total = sum(prices)

# Bien
def calculate_total(prices: list[float]) -> float:
    """Return the sum of all item prices, excluding taxes."""
    return sum(prices)
```

## R-05 · Sin literales en comparaciones

Los textos y números que se usan en una comparación se declaran antes como **constantes con nombre**.

```python
# Mal
if message == "mensaje aceptado":
    ...
if retries > 3:
    ...

# Bien
ACCEPTED_MESSAGE = "mensaje aceptado"
MAX_RETRIES = 3

if message == ACCEPTED_MESSAGE:
    ...
if retries > MAX_RETRIES:
    ...
```

**Excepciones permitidas** (valores cuyo significado es obvio):
- `0` y `1` usados como índices, contadores o para verificar vacío.
- `null` / `None` / `undefined`, `true` / `false`.
- Cadena vacía `""` para verificar vacío.
- **Código de pruebas:** dentro de los tests se permiten literales en comparaciones y aserciones (`assert total == 30`). Ver también R-06.

## R-06 · Sin literales en retornos de mensajes

Los mensajes que se devuelven (respuestas, errores, textos) se asignan antes a una **constante o variable con nombre**, nunca se retornan como literal directo.

```js
// Mal
return 'User created successfully';

// Bien
const USER_CREATED_MESSAGE = 'User created successfully';
return USER_CREATED_MESSAGE;
```

**Excepciones permitidas:**
- **Código de pruebas:** dentro de los tests se permiten literales en los valores devueltos por dobles de prueba (mocks, stubs, fakes) y en los valores esperados de las aserciones.

## R-07 · Ubicación de las constantes

- Las constantes de R-05 y R-06 se declaran a **nivel de módulo o de clase**, no dentro de la función en cada llamada.
- Si el proyecto ya tiene un archivo o módulo de constantes o de mensajes (por ejemplo `constants.ts`, `messages.py` o archivos de i18n), se usa ese.
- No se duplican: si la constante ya existe, se reutiliza.

## R-08 · Convenciones de nombres según el lenguaje

Se sigue la convención oficial o más aceptada de cada lenguaje. Si el proyecto tiene un linter o formateador configurado, **manda la configuración del proyecto**.

| Lenguaje | Variables y funciones | Clases y tipos | Constantes | Archivos |
|---|---|---|---|---|
| Python | `snake_case` | `PascalCase` | `UPPER_SNAKE_CASE` | `snake_case.py` |
| JavaScript / TypeScript | `camelCase` | `PascalCase` | `UPPER_SNAKE_CASE` | `kebab-case` o `camelCase` según el proyecto; componentes `PascalCase` |
| Java / Kotlin | `camelCase` | `PascalCase` | `UPPER_SNAKE_CASE` | `PascalCase.java` / `.kt` |
| C# | `camelCase` (locales), `PascalCase` (métodos y propiedades) | `PascalCase` (interfaces con prefijo `I`) | `PascalCase` | `PascalCase.cs` |
| Go | `camelCase` (privado), `PascalCase` (exportado) | `PascalCase` / `camelCase` según visibilidad | igual que variables | `snake_case.go` |
| PHP | `camelCase` | `PascalCase` | `UPPER_SNAKE_CASE` | `PascalCase.php` (PSR-4) |
| Ruby | `snake_case` | `PascalCase` | `UPPER_SNAKE_CASE` | `snake_case.rb` |
| SQL | `snake_case` (tablas y columnas) | — | — | — |

Para lenguajes que no estén en la tabla, se usa la guía de estilo oficial del lenguaje.

---

## Cómo agregar una regla

1. Asigna el siguiente identificador libre (`R-09`, `R-10`, …). **Nunca** reutilices ni renumeres identificadores existentes: los revisores y los planes los citan.
2. Usa esta estructura:

````markdown
## R-XX · Título corto

Explicación de la regla en una o dos frases.

```<lenguaje>
// Mal
...

// Bien
...
```

**Excepciones permitidas** (si las hay):
- ...
````

3. Si una regla queda obsoleta, no la borres: márcala como `~~R-XX · Título~~ (obsoleta desde AAAA-MM-DD, reemplazada por R-YY)`.
