# Costeo por componentes (subproductos): visión del dueño, con consistencia (29-nov-2026)

**Decisión del dueño:** entra en la MN 01. Es clave para B (programación por componente, fabricar o comprar, compras).

## 1. Definición (la visión, sin ambigüedad)
Un **componente** es un **subproducto**. Sigue la misma lógica que el objeto de costo (es lo que se quiere costear), con una sola diferencia: **no se vende directamente**. Para ser componente debe cumplir **las tres condiciones**:

| Condición | Prueba práctica | Respaldo |
|---|---|---|
| **Reconocible** | Tiene código y nombre en el catálogo, y el cotizador lo puede nombrar («sistema eléctrico», «carrocería», «motor modelo X») | Tino: el producto es la síntesis de la combinación de sus componentes; un componente es parte del producto si al variarlo cambia el precio («sensible al precio») |
| **Consume actividades** | Tiene ruta propia (horas por actividad). Si solo se compra y se usa, es **insumo**, no componente. Unir dos cables es una tarea **dentro** de una actividad, no un componente | Oria: objeto de costo con criterio de reparto y relevancia (más del 10 %) |
| **Decidible** | Tiene sentido preguntar si se fabrica o se compra (o se terceriza), y el costo de cada opción se puede comparar | Decidir · producir o tercerizar (ya existe) |

**Producto = Σ (variantes de componente elegidas) + ensamble final.**
- Cada componente puede tener **variantes** (por ejemplo, motor D1, D2 y E1).
- Un producto nuevo (mototaxi) reutiliza las variantes que ya tienen costo. Solo lo nuevo (motor eléctrico) se estima por atributos: regla de ingeniería mezclada con la historia, con peso n/(n+k), y aviso de extrapolación.

**¿Dos variantes son distintas?** Se aplican dos pruebas por actividad:
- **Diferencia:** t de Welch, p < 0.05 y diferencia mayor que el margen → **costo propio**, indicando en qué actividad está la diferencia.
- **Equivalencia:** TOST dentro de ±5 % → **se agrupan** (más datos, menos error).
- **Ninguna concluye:** se mantienen separadas, con ingeniería + historia y la marca «sin evidencia».

Con más de dos variantes se usa la comparación entre grupos con corrección de Holm. El margen es un **parámetro con vigencia**.

## 2. ¿Cuesta tanto? No: el modelo de datos ya lo previó
Revisé el libro DBD vigente: **los campos ya existen y ningún código los usa**. No hace falta crear entidades:

