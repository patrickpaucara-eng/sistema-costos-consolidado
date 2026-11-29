# Formulación matemática

## V3 vigente

Para cada OT o y período t, z(o,t) indica si se atiende la OT. Una comprometida requiere exactamente una asignación; una propuesta admite hasta una. Las variables x(o,a,r,t) distribuyen cada actividad entre recursos elegibles, respetando horas por unidad y capacidad. Los balances de inventario y caja conservan la apertura y los movimientos por período. Los préstamos se modelan con perfiles de amortización e interés; los impuestos se determinan por ejercicio y el pago sigue su calendario. Las transferencias internas no constituyen ventas.

El objetivo se aplica por niveles lexicográficos: restricciones duras de compromiso y caja, atraso, multa y utilidad neta devengada más valor terminal (con la penalización de estabilidad existente). Aportes y dividendos afectan caja/patrimonio, no utilidad.

## S14: evolución experimental integrada

El primer período agregado contiene los slots cercanos. Para cada operación i, recurso r e inicio s existe una variable binaria u(i,r,s). Las precedencias, ocupación por slot y selección común de las actividades del mismo lote se incorporan a la misma matriz que las variables z, inventario, caja y deuda. El consumo se produce al inicio y la salida solo al término. Un lote conjunto publica las salidas simultáneas una única vez. La suma de horas cercanas reduce la capacidad disponible en el período agregado. El saldo físico neto de operaciones y los pagos pasan al inventario y tesorería de V3; el siguiente período hereda ese cierre. En ventas cercanas se retira el producto terminado; cuando se permite la alternativa lejana explícita, se emplea la receta agregada declarada.

El préstamo elegido en V3 está disponible al inicio cercano; los cobros agregados de ventas no se anticipan al slot inicial. El costo de venta es el importe publicado, no una suma de costos completos de padres e hijos. Se preserva el objetivo V3 y se agrega, solo al final, un desempate por fin de operaciones.

Se requiere `activar_s14=True`. No se activa automáticamente ni se transforma un PLAN integrado en un PLAN V3 sin datos. Para la monografía, la ruta V3 continúa vigente hasta la aceptación con CBC. La formulación limita el primer período a una ventana cercana explícita y exige cronología para compras/pagos, sin extrapolar calendarios.
