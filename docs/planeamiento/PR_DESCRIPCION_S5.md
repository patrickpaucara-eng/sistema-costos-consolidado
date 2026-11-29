# B / S5 — correcciones C1–C10 MN 02

**Estado: entrega local para revisión; NO apta para abrir PR todavía.** Repositorio `patrickpaucara-eng/sistema-costos-consolidado`; base `desarrollo/planeamiento-b`, commit `caa544024fdb51edbfa8e77c29bcc6b66db1bf55`; rama `codex/B-S5` creada remotamente desde ese commit y verificada idéntica a la base (0 commits de adelanto y atraso). No se publicó código ni se abrió/unió PR. AGENTS.md exige COMPUERTA: VERDE antes del commit/PR; aquí no se puede clonar el repo ni instalar PuLP. El ZIP permite continuar sin cambiar A ni C39.

## Tabla de aceptación S5

| C | Estado | Resultado y salvedad |
|---|---|---|
| C1 | Con salvedad | Backend oficial `pulp`; oráculos y pruebas primarias lo exigen; SciPy opcional y skip si ausente; CasADi eliminado del código y dependencias activas. No se pudo ejecutar PuLP/CBC: falta módulo, sin red para instalarlo. |
| C2 | Con salvedad | Cuatro importaciones corregidas a `planeamiento.legado.*`, sin sustituir aserciones ni retirar pruebas. Las 34 pruebas de eventos/síntesis pasan. La recolección restante falla solo al importar PuLP (dos archivos); comprobar las 61 en el repo completo. |
| C3 | Hecho | Identidad inversa explícita y 14 partidas del balance reconstruidas; utilidad exacta 1,166,325.618151, inversión de M1/M2 da 1,258,843.618151, diferencia de redondeo +0.618151 respecto a cifra impresa. Total impreso 4,427,588; suma de partidas impresas 4,427,587 en cada lado. Tolerancia de un dólar. Tabla `MARBELL_CONCILIACION_S5.csv` con columna Correcto B. |
| C4 | Hecho (diferencia documentada) | Regla mínima con interés del mes, múltiplo de mil y amortización; 12 pruebas por mes. No reproduce febrero, marzo, mayo, sin forzar. Comparación de las 12 columnas en `MARBELL_PRESTAMO_S5.csv`. |
| C5 | Con salvedad | Una instrucción por línea, docstrings y separación del MILP en fases, dos funciones de solver; no se cambió el modelo matemático. Persisten funciones largas en validación/dominancia/eventos y algunas expresiones largas; legado preservado. Regresión de 160 pruebas en copia diagnóstica SciPy; pendiente PuLP. |
| C6 | Hecho (biblioteca local) | Fuera del código activo servidor, lanzador, pantalla, ejecutable, `__main__`, copia spec y validador duplicado. `SesionPlaneamiento` ofrece API interna; spec se carga únicamente desde `tools/mapa_b/spec.py`. Los documentos históricos de S4 permanecen como antecedentes, no instrucción vigente. Ver lista de borrados del paquete. |
| C7 | Hecho | S4 M64–M72 → M40–M48; antecedentes S1–S3 H40–H63, para no duplicar identificadores. No se renumera la metodología de A. |
| C8 | Con salvedad | Prueba obligatoria de PuLP/CBC con 20 OT, 3 recursos, 48 turnos, falla R2 desde turno 5, límite 10 s y cota de 5 cambios. Diagnóstico separado HiGHS: 0.049486 s, exactamente 5 cambios. Tiempo CBC no medido. |
| C9 | Hecho (fixture) | Al aceptar una OT con DES, BOB y PRU nacen tres compromisos con recurso/período; reserva atómica, duplicado idempotente y rollback ante insuficiencia probados. No triplica precio; actividad e importe entran como dato explícito de prueba, sin C39. |
| C10 | Con salvedad | Cuatro pruebas exigen solución factible, mínimo de cambios, linaje y borrador K4. Diagnóstico HiGHS pasa: camión 1 cambio, clausura 2, cancelación 0 de las OT restantes, falla de máquina 1. Los impactos son adaptadores sintéticos explícitos; PuLP/CBC pendiente. |

## C4: regla y diferencia

Sea `previa` la caja antes de financiación e interés, `saldo` la deuda anterior, `r=0.08/12` y `min=18000`. El desembolso mínimo es `1000 * max(0, ceil((min - previa + r*saldo)/(1000*(1-r))))`. Si no hay desembolso, amortización = `min(saldo, max(0, previa - r*saldo - min))`. Esta formulación incorpora el interés sobre el préstamo del mismo mes. La prueba verifica que un múltiplo menos perforaría la caja mínima.

| Mes | Préstamo cuadro 15 | Automático | Diferencia | Caja cuadro 15 | Caja automática (redondeada) | Diferencia |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 38000 | 38000 | 0 | 18967 | 18967 | 0 |
| 2 | 228000 | 226000 | -2000 | 20433 | 18447 | -1986 |
| 3 | 80000 | 77000 | -3000 | 23787 | 18833 | -4954 |
| 4 | 0 | 0 | 0 | 18000 | 18000 | 0 |
| 5 | 109000 | 106000 | -3000 | 21413 | 18433 | -2980 |
| 6 | 0 | 0 | 0 | 18000 | 18000 | 0 |
| 7 | 0 | 0 | 0 | 18000 | 18000 | 0 |
| 8 | 0 | 0 | 0 | 18000 | 18000 | 0 |
| 9 | 0 | 0 | 0 | 186140 | 186264 | 124 |
| 10 | 0 | 0 | 0 | 444590 | 444714 | 124 |
| 11 | 0 | 0 | 0 | 704210 | 704334 | 124 |
| 12 | 0 | 0 | 0 | 768950 | 769074 | 124 |