| Necesidad | Dónde vive (ya existe) | Uso hoy |
|---|---|---|
| La orden es de un componente o de un producto | `OBJETO.OBJ_TIPO` | Vacío, sin uso |
| El recurso es un componente fabricado | `RECURSO.REC_COMP` | Vacío, sin uso |
| La salida de la orden de componente entra a existencias como recurso | `PRODUCTO_PT` (PPT_REC ↔ PPT_PRO) + liquidación T23.3 → T23.5 | Usado en coproductos (D9) |
| Estructura del producto (qué componentes y cuántos) | `COMPONENTE` (CMP_PRO → CMP_REC, CMP_CAN_EST, CMP_MERMA) | Hoy solo para materiales |
| Consumo del componente en la orden del producto | T15 (consumo desde el kardex, a promedio ponderado) | Usado con materiales |
| Atributos de la variante | `FAMILIA_ATRIBUTO`, `FAMILIA_REGLA`, `OBJETO_ATRIBUTO` (PR #68) | Nuevo, ya unido |

**Lo que sí hay que construir:**

| Pieza | Qué | Riesgo | Esfuerzo |
|---|---|---|---|
| K1 · Orden de cálculo por niveles | En cada período se costean primero las órdenes de componente (nivel 1) y luego las de producto (nivel 0), que consumen el componente con su costo del mismo período | **Medio** (es el motor) | 1 día |
| K2 · Traza heredada | En la ruta de la orden del producto, el componente no aparece como «material»: se abre en su MD/MOD/CIF y en sus actividades (por qué cuesta lo que cuesta) | Bajo | 0.5 día |
| K3 · Pruebas de diferencia y de equivalencia | Funciones puras de estadística, con su oráculo calculado a mano | Bajo | 0.5 día |
| K4 · Cotizador por componentes | El cliente elige las variantes (o da atributos si la variante es nueva); costo = Σ variantes + ensamble, con rango | Bajo | 0.5 día |
| K5 · Fabricar o comprar por componente | Decidir ya existe; se alimenta con el costo variable y el fijo evitable del componente | Bajo | 0.25 día |
| K6 · Caso de prueba | Ensambladora con dos líneas (carro y mototaxi), 4 componentes, 3 variantes de motor, 12 meses con variación realista y semilla fija; datos marcados SUPUESTO | Bajo | 0.5 día |
| K7 · Pantallas | Pedido (elegir componentes), Ruta (traza heredada), Decidir (fabricar o comprar) | Bajo | 1 día (Codex o agente) |

**Total:** unos 4–5 días de trabajo, que se reducen a **2–3 días de calendario** con agentes en paralelo:
- K1 y K2 juntos;
- K3, K5 y K6 en paralelo;
- K4 y K7 después.

**Garantía que no se negocia:** los libros sin componentes (SERVITEC, Frenosa, el caso P10 de Oria) dan **exactamente** lo mismo que hoy, porque K1 no cambia nada si no hay niveles. El oráculo de SERVITEC (22,975 / 5,165) y el caso P10 forman parte de la compuerta.

**Oráculo de K1:** un caso de dos niveles calculado a mano en Excel, con fórmulas visibles (como el oráculo de SERVITEC):
- la orden de componente se costea completa;
- el componente entra a existencias;
- la orden de producto lo consume;
- el costo total se conserva;
- la traza heredada suma lo mismo que el elemento.

## 3. Qué desplaza (para cumplir el 6-dic)
- Las pantallas de OT-C43 se reordenan: primero R3 (Cotizador, ya con componentes, K4/K7) y E52; luego R2 y R5 (E53).
- Los datos de prueba con variación para SERVITEC se reemplazan por el caso K6, que ya trae variación.
- C42-2 a C42-4 siguen después de la MN 01.

## 4. Ampliación validada (29-nov): costeo por procesos integrado en las OT

**29-nov-2026 — autorizado por Claude, K2-1:** `INV_PROCESO.IPR_CAN` (unidades físicas al cierre, iguales por objeto/período/elemento) e `IPR_AVA` (avance de cada elemento entre 0 y 1). Si falta avance: MD=1 y otros=0.5, SUPUESTO explícito. No se crea entidad.

**Propuesta del dueño:** el **proceso** es otro objeto de costo del mismo mecanismo. A la orden solo le importa el resultado del proceso, no cómo se calculó; el usuario sí puede ver el detalle.
- **Proceso** = objeto de costo del período en un centro productivo continuo. Recibe recursos y actividades por el mismo reparto P1–P7.
- Al cierre se calcula su costo unitario con **producción equivalente** (promedio ponderado) y con merma normal o anormal.
- Su salida entra a existencias como **componente**:
  - si es una sola salida, al costo unitario;
  - si son productos conjuntos, el costo se reparte por **VNR** (o por unidades físicas, como parámetro). Ya existen AJUSTE_VNR y T23.3.
- La OT (o la venta) la consume como cualquier componente: es el **mismo cálculo por niveles de K1**. Un proceso es un nivel más.
- **Oráculo:** Oria SEM 05 (costeo por procesos continuos, con su solución) y SEM 06 (producción equivalente).
- **Sin entidades nuevas:** `OBJETO.OBJ_TIPO = PROCESO` · `INV_PROCESO` (ya existe) · `PRODUCTO_PT` / T23.3 / T23.5 · `AJUSTE_VNR`.
- **Esfuerzo:** pieza P1, 1.5–2 días, en paralelo con K3–K6. Comparte K1 (niveles).

**Alcance resultante (corrige la tabla de industrias del 29-nov):** con componentes + procesos + productos conjuntos, el mismo mecanismo cubre:
- manufactura discreta y ensambladoras;
- procesos continuos (bebidas, química, cemento);
- productos conjuntos (minería y petróleo, con VNR; el agotamiento entra como depreciación por unidades producidas);
- comercio: el objeto de costo es el producto, la categoría, la tienda o el cliente; la mercadería es material por kardex; inductores como reposiciones, m³ y unidades movidas;
- servicios financieros: costeo de operaciones con ABC (abrir cuenta, evaluar, cobrar); costo de fondos con tasa de transferencia (FTP) como recurso financiero en P7; pérdida esperada como recurso.

**Límites que quedan** (de ingeniería, no de método):
- volumen muy alto: se resuelve con inductores agregados por período (TDABC), no por transacción;
- varios usuarios a la vez y consolidación de grupos;
- NIC 41 (activos biológicos);
- reportes regulatorios (fuera del alcance: el sistema es de gestión).
