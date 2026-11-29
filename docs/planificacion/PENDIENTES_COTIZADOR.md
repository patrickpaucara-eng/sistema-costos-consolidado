# Pendientes del Cotizador (guardados 28-nov-2026)

Origen: evaluación del modelo de cotización por atributos (DeepSeek) en `docs/diseno/EVAL_COTIZACION_ATRIBUTOS.md`. Ninguno entra antes de cerrar la MN 01, salvo C42-1 si sobra tiempo antes del 6-dic.

| Id | Qué | Por qué vale | Cuándo |
|---|---|---|---|
| C42-1 | **Aviso de extrapolación por pedido**: avisar cuando el pedido se sale del rango histórico de la familia (horas, cantidad, medidas). | Barato; evita cotizar fuera de lo que el sistema conoce. | Antes del 6-dic si hay tiempo; si no, después |
| C42-2 | **Intervalo con cobertura medida**: intervalo calculado con los errores reales pasados y registro de cuántas veces el costo real cayó dentro (PICP). | Hoy el rango P05–P95 supone errores independientes. | Después de la MN 01 |
| C42-3 | **Familias propuestas desde la historia** (= E48 c): el sistema propone las familias; el dueño solo confirma. | Quita el bloqueo del día 1 sin pedir configurar FAMILIA_PARAM a mano. | Después del 6-dic |
| C42-4 | **Registro del cotizador**: quién cotizó, qué ajustó a mano y por qué; medir el sesgo humano frente al modelo. | Cierra el ciclo de aprendizaje; alimenta C41. | Después de la MN 01 |

No adoptar: GBM cuantílico/SHAP (SERVITEC tiene unas 16 órdenes; con pocos datos manda el modelo lineal) ni las cifras de las 142 OT del documento (inventadas). Las actividades siguen siendo necesarias: atributos → horas por actividad → costo.
