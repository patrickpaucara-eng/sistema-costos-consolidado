# S9 — revisión adversarial de S8 (MN 02)

Base: árbol local S8 y manifiesto de B_S8_DELTA.zip. La aceptación oficial previa de S7 (252 CBC) fue comunicada por el coordinador; no es la suite ejecutada aquí. No se crea M central ni nueva entidad PRES; estas son observaciones S9 para calificación. No se modifican A, C39-1, reglas de reparto, servidor HTTP ni pruebas heredadas.

## Hallazgos y medidas

| ID | Defecto/riesgo | Medida | Evidencia / límite |
|---|---|---|---|
| S9-M01 | Permisos suministrados como cadena `no-decidir` pasan por coincidencia de subcadena; diccionario puede contener permiso falso; acciones no hashables causan excepción fuera del despacho | Exigir colecciones explícitas de identidades, validar acción y datos antes de invocar proveedor, prohibir publicación C39 anidada en solicitud, validar índices/ID/fijaciones | Reproducción S8 devolvió 200 y ejecutó decisión ficticia. Pruebas sin solver; autenticación, aislamiento de empresa, CSRF y auditoría de HTTP siguen en anfitrión. |
| S9-M02 | Factible no óptima, Not Solved, Undefined no admitían nuevo intento | Permitir reintento sin duplicar hechos, mantener estado no activable e intentos previos | Inyección explícita del estado solver para probar flujo; no certifica comportamiento CBC al agotar tiempo. |
| S9-M03 | Indicadores de versión rechazada/antigua parecen actuales; exportación no advierte hechos inválidos pendientes de conciliar cuando revisión no cambió | Marcar proyección desactualizada, advertir en Excel, separar revisión y huellas actuales de las de la proyección | Reproducción de S8 y pruebas sin solver. |
| S9-M04 | Cambiar calendario fiscal, gastos, flujos o fecha de compromiso podía no exigir revisión económica K4 | Comparar políticas y resultados económicos, incluidas fechas y flujos | Contraejemplo `ir_pago` devuelve False en S8. Criterio deliberadamente prudente: cambios monetarios reales siempre revisión del gerente. |
| S9-M05 | Omitir EST pendiente elimina la actividad y permite consumir menos capacidad | Rechazar planificación si falta pendiente de alguna actividad publicada o existe aviso OT/actividad falta EST. Cero explícito es actividad terminada | C39 continúa legible; PLAN no inventa horas. A debe declarar cero o pendiente en publicación. |
| S9-M06 | Propuesta de OT nueva puede declarar cero insumos nominalmente requeridos | Exigir consumo >= cantidad nominal por insumo, sin recostear ni inventar convención de merma | Motor D1 sin KIT_MEC era aceptado; ahora se rechaza. Merma/rendimiento efectivo depende de A/PLAN. |
| S9-M07 | Carro requiere componentes con stock cero; riesgo de interpretar la existencia de receta de componente como disponibilidad o producción automática | Diagnóstico de cotas compartidas y prueba de no fabricación de transferencias, no se duplica el stock de motores entre OT | S9 devuelve déficit de 1 en dos OT obligatorias con stock 1. Ensayo CARRO_D1 con C39 real queda sin seleccionar (propuesta opcional), con cero compras, caja inicial preservada. Transferencias internas endógenas y coproductos no se implementan sin definición de salidas, tiempos, cantidades y valorización A. |
| S9-M08 | C39 idéntico no garantiza PLAN idéntico: una preimagen vieja puede pasar si no cambian los datos de A | Huella de la pareja A+PLAN y validación de preimagen, conservar huella C39 original. Exigir preimagen completa en sesiones reales nuevas. Compatibilidad explícita con replay histórico S7/S8 | Prueba de dos hechos sucesivos, bloqueo de preimagen vieja y rectificación con ID nuevo, conserva original y K4 pendiente. Validado diagnósticamente. No es firma digital; proveedor debe ser confiable. |
| S9-M09 | Simulación dependiente del orden de claves, NaN en colchón devuelve riesgo cero; NaN en caja previa infactible se oculta; cuantiles parciales sin cobertura | Orden estable de factores, validar finitud/dominios y percentiles, contabilizar cobertura de cuantiles de deuda y caja previa | Reproducción S8 con riesgo 0 incorrecto. Semilla + mismo mapa da mismos resultados. Distribuciones triangulares independientes; correlaciones y calibración no publicadas, no se inventan. |
| S9-M10 | No hay diagnóstico de infactibilidad accesible; compromiso textual se interpreta truthy; horarios pasados pueden pasar validación de calendario | Cotas necesarias de inventario y capacidad exclusiva, ventana vacía; compromiso booleano estricto; validar fecha del calendario/slots contra corte real | No pretende IIS ni identifica todas las causas; no relaja restricciones. S9 no fuerza nuevo horizonte ni inventa fecha de apertura; requiere datos reales. |

## Ocho riesgos residuales planteados en S8

| Riesgo | Resultado S9 | Residuo / aceptación |
|---|---|---|
| Componentes multinivel | M05–M07, prueba con C39 publicado y stock compartido | Producción y transferencias internas optimizadas entre niveles no modeladas: V3 B3 no declara cantidades de salida ni reglas de reconocimiento de transferencias. A debe publicar evidencias de transferencias y saldos; no agregar producción desde recetas ni duplicar costo completo. |
| Coproductos | Se conserva rechazo de producción sin receta propia y uso de stock publicado | Fundición: receta del proceso conjunto no basta para deducir rendimiento de cada salida; faltan coeficientes físicos, lotes, momento de salida y criterio de costo publicado. |
| Reprogramaciones sucesivas | M02/M03/M08, caso de dos eventos y rectificación | CBC y montaje reales pendientes. |
| Adversariales simultáneos | Regresión de los combinados S8, caso adicional publicación obsoleta y stock escaso | No se ha hecho una auditoría exhaustiva de combinaciones; no ampliar fuera de MN02. |
| Infactibilidad | M10, diagnóstico útil de cotas necesarias | Si no se viola una cota, no atribuir causa específica. IIS completo no implementado. No se relajan compromisos automáticamente. |
| Monte Carlo | M09, pruebas de semilla/cobertura/inviables | Dependencia estadística y calibración real no disponibles. |
| Servidor | M01/M03/M08 | Prueba HTTP/CSRF, aislamiento real y autenticación del anfitrión pendiente. |
| Horizontes mixtos | M10, regresión S7/S8 de frontera mensual y plazos | No se resuelve transferencia inter-OT ni operación que cruza períodos agregados; la restricción B1 continúa vigente. |

No se declara una certificación industrial ni un porcentaje de avance global. Se corrigen contraejemplos, no se afirma que ya no existen defectos. Las observaciones pendientes se deben evaluar junto al diseño de Claude y la publicación vigente.
