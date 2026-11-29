# Cotizador
C44 distingue pedido incremental con capacidad ociosa, capacidad parcial o saturada (margen sacrificado, optimizado simultáneamente) y pedido recurrente (costo completo). Si falta información, no recomienda un piso. La cobertura continua no garantiza lotes enteros. ATR combina ingeniería con historia anterior al período base mediante w=n/(n+k), con guardas de tamaño muestral y extrapolación. El dato explícito del cliente prevalece.

Precio tercero S/ 9,000 y cantidad 8: parámetros de escenario, no precios observados.

Fabricar: S/ 64775.72; comprar: S/ 72000.00; decisión: producir.

| Carga A | Carga B | Sacrificio S/ | Piso S/ | Mínimo S/ |
| --- | --- | --- | --- | --- |
| 10 | 10 | 100.0 | 100 | 200.0 |
| 5 | 8 | 68.0 | 100 | 168.0 |
| 10 | 5 | 80.0 | 100 | 180.0 |

| Familia | Inductor | n | WAPE ATR % | WAPE ingeniería % |
|---|---|---:|---:|---:|
| MPR | DES | 8 | 1.10 | 1.64 |
| MPR | MAT_COBRE | 8 | 7.40 | 10.02 |
| MPR | PRU | 8 | 1.74 | 2.44 |
| REB | BOB | 8 | 2.92 | 4.24 |
| REB | DES | 8 | 4.89 | 6.79 |
| REB | MAT_COBRE | 8 | 6.48 | 9.01 |
| REB | PRU | 8 | 4.68 | 5.83 |

Backtesting: Corte al mes anterior, OT de evaluación no incluidas en ajuste; atributos SUPUESTOS; métricas por inductor, no por costo ni agregado de unidades heterogéneas. Fuente: K5_VALIDACION.json.

Decisiones: M9, M21, M22, M24. Véase `docs/metodologia/DECISIONES_METODOLOGICAS.md`.
