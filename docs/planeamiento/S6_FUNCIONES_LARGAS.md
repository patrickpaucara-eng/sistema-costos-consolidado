# S6-1 · Inventario final de legibilidad
Medición AST: líneas físicas desde `def` a `end_lineno` en todas las funciones y métodos de `src/planeamiento`, incluidas las anidadas y las heredadas.

| Estado | Funciones | >40 líneas | Máximo | Operadores `;` |
|---|---:|---:|---:|---:|
| Base | 204 | 25 | 158 | 3 |
| S6 intermedio | 270 | 23 | 158 | 3 |
| S6 cierre | 324 | 0 | 40 | 0 |

Se conservó el texto de documentación de entrada del legado en una constante y se añadió una descripción breve a la función. La extracción de auxiliares incluye finanzas, optimizador, eventos, coordinador, programación, proyección, simulación y calculadora/síntesis/líneas heredadas. Las cuatro suites densas conservan sus 239 aserciones; la auditoría registra 105 matrices idénticas en las pruebas existentes. La compilación y las pruebas disponibles no detectan regresiones; falta regresión oficial CBC, especialmente en legado. Algunos auxiliares reciben varios argumentos explícitos para evitar estado implícito. No se presenta el límite de líneas como certificación de diseño.
