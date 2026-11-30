# MN02_7 · Bloque estocástico y predictivo

Marco SIC-ABCDIEP de Oria: se conserva el presupuesto determinista como referencia, se agrega la predicción y el riesgo estocástico; la decisión queda gobernada por K4. La validación temporal de ALPROSA (hoja Validacion) utiliza orígenes expansivos. Aquí ridge logarítmico con tendencia, armónicos anual y semestral; lanzamiento E1 desde julio 2024.

## Pronóstico fuera de muestra (jul–dic 2025)
| Producto | λ | WAPE ridge | Ingenuo | Cobertura P10–P90 |
|---|---:|---:|---:|---:|
| CARRO_D1 | 10.0 | 10.01% | 11.29% | 100.00% |
| CARRO_D2 | 10.0 | 12.54% | 11.76% | 66.67% |
| MOTOTAXI_D1 | 100.0 | 11.49% | 12.64% | 83.33% |
| MOTOTAXI_E1 | 100.0 | 37.08% | 36.17% | 33.33% |

## Recuperación de parámetros (IC aproximados)
| Parámetro | Estimado | Verdad | IC 95% | Dentro |
|---|---:|---:|---|---|
| rho CARRO_D1/CARRO_D2 | 0.7040 | 0.5500 | [0.4548, 0.8509] | True |
| rho CARRO_D1/MOTOTAXI_D1 | 0.2991 | 0.2500 | [-0.0757, 0.5998] | True |
| rho CARRO_D1/MOTOTAXI_E1 | 0.4442 | 0.2500 | [-0.2122, 0.8244] | True |
| rho CARRO_D2/MOTOTAXI_D1 | 0.3224 | 0.2500 | [-0.0500, 0.6161] | True |
| rho CARRO_D2/MOTOTAXI_E1 | 0.4763 | 0.2500 | [-0.1731, 0.8370] | True |
| rho MOTOTAXI_D1/MOTOTAXI_E1 | 0.4889 | 0.5500 | [-0.1570, 0.8419] | True |
| phi CARRO_D1 | 0.3689 | 0.4500 | [-0.0124, 0.6400] | True |
| sigma CARRO_D1 | 0.1406 | 0.1200 | [0.1008, 0.1714] | True |
| phi CARRO_D2 | 0.4486 | 0.4500 | [0.0607, 0.7042] | True |
| sigma CARRO_D2 | 0.1095 | 0.1200 | [0.0799, 0.1352] | True |
| phi MOTOTAXI_D1 | 0.3511 | 0.4500 | [-0.0307, 0.6309] | True |
| sigma MOTOTAXI_D1 | 0.1324 | 0.1200 | [0.0985, 0.1652] | True |
| phi MOTOTAXI_E1 | -0.0612 | 0.4500 | [-0.5836, 0.4727] | True |
| sigma MOTOTAXI_E1 | 0.1604 | 0.1200 | [0.0911, 0.2245] | True |
| rho entre líneas (media de 4 pares) | 0.3855 | 0.2500 | [-0.2122, 0.8370] | True |
| sigma precio ACERO | 0.0271 | 0.0300 | [0.0165, 0.0355] | True |
| sigma precio ALUMINIO | 0.0397 | 0.0350 | [0.0301, 0.0464] | True |
| sigma precio BATERIA | 0.0388 | 0.0400 | [0.0295, 0.0457] | True |
| sigma precio CABLE | 0.0252 | 0.0280 | [0.0180, 0.0308] | True |
| sigma precio KIT_ACC_M | 0.0170 | 0.0220 | [0.0124, 0.0205] | False |
| sigma precio KIT_ELEC | 0.0329 | 0.0320 | [0.0251, 0.0391] | True |
| sigma precio KIT_INTERIOR | 0.0297 | 0.0270 | [0.0219, 0.0361] | True |
| sigma precio KIT_MEC | 0.0190 | 0.0250 | [0.0151, 0.0220] | False |
| sigma precio PINTURA | 0.0224 | 0.0240 | [0.0159, 0.0281] | True |
| rho commodities (carga²) | 0.3853 | 0.3600 | [0.1407, 0.5691] | True |
| carga commodities | 0.6207 | 0.6000 | [0.3751, 0.7544] | True |

## Simulación de 10 000 escenarios PCG64
| Mes | Caja P50 | Utilidad antes IR P50 | P(caja sin crédito bajo mínimo) | Reserva P95 |
|---|---:|---:|---:|---:|
| 2025-07 | 163,882.88 | 117,543.39 | 14.68% | 7,976.64 |
| 2025-08 | 277,850.29 | 98,221.80 | 0.00% | 0.00 |
| 2025-09 | 385,325.27 | 78,686.22 | 0.00% | 0.00 |
| 2025-10 | 473,548.27 | 80,800.79 | 0.00% | 0.00 |
| 2025-11 | 549,075.56 | 105,876.95 | 0.00% | 0.00 |
| 2025-12 | 633,592.57 | 132,502.53 | 0.00% | 0.00 |

