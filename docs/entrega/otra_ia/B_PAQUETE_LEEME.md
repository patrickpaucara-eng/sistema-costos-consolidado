# Paquete B: sistema de presupuestos (MN 02) para trabajar sin GitHub. Versión del 28-nov-2026

Eres la IA que construye **B (planeamiento y presupuestos)**. No tienes acceso al repositorio, así que todo lo que necesitas está en este ZIP. Trabajas **en serie**: una pieza a la vez y con su prueba en verde antes de pasar a la siguiente. Al terminar cada sesión devuelves un ZIP. Claude lo integra al repositorio y corre la compuerta.

## 1. Qué es B (léelo antes de programar)
- **Misión de B:** entregar la programación de la realización de los recursos comprometidos para cumplir los objetivos.
- **El plan son tickets.** Cada línea de ticket tiene estos campos: `ticket`, `recurso`, `monto`, `fecha_devengo`, `fecha_caja`, `clase`, `estado` y `sentido`.
  - Valores de `clase`: INGRESO, EGRESO, INVERSION, FINANCIAMIENTO, APORTE, DIVIDENDO, IMPUESTO.
  - Valores de `estado`: programado, comprometido, ejecutado.
  - `sentido` (entrada/salida) solo se usa en FINANCIAMIENTO y APORTE.
- **Los presupuestos no son tablas aparte. Son síntesis de esas líneas** (`piezas/sintesis.py`): operativo, efectivo, inversiones, financiero, control y estados.
- **Dos modos con la misma base:**
  - **política**: reglas fijas, como en Marbell, para probar que cuadra;
  - **óptimo**: la calculadora PuLP/CBC elige, para decidir.
  - Los dos modos producen las mismas líneas.
- **B lee a A (el sistema de costos) solo por el contrato de resultados** (`contrato_A/`). Nunca lee el libro de costos.

Diseño completo: `diseno/B_PLAN_DESARROLLO.md` (orden N1–N10 con sus oráculos) y `diseno/B_TRES_DECISIONES.md`. Visual: `mapas/mapa-presupuesto-B.html`.

## 2. Reglas que no se negocian
1. **Material a promedio ponderado**, igual que A: devengo al consumir, caja al pagar la compra. `piezas/lineas.py` hoy valora el material por lotes **PEPS**; hay que cambiarlo en N5 y dejar la prueba a mano nueva.
2. **Cada pieza se acepta solo con su oráculo** (tabla del §3). No edites una prueba para que pase. Si el oráculo no cuadra, explica por qué y detente.
3. **No inventes datos ni fuentes.** Si falta un dato, usa un parámetro con nombre y márcalo `[SUPUESTO]`. «Lo dice Oria» solo vale con el archivo y la celda o página.
4. **Toda decisión de método nueva se anota** en `diseno/DECISIONES_METODOLOGICAS.md`, con el mismo formato (qué se eligió, qué alternativa se descartó, respaldo, dónde y pregunta para Oria). Numera desde M19.
5. Lo nuevo va en `planeamiento/` (código) y `tests/planeamiento/` (pruebas). Las piezas 1–4 se mueven ahí en N10. No toques `contrato_A/`.
6. Entorno: Python 3.11 o superior, `pulp==2.9.0` (trae CBC), `openpyxl`, `pytest`. Sin internet en tiempo de ejecución.

## 3. Orden de trabajo (en serie)
| Paso | Pieza | Prueba que la cierra |
|---|---|---|
| 0 | Correr `pytest piezas/` | Deben pasar 61 y saltarse 1. Si no, detente y repórtalo |
| N1 | `parametros.py`: parámetros con vigencia y políticas | Cambiar la caja mínima cierra el valor viejo; la consulta a una fecha devuelve el vigente |
| N2 | Plantilla `PLAN.xlsx` + `lector_plan.py` | Carga los cuadros 1–6 de Marbell sin error; si falta una hoja o columna, da un mensaje claro |
| N3 | `politicas.py` (modo política) | Reproduce los cuadros 8–10 de Marbell al céntimo |
| N4 | `caja.py`: cobranzas, pagos y caja con préstamo automático | Caja final **768,950**; préstamos 38,000 / 228,000 / 80,000 / 109,000 |
| N5 | `estados.py` sobre `sintesis` + material a promedio ponderado | Utilidad neta **1,258,843**; balance **4,427,588 = 4,427,588** |
| N6 | `deuda.py`, `evaluacion.py` | Superiora: cuota **194,257**; flujo neto del semestre 1 **171,757**; tabla de amortización; VAN y TIR |
| N7 | `lector_costos.py` (lee A) | Con `segundo_2025-08_REAL.json`, la tasa y el costo por actividad son iguales a los publicados (Bobinado 9,500 / 17.2727; Pruebas 3,800, capacidad 200, ocio 24 h) |
| N8 | Modo óptimo con los datos de Marbell | Utilidad ≥ la del modo política, con caja ≥ 18,000. Si no la supera, explica por qué |
| N9 | `desviacion.py` | Marbell con ventas de julio −20 %: recalcula agosto–diciembre desde lo real |
| N10 | `integracion.py` + mover piezas | De la plantilla al Excel (programa, caja, estados, VAN) en una sola corrida |

**Sobre N7 (límite conocido):** el contrato de A todavía no publica:
- la capacidad práctica de Desarmado y Bobinado (solo la de Pruebas);
- la receta por producto;
- las órdenes abiertas con su fecha de entrega.

Eso es la orden C39, que la hace Claude. Mientras tanto, lee lo que sí trae el JSON (`actividades`, `capacidad_ociosa`, `kardex`, `objetos`, `trazas`) y pide lo que falta como parámetro marcado `[SUPUESTO: falta C39]`.

**Del pedido a B:** un pedido aceptado en el Cotizador de A pasa a B como **ticket comprometido** (`diseno/PROPUESTA_CIERRE_A.md` §3). Deja preparada la entrada `ticket_desde_pedido(...)` en N10.

## 4. Al terminar cada sesión (obligatorio)
Devuelve un ZIP llamado `B_SESION_<fecha>_<pieza>.zip` con:
- `planeamiento/` y `tests/planeamiento/` completos;
- la salida de `pytest -q` (texto);
- `BITACORA_B.md` actualizada con hecho, inconsistencias y un apartado «Cómo retomar» para la pieza siguiente;
- `DECISIONES_METODOLOGICAS.md`, si agregaste decisiones.

Si te quedas sin contexto a mitad de una pieza, entrega lo que tengas con la prueba en rojo, marcado **«INCOMPLETO»**. No lo marques como terminado.

## 5. Qué no hacer
- No reescribir A ni el contrato.
- No cambiar las pruebas existentes de las piezas 1–4 salvo en N5 (PEPS → promedio ponderado), y en ese caso declararlo.
- No agregar pantallas: la interfaz de B viene después de N10.