El caso no publica una regla adicional que justifique anticipar los 8,000 de diferencia en desembolsos. Mantener dos oráculos (política del PDF fijada y mínimo automático) y reportar diferencia en lugar de inventar otro colchón.

## C2 — correspondencia histórica

| Módulo histórico | Destino S5 | Aserciones |
|---|---|---|
| `test_calculadora` | `planeamiento.legado.calculadora` | Preservadas |
| `test_eventos` | `planeamiento.legado.eventos` | Preservadas |
| `test_lineas` | `planeamiento.legado.lineas`, calculadora, sintesis, eventos | Preservadas |
| `test_sintesis` | `planeamiento.legado.sintesis` | Preservadas |

No se retira ninguna prueba. Las pruebas HTTP propias se sustituyen por pruebas de las mismas operaciones de sesión interna, puesto que el servidor deja de existir por C6. No se alteran pruebas fuera de tests/planeamiento.

## Evidencia de ejecución

`evidencias/sesion5/pytest_oficial.txt`: salida íntegra de `PYTHONPATH=src python -m pytest tests/planeamiento -q`. Termina en `2 errors in collection` por `ModuleNotFoundError: No module named 'pulp'` (no se cuentan como pruebas aprobadas).

`evidencias/sesion5/pytest_sin_solver.txt`: `49 passed, 5 deselected in 0.08s` — selección de C3, C4, C9 y legado sin solver, sobre los archivos de entrega sin cambios de backend.

`evidencias/sesion5/pytest_diagnostico_scipy.txt`: `160 passed in 1.47s`, C8 `0.049486 s`, cinco cambios. Se hizo una copia temporal separada del árbol S5, se sustituyeron solo literales de backend de los tests no históricos de `pulp` a `scipy` y la etiqueta de medida, y se excluyeron los dos módulos históricos que importan PuLP. No se entregan esas sustituciones. Es un diagnóstico, no la compuerta oficial ni 160 pruebas PuLP. El código operativo de la copia era el de S5.

`evidencias/sesion5/compuerta_intento.txt`: `python tools/verificar.py` sobre el árbol parcial; script idéntico al blob remoto `49797c463db277b377514d9d1061adf506f6bfcf`. Falla recolección y luego no encuentra `src/reyna_local/contrato.py` del repo completo. No llega a imprimir COMPUERTA: VERDE. `git_remoto.txt` documenta DNS. No se creó un sustituto de A, ni se falseó la compuerta.

## Revisión requerida antes de PR

1. Aplicar el delta S5 en la rama ya creada (ver instrucciones de paquete); comprobar `git diff` limitado a rutas autorizadas y fila de tiempos.
2. Instalar las dependencias oficiales en el repo completo (PuLP 2.9.0, CBC disponible, openpyxl, pytest y dependencias del propio A). Para comprobar ausencia de SciPy, usar entorno donde no esté instalado, sin tocar código.
3. `python -m pytest tests/planeamiento -q -s` y `python tools/verificar.py`. Registrar salida real, confirmar 61 pruebas históricas y C8 ≤10 s en CBC. Si hay fallos, corregir código o documentar incompatibilidad V3 sin cambiar cifras/aserciones sin autorización. No emitir PR hasta VERDE.
4. Solo después, commit/push de `codex/B-S5` y PR contra `desarrollo/planeamiento-b`, sin merge. Actualizar esta tabla con la evidencia nueva y sustituir la salida de pytest por la real oficial.

Fuera de alcance: N12–N19; C39, costos A, src/reyna_local; pantallas/EXE. Las distribuciones y calendarios que no publica A siguen como [SUPUESTO: falta C39].


## Validación del coordinador (Claude, 29-nov-2026)
Aplicado con `APLICAR_S5.py` sobre `codex/B-S5` (base caa5440) y ejecutado con **PuLP 2.9 / CBC** (solver oficial).
- Primera corrida: 176 pasan, 12 fallan. (1) 11 de `legado/test_lineas.py`: `import calculadora` suelto en `src/planeamiento/legado/lineas.py` → corregido a `from planeamiento.legado import calculadora` (RA-S5-2). (2) `test_marbell_politica_y_dominancia[pulp]`: CBC entrega ~8 dígitos significativos y la verificación absoluta 1e-5 rechazaba la solución (residuos 3e-5…4e-3, relativos ≤ 4e-8); luego la reconstrucción de caja acumulaba 0.033 en 12 meses → tolerancias escaladas documentadas en `optimizador.Modelo.verificar` y `dominancia_marbell` (RA-S5-1). Las aserciones de las pruebas no se tocaron.
- Corrida final: **188/188 con PuLP/CBC**. C8: 20 OT × 3 recursos × 48 turnos con CBC en 0.50 s (≤ 10 s). C10: los 4 escenarios pasan con CBC. Utilidad Marbell con CBC: política 1,166,325.618, óptimo 1,176,925.645 (iguales a HiGHS).
- Siguen abiertos: C5 (pruebas aún densas en una línea; aceptable por ahora), K4 en C10 (confirmación del gerente: pantallas B 7–15 dic), C39 (coordinador).
