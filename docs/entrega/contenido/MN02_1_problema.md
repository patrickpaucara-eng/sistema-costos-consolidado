# Problema y propósito del sistema B

El sistema de costos A permite conocer qué recursos se consumieron y su valor. Para comprometer pedidos, esos resultados no bastan: hay que decidir qué cantidades producir, cuándo asignar recursos, cómo abastecerlas y si la tesorería permite ejecutar el plan. El objetivo de B es programar los recursos comprometidos y sintetizar sus efectos económicos, conservando trazabilidad entre hechos consumados y compromisos futuros.

El presupuesto maestro responde primero a qué se espera producir, vender, consumir y financiar, y cómo quedan caja, resultados y patrimonio. La reoptimización posterior responde a qué debe cambiar cuando un hecho invalida una condición del presupuesto.

La separación de A y B es funcional. A publica datos de costo, recetas, capacidad y stock; B no vuelve a calcular costos. El mismo bloque C39-1 puede provenir de un archivo JSON, un libro Excel o la publicación de A. Las políticas de venta, crédito, fechas y caja que falten se declaran en PLAN. La ausencia de información no equivale a disponibilidad cero ni a una autorización de operar.
