# MN 01 — 9. ABC dinámico inteligente estocástico predictivo (DIEP)

## Fundamento y reproducción
El modelo de Oria (CLEIN 2026, Modelo_Montecarlo_ABC.xlsx, Supuestos/Diciembre/Uniformes/Método) simula costos de actividad triangulares vinculados por una cópula gaussiana de factor común. El ABC conserva su base de asignación; el nivel estocástico describe incertidumbre, no sustituye el costo realizado. La propuesta M34 distingue regresión sustentada de triangular histórica o de juicio declarado. La regresión usa costo mensual = fijo + pendiente × inductor + error normal. Con evidencia insuficiente la triangular P5/P50/P95 es una distribución de costo mensual, no una tasa dependiente de volumen.

Oráculo de diciembre, 10.000 escenarios, semilla 20261201, ρ=0,35: media S/ 41,372.68; P10 S/ 39,562.74; P50 S/ 41,298.83; P90 S/ 43,292.12; P95 S/ 43,827.11. El aporte al riesgo es Cov(actividad,total)/Var(total). La sensibilidad se calcula manteniendo los demás supuestos.

## Recuperación de verdad sintética
En 36 meses el motor conserva los costos al centavo. Calibración 2023-01–2025-06: K9 recupera 2/8 inductores desde el reparto DBD y R1 vigente identifica 3/3 difíciles; con el costo latente usado únicamente como oráculo independiente, el comparador recupera 8/8. No se observan costos por actividad en el XLSX v3: el reparto por HP a partir de bolsas por centro no identifica la descomposición latente. No se cambian los umbrales M30 ni se usa la verdad para calibrar.

## Validación temporal
C39-1.1 R-1: ρ=0.067449. En julio–diciembre 2025, cobertura P10–P90 sobre el costo del motor: 40/66 (60.61 %); contra el costo latente independiente: 17/66 (25.76 %). El objetivo nominal es 80 %, no una condición garantizada. Se utilizan los inductores realizados de los seis meses, sin volver a ajustar: es cobertura condicional, no pronóstico ex ante de demanda.

| Actividad | Método | Inductor | Motor dentro/n | Latente dentro/n |
|---|---|---|---:|---:|
| ARMAR_CAR | TRIANGULAR | — | 5/6 | 0/6 |
| ARMAR_MOT | REGRESION | HP | 5/6 | 0/6 |
| BOBINAR | TRIANGULAR | — | 2/6 | 0/6 |
| CABLEAR | TRIANGULAR | — | 3/6 | 0/6 |
| ENSAMBLAR | TRIANGULAR | — | 2/6 | 4/6 |
| FUNDIR | TRIANGULAR | — | 2/6 | 0/6 |
| INSPECCION | REGRESION | P | 4/6 | 0/6 |
| MECANIZAR | REGRESION | P | 3/6 | 3/6 |
| PROBAR_MOT | REGRESION | P | 6/6 | 1/6 |
| RECUBRIR | REGRESION | N | 6/6 | 4/6 |
| SOLDAR | TRIANGULAR | — | 2/6 | 5/6 |

## Aplicación y límites
Escenario mensual de referencia: P95 S/ 297,915.25 de actividades cubiertas. No es reserva total de caja ni costo integral de una empresa. Cotizar mantiene el ABC determinista e imputa las desviaciones de las bolsas mensuales por participación del criterio vigente frente al mes comparable; este supuesto no se ha calibrado por OT. No se imputan actividades ausentes ni se extrapola un pedido superior al mes de referencia. La distribución triangular mensual no cambia con X. El modelo normal no se trunca. La cobertura de seis meses es pequeña, la historia es SUPUESTO y falta una medición real por actividad, validación comercial y predicción de la carga. Las capacidades prácticas no observadas no se publican desde la verdad. M34 es predicción separada de REAL.

Fuente de cifras: `PYTHONPATH=src python tools/entrega/generar_k7_evidencia.py --etapa B`. Detalle completo en `docs/entrega/evidencias/K7B_EVIDENCIA.json`.
