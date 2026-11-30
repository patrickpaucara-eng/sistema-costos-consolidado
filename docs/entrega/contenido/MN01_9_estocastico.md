# MN 01 — 9. ABC dinámico inteligente estocástico predictivo (DIEP)

## Fundamento y reproducción
El modelo de Oria (CLEIN 2026, Modelo_Montecarlo_ABC.xlsx, Supuestos/Diciembre/Uniformes/Método) simula costos de actividad triangulares vinculados por una cópula gaussiana de factor común. El ABC conserva su base de asignación; el nivel estocástico describe incertidumbre, no sustituye el costo realizado. La propuesta M34 distingue regresión sustentada de triangular histórica o de juicio declarado. La regresión usa costo mensual = fijo + pendiente × inductor + error normal. Con evidencia insuficiente la triangular P5/P50/P95 es una distribución de costo mensual, no una tasa dependiente de volumen.

Oráculo de diciembre, 10.000 escenarios, semilla 20261201, ρ=0,35: media S/ 41,372.68; P10 S/ 39,562.74; P50 S/ 41,298.83; P90 S/ 43,292.12; P95 S/ 43,827.11. El aporte al riesgo es Cov(actividad,total)/Var(total). La sensibilidad se calcula manteniendo los demás supuestos.

## Recuperación de verdad sintética: v3 → v4
V3 es el antecedente: K9 recuperó 2/8 y R1 vigente detectó 3/3 difíciles. V4 registra nómina y consumibles dedicados, energía directa y recursos compartidos por centro. P2 y P4A asignan cada recurso dedicado a su actividad; P4D reparte solo recursos compartidos mediante H. K9 recupera 8/8 desde el motor DBD y R1 vigente detecta 3/3 difíciles. Se conserva el costo en los 36 meses; el máximo desvío del costo por actividad-mes frente al oráculo es S/ 0,01805 por redondeo de pools. La verdad se consulta después del cálculo. El generador y el DBD comparten el criterio H, por lo que esta prueba no demuestra la elección independiente de esa base.

## Enmienda M34 y validación temporal
Antes de formar una triangular, los componentes tarifados de nómina y energía variable se reexpresan al precio del cierre de calibración (junio 2025); otros importes quedan nominales. No cambia el volumen ni REAL, y la regresión conserva su ajuste original. Energía: base de S/ 5.500 documentada por v4, tarifa de consumo inferida de los importes y H; el DBD registra dicha tarifa en LIN_CU_DOC. Solo tarifas documentadas disponibles hasta el cierre.

C39-1.1 R-1: ρ=0.284915, ocho regresiones y tres triangulares. Calibración 2023-01–2025-06; en julio–diciembre 2025, cobertura P10–P90 motor y latente 41/66 (62.12 %), frente a 39/66 (59.09 %) nominal v4. No se alcanza el 80 % nominal. Se usan inductores realizados: cobertura condicional, no pronóstico ex ante.

| Actividad | Método | Inductor | R² ajustado K9 | Motor y latente dentro/n |
|---|---|---|---:|---:|
| ARMAR_CAR | REGRESION | H | 0.9215 | 6/6 |
| ARMAR_MOT | REGRESION | HP | 0.8724 | 6/6 |
| BOBINAR | REGRESION | H | 0.9278 | 6/6 |
| CABLEAR | TRIANGULAR | — | -0.0140 | 1/6 |
| ENSAMBLAR | TRIANGULAR | — | 0.4026 | 3/6 |
| FUNDIR | TRIANGULAR | — | 0.2791 | 2/6 |
| INSPECCION | REGRESION | N | 0.8962 | 2/6 |
| MECANIZAR | REGRESION | HP | 0.9268 | 5/6 |
| PROBAR_MOT | REGRESION | N | 0.9441 | 2/6 |
| RECUBRIR | REGRESION | N | 0.9899 | 3/6 |
| SOLDAR | REGRESION | HP | 0.9466 | 5/6 |

## Aplicación y límites
P95 mensual de referencia: S/ 372,165.40. No es reserva total de caja. El cotizador conserva el ABC determinista e imputa desviaciones de bolsas mensuales por participación del criterio vigente: no hay calibración por OT. La triangular no cambia con X; la normal no se trunca. Solo Frenosa contiene datos de empresa: v4 es SUPUESTO, requiere datos reales y validación comercial. Los seis meses de prueba son una muestra pequeña. La estimación de regresión no se reexpresa por la enmienda, limitada a triangulares. No se fuerza cobertura ni se amplían intervalos tras ver el resultado. El fixture v3 queda como antecedente histórico; el fixture v4 tiene una ruta distinta para acordar su consumo con B.

Fuente reproducible: `PYTHONPATH=src python tools/entrega/generar_k7c_evidencia.py`; detalle `docs/entrega/evidencias/K7C_EVIDENCIA.json`.
