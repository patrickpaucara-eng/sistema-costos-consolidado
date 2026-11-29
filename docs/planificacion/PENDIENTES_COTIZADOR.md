# Pendientes del Cotizador (guardados 28-nov-2026)

Origen: evaluación del modelo de cotización por atributos (DeepSeek) en `docs/diseno/EVAL_COTIZACION_ATRIBUTOS.md`. Ninguno entra antes de cerrar la MN 01, salvo C42-1 si sobra tiempo antes del 6-dic.

| Id | Qué | Por qué vale | Cuándo |
|---|---|---|---|
| C42-1 | **Aviso de extrapolación por pedido**: avisar cuando el pedido se sale del rango histórico de la familia (horas, cantidad, medidas). | Barato; evita cotizar fuera de lo que el sistema conoce. | Antes del 6-dic si hay tiempo; si no, después |
| C42-2 | **Intervalo con cobertura medida**: intervalo calculado con los errores reales pasados y registro de cuántas veces el costo real cayó dentro (PICP). | Hoy el rango P05–P95 supone errores independientes. | Después de la MN 01 |
| C42-3 | **Familias propuestas desde la historia** (= E48 c): el sistema propone las familias; el dueño solo confirma. | Quita el bloqueo del día 1 sin pedir configurar FAMILIA_PARAM a mano. | Después del 6-dic |
| C42-4 | **Registro del cotizador**: quién cotizó, qué ajustó a mano y por qué; medir el sesgo humano frente al modelo. | Cierra el ciclo de aprendizaje; alimenta C41. | Después de la MN 01 |

No adoptar: GBM cuantílico/SHAP (SERVITEC tiene unas 16 órdenes; con pocos datos manda el modelo lineal) ni las cifras de las 142 OT del documento (inventadas). Las actividades siguen siendo necesarias: atributos → horas por actividad → costo.

## Planteados el 28-nov (sin aprobar; no se toca código)

| Id | Qué | Estado |
|---|---|---|
| E52 | Sin familias, el indicador de tres pasos (Qué pide · Resultado · Aceptar) queda visible pero la cotización por actividades no pasa por ellos. Ocultarlo o llevar esa cotización a Resultado/Aceptar; verificar que «Aceptar» cree la OT. | Hallazgo del dueño |
| C43-1 | Ficha estadística por actividad: n, R², pendiente con intervalo (bootstrap), error fuera de muestra (dejar un mes fuera), semáforo (sin datos n<6 · débil · sustentado). | Planteado |
| C43-2 | Prueba central: costo por orden ABC contra tradicional, mismas órdenes, error fuera de muestra (MAE/WAPE, marco C41) y **subvención cruzada** por producto (sobre/subcosteo). El mecanismo ya existe como paquete de reglas (Oria P10: tasa única de planta sobre horas de personal directo, `tests/test_regresion_oria.py`); falta aplicarlo a SERVITEC/Frenosa y agregar variante departamental cuando haya varios centros productivos. | Planteado (M7) |
| C43-3 | Curva de aprendizaje: error ABC y tradicional contra meses de historia. | Planteado |
| C43-4 | Escalera de evidencia para la monografía: mes 1 causal por juicio · 6+ meses R² y pendiente con intervalo · 12+ meses comparación de inductores. | Planteado |
| C43-5 | Criterio compuesto de Oria (SEM 03): probar si un inductor compuesto (p. ej. horas × peso, o horas × potencia del motor) correlaciona más que el simple; si sí, usarlo y mostrar R de ambos. Es la respuesta de Oria a los «n factores». | Planteado (M16) |
| C44 | **Cotización por escenarios de capacidad** (no una suma): el sistema elige el escenario y muestra la cifra que corresponde, con la otra como referencia: piso (variable + fijos específicos [+ margen sacrificado]) y costo ABC completo; escenario elegido por el sistema según horas libres de cada actividad (capacidad práctica − comprometida) frente a las del pedido. Une Cotizador y Decidir (E41). Horas extra con recargo = R35, aún sin datos. | Planteado |

Mapa visual: integrado en `docs/diagramas/mapa-detalle-mn01.html` (secciones C44 y C43 · A→B).
