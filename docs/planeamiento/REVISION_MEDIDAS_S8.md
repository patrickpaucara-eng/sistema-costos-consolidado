# S8 — auditoría de las 12 medidas S7 (para calificación independiente)

Base: S7, 252/252 CBC según informe de Claude (PR #71). No se asignan nuevos números M centrales. Las evidencias locales son diagnósticas; no equivalen a la compuerta oficial.

| Medida S7 | Revisión / contraejemplo | Decisión y evidencia S8 | Residuo |
|---|---|---|---|
| M01 CAS | Escritor obsoleto y actor no autorizado | Conservar CAS; `atender` exige permisos del anfitrión, revisión y recurso autorizado; test_servidor_b_permiso | Prueba HTTP/concurrencia real pendiente |
| M02 recuperación | Corte entre persistencia y cálculo | Conservar replay; regresión existente intacta | Windows/FS anfitrión no probado |
| M03 publicación | Bloque correcto no implica empresa ni autenticidad | Conservar huella e identidad de sesión; validar envoltura con validador oficial de A cuando está disponible | Hash no es firma; proveedor anfitrión de confianza |
| M04 fixture | C39 real sin órdenes abiertas no equivale a plan real | Propuestas de ensayo explícitas, bloqueo operativo y diagnóstico, prueba con huella publicada | Pedidos reales y datos económicos no publicados |
| M05 desagregación | Descontar dos veces capacidad comprometida | Recuperar solo reserva trazada por OT/actividad/recurso/mes y limitada por pendientes y comprometida; default libre_h; pruebas con sobrecompromiso | A/gerente debe declarar qué reserva se reemplaza; recursos físicos nulos |
| M06 reserva | OT de dos etapas, entrada material/dinero entre etapas: S7 infactible | POR_ACTIVIDAD con fracciones completas; enumeración de cuatro inicios, S8 recupera único factible; auditoría independiente de saldos | No anticipa ventas, compras, préstamos no fechados; no representa todos los flujos endógenos intraturno |
| M07 plazos | Período modelo no equivale a 30 días | Conservar calendario y políticas de vigencia; prueba regresión | Cobranza/tributación real requiere calendario contractual |
| M08 compras | Coproductos no tienen recetas separadas | Rechazar OT sin receta; usar stock de coproductos existentes para ensayo de motor, no producirlos artificialmente | Producción conjunta, transferencias entre niveles y merma efectiva requieren datos y decisión de A/gerente |
| M09 K4 | Fecha omitida no debe degradar compromiso | Fecha PLAN declarada, origen/vigencia y no degradación; test_fecha_faltante; permisos actor | Autenticación y autorización efectivas del anfitrión |
| M10 instrucciones | Capacidad por actividad sin identificador físico no es orden a operario | Bloquear instrucción real para recurso no identificado y toda instrucción de ensayo | Identificación real y calendario requerido |
| M11 conciliación | C39 no trae partidas contables completas | Conservar conciliación bruta y auditar saldos temporales, no fabricar balance de ensambladora | Partidas de A/PLAN y apertura real necesarias |
| M12 API | B no debe crear HTTP paralelo; acciones sin permiso | `api_servidor.atender`, vistas y callback anfitrión, prueba de ensayo API→K4→Excel | Montaje real, CSRF, aislamiento de sesión, navegación y compuerta quedan pendientes |

## Decisiones adicionales
- Mantener objetivos lexicográficos y CBC oficial. Si solver solo encuentra incumbente verificado, distinguir `Factible no óptima` y no emitir versión operativa; no informar brecha numérica inexistente. La rama CBC nueva aún necesita prueba oficial.
- Tasas publicadas `*_H` se identifican por correspondencia explícita PLAN; no se infiere unidad por sufijo ni se duplica costo de venta.
- Reserva temporal: ingresos externos confirmados disponibles antes del inicio del slot, pagos y consumos al inicio indicado. Fracciones exactas por OT/material/pago. Egresos agregados sin fecha fina se reservan al inicio, incluidos intereses, compras, multas e impuestos; entradas endógenas sin fecha no se anticipan. S8 relaja S7 solo con datos explícitos; no garantiza optimalidad respecto a una realidad no publicada. Si no hay perfil fino, S7 permanece como alternativa.
- Compromisos reales conservan obligatoriedad; propuestas de ensayo no se presentan como pedidos aceptados. La regla de no inventar fecha prevalece sobre convertir automáticamente compromisos a propuestas.
