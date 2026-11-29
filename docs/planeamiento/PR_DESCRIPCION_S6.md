# S6 · Delta de planeamiento B (MN 02)
Base solicitada: `codex/B-S5`, `822cee6` (PR #70 abierto según la orden). No se modificó GitHub. Reconstrucción local desde S4 + delta S5 + los cinco archivos del coordinador. El resto del repositorio A no está presente. La orden reporta compuerta verde en la base; no se ha certificado aquí.

## Estado por tarea (orden de ejecución; cierre acumulativo)
| Tarea | Estado | Evidencia y límite |
|---|---|---|
| S6-0 | Hecho | Parche 5/5 aplicado y hashes verificados. No reaplicar en 822cee6. |
| S6-1 | Hecho en legibilidad; salvedad CBC | 324 funciones fuente, ninguna >40 líneas; cero operadores `;`. Cuatro suites, 71 funciones, 239 aserciones conservadas. 105 matrices idénticas. Regresión oficial del legado requiere PuLP. |
| S6-2 | Implementado; aceptación parcial | Vigencias PLAN, horizonte editable, arrastre y VAN. Pruebas de vigencia, cambio del horizonte y VAN aprobadas. Prueba de arrastre MILP pendiente CBC. |
| S6-3 | Implementado; aceptación parcial | K4, revisión, actor/fecha, aprobación/rechazo/ajuste y modos automáticos autorizados. Pruebas puras de autorización y comunicado aprobadas. Ciclo C10 y AUTO con CBC pendiente. |
| S6-4 | Implementado; aceptación parcial | C39 validado; fixture B marcado. Se rechaza capacidad faltante y se admite cero explícito. Pruebas de consumo CBC y archivo real A pendientes. |
| S6-5 | Implementado; aceptación parcial | JSON gerente/operario y HTML estático; cuatro snapshots C10 aprobados; prueba integral de C10 con CBC pendiente. No servidor. |

## Pruebas reproducibles
- `PYTHONPATH=src python -m pytest tests/planeamiento -q`: 2 errores de colección por PuLP; salida oficial `pytest.txt`.
- `PYTHONPATH=src python -m pytest tests/planeamiento -q --continue-on-collection-errors`: **157 passed, 41 failed, 2 errors**. S6 anterior 146/40/2; se agregan 11 aprobadas y una prueba CBC pendiente. Los 40 nodos de fallo anteriores coinciden exactamente.
- Cierre adicional: `PYTHONPATH=src python -m pytest tests/planeamiento/test_s6_cierre.py -q -k 'not cbc'`: 11 passed, 1 deselected. S6 total: 38 casos nuevos, 28 aprobados localmente, 10 pendientes de CBC.
- Auditoría diferencial: 105 matrices de las pruebas existentes son idénticas antes y después (incluidas 40 llamadas PuLP que no pudieron resolver). 106 matrices finales al agregar una nueva llamada. Se conserva el backend original; no constituye verificación de optimalidad.
- No se instaló PuLP (índice sin distribución y fallo de acceso al wheel oficial). No se sustituyó CBC; la orden lo prohíbe. No se certifica la compuerta. La ejecución oficial y el C39 real son las validaciones externas pendientes.

## Medidas y decisiones para revisión puntual
| Medida | Justificación | Riesgo residual / prueba exigida |
|---|---|---|
| Vigencias | Valores iniciales editables desde `PARAMETROS_VIGENCIA`; corte explícito. Arrastre A 100%/4 ejercicios, B 50%/sin límite; tasa VAN calculada CPPC o usuario. | Calendario por turno requiere duración declarada y series compatibles. No extrapolar datos; si no coinciden se rechazan. Régimen fiscal seleccionado al corte, no cambia dentro de la misma proyección. |
| VAN | CPPC como tasa por defecto; Ke histórico se conserva como referencia separada, no oráculo del VAN impreso. | La tasa del PDF no se publicó; no se fuerza coincidencia. Prueba manual de flujo -100/+110 a 10%=0 y CPPC 5%=4.7619. |
| K4 | Diferencia por actividad contra última versión aprobada; rechazo conserva vigente; ajuste fija asignaciones y reoptimiza. AUTO requiere autorización expresa, primer plan siempre manual; umbral estricto menor a n. | Medir flujo de cuatro eventos con CBC, revisar criterio de contar cambios por actividad/OT en vez de importe. Ante riesgo, vista operario retiene instrucciones afectadas sin emitir las nuevas. |
| C39 | SHA canónico, referencias, tipos, importes y unidades comprobados. Se consume `libre_h`, costos y stock publicados, no se recostea A. | El esquema no contiene precio, caja, penalidad ni política de cobro/pago; se exigen desde PLAN. No asumir capacidad futura ni compras; recurso compartido sin capacidad conjunta se rechaza; calendario publicado mensual. Revisar con el contrato real. La ausencia de capacidad de un recurso/período se rechaza; un cero explícito se admite. |
| Fixture | `[SUPUESTO: fixture B]` en tests/datos/c39/fixture_B.json, sustituible por coordinador cuando publique el archivo real. | No representa empresa real. No tocar pruebas de A. |
| Vistas | JSON puro gerente/operario, plantilla estática sin servidor, botones estructurales; sin instrucciones de borrador. | Integración con servidor único corresponde a Claude. Días de riesgo solo si calendario lo permite. Se advierte si el modelo está desactualizado, hay hechos pendientes o se usa fixture. |
| Legibilidad | Funciones menores para validación, programación, finanzas y optimizador. Predicados de las 4 suites densas conservados. | Cero funciones mayores a 40 líneas; falta ejecutar la regresión del legado con CBC. |

## Medidas adicionales de robustez del cierre
| Medida | Evidencia | Criterio para revisión |
|---|---|---|
| Autorización AUTO | Prueba pura impide autorización vacía | Primera versión manual; auto solo con autorización expresa. |
| Comunicados obsoletos | Prueba de referencia a última versión vigente | Eliminar posiciones no aprobadas del término de estabilidad. |
| Hechos pendientes | Prueba pura de advertencia y retención de instrucciones | No publicar una propuesta aunque se obtenga óptimo si faltan hechos por conciliar. |
| Parada conocida | Prueba de tarea que ocupa dos turnos con segundo indisponible | No iniciar tarea que no puede terminar según disponibilidad conocida. |
| C39 | Prueba de capacidad ausente frente a cero explícito | Nunca convertir ausencia de dato en capacidad conocida. |
| Horizonte | Prueba de edición PLAN (6 turnos a 3 turnos y 1 día) | Exigir capacidad/caja coherentes con la nueva granularidad y ambos límites del calendario. |
| C10 vistas | Cuatro snapshots manuales, cambios 1/2/1/1 | Se prueba el JSON y la retención, no el óptimo; pruebas CBC completas siguen pendientes. |
| HTML | Render mediante textContent, cambios legibles y advertencias | Botones desactivados hasta integración con servidor único. |

## Alcance
No se tocó src/reyna_local, cálculo A, pruebas existentes fuera de tests/planeamiento ni entidades nuevas PRES. Única ruta adicional de pruebas: fixture expresamente solicitado. No se hizo servidor, EXE, N12–N19 ni se publicó C39 de A. Las políticas y las vistas son biblioteca; JSON/HTML son adaptadores sin persistencia nueva. La base local incluye spec canónico solo para ejecutar pruebas; no se incluye copia de spec en delta.

## Avance N0–N11 (no confundir implementación y aceptación)
| N | Pieza | Estado al cierre S6 |
|---|---|---|
| N0 | Modelo PRES | Con salvedad: CBC y revisión completa |
| N1 | Parámetros con vigencia | Ampliado, pruebas puras aprobadas |
| N2 | PLAN y lector | Ampliado con parámetros; series verificadas |
| N3 | Producción y compras | Conservado de S5, no regresión CBC local |
| N4 | Inventarios, caja y préstamos | Diferencias documentadas S5; C39 stock pendiente CBC |
| N5 | Resultados, impuestos y balance | Identidad S5; nuevo arrastre pendiente CBC |
| N6 | Deuda y evaluación | CPPC por defecto y VAN declarado, pruebas puras |
| N6b | CPPC y recuperación | Conservado; prueba CPPC |
| N7 | Contrato A | Lector C39 implementado; fixture supuesto, real pendiente |
| N8 | MILP | Refactorizado; certificación CBC pendiente |
| N9 | Reprogramación y linaje | K4 ampliado; ciclo CBC pendiente |
| N10 | Integración/exportación | PLAN y vistas puras; sin servidor propio |
| N11 | Monte Carlo | Conservado; no recalibrado |

## Continuidad
Aplicar desde carpeta extraída con `python APLICAR_S6.py /ruta/repo` en checkout limpio basado exactamente en 822cee6 (rama codex/B-S5 o codex/B-S6). Verificar `git diff`, ejecutar `PYTHONPATH=src python -m pytest tests/planeamiento -q` y la compuerta del repo. El script no crea commits ni publica. Si algún hash de preimagen no coincide, cotejar con la base oficial; no forzar. Claude decide aceptación y merge. Tiempo inicial: 14:19–14:39. Cierre adicional con inicio aproximado; ver CSV.
