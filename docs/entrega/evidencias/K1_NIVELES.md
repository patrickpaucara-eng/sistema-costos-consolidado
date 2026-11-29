# K1 + K2 + K8 · Costeo por niveles, traza heredada y estándar (29-nov-2026)

Orden: `ordenes/OT-K_COMPONENTES.md` (CONVENCIÓN + K1/K2/K8). Diseño: `docs/diseno/COSTEO_POR_COMPONENTES.md`. Decisiones M31–M33.

## Qué hace

| Pieza | Dónde | Qué |
|---|---|---|
| K1 niveles | `src/reyna_local/niveles.py` (`aplicar`, llamado desde `resultados.previos`) | Detecta recursos `REC_COMP = S`; liga cada entrada de producción del kardex (T18, `EVE_OBJ`) a su orden; deriva el nivel del grafo `COMPONENTE` + `PRODUCTO_PT` + consumos T15 (ciclo = rechazo); por periodo y por altura corre el reparto, toma lo que la etapa K1 pasó a existencias y fija el valor y la composición de la entrada. El kardex queda valuado con el costo del MISMO periodo y el padre consume a promedio ponderado. |
| K1 en el motor | `src/metodos/reparto_etapas.py` | Etapa `K1` después de P7: la orden productora pasa su costo de producción NORMAL (MD, PD, SD, CIF) al nodo `INV` del componente; pérdida, ocio, ineficiencia y gastos se quedan en la orden. El consumo P1 del componente llega abierto en sus elementos. |
| K2 traza heredada | `niveles.heredar`, `resultados._trazas`; `reparto_etapas.trazar_aristas` | El tramo del consumo del componente queda como conector (`raiz = False`, `componente`); en su lugar van los tramos de la orden productora escalados (`heredada`, `orden_componente`, `periodo_componente`). Σ raíz = elemento (ALG-09 por tramo). Varios niveles: recursivo. |
| K8 estándar | `reparto_etapas._partir_estandar`; `niveles.causas` | `MEDIDA` `EST`: a la orden estándar × tasa; (real − estándar) × tasa = ineficiencia (negativa = eficiencia). `EST_E`: a la orden lo real menos la `PARADA` con causa (no `CIF`); el resto es error de estimación y queda en la orden. Sin filas EST nada cambia. |

## Contrato (cambios, todos opcionales y compatibles)

- `objetos[].ineficiencia` (siempre publicado; entra en `costo_total` en REAL, como pérdida y ocio; CONTABLE la excluye y `validar` lo exige).
- `objetos[].tipo = "COMPONENTE"` y `objetos[].transferido` en las órdenes que producen componentes (su costo de producción quedó en existencias).
- `componentes`: `ordenes` (costo completo transferido, costo unitario, MD/MOD/CIF, nivel, orden de cálculo, valor provisional del libro), `consumos` (por orden padre, abiertos), `existencias`, `niveles`, `orden_calculo`, `transferido`, `avisos`.
- `estandar`: `ordenes` (real, estándar, causada, efectivo, tasa, producto, ineficiencia, error de estimación) e `identidad` (tasa × capacidad = producto + ineficiencia + ocio).
- `trazas[]`: `heredada`, `componente`, `orden_componente`, `periodo_componente`, `consumido_en`.
- Estado de resultados: línea «Ineficiencia: trabajo sobre el estándar (M31, NIC 2 §16)».
- Controles nuevos: K1 (recursos = órdenes + entrada a existencias − consumo de componentes) e identidad K8 por actividad.

## Evidencia

- Oráculo a mano `tests/datos/oraculo_niveles/` (224 fórmulas; 42 cifras iguales al motor; prueba al revés detecta alteraciones).
- `tests/test_k1_niveles.py` (10 pruebas): oráculo, sin componentes previos idéntico (SERVITEC, Frenosa, P10), traza heredada, CONTABLE,
  ciclo, entrada sin orden, segundo periodo que consume existencias del primero, estándar holgado (eficiencia), EST_E sin causa.
- SERVITEC julio 22,975 / 5,165 sin cambio (`verificar_pieza30.py`), P10 (`test_regresion_oria.py`) y compuerta completa.

## Límites

1. La orden del componente se liquida en el periodo en que recibe costo (su entrada T18 en ese periodo); costo de un periodo sin entrada se queda en la orden (aviso).
2. Varias salidas de componente de una misma orden se reparten por unidades; el reparto por VNR de productos conjuntos queda para la integración con P1.
3. Procesos continuos (`OBJ_TIPO = PROCESO`, producción equivalente) no están integrados: una orden PROCESO con entrada al kardex se liquida como componente, sin producción equivalente.
4. Proyección: el consumo del componente usa el costo unitario del mes base; la orden productora proyectada pasa su costo a existencias (no se recorre por niveles en el futuro).
5. `PARADA` no dice la actividad: si la orden tiene varios criterios `EST_E`, la parada se reparte por el exceso de cada uno; unidades de criterio solo en minutos u horas.
6. La traza heredada abre lo consumido por la composición del kardex (promedio ponderado por capas); la merma en exceso de un componente se abre con la misma composición.
