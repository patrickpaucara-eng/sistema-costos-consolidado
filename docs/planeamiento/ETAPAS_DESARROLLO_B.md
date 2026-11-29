# Estado MN 02 — sesión 4 (29/11/2026)

**Alcance: N0–N11 y N6b únicamente.** No se iniciaron N12–N19. «Hecho» indica aceptación local de la función/oráculo indicado, no compuerta final de Claude. Los supuestos se mantienen visibles. El PR debe permanecer sin unir.

| Pieza | Estado | Evidencia y salvedad/bloqueo |
|---|---|---|
| N0 — Adaptación PRES | Con salvedad | Catálogo y máquinas V3, dos relojes, receptor, replay, rectificación con linaje, recuperación de modelo obsoleto; 34 pruebas históricas sin solver pasan. Compuerta completa PuLP no ejecutable aquí; las demás pruebas históricas conservan expectativas del legado V2, no afirmar adaptación exhaustiva de cada caso. Falta cotejo del MCD físico original. |
| N1 — Parámetros con vigencia | Hecho | Vigencia inclusiva, transición y evidencia MEDIDO; granularidad intradía no disponible en fixture. |
| N2 — PLAN.xlsx y lector | Hecho | Valores y catálogos de Marbell y formato de intercambio genérico probados; estructura técnica provisional C39. |
| N3 — Producción y compras | Hecho | Cuadros 8–10 mes a mes en fixture; no recosteo en el núcleo B. |
| N4 — Inventarios, caja y préstamos | Con salvedad | Reproducción de caja/financiación PDF en 12 meses; algoritmo mínimo y variante CIF incurrido a 30 días probados y conciliados. PDF no justifica desembolsos superiores al mínimo; no forzar algoritmo. Kardex valorizado real depende de A. |
| N5 — Resultados, impuestos y balance | Con salvedad | Doce balances, verificación de flujo y cierre partida por partida PDF+M1+M2, contabilidad genérica con partidas explícitas y rechazo de libros que no concilian con el óptimo. ER mensual original independiente no publicado. Calendario CIF incurrido a 30 días marcado supuesto; C39 debe suministrar detalle real. |
| N6 — Deuda y evaluación financiera | Con salvedad | Cuota y flujos Superiora reproducidos; tasa original VAN no publicada; usa CPPC/Ke declarados. |
| N6b — CPPC y recuperación | Hecho | Oráculos de Superiora superados. |
| N7 — Contrato A | Bloqueado | R1 sí existe como código `contrato_A/fundamento.py`; C38 no contiene la ficha calculada de empresa/período. No se recalcula ni inventa. Claude publica C39. Campos sin soporte marcados [SUPUESTO: falta C39]. |
| N8 — Optimización MILP | Con salvedad | CBC vía CasADi y HiGHS, verificación cruzada, dominancia fixture; PuLP/CBC oficial pendiente de compuerta. Conflicto objetivo (g), datos c/f reconstruidos, capacidad HH faltante, IGV sobre descuento y deuda terminal documentados. |
| N9 — Reprogramación y linaje | Con salvedad | Receptor persistente → corrida → flujos y vistas PRES → aprobación K4; rectificaciones y replay sin pérdida de originales; escenarios julio y caja de prueba. Adaptador real de impactos C39 pendiente; caja/materiales certificados por período agregado, no intra-slot cuando hay varios slots; falta oráculo independiente julio. |
| N10 — Integración y exportación | Con salvedad | PLAN.xlsx → modelo → primera corrida → K4 → hecho → nueva corrida/K4 → Excel de versión almacenada; HTTP persistente y reapertura probados. Balance genérico se emite solo con partidas completas. Adaptador C39 y EXE Windows no probados; no es certificación industrial. |
| N11 — Monte Carlo | Con salvedad | Oráculo cero dispersión, reproducibilidad y riesgo con crédito limitado; faltan distribuciones empíricas de A. |

## Compuertas
- 106 pruebas V3/nuevas, 34 pruebas históricas locales sin solver (1 omitida por dependencia), 11 controles estructurales; resultados en `evidencias/sesion4/`.
- Compuerta histórica y oficial PuLP/CBC: bloqueada localmente por `ModuleNotFoundError: pulp`. No instalar shim ni ocultar error. Claude corre compuerta completa y revisa la correspondencia de pruebas V2→V3 antes de unir.
- Publicación: GitHub reportó permiso push para `patrickpaucara-eng/sistema-costos-reyna`, pero 292 ramas enumeradas sin `desarrollo/mono`; lectura directa del ref devolvió 404 «No commit found for the ref desarrollo/mono». No se creó rama alternativa, no se subió código ni se abrió PR.
- La entrega está preparada en `src/planeamiento/`, `tests/planeamiento/`, `docs/planeamiento/`; no reemplazar configuración global de pruebas o dependencias del repositorio.

## Actualización S5 — estado vigente

| Pieza | Estado | Evidencia / salvedad |
|---|---|---|
| N0 | Con salvedad | C2: imports reparados, 34 regresiones sin solver aprobadas; compuerta histórica pendiente. |
| N1 | Hecho | Se mantienen oráculos de vigencia. |
| N2 | Hecho | Lector/intercambio PLAN.xlsx, C39 no implementado. |
| N3 | Hecho | Producción y compras de Marbell. |
| N4 | Hecho con diferencia documentada | C4: 12 meses, mínimo automático y diferencia frente a cuadro 15; valorización real depende de A. |
| N5 | Hecho con salvedad | C3: identidad y balance partida por partida a un dólar; calendario real del CIF y ER mensual independiente siguen sin fuente. |
| N6 | Con salvedad | Tasa VAN original no publicada. |
| N6b | Hecho | CPPC y recuperación. |
| N7 | Bloqueado | C39 de Claude; [SUPUESTO: falta C39]. |
| N8 | Con salvedad | C1: PuLP/CBC oficial requerido; HiGHS diagnóstico pasa; CasADi retirado. |
| N9 | Con salvedad | C8–C10: pruebas nuevas, C9 reserva atómica; diagnósticos HiGHS pasan, rendimiento CBC no certificado, impactos reales C39 y disponibilidad intra-slot pendientes. |
| N10 | Con salvedad | C6: biblioteca interna, exportación y coordinación; no servidor propio ni pantallas; C39 y compuerta pendientes. |
| N11 | Con salvedad | Distribuciones reales de A pendientes. |

Compuerta oficial no verde. Rama remota creada, sin commits ni PR. Ver descripción S5 y evidencia, que prevalecen sobre el estado histórico anterior.
