# K · Integración de componentes y procesos (SUPUESTO)

Generado por `tools/entrega/generar_k_integracion.py`. Fuente: `casos/libros/ensambladora.xlsx`.
SHA-256: `b7c1da964480e61bc75e0b307f06430b9a864b2441ff56350bc260c116cac037`. Período de detalle: 2025-03.

## T1 · Conservación mensual

Delta de existencias de componentes = entradas K1 menos consumos T15. Cálculo interno antes de redondear.

| Mes | Recursos externos S/ | OT S/ | Delta existencias S/ | Diferencia S/ |
| --- | --- | --- | --- | --- |
| 2025-01 | 493,831.48 | 488,538.87 | 5,292.61 | 0.00 |
| 2025-02 | 492,705.34 | 486,003.32 | 6,702.02 | 0.00 |
| 2025-03 | 522,583.18 | 517,813.89 | 4,769.28 | 0.00 |
| 2025-04 | 570,452.99 | 566,765.59 | 3,687.40 | 0.00 |
| 2025-05 | 679,437.37 | 680,005.53 | -568.16 | 0.00 |
| 2025-06 | 718,579.22 | 710,505.60 | 8,073.63 | 0.00 |
| 2025-07 | 759,927.50 | 754,414.23 | 5,513.27 | 0.00 |
| 2025-08 | 728,166.12 | 729,153.34 | -987.22 | 0.00 |
| 2025-09 | 712,242.11 | 710,737.23 | 1,504.88 | 0.00 |
| 2025-10 | 669,479.91 | 667,202.08 | 2,277.83 | 0.00 |
| 2025-11 | 617,365.04 | 611,066.43 | 6,298.61 | 0.00 |
| 2025-12 | 555,758.27 | 550,116.73 | 5,641.54 | 0.00 |

## T2 · Fundición: comparación de bases

| Salida conjunta | Unidades | CU VNR S/ | CU físico S/ |
| --- | --- | --- | --- |
| CMP_BLOQUE_ALU | 30.00 | 471.42 | 347.25 |
| CMP_CULATA_ALU | 30.00 | 223.07 | 347.25 |

## 1. Costos unitarios

Componentes: producción normal transferida; productos vendidos: síntesis REAL integral.

| Producto/recurso | Cantidad | Costo S/ | CU S/ |
| --- | --- | --- | --- |
| CMP_BLOQUE_ALU | 30.00 | 14,142.46 | 471.42 |
| CMP_CULATA_ALU | 30.00 | 6,692.24 | 223.07 |
| CMP_RECUBRIMIENTO | 312.00 | 6,850.39 | 21.96 |
| CMP_CARROCERIA_C | 12.00 | 40,182.19 | 3,348.52 |
| CMP_CARROCERIA_M | 16.00 | 16,001.36 | 1,000.09 |
| CMP_ELECTRICO_C | 12.00 | 9,261.54 | 771.79 |
| CMP_ELECTRICO_M | 16.00 | 3,761.19 | 235.07 |
| CMP_MOTOR_D1 | 19.00 | 165,205.36 | 8,695.02 |
| CMP_MOTOR_D2 | 4.00 | 34,780.08 | 8,695.02 |
| CMP_MOTOR_E1 | 5.00 | 35,461.08 | 7,092.22 |
| CARRO_D1 | 8.00 | 185,305.49 | 23,163.19 |
| CARRO_D2 | 4.00 | 91,647.51 | 22,911.88 |
| MOTOTAXI_D1 | 11.00 | 138,260.02 | 12,569.09 |
| MOTOTAXI_E1 | 5.00 | 55,053.11 | 11,010.62 |
| CARRO (ponderado) | 12.00 | 276,953.00 | 23,079.42 |
| MOTOTAXI (ponderado) | 16.00 | 193,313.13 | 12,082.07 |

## 2. Traza heredada del motor

OT `OT-ENS-CARRO_D1-2025-03`; consumo publicado CMP_MOTOR_D1: S/ 69,560.15.

| Elemento | Conector | Raíz heredada | Diferencia |
| --- | --- | --- | --- |
| CIF | 5,017.38 | 5,017.38 | 0.00 |
| MD | 62,108.24 | 62,108.24 | 0.00 |
| MOD | 2,434.54 | 2,434.54 | 0.00 |

Total conector: S/ 69,560.15; raíces: S/ 69,560.16. Los elementos coinciden al centavo; la diferencia de un centavo en el total procede del redondeo separado de los tramos.

Actividades P4C heredadas (tramos intermedios; no sumar otra vez a las raíces):

