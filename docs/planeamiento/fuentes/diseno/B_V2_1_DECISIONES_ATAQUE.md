# Respuesta al ataque A1–A21 y decisiones para cerrar la sección 2 (28-nov-2026)

Veredicto general: el ataque es correcto. La brecha entre el V2 escrito y `calculadora.py` existe y se confirmó en el código:
- no hay impuesto en el MILP;
- `L[t]` es continuo y se paga en t+1;
- R3 elige un solo recurso por OT;
- el material se carga al comprar.

**Decisión principal (Claude, por delegación del dueño):** `calculadora.py` **se extiende** con todo lo que los oráculos exigen. No se entrega con esos límites declarados, porque sin esas extensiones no se reproducen Marbell ni Superiora y N8 no sería válido.

**Los datos que te faltaban ya están en texto:** `oraculos/Marbell_solucion.txt` y `oraculos/Superiora_solucion.txt`. No pudiste leer el PDF y el .doc, así que la sección 3 ya no tiene excusa de «FALTA»: hazla.

## Veredicto por punto

| # | Veredicto | Decisión |
|---|---|---|
| A1 Sin impuesto | **Aceptado** | Impuesto dentro del MILP. **Marbell lo calcula anual** (30 %; cuadro 16: 284,682 + 254,822 = 539,504 por semestre). El impuesto del año anterior se paga en junio. Para el horizonte de 12 meses: impuesto del ejercicio = 30 % × max(0, utilidad del ejercicio − pérdida arrastrada); se devenga por mes en proporción y la caja sigue el calendario del caso. **No uses binaria si basta una variable de pérdida no negativa** (impuesto ≥ 0, impuesto ≥ tasa × base); explica cuándo hace falta la binaria |
| A2 Préstamo de un período | **Aceptado** | Saldo de deuda `D[t] = D[t-1] + L[t] − amort[t]` con plazos como parámetro. Modo **cuota constante** (Superiora: 10 cuotas semestrales al 10 % anual, cuota 194,257) y modo **revolvente mensual** (Marbell). El cronograma sale como líneas |
| A3 Descuento e incobrable | **Aceptado** | Parámetros `pct_contado`, `desc_contado`, `pct_incobrable`. La caja usa el cobro esperado; las líneas siguen tu tabla de partición |
| A4 IGV | **Aceptado como parámetro, apagado en los oráculos** | `tasa_igv` (por defecto 18 % para una PYME peruana; **0 en Marbell y Superiora**, que no lo tienen). Débito, crédito, saldo a favor arrastrado y pago al mes siguiente. Una prueba propia lo verifica |
| A5 / A14 Material al comprar; tres métodos | **Aceptado** | **Un solo método: promedio ponderado** (devengo al consumir, caja al pagar). En el MILP: valor del inventario por período con costo promedio del período. Explica cómo mantenerlo lineal: el promedio depende de las compras, que son variables. Propuesta: costo de compra fijo por período, lo que da promedio lineal en unidades; si no alcanza, dilo |
| A6 Pérdida sin arrastre | **Aceptado** | Arrastre de la pérdida. **Corrige tu dato:** en la Ley del Impuesto a la Renta de Perú (art. 50), el **sistema A** compensa el **100 %** contra las rentas de los **4 años** siguientes, y el **sistema B** sin límite de tiempo, pero solo contra el **50 %** de la renta de cada año. Verifícalo; en el horizonte de 12 meses basta el sistema B como parámetro |
| A7 R3 elige un solo recurso | **Aceptado, y es el más importante para A** | Cada OT exige **horas por actividad** (DES, BOB y PRU **todas**), según la receta que publica A. El «recurso alternativo» (dos máquinas que hacen lo mismo) sigue siendo una elección aparte. Es un plan agregado, no secuencia |
| A8 Préstamo continuo | **Aceptado** | Entero × 1,000 |
| A9 Plazos de pago y cobro | **Aceptado** | Parámetros por período; Marbell: proveedor a 7 días = mismo mes. Revisa en el texto la regla exacta |
| A10 Fijos en `flujos_externos` | **Aceptado** | Se separan en fijos, inversiones, aportes y dividendos. `flujos_externos` se elimina |
| A11 Aportes y dividendos | **Aceptado** | Marbell: dividendo = 20 % del capital inicial (1,065,000 → 213,000), pagado en mayo. Superiora: 40,000 sobre 500,000 = costo de 8 % |
| A12 Depreciación | **Aceptado** | Sin caja, con escudo fiscal. Superiora: depreciación 200,000 por 8 años; amortización 80,000 por 5 años |
| A13 / A16 Apertura incompleta | **Aceptado** | Hoja de apertura completa (cuadro 1 de Marbell), obligatoria cuando `hoy > 1` |
| A15 VAN y TIR con convenciones distintas | **Rechazado** | No es un error: vpn(x) = (1+x)·VAN(x), así que **la raíz y el signo son los mismos**. Puede quedar una línea de comentario |
| A17 Separación entre productos (R5) | **Aceptado, prioridad baja** | El desfase (`lag`) por par como parámetro; por defecto se conserva lo actual |
| A18 Pesos del diagnóstico | **Aceptado** | Se declara heurístico y se ordena por falta ÷ capacidad |
| A19 Casos fáciles | **Aceptado** | Instancias nuevas (a)–(f) que tú propones. **Calcula a mano el óptimo de cada una:** que el óptimo sea tuyo está bien si la cuenta es verificable paso a paso. Las cifras de Oria son para Marbell y Superiora |
| A20 Precio total | **Aceptado** | Se renombra a `precio_total` |
| A21 Desempate | **Aceptado** | Se declara **cosmético** para la MN 02 |

**Cifras de Superiora que ya puedes usar** (cuadros 4–8 del .txt): tasa efectiva anual de la deuda 7.12 %; costo de recursos propios 8.00 %; **CPPC 7.34 %** (25 % / 75 %); VANE 1,739,189 y TIRE 25.24 %; VANF 1,680,474 y TIRF 49.42 %.

## Lo que te pido ahora
1. **Sección 2 completa:** el MILP V2.1 con todas las decisiones de arriba, listo para PuLP. Para cada bloque, la **prueba mínima** que lo valida.
2. **Sección 3 con números:**
   - (a) Marbell mes por mes: los cuadros 8, 9, 10, 15 y 16 que debe reproducir N3–N5, como tabla con su número de cuadro;
   - (b) Superiora: cronograma, CPPC, VANE/TIRE y VANF/TIRF;
   - (c) las instancias (a)–(f) de A19, con el óptimo a mano;
   - (d) para N9 (julio −20 %), el procedimiento exacto. Si las cifras exigen correr el modelo, dilo así: será el primer resultado que la otra IA verifique en Excel.
3. Avisa si alguna cifra del texto no cuadra con otra: eso también es un hallazgo.
