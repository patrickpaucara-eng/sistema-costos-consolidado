# Estado acumulativo — sesión 3 (29/11/2026)

**INCOMPLETO para producción.** "Oráculo superado" significa la prueba indicada, no aceptación del coordinador. No se asignan porcentajes arbitrarios. Las medidas provisionales se califican en REVISION_MEDIDAS_SESION3.md.

| Etapa | Estado actual | Evidencia y pendiente para cierre |
|---|---|---|
| N0 | Parcial, robustecido | Vistas PRES; entregas parciales, variación de precio, pago real con tesorería negativa, snapshot y bloqueo K4. 61 históricas adaptadas sin certificar: PuLP ausente, discrepancia V3/legado; MCD completo y corrección/replay pendientes. |
| N1 | Oráculo básico superado | Vigencias inclusivas y MEDIDO con aprobación; reglas por parámetro, vigencia intradía y calendario anidado pendientes. |
| N2 | Oráculo del caso + intercambio genérico probado | PLAN.xlsx y PLAN_OPERATIVO_DEMO.xlsx; validación de catálogo, referencias de modelo y fuentes; formato técnico JSON por registro, falta plantilla final C39 y validación de todos los cuadros con oráculo independiente. |
| N3 | Oráculo mensual superado en fixture | Producción y materiales; matriz de dominancia con stocks PT y MP. Sin receta/capacidad certificadas de A. |
| N4 | Réplica y automático probados con salvedad | 12 cajas PDF con desembolsos fijados; política mínima difiere; simulación con límite. Falta confirmar regla de deuda del caso y kardex real publicado A. |
| N5 | Conciliación y 12 balances probados | Utilidad corregida y balance mensual, saldos fiscales terminales y apertura de pérdidas en MILP. Falta oráculo mensual independiente y resolver calendario de pagos CIF. |
| N6 | Oráculo del cronograma superado | Cuota, 10 flujos; VAN con tasa declarada; tasa original no publicada. |
| N6b | Oráculo superado | CPPC y recuperación del caso; falta evaluación/calendario general integrado. |
| N7 | Bloqueado por fuente, mitigado | C38 original valida SERVITEC; hash de bytes y huella declarada separados; PRU 21.590909 vs 19; C39/R1 no publicados. No autorizar operación. |
| N8 | Doble solver y dominancia fixture superados | HiGHS y CBC vía CasADi, instancias a–g (c/f reconstruidas), enumeración exhaustiva pequeña, cotas derivadas, terminales y pérdidas de apertura. Política Marbell factible, utilidad óptima >= política; sin capacidad HH certificada. Pendiente PuLP oficial, C39, descuento IGV, coste futuro deuda, generación de líneas operativas. |
| N9 | Integración demostrativa probada | MILP unido a turnos y recursos; julio -20% caja/estados conservando ene–jun; hecho→corrida→borrador→K4, persistencia de demostración. Falta mapping C39/impacto real, flujos intraperíodo, correcciones, calendario y oráculo Excel independiente. |
| N10 | Dos pipelines Excel probados | Réplica + intercambio genérico → MILP → salida Excel con huella y procedencia; coordinador Python con snapshot. Servidor HTTP antiguo sigue demo en memoria, no integrado al coordinador persistente, sin autenticación; EXE no probado. |
| N11 | Oráculo cero dispersión y riesgo limitado superados | Cuantiles condicionados, probabilidad de infactibilidad, límites de crédito y semilla. Distribuciones/límites de sensibilidad no calibrados; falta estocástico A. |

Compuerta nueva: **86/86**. Estructural: **11/11**. `pytest -q` integral: exit 2, PuLP ausente; legado sin calculadora: 33 aprobadas, 1 fallida, 1 omitida. No se oculta ninguna falla. Los Word/PPT y el DBD de sesión 2 se conservan como entregables históricos; para estado actual usar este archivo y la revisión de medidas.
