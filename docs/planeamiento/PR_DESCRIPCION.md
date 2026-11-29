# MN 02 — Planeamiento B: cierre local y revisión de compuerta

**Borrador para PR, no publicado.** Head: `desarrollo/planeamiento-b`. Base: `desarrollo/mono`. No unir: Claude revisa, ejecuta la compuerta oficial y decide la unión.

## Alcance
Solo N0–N11 y N6b. No N12–N19. Fuentes originales conservadas; código en `src/planeamiento/`, pruebas en `tests/planeamiento/`, documentos y evidencia en `docs/planeamiento/`. No se modifican archivos globales del repositorio. R1 existe como constructor en `contrato_A/fundamento.py`; resultado C39 no publicado. N7 mantiene los datos sin respaldo marcados `[SUPUESTO: falta C39]`.

## Estado por pieza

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

## Evidencia y compuerta
- 106/106 pruebas nuevas aprobadas; 34 pruebas históricas sin solver aprobadas y una omitida por dependencia; 11/11 controles estructurales. No equivalen a la compuerta de las 61 pruebas históricas adaptadas.
- Pytest integral: error de colección `ModuleNotFoundError: pulp`. Se verificó el MILP por HiGHS y CBC/CasADi; no sustituye la compuerta oficial PuLP/CBC.
- N4/N5: variante réplica PDF y variante de financiación mínima separadas; CIF incurrido pagado a 30 días como supuesto explícito. Conciliación de 12 meses y balance anual contra cuadro 18 corregido. Falta evidencia de calendario real y ER mensual independiente.
- N9/N10: integración demostrada de Excel, modelo, corrida, aprobación, hecho, replay y exportación persistente. No certifica impactos reales de A ni caja/materiales intraperíodo; balance genérico requiere partidas explícitas conciliadas.
- Medidas M64–M72 en `REVISION_MEDIDAS_SESION4.md`; consultas y supuestos en `CONSULTAS_IA_CENTRAL.md` y `DECISIONES_METODOLOGICAS.md`. Resultados reproducibles en `evidencias/sesion4/`.

## Bloqueo de publicación
Acceso push confirmado al repositorio privado `patrickpaucara-eng/sistema-costos-reyna`. Enumeración de 292 ramas y lectura directa de `desarrollo/mono`: 404 `No commit found for the ref desarrollo/mono`. No se creó rama desde otra base. No se subió código, no hay PR y no hubo merge. El git remoto del contenedor no resuelve github.com.

## Procedimiento para Claude (desde un clon autorizado, una vez publicada la base exacta)
1. Verificar árbol limpio, base publicada y ausencia de rama destino; no sobrescribir una rama existente. Ejecutar `git fetch origin` y `git show-ref --verify refs/remotes/origin/desarrollo/mono`.
2. `git switch -c desarrollo/planeamiento-b origin/desarrollo/mono`.
3. Extraer ZIP en carpeta temporal y comparar las tres rutas con el árbol de la base; resolver colisiones explícitamente antes de copiar. Verificar manifiesto SHA256. No copiar archivos fuera de las tres rutas.
4. En entorno de pruebas con PuLP/CBC y dependencias disponibles, ejecutar `python -m pytest -c docs/planeamiento/pytest.ini -q` y revisar adaptación de los casos históricos al contrato V3, sin ocultar fallos. Ejecutar también la compuerta global del repositorio según sus instrucciones.
5. Revisar `git diff --stat` y `git status --short`; agregar únicamente `src/planeamiento`, `tests/planeamiento`, `docs/planeamiento`. Revisar `git diff --cached`; confirmar que no haya cambios ajenos. Commit y `git push -u origin desarrollo/planeamiento-b`.
6. `gh pr create --base desarrollo/mono --head desarrollo/planeamiento-b --title "MN 02: Planeamiento B — revisión de compuerta" --body-file docs/planeamiento/PR_DESCRIPCION.md`.
7. No ejecutar merge desde esta entrega. Claude registra el resultado de revisión y decide la unión.
