# K3 · Preguntas metodológicas para Oria

Cifras de `K3_ROBUSTEZ.md` y casos manuales en `tests/test_k3_robustez.py`. Los ejemplos de ensambladora y SERVITEC son sintéticos. Se consulta el criterio, no un error de programación.

| Pregunta | Criterio vigente y alternativa | Consecuencia cuantitativa |
|---|---|---|
| ¿PEPS o promedio para WIP cuando los costos cambian? | Oria SEM 05/06 se reproduce con promedio; PEPS separa el costo inicial. ¿Cuál presentar en REAL y en CONTABLE? | Abril: PT 13,222.83 vs 13,252.98; WIP 3,408.55 vs 3,400.93. |
| ¿Dónde se imputa la merma normal y a qué avance se valora la anormal? | P1 omite merma normal de equivalentes; la anormal sale del costo, avance 100 % en ausencia de otra declaración. Alternativa: cargar normal solo a terminadas y parametrizar el punto de inspección. | Abril promedio: pérdida anormal S/ 8,154.08; PEPS S/ 8,131.55. |
| ¿Un fijo de actividad exclusiva siempre es evitable? | K2 adopta exclusividad como proxy. K3 separa la fracción que realmente desaparece de la inevitable, con oportunidad explícita. | Ejemplo: fijo 100, solo 25 evitables, 30 de oportunidad; fabricar 155 vs comprar 140. Sin reconocer oportunidad, fabricar 125. |
| ¿Es válido fraccionar OT para el costo de oportunidad? | C44 resuelve un programa continuo de cobertura; si lotes/OT indivisibles, usar MILP de planeamiento. | Dos cuellos, 10 h cada uno: sacrificar una OT que libera ambos cuesta 100, frente a 120 al desplazar las dos especializadas. |
| ¿Cómo asignar valor y capacidad a coproductos? | VNR o unidades físicas asignan costo, pero el consumo físico de capacidad es único. Planeamiento debe modelar la proporción y los excedentes. | 20 bloques y 20 culatas: dos coladas de 10+10; 27.96 h de FUNDIR. No cuatro coladas. |
| ¿Cuándo declarar variantes equivalentes? | Welch identifica diferencia; TOST contrasta equivalencia dentro de margen configurable, Holm por actividad. No rechazar igualdad no demuestra equivalencia. | En marzo solo hay tres meses disponibles: no extrapolar la evidencia de diciembre a la cotización de marzo. Véase tabla de p y veredictos en K3_ROBUSTEZ. |
| ¿Qué validez tiene medir ABC frente a tradicional contra ABC futuro? | WAPE usa ABC siguiente como referencia interna. Alternativa: validación con consumos observados independientes o costo auditado. | SERVITEC sintético: WAPE ABC 7.53 %, tradicional por unidades 65 %. No prueba superioridad universal. |
| ¿La credibilidad ATR debe depender de n, dispersión o validación temporal? | K2 usa n/(n+k); K3 evita OT futuras. Alternativa: calibrar k por error fuera de muestra con suficientes observaciones fechadas. | Ejemplo K2: n=3, k=5, w=0.375 y 47.5 horas para dos unidades; no evidencia de error comercial real. |

No se modifican las decisiones metodológicas ni el DBD hasta tener respaldo. La regla R-50 y la conservación de costo son requisitos técnicos, no temas de votación.
