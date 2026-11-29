# K3 · evidencia cuantitativa reproducible

Casos de ensambladora y SERVITEC: **SUPUESTOS sintéticos**, no evidencia empresarial observada. Oria: oráculos conservados en las pruebas.

Libro base SHA-256: `16f4f6eced508dafee5a2fb74fd36ea3cd057aef13c0d7483822dba76bacb7f1`.
Libro WIP SHA-256: `1c077c0f799d530b2d248183f4ac647f4b55c89ca828f8ea5f6795c8aef2235a`. Período de cotización: 2025-03.

## Costos normales ABC publicados en C39-1

| Producto | Variable/u S/ | Fijo específico/u S/ | Completo/u S/ |
| --- | --- | --- | --- |
| CARRO_D1 | 19824.84 | 0.00 | 21416.97 |
| CARRO_D2 | 19825.44 | 0.00 | 21418.05 |
| CMP_BLOQUE_ALU | 304.06 | 167.36 | 471.42 |
| CMP_CARROCERIA_C | 2851.29 | 0.00 | 3348.52 |
| CMP_CARROCERIA_M | 820.44 | 0.00 | 1000.09 |
| CMP_CULATA_ALU | 143.88 | 79.19 | 223.07 |
| CMP_ELECTRICO_C | 642.14 | 0.00 | 771.79 |
| CMP_ELECTRICO_M | 191.69 | 0.00 | 235.07 |
| CMP_MOTOR_D1 | 8096.97 | 0.00 | 8695.02 |
| CMP_MOTOR_D2 | 8096.97 | 0.00 | 8695.02 |
| CMP_MOTOR_E1 | 6925.04 | 59.20 | 7092.22 |
| CMP_RECUBRIMIENTO | 12.87 | 9.08 | 21.96 |
| MOTOTAXI_D1 | 10632.67 | 0.00 | 11586.27 |
| MOTOTAXI_E1 | 9483.74 | 0.00 | 10024.54 |

## WIP: PEPS frente a promedio

| Método | Mes | UI | Iniciadas | UT | UF | A distribuir S/ | PT S/ | WIP S/ | Pérdida anormal S/ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PROMEDIO | 2025-03 | 0.0 | 5.0 | 3.0 | 1.0 | 20834.71 | 13532.80 | 3467.61 | 3834.29 |
| PROMEDIO | 2025-04 | 1.0 | 5.0 | 3.0 | 1.0 | 24785.46 | 13222.83 | 3408.55 | 8154.08 |
| PROMEDIO | 2025-05 | 1.0 | 2.0 | 3.0 | 0.0 | 23409.17 | 23409.17 | 0.00 | 0.00 |
| PEPS | 2025-03 | 0.0 | 5.0 | 3.0 | 1.0 | 20834.71 | 13532.80 | 3467.61 | 3834.29 |
| PEPS | 2025-04 | 1.0 | 5.0 | 3.0 | 1.0 | 24785.46 | 13252.98 | 3400.93 | 8131.55 |
| PEPS | 2025-05 | 1.0 | 2.0 | 3.0 | 0.0 | 23401.55 | 23401.55 | 0.00 | 0.00 |

## ABC vs tradicional

SERVITEC agosto 2025, tasa única por unidades; la base por horas PD da igualdad (oráculo existente).

| Producto | CIF ABC S/ | CIF tradicional S/ | CU ABC S/ | CU tradicional S/ |
| --- | --- | --- | --- | --- |
| MPR | 1225.00 | 3500.00 | 111.36 | 318.18 |
| REB | 5775.00 | 3500.00 | 525.00 | 318.18 |

Conservación: True. WAPE ABC 7.5300 %; tradicional 65.0000 %. Referencia: ABC del período posterior; no es costo externo observado.

## Variantes e inductores (corte marzo, no diciembre)

