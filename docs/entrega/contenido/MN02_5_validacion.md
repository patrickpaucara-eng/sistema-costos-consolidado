# Validación del presupuesto y del planeamiento

## Marbell: primero las cédulas

La ejecución de `tools/planeamiento/evidencia_mn02.py` genera `MARBELL_CEDULAS.xlsx` y `CIFRAS_MN02.json`. HH 7,775,000; MOD 3,887,500; CIF aplicado 1,555,000 e incurrido 1,473,050.

- **M-1:** sobreaplicación 81,950; se reduce PT en 7,378 y costo de ventas en 74,572. Efecto neto en utilidad +52,200.
- **M-2:** el impreso reconoce 206,740 de incobrables como activo. B corrige ambos lados; efecto neto -144,718.
- **M-3:** evaluada y rechazada. Ajuste de un solo lado; el asiento completo concilia PT, CV, IR, CxP y superávit. El residual máximo de balance mensual es 9.31e-10.

Identidad al dólar: **1,258,843 + 52,200 − 144,718 = 1,166,325**. Motor Correcto B sin redondear: 1,166,325.618151; puente inverso 1,258,843.618151 (diferencia menor a un dólar respecto del impreso). La hoja de balance concilia partida por partida.

| Política de préstamos | Total | Caja final |
|---|---:|---:|
| Cuadro 15 PDF, réplica | 455,000 | 768,950.44 |
| Regla automática, mismo calendario de pagos | 447,000 | 769,073.94 |

La diferencia mensual está en la cédula de caja. El estado de resultados y balance corresponden a los préstamos fijados del PDF.

## Superiora

Cuota 194,256.86; Kd 7.1225 %, Ke 8.00 %, CPPC **7.34 %**; TIRE 25.2433 % y TIRF 49.4206 %. El caso no declara la tasa del VAN. Se usa explícitamente 7.3419 % (CPPC, decisión S6), VANE 1,866,878.30, VANF 1,901,271.52; no se fuerza la tasa para reproducir el VAN impreso.

## Ensambladora: mismo modelo, distintos proveedores

C39 marzo 2025, huella `71c4538e46843209ee84054cdbd0c27930b2dd7fd02cd6a28a34ce672b535170`. PLAN compartido de ensayo con demanda de una unidad de CARRO_D1, CARRO_D2 y MOTOTAXI_D1, S14 apagado. Demanda, precios, fechas, caja, ofertas y pagos son supuestos explícitos. Stock, recetas y costos completos son de la publicación A. El desglose por elementos se proyecta solo con proporciones MD/MOD/CIF REAL del mes; faltantes no se deducen.

| Proveedor C39-1 | Ventas | Utilidad | Caja final |
|---|---:|---:|---:|
| A | 76,000.00 | 21,578.71 | 87,939.16 |
| excel | 76,000.00 | 21,578.71 | 87,939.16 |
| json | 76,000.00 | 21,578.71 | 87,939.16 |

Equivalencia de resultados e inventarios: sí. Backend de esta evidencia: pulp (CBC oficial). Elementos REAL disponibles: ninguno en el bloque local. Faltantes: MD/MOD/CIF: requiere objetos REAL del período base C39; balance requiere apertura y asientos declarados.

S14 permanece como evolución desactivada; los ensayos integrados no sustituyen la aceptación oficial ni la base S12.