### Utilidad antes IR · soles
| Mes | Media | P10 | P50 | P90 | P95 |
|---|---:|---:|---:|---:|---:|
| 2025-07 | 119,706.14 | 59,285.18 | 117,543.39 | 182,065.85 | 202,184.18 |
| 2025-08 | 101,137.76 | 42,108.92 | 98,221.80 | 164,108.30 | 184,364.89 |
| 2025-09 | 81,450.94 | 23,285.84 | 78,686.22 | 142,473.69 | 162,821.25 |
| 2025-10 | 83,507.82 | 24,396.41 | 80,800.79 | 145,467.65 | 165,350.40 |
| 2025-11 | 108,863.88 | 44,533.82 | 105,876.95 | 175,522.54 | 196,439.03 |
| 2025-12 | 135,874.25 | 67,901.24 | 132,502.53 | 208,050.96 | 230,849.88 |

### Caja con crédito supuesto · soles
| Mes | Media | P10 | P50 | P90 | P95 |
|---|---:|---:|---:|---:|---:|
| 2025-07 | 165,086.18 | 150,592.08 | 163,882.88 | 181,344.29 | 186,181.72 |
| 2025-08 | 278,150.81 | 246,789.36 | 277,850.29 | 310,040.70 | 319,100.60 |
| 2025-09 | 387,724.72 | 316,055.15 | 385,325.27 | 462,482.44 | 486,168.75 |
| 2025-10 | 477,642.08 | 372,112.39 | 473,548.27 | 589,518.75 | 623,309.11 |
| 2025-11 | 553,570.91 | 418,780.74 | 549,075.56 | 692,864.14 | 737,004.50 |
| 2025-12 | 637,922.43 | 476,076.81 | 633,592.57 | 804,009.43 | 856,321.68 |

### Ventas · soles
| Mes | Media | P10 | P50 | P90 | P95 |
|---|---:|---:|---:|---:|---:|
| 2025-07 | 861,190.59 | 745,800.00 | 856,000.00 | 987,000.00 | 1,023,500.00 |
| 2025-08 | 823,366.06 | 709,300.00 | 818,800.00 | 943,700.00 | 980,900.00 |
| 2025-09 | 785,268.77 | 673,500.00 | 782,300.00 | 900,400.00 | 936,900.00 |
| 2025-10 | 788,060.04 | 679,800.00 | 783,000.00 | 906,500.00 | 943,700.00 |
| 2025-11 | 834,243.25 | 716,800.00 | 827,200.00 | 958,200.00 | 1,002,010.00 |
| 2025-12 | 882,053.60 | 760,300.00 | 877,500.00 | 1,016,000.00 | 1,059,810.00 |

### Sensibilidad al factor común de actividades
| ρ | P(perforar julio, sin nuevo crédito) | Reserva P95 horizonte |
|---:|---:|---:|
| 0.00 | 1.90% | 0.00 |
| 0.30 | 14.68% | 7,976.64 |
| 0.60 | 22.17% | 15,105.27 |
| 0.90 | 26.50% | 21,255.55 |

### Convergencia · diciembre (media y error estándar)
| N | Utilidad media | EE utilidad | Caja sin crédito media | EE caja |
|---:|---:|---:|---:|---:|
| 2000 | 134,016.79 | 1,196.97 | 635,602.91 | 2,862.22 |
| 5000 | 134,943.99 | 765.56 | 636,628.89 | 1,825.17 |
| 10000 | 135,874.25 | 547.67 | 637,342.27 | 1,297.58 |

### Aportes Cov/Var a utilidad (media de seis meses; no causalidad)
| Fuente | Aporte |
|---|---:|
| demanda | 86.25% |
| precios | 6.59% |
| actividad | 7.16% |
| financiacion | -0.00% |

Reserva de liquidez P95 del déficit máximo de trayectoria: S/ 7,976.64. No sumar percentiles mensuales.

## Backtest
- caja: 83.33% dentro de P10–P90.
- utilidad: 100.00% dentro de P10–P90.
- demanda: 70.83% dentro de P10–P90.

## Límites
Caso íntegramente sintético. No se ajusta con verdad ni prueba. IC AR condicionales y Fisher aproximados (envolvente de los pares para la media entre líneas, no IC exacto), muestra corta E1; no corrigen sesgo de selección ridge. R-1 fixture de juicio hasta publicación A. Sin inventario valorizado ni costeo paralelo, utilidad antes IR aproximada, compras=consumo, demanda atendida, crédito automático francés supuesto sin límite (cuotas desde el siguiente mes), IR a cuenta; el riesgo de caja se mide sin crédito adicional, el backtest usa caja financiada. No sustituye un presupuesto de inventarios y estados contables completos. No implica cobertura garantizada. El JSON contiene sensibilidad, convergencia y Cov/Var. No se activa S14 por defecto.
