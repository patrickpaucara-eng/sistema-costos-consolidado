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
| 2025-07 | 150,498.46 | 30,425.78 | 100.00% | 178,173.89 |
| 2025-08 | 150,498.39 | 13,552.84 | 100.00% | 232,481.50 |
| 2025-09 | 150,525.93 | -1,795.28 | 100.00% | 319,064.67 |
| 2025-10 | 150,509.33 | -498.53 | 100.00% | 422,805.56 |
| 2025-11 | 150,504.67 | 20,426.45 | 100.00% | 537,673.75 |
| 2025-12 | 150,500.15 | 43,444.35 | 99.99% | 636,183.12 |

### Utilidad antes IR · soles
| Mes | Media | P10 | P50 | P90 | P95 |
|---|---:|---:|---:|---:|---:|
| 2025-07 | 32,455.39 | -14,992.58 | 30,425.78 | 81,902.97 | 97,991.55 |
| 2025-08 | 16,276.05 | -30,940.89 | 13,552.84 | 66,960.11 | 82,452.13 |
| 2025-09 | 374.33 | -45,517.67 | -1,795.28 | 49,608.85 | 66,145.23 |
| 2025-10 | 1,968.50 | -44,881.01 | -498.53 | 51,273.02 | 68,875.83 |
| 2025-11 | 23,096.95 | -28,680.59 | 20,426.45 | 77,372.41 | 95,064.94 |
| 2025-12 | 45,938.84 | -9,605.32 | 43,444.35 | 104,670.08 | 124,635.06 |

### Caja con crédito supuesto · soles
| Mes | Media | P10 | P50 | P90 | P95 |
|---|---:|---:|---:|---:|---:|
| 2025-07 | 150,501.21 | 150,099.20 | 150,498.46 | 150,906.11 | 150,951.63 |
| 2025-08 | 150,514.25 | 150,103.83 | 150,498.39 | 150,900.96 | 150,951.09 |
| 2025-09 | 151,390.20 | 150,104.21 | 150,525.93 | 150,945.47 | 150,997.27 |
| 2025-10 | 151,048.77 | 150,106.41 | 150,509.33 | 150,920.17 | 150,972.24 |
| 2025-11 | 150,669.87 | 150,101.66 | 150,504.67 | 150,905.58 | 150,959.08 |
| 2025-12 | 150,758.07 | 150,097.56 | 150,500.15 | 150,911.95 | 150,958.25 |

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
| 0.00 | 100.00% | 633,119.41 |
| 0.30 | 100.00% | 636,479.43 |
| 0.60 | 100.00% | 638,953.39 |
| 0.90 | 100.00% | 641,060.36 |

### Convergencia · diciembre (media y error estándar)
| N | Utilidad media | EE utilidad | Caja sin crédito media | EE caja |
|---:|---:|---:|---:|---:|
| 2000 | 44,235.93 | 984.19 | -322,992.81 | 2,312.05 |
| 5000 | 45,080.43 | 629.56 | -322,244.51 | 1,472.69 |
| 10000 | 45,938.84 | 449.81 | -321,955.49 | 1,041.76 |

### Aportes Cov/Var a utilidad (media de seis meses; no causalidad)
| Fuente | Aporte |
|---|---:|
| demanda | 85.75% |
| precios | 10.13% |
| actividad | 4.04% |
| financiacion | 0.08% |

Reserva de liquidez P95 del déficit máximo de trayectoria: S/ 636,183.12. No sumar percentiles mensuales.

## Backtest
- caja: 50.00% dentro de P10–P90.
- utilidad: 66.67% dentro de P10–P90.
- demanda: 70.83% dentro de P10–P90.

## Límites
Caso íntegramente sintético. No se ajusta con verdad ni prueba. IC AR condicionales y Fisher aproximados (envolvente de los pares para la media entre líneas, no IC exacto), muestra corta E1; no corrigen sesgo de selección ridge. R-1 publicado por A en K7-C sobre la historia sintética v4: 8 regresiones y 3 triangulares, rho = 0.2849147841619269, calibración enero 2023–junio 2025. No es un fixture de juicio de B ni una calibración con datos empresariales reales. El backtest ex ante de B no equivale al backtest condicional por actividad de A. Sin inventario valorizado ni costeo paralelo, utilidad antes IR aproximada, compras=consumo, demanda atendida, crédito automático francés supuesto sin límite (cuotas desde el siguiente mes), IR a cuenta; el riesgo de caja se mide sin crédito adicional, el backtest usa caja financiada. No sustituye un presupuesto de inventarios y estados contables completos. No implica cobertura garantizada. El JSON contiene sensibilidad, convergencia y Cov/Var. No se activa S14 por defecto.
