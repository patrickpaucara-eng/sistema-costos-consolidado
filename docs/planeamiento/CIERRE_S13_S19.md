# Cierre acumulativo S13–S19 (ajuste de prioridad del dueño)
Base `codex/B-S12`, `ba48488`; aceptación previa comunicada: S12 341/341, árbol A+B 1,103, VERDE. No se ha publicado nada nuevo.

## Orden y estado
| Etapa | Estado | Evidencia / límite |
|---|---|---|
| S13 | Implementada | Puerto `Proveedor.leer`, A/Excel/JSON, C39-1 y huella sin cambio. Excel con hojas y META; números como texto JSON para conservar precisión. Una hoja ausente se declara; si rompe referencias C39, se rechaza el bloque. Plantilla incluida. |
| S13b | Implementada en Marbell; genérica con salvedad | Diez cédulas y dos puentes de conciliación, antes de programación en exportación operativa. Marbell usa `calcular`/`estados_replica` existentes con préstamos del PDF. Balance y utilidad Correcto B; detalle genérico no publicado se marca, no se inventa. No hay ER mensual impreso independiente. |
| S14 | Evolución experimental; apagada por defecto | Una matriz V3 con variables de red, saldos de frontera, financiación y prioridad lexicográfica. La activación requiere `activar_s14=True`. Sin CBC local no se habilita en operación. Primer período coincide con horizonte fino explícito; la alternativa agregada lejana se declara. |
| S15 | Implementada con salvedad | Capas y diario proyectado; valor completo publicado y PEP por consumo y actividad. Concilia con resultado de la misma corrida. Se requieren movimientos explícitos, apertura y conciliaciones de diferencias; no se deriva aún el diario completo de cualquier red C39. |
| S16 | Implementada en ensayo | K4, posición iniciada fija, cambios por nivel, cuatro adversariales. La actualización real requiere publicación A/PLAN y avance explícito; no habilita red real. |
| S17 | Implementada | CLI cargar/resolver/evento/aprobar/exportar vía PuenteB. Demostración autónoma sin servidor, sin instrucciones reales. PLAN complementario Excel (no sustituye C39). |
| S18 | Diagnóstico aprobado; certificación pendiente | Equivalencia de tres proveedores en V3 y S14, ciclo Excel con import A bloqueado y evento; taller de 20 OT × 3 niveles × 48 slots. Falta CBC oficial y compuerta A+B. |
| S19 | Capítulos entregados | Seis Markdown; MN02_2 empieza por cédulas. Cifras regenerables con `tools/planeamiento/evidencia_mn02.py`; límites y sintéticos explícitos. |

## Decisión de corte S14
Por instrucción del dueño, no se activa antes de estabilidad demostrada con CBC. Ausencia de PuLP local = no hay aceptación; queda apagada aun después de aprobar las pruebas hasta decisión explícita. Para ejecutar ruta vigente, usar el PLAN V3 existente sin red experimental. Si se proporciona una red sin `activar_s14=True`, se rechaza con explicación en vez de ignorarla. El ensayo `armar_red_c39` requiere datos declarados, y se marca de prueba. No cambia el esquema C39. No se adicionaron mecanismos de concurrencia ni de seguridad de archivos al producto. Se conserva la infraestructura S12.

## Resultados
- 338 pruebas en diagnóstico HiGHS; se excluyen dos módulos de legado que importan PuLP directamente. 25 pruebas nuevas; expectativa 366 oficiales si se conserva la base de 341. Oficial local: 255 aprobadas, 83 fallidas y 2 errores de recolección; falta PuLP. No se atribuye automáticamente todo fallo a la dependencia sin revisar el log; la comparación diagnóstica y la matriz son evidencias complementarias, no CBC.
- Regresión diferencial: 313/313 S12 en ambas copias; 412/412 matrices idénticas como multiconjunto de identificador de prueba y hash de nombres, cotas, integralidad, restricciones y objetivo. No se modificaron pruebas anteriores. No equivale a verificar todas las rutas posibles.
- Tiempo diagnóstico taller integrado: 0.496990 s en corrida registrada en esta sesión; 20 OT, 60 operaciones, 48 turnos y ventanas escalonadas. Falta medir CBC, no se garantiza tiempo industrial. Las nuevas pruebas mantienen backend oficial por defecto.
- Marbell: ver `evidencias/sesion18/MARBELL_CEDULAS.xlsx`, `CIFRAS_MN02.json`. La cédula monetaria MOD/CIF genérica exige desglose publicado; no se atribuye a C39 información que no contiene.

## Restricciones y aceptación
No se tocó A, `src/reyna_local`, C39-1 ni pruebas previas. No se creó servidor, EXE, costeo, PEPS ni entidades persistentes. No N12–N19 (S19 documental no es N19). No se añaden medidas de infraestructura al producto. Revisión de cambios de método y aceptación oficial por Claude; si algún test falla, mantener S14 apagado y devolver el defecto con evidencia. Las cifras del caso sintético no se presentan como operación empresarial real.

## Revisión final posterior a S18 (sustituye cifras locales anteriores)

| Solicitud | Resultado |
|---|---|
| 1. M-1/M-2/M-3 | CIF y conciliación ampliados; efecto neto al dólar y asiento completo, M-3 rechazada. |
| 2. Caja doble | 455,000/447,000; diferencias de préstamos, caja, intereses y amortizaciones por mes. ER y balance corresponden a PDF. |
| 3. Cédulas ensambladora | Exportador genérico y proporciones REAL implementados y probados con oráculo explícitamente sintético. Excel incluido con las tres OT y montos globales, pero desglose REAL pendiente de regenerar con A. |
| 4. PLAN común | Excel y tres propuestas con fechas, ofertas y caja declaradas como ensayo. |
| 5. Pruebas nuevas | 12 aprobadas, 17 omitidas por falta de PuLP; 29 nodos (25 originales + 4). Pruebas S12 intactas. |
| 6. Certificador | `tools/planeamiento/certificar_cbc.py`; diagnostica si falta CBC y no declara verde. Comparación alternativa y tiempos en evidencia. |
| 7. MN02_5 | Generado desde evidencia reproducible: M1–M3, Superiora, tres proveedores. |

Regresión local diagnóstica final: 342 aprobadas con HiGHS, excluyendo `legado/test_calculadora.py` y `legado/test_lineas.py` que requieren PuLP al importar. Se utiliza un plugin temporal de diagnóstico, no el solver oficial ni una modificación de las aserciones. Las pruebas nuevas, en ejecución normal, producen 12 aprobadas y 17 omitidas, motivo exacto solicitado. No se ejecutó CBC local. Expectativa en base íntegra: 341 + 29 = 370, por certificar. La comparación S12 de 412 matrices pertenece a la entrega anterior; esta revisión no modifica la formulación MILP, solo síntesis y datos de ensayo.

Bloqueo de datos: la publicación JSON de C39 disponible por separado no contiene `objetos`. Los intentos de localizar la publicación completa en GitHub devolvieron 404; las pruebas de K2 confirman que se genera con el motor A en ejecución. El libro y código anteriores disponibles localmente no cierran el caso; no se usan como sustituto ni se imputan porcentajes ficticios. El certificador utiliza el motor existente y la publicación REAL del mismo mes, sin incorporar un nuevo costeo. Por ello la mejora 3 queda parcialmente aceptable, no se afirma haber obtenido MD/MOD/CIF REAL. El PLAN es compartido y reproducible; S14 permanece apagada.