| Actividad | Elemento | S/ |
| --- | --- | --- |
| ARMAR_MOT | CIF | 1,144.48 |
| ARMAR_MOT | MOD | 889.84 |
| FUNDIR | CIF | 2,163.20 |
| FUNDIR | MOD | 331.28 |
| MECANIZAR | CIF | 1,433.29 |
| MECANIZAR | MOD | 1,012.34 |
| PROBAR_MOT | CIF | 276.41 |
| PROBAR_MOT | MOD | 201.08 |

## 3. K8 · EST / EST_E

| OT | Actividad | Nivel | Real h | Est. h | Producto S/ | Inef. S/ | Error est. S/ |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OT-ENS-CARRO_D1-2025-03 | ENSAMBLAR | EST | 87.81 | 72.0 | 6,195.63 | 1,360.46 | 0.00 |
| OT-ENS-MOTOTAXI_E1-2025-03 | ENSAMBLAR | EST_E | 18.36 | 15.0 | 1,579.89 | 0.00 | 289.13 |

Identidad M31 en centro de actividad `ENSAMBLAR`: 86.050404 × 340.0 = 29,257.14 = 13,902.30 (producto) + 1,692.61 (ineficiencia) + 13,662.22 (ocio).

## 4. K3 · Variantes

Welch + TOST, margen 5%, alfa 0.05; Holm por actividad.

| Actividad | Vs D1 | p Welch | p TOST | p W Holm | p T Holm | Veredicto |
| --- | --- | --- | --- | --- | --- | --- |
| ARMAR_MOT_H | MOTOR_D2 | 0.384731 | 0.00112638 | 0.384731 | 0.00337915 | equivalentes |
| ARMAR_MOT_H | MOTOR_E1 | 2.84695e-17 | 1 | 5.69391e-17 | 1 | distintas |
| MECANIZAR_H | MOTOR_D2 | 0.599589 | 3.23732e-06 | 0.599589 | 3.23732e-06 | equivalentes |
| PROBAR_MOT_H | MOTOR_D2 | 0.697142 | 0.00071848 | 0.697142 | 0.00215544 | equivalentes |
| PROBAR_MOT_H | MOTOR_E1 | 2.03447e-15 | 1 | 4.06894e-15 | 1 | distintas |

- MOTOR_D2 vs MOTOR_D1: **equivalentes**.
- MOTOR_E1 vs MOTOR_D1: **distintas**.

## 5. K9 · Inductores

Costo real total de actividad contra sus criterios candidatos declarados; sin EST ni CAP. No se modifica el libro.

| Actividad | Propuesta | R² ajustado | Nivel |
| --- | --- | --- | --- |
| FUNDIR | FUNDIR_N | 0.9258 | transacción |
| MECANIZAR | MECANIZAR_P*MECANIZAR_HP | 0.8998 | intensidad |
| ARMAR_MOT | ARMAR_MOT_P*ARMAR_MOT_HP | 0.8945 | intensidad |
| PROBAR_MOT | PROBAR_MOT_N | 0.8886 | transacción |
| BOBINAR | BOBINAR_H | 0.9731 | duración |
| SOLDAR | SOLDAR_H*SOLDAR_P | 0.9814 | intensidad |
| ARMAR_CAR | ARMAR_CAR_H | 0.8991 | duración |
| RECUBRIR | RECUBRIR_N | 0.9763 | transacción |
| CABLEAR | CABLEAR_H | 0.9478 | duración |
| ENSAMBLAR | ENSAMBLAR_HP | 0.9656 | intensidad |
| INSPECCION | INSPECCION_N | 0.9826 | transacción |

## 6. K5 · Fabricar o comprar

Escenario SUPUESTO: MOTOR_D1, 19 unidades, tercero S/ 9,000.00/u.

CV unitario S/ 7,763.53; fijo evitable S/ 0.00; fabricar S/ 147,507.06; comprar S/ 171,000.00; ahorro al tercerizar S/ -23,492.94. Decisión: **PRODUCIR**.

Clasificación supuesta: ALQ, ALUMINIO, DEP_MAQ, ENE, KIT_MEC, MOD, SUP. Se usó la traza de producción transferida (no el saldo residual de la OT). Sin cotización real ni costos de transición.

## Límites

Libro, costos, historia y precio de tercero SUPUESTOS. VNR por defecto; UNIDADES configurable. Proceso cerrado por coladas: sin inventario inicial/final en proceso ni pérdidas físicas declaradas. INV_PROCESO carece de campos para cantidades y avances por elemento: no se implementa WIP no nulo. K9 usa candidatos de la actividad y costos totales, no solo MOD; una correlación no demuestra causalidad. K5 requiere validar comportamientos, costos evitables y precio real; la función recibe aquí una vista de la producción transferida, no el resultado residual de la OT. No se prueba la interfaz ni la compuerta completa. 
