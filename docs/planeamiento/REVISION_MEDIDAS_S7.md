# Medidas S7 para revisión y calificación del coordinador

No se asignan números M por cuenta propia (evitar colisiones con registro central). Todas son propuestas operativas del lado B, no cambios autorizados de C39/PRES.

| ID | Medida y criterio | Evidencia | Riesgo residual / decisión requerida |
|---|---|---|---|
| S7-M01 | Snapshot CAS con bloqueo de fichero y reemplazo atómico; pierde escritor obsoleto, no hecho | test_snapshot_* | Bloqueos OS locales, no almacenamiento distribuido; anfitrión serializa por sesión. |
| S7-M02 | Persistir antes de resolver y reconstruir desde apertura tras corte | test_recuperacion_* | Durabilidad del disco/FS anfitrión; probar Windows real. |
| S7-M03 | Publicación inmutable y cadena por huella; fecha de hecho, empresa y moneda | test_adaptador_publicacion_*, test_hecho_sin_publicacion_* | A debe publicar datos correctos; huella no es firma ni autentica emisor. No se modifica esquema. |
| S7-M04 | Fixture exclusivamente ensayo; falta de C39 implica bloqueo explícito | test_puente_fixture_* | Se exige contrato completo y periodo_base=periodo_actual para operación real; Claude confirma esa condición o ajusta explícitamente. |
| S7-M05 | Calendario físico de PLAN, suma de horas <= libre_h mensual | test_c39_desagregacion_*, test_corte_mes_* | Sin interpolar disponibilidad, horas, cobros ni insumos. Cortar semana en frontera mensual; fechas locales uniformes. |
| S7-M06 | Reserva conservadora: consumo y pago OT completos al comenzar; no anticipar compra/crédito ni venta optimizada | matriz verificada por enumeración y test_reserva_cbc_* | Política suficiente pero no necesaria; puede declarar infactibilidad conservadora donde un calendario real más detallado sería factible. No afirmar óptimo económico intra-slot. |
| S7-M07 | Cobranza desde cierre y pago proveedor desde inicio con días calendario; plazo cero dentro del período | test_plazo_calendario_* | Convención explícita a validar, no regla tributaria/contractual universal; multa sigue en unidad de período del modelo. Los perfiles diferidos deben declarar unidad PERIODO_MODELO, ejercicios fiscales explícitos. |
| S7-M08 | Compra con límite y precio explícitos de oferta; stock A no sobrescrito; no consumo doble de componentes | test_compra_declarada_* | PLAN debe declarar consumo pendiente directo y almacén; precios no deducidos del costo contable. |
| S7-M09 | K4 compara fechas reales, no índices; exige revisión temporal/económica y autorización por tipo en C39 real | test_corte_mes_*, test_k4_real_* | Actores autenticados y autorización escrita vigentes dependen del anfitrión. Se privilegia retener ante duda; no autoejecutar compra/pago. |
| S7-M10 | Retener tareas cuando hecho, calendario, recurso, propuesta o reserva no certificados | test_s7_integracion + legado | En real solo versión aprobada actual; no liberar operación por fixture. Revisar rutas del servidor. |
| S7-M11 | Conciliación de ingresos/gastos brutos; PRES separa turnos del mismo día | test_estado_no_acepta_*, test_pres_separa_* | Partidas completas y criterios reales los publica A/PLAN; no se inventa asiento. |
| S7-M12 | API interna exporta versión persistida (incluye saldos, actividades, inventario y deuda) | test_exportacion_*, E2E CBC pendiente | Sin servidor propio; anfitrión asume permisos, sesión y errores. |

## Límites de aceptación
La matriz de reserva es una alternativa explícita del modelo B: comparar con restricciones oficiales de V3. No existe una garantía de universalidad, de optimalidad ante información no publicada, ni de disponibilidad 24/7. Probar rendimiento CBC del taller C8 y de la nueva reserva. Si CBC revela defecto de código, no atribuirlo automáticamente a dependencias. La entrega se limita a MN 02.