| Familia | Actividad | A | B | p Welch | p TOST Holm | Decisión |
| --- | --- | --- | --- | --- | --- | --- |
| CARRO | ENSAMBLAR | CARRO_D1 | CARRO_D2 | 0.3832798686648691 | 0.5849096811634573 | sin evidencia |
| CARRO | INSPECCION | CARRO_D1 | CARRO_D2 | 0.8314430669740066 | 0.3688892959514927 | sin evidencia |
| CARROCERIA | ARMAR_CAR | CARROCERIA_C | CARROCERIA_M | 0.0006478701456223 | 0.9995989180457299 | distintas |
| CARROCERIA | SOLDAR | CARROCERIA_C | CARROCERIA_M | 0.003052681088762851 | 0.9981261652803026 | distintas |
| ELECTRICO | CABLEAR | ELECTRICO_C | ELECTRICO_M | 0.0036488570144750784 | 0.9978078238563524 | distintas |
| MOTOR | ARMAR_MOT | MOTOR_D1 | MOTOR_D2 | 0.8737772163169975 | 0.49147417321315634 | sin evidencia |
| MOTOR | ARMAR_MOT | MOTOR_D1 | MOTOR_E1 | 0.00474473893056338 | 1.0 | distintas |
| MOTOR | ARMAR_MOT | MOTOR_D2 | MOTOR_E1 | 0.00044397733389183537 | 1.0 | distintas |
| MOTOR | MECANIZAR | MOTOR_D1 | MOTOR_D2 | 0.1746359363252833 | 0.17373328255054626 | sin evidencia |
| MOTOR | PROBAR_MOT | MOTOR_D1 | MOTOR_D2 | 0.7516929073757307 | 0.0123149627826591 | equivalentes |
| MOTOR | PROBAR_MOT | MOTOR_D1 | MOTOR_E1 | 2.294698978895502e-05 | 1.0 | distintas |
| MOTOR | PROBAR_MOT | MOTOR_D2 | MOTOR_E1 | 3.273600791052904e-05 | 1.0 | distintas |
| MOTOTAXI | ENSAMBLAR | MOTOTAXI_D1 | MOTOTAXI_E1 | 0.0024603063992465666 | 0.9880142414654467 | distintas |
| MOTOTAXI | INSPECCION | MOTOTAXI_D1 | MOTOTAXI_E1 | 0.9542446180824956 | 0.3168262860595703 | sin evidencia |

| Actividad | n | R² ajustado actual | Propuesta | Decisión |
| --- | --- | --- | --- | --- |
| ARMAR_CAR | 3 | 0.8302901165916912 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| ARMAR_MOT | 3 | 0.9627037109578915 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| BOBINAR | 3 | 0.9732774989154305 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| CABLEAR | 3 | 0.9617846217368411 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| ENSAMBLAR | 3 | 0.9239207163465541 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| FUNDIR | 3 | 0.9002117157923939 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| INSPECCION | 3 | -0.07262845217497516 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| MECANIZAR | 3 | 0.9979612149092085 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| PROBAR_MOT | 3 | -0.9990733241709937 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| RECUBRIR | 3 | 0.5089532192064248 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |
| SOLDAR | 3 | -0.8733069750608045 | None | sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0) |

## K5 y C44

Precio tercero S/ 9,000 y cantidad 8: parámetros de escenario, no precios observados.

Fabricar: S/ 64775.72; comprar: S/ 72000.00; decisión: producir.

| Carga A | Carga B | Sacrificio S/ | Piso S/ | Mínimo S/ |
| --- | --- | --- | --- | --- |
| 10 | 10 | 100.0 | 100 | 200.0 |
| 5 | 8 | 68.0 | 100 | 168.0 |
| 10 | 5 | 80.0 | 100 | 180.0 |

## Cotización y carga conjunta

11 mototaxis: cotización S/ 127486.68; producción normal S/ 127448.94; diferencia S/ 37.74 (0.0296 %). Comparación contemporánea, no predicción fuera de muestra.

| Coproducto | Proceso | Unidades por colada |
| --- | --- | --- |
| CMP_BLOQUE_ALU | FUNDICION | 10.0 |
| CMP_CULATA_ALU | FUNDICION | 10.0 |

Demanda de ejemplo (SUPUESTO): {'CMP_BLOQUE_ALU': 20.0, 'CMP_CULATA_ALU': 20.0}. Coladas: {'FUNDICION': 2.0}; carga de FUNDIR: 27.96 h; avisos: []. Sin descuento de existencias ni indivisibilidad de colada.

C39-1 idéntico a fixture: `71c4538e46843209ee84054cdbd0c27930b2dd7fd02cd6a28a34ce672b535170`. Faltantes conservados: ['FUNDICION: coproductos CMP_BLOQUE_ALU, CMP_CULATA_ALU; no hay receta independiente de cada salida', 'fecha_compromiso: no registrada en el libro'].

## Límites

C44: fracciones continuas y margen de las OT desplazables; no garantiza una secuencia entera. Si excede el presupuesto de enumeración, no publica precio mínimo. K5: la evitabilidad real debe confirmarla gerencia. ATR por componentes excluye OT sin fecha de cierre y posteriores al corte; no hay historia ATR real en ensambladora ni backtest comercial. El árbol muestra orígenes de la valorización promedio del período, no trazabilidad física de lotes. C39-1 no incorpora los ratios: el consumidor requiere coordinación para usar PRODUCTO_PT.
