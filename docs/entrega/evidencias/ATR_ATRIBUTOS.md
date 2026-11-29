# ATR · Costeo por atributos (28-nov-2026)

**Qué resuelve:** cotizar un producto **sin historia** con reglas de ingeniería, y que la precisión **mejore sola** a medida que se cierran OT.
Código: `src/reyna_local/atributos.py` · integración: `pedido.cotizar_pedido(..., estimacion=)` y `/api/pedido/cotizar` · pruebas: `tests/test_atributos.py` · decisiones: M21–M26.

## 1. Cómo funciona

| Paso | Qué hace | Dato (hoja opcional del libro) |
|---|---|---|
| 1 | Atributos de la familia, uno por fila. `ATR_SUMA` = se suma por ítem del pedido (`1` cuenta, `kw`, `kw*polos`) | `FAMILIA_ATRIBUTO` |
| 2 | Regla por familia × inductor (actividad, criterio o material): **cantidad = base + Σ coef × término**. El término es un atributo o un producto `A*B` (criterio compuesto de Oria). Origen `INGENIERIA` (con valor, funciona con 0 OT) o `APRENDIDA` (término a aprender) | `FAMILIA_REGLA` |
| 3 | Historia: valor de los atributos de cada OT. Las cantidades reales salen de los hechos (MEDIDA OBJ; T15 sin exceso) | `OBJETO_ATRIBUTO` |
| 4 | **Mezcla:** w = n/(n+k), k = 5 (supuesto de política). Si n < términos + 2, w = 0 | — |
| 5 | **Simple contra compuesto:** R² y R² ajustado de cada término; el compuesto se recomienda solo si su R² ajustado supera al mejor simple **y** a la suma de sus componentes, **y** la línea pesa > 10 % | — |
| 6 | **Extrapolación (C42-1):** aviso si un atributo usado sale del rango de la historia o del declarado, y perfil por ítem (escala o tipo) | — |

Agregar un atributo o un término = **una fila nueva**; no se toca código. Un libro sin estas hojas funciona igual que antes (FAMILIA_PARAM y su flujo no cambian). `/api/pedido/familias` las devuelve en `familias_atributos`, aparte, para no cambiar la pantalla actual (E48).

## 2. Ejemplo: SERVITEC, 1 motor nuevo de 15 kW, 4 polos, trifásico (rebobinado REB)

Pedido: `{"empresa":"segundo","familia":"REB","items":[{"kw":15,"polos":4,"trifasico":1}], ...}` → atributos del pedido: MOTORES 1 · Σ kW 15 · Σ kW×polos 60 · trifásicos 1. Tasas: resultado REAL 2025-08 (provisional).

| Línea | Ingeniería (SUPUESTO) | Historia (8 OT) | Cotizado | Origen | R² | S/ | Peso |
|---|---|---|---|---|---|---|---|
| BOB Bobinado | 20·motores + 0.75·Σ(kW×polos) = 65.0 h | 50.0 h | **55.77 h** | ingeniería 38 % · historia 62 % (n=8, k=5) | 1.000 | 963.29 | 44 % |
| DES Desarmado | 12·motores + 0.6·Σ kW = 21.0 h | 20.0 h | 20.38 h | igual | 1.000 | 352.10 | 16 % |
| PRU Pruebas | 5·motores + 0.3·Σ kW + 1.5·trifásicos = 11.0 h | 10.0 h | 10.38 h | igual | 1.000 | 197.31 | 9 % |
| MAT_COBRE | 1.2·motores + 1.1·Σ kW = 17.7 kg | 14.7 kg | 15.85 kg | igual | 1.000 | 680.27 | 31 % |
| **Total** | | | | | | **2,192.97** | |

Comprobación a mano de BOB: 8/13 × 50 + 5/13 × 65 = 30.77 + 25.00 = 55.77 h.
Criterio: el mejor simple es «motores» (R² aj. 1.000); el compuesto Σ kW×polos (R² aj. 0.771) no supera a Σ kW + Σ polos (0.985): **no se recomienda**. PRU pesa 9 %: no se exige afinar su criterio.
Avisos que da: extrapolación de la historia (motores 1 frente a 8–11; Σ kW 15 frente a 94.7–120.7…), perfil por motor fuera de las mezclas históricas, «8 de 8 OT con atributos SUPUESTOS», P05–P95 no estimable → **PRELIMINAR**.
MPR (15 kW, 5 mil h de uso): DES 10.0 h · PRU 6.10 h · cobre 2.12 kg · S/ 379.33.

## 3. Datos SERVITEC (todo SUPUESTO)

- `casos/segundo/generar.py` agrega las tres hojas. Cada OT mensual agrupa 8–11 motores tomados de un catálogo fijo (REB: kW, polos, trifásico; MPR: kW, miles de horas de uso). Columna `ATR_ORIGEN`/`OAT_ORIGEN` = **SUPUESTO**; `REG_NOTA` = «SUPUESTO: regla de ingeniería inventada».
- No cambia ninguna hora, consumo ni costo: el oráculo de julio sigue en **REB 22,975 · MPR 5,165** (diferencia 0.00, `verificar_pieza30.py`); `tests/test_segundo_caso.py` pasa con el libro regenerado.
- Las horas del generador son exactamente proporcionales al número de motores (BOB 50 h, DES 20 h, PRU 10 h y cobre 14.7 kg por motor). Por eso la historia da R² = 1 con «motores».

## 4. Límites (decirlos de frente)

1. **Los datos inventados no son evidencia estadística.** El R² = 1 de SERVITEC sale de la construcción del caso, no del taller. Demuestra el mecanismo; no valida las reglas ni el k.
2. k = 5 es **política**, no un dato medido (M21). Con historia real se puede elegir k por error fuera de muestra.
3. Sin P05–P95 en la mezcla: la regla de ingeniería no tiene error medido (pendiente C42-2).
4. Las OT de SERVITEC son lotes mensuales de ~10 motores; cotizar 1 motor **extrapola en escala** y el sistema lo avisa. n cuenta OT (8), no motores (~80).
5. La recomendación del compuesto solo **propone** (K4); el cambio de regla lo hace el dueño en `FAMILIA_REGLA`.
6. Falta la pantalla (la hace otro agente): hoy se usa por la API.
