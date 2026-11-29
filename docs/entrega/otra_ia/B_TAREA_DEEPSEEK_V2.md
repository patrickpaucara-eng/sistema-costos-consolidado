# Tarea para DeepSeek: bajar el plan V2 de B a tierra

Tu crítica anterior se aceptó casi completa. Lee primero `B_PLAN_V2_RESPUESTA_CRITICA.md`, que tiene el veredicto por punto, el modelo de datos V2, el orden de cálculo y el plan N0–N11. El resto del paquete es el mismo que ya revisaste. Ahora también incluye `referencia_A/`: el costeo tradicional como configuración de A (R4) y la ficha de fundamento con sus tasas (R1).

## Qué te pido (sin escribir código todavía)
1. **Ataca el V2.** Busca lo que siga sin cuadrar con Marbell o Superiora, o con la realidad de una PYME. Ejemplos: pagos parciales, compras al crédito, ventas que se cancelan, IGV, meses con pérdida y su efecto en el impuesto.
2. **Formulación MILP completa de N8**, lista para PuLP:
   - variables, con su unidad y período;
   - restricciones de balance (unidades, kardex con costo promedio por período, caja con caja mínima, préstamos en múltiplos de 1,000, impuesto lineal con variable de pérdida);
   - función objetivo (utilidad neta nominal después de impuestos + valor terminal de las inversiones);
   - dónde se carga la solución de política como punto factible.
3. **Oráculos numéricos que faltan.** Escribe los números, no solo el método:
   - (a) una instancia de 2 períodos × 1 producto con su óptimo resuelto a mano, paso a paso;
   - (b) las cifras esperadas de N9 (Marbell con julio −20 %, de agosto a diciembre), o el procedimiento exacto en Excel para obtenerlas;
   - (c) el CPPC de Superiora.

   Saca los datos de `piezas/oraculos/` (Marbell_solucion.pdf, Superiora_solucion.doc). Cita el cuadro y la página. **No inventes cifras:** si un dato no está, escribe «FALTA: …».
4. **La partición de líneas en una tabla:** un evento real → las líneas que genera (clase, monto, fecha de devengo, fecha de caja). Como mínimo para: venta al contado con descuento, venta al crédito con incobrable, compra al crédito, préstamo con cuota, depreciación, impuesto, dividendo y apertura.

## Formato de entrega
Un solo `.md` con estas secciones: 1 Ataques (tabla: problema · caso que lo rompe · corrección) · 2 MILP · 3 Oráculos · 4 Partición. Sin propaganda: si algo no se puede con los datos del caso, dilo así.
