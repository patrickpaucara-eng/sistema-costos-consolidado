# Manual MN 02 · Planeamiento B

**Uso:** biblioteca del servidor único; versión de integración previa a aceptación. B planifica, no calcula costos ni registra hechos ficticios. La fuente contable es A. Las pantallas se montan en el servidor único; las funciones del adaptador se pueden probar sin servidor. Los archivos de demostración nunca habilitan instrucciones reales.

## Flujo del gerente

| Paso | Qué hacer | Qué verificar antes de continuar |
|---|---|---|
| 1 | Cargar publicación C39 completa y PLAN de la empresa (fecha de corte, políticas y demanda). | Empresa, moneda, huella, capacidad libre, faltantes, fechas, stock. No completar faltantes con cero sin evidencia. |
| 2 | Calcular propuesta y revisar diferencias. | Compromisos, caja mínima, actividades, recursos, atraso, resultado y datos supuestos. Una propuesta no óptima, obsoleta o bloqueada no autoriza trabajo. |
| 3 | Aprobar, ajustar o rechazar K4. | Revisión actual, autorizador, motivo y efecto económico. Solo lo aprobado y respaldado se comunica. |

Ante un hecho (pedido, parada, llegada, pago), el servidor registra el hecho y suministra publicación A+PLAN actualizada. Si falta el dato, se conserva el hecho, se bloquea la nueva instrucción afectada y se solicita conciliación. Si hay conflicto de sesión, recargar revisión y consultar antes de decidir otra vez. No volver a crear sesión para borrar el historial.

## Operario

Consultar su recurso y turno autorizados. La vista devuelve instrucciones solo de una versión vigente y segura, no de un borrador ni un fixture. Si hay parada, ausencia de datos, hecho pendiente o instrucción retenida, consultar responsable; no ejecutar una orden basándose en el Excel de una versión anterior.

## Datos indispensables

C39: publicación validada y huella, capacidad/recetas/stock/tasas/costos unitarios, OT pendientes, faltantes. PLAN: fecha de corte, calendarios, precios y pagos, caja inicial/mínima, plazos, impuestos, demanda, políticas con vigencia, autorizaciones K4. Un recurso nulo de C39 permite análisis por actividad, no instrucción a una máquina sin identidad. No recalcular tasas ni valorizar material en B. Se conserva la regla de valoración de A.

## Ensayo de red multinivel (S10, no operación)

`planeamiento.red_productiva.planificar_red(modelo)` recibe los slots y períodos contiguos, disponibilidad 0/1 por recurso, stock, llegadas, entregas, cobros/pagos por frontera, caja y lotes explícitos. El resultado contiene programación, ledger físico, saldos y horas por período; `operativo=False`. La entrada `docs/planeamiento/evidencias/sesion12/COPRODUCTOS_PLAN.json` es sintética. El ensayo `CARRO_D1_PLAN_ENSAYO.json` se contrasta con el C39 real mediante `planeamiento.red_c39.ensayar_red_c39`. Ambos requieren PuLP/CBC. No usar el costo incremental supuesto como costo de fabricación real.

Si la red es infactible, revisar disponibilidad física y caja y usar `diagnosticar_red`. Para el MILP normal, `diagnosticar_modelo` devuelve familias incompatibles y cotas básicas. Un diagnóstico no autoriza ampliar capacidad, cambiar plazos ni cancelar compromisos. `deficit_fila` responde el mínimo de un límite en sus unidades, manteniendo todos los demás; si otra causa persiste devuelve `None`.

## Errores y recuperación

| Situación | Acción |
|---|---|
| Sin C39 o huella no coincide | Solicitar publicación correcta; no operar. |
| Falta receta, pendiente EST o fecha | Declarar dato confirmado en A/PLAN según corresponda, sin inventar. |
| Stock insuficiente | Confirmar llegada/transferencia desde A, revisar propuestas; no comprar automáticamente. |
| Infactible o límite solver | Revisar diagnóstico y datos, reintentar; no ejecutar un incumbente sin certificación. |
| Sesión obsoleta | Recargar y confirmar nueva revisión. |
| Apagado | Reabrir snapshot de la misma empresa/sesión; verificar replay y hechos pendientes; no borrar lockfile. |
| Fixture | Solo ensayo; no emisión de instrucción. |

## Validación del dueño en 15 min (cuando esté integrado)

1. Cargar la publicación y PLAN confirmados; contrastar stock, capacidad, compromisos y faltantes con A.
2. Calcular, registrar una parada de recurso, comprobar la propuesta y rechazarla; verificar que el operario no recibe instrucción inválida.
3. Conciliar datos, aprobar la revisión nueva, comprobar instrucción y exportación Excel; reabrir sesión y contrastar el historial. Si algo no coincide, registrar evidencia y no autorizar ejecución.
