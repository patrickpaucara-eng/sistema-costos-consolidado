# Correcciones a la entrega S4 de B (revisión de Claude, 29-nov-2026)

Revisé el ZIP `B_SESION_2026-11-29_N0_N11_S4_MN02_PARA_PR.zip` contra `B_MODELO_CONSOLIDADO_V3.md`, ejecutando las pruebas aquí (Python 3.13, con PuLP/CBC instalado).

## Lo que está bien (no tocar)
- Los valores esperados de las instancias del V3 coinciden **exactamente**:

  | Instancia | Cifras |
  |---|---|
  | a | A 6/14 · B 18/2 · sin arrastre 36/−16 |
  | b | Caja 182/370, utilidad 70 |
  | c | 97.6 |
  | d | 330 |
  | e | Préstamo 4,000; caja 1,500/2,460/8,440 |
  | f | 50, cuentas por cobrar 100 |
  | g | 25/30 |

- La caja mensual de Marbell (las 12 columnas) cuadra con los préstamos fijados.
- La utilidad corregida es 1,166,325.
- El objetivo es lexicográfico: atraso → multa → utilidad.
- Aportes y dividendos quedan fuera del objetivo.
- Hay penalización por cambiar lo ya comunicado.
- El horizonte cercano queda pendiente de confirmación (K4).
- No se inventan datos de C39.

## Correcciones (en este orden)

| # | Problema verificado | Corrección | Prueba que la cierra |
|---|---|---|---|
| C1 | Las pruebas de oráculo usan `backend='scipy'` y `cbc_casadi`. **14 fallan aquí porque `casadi` no está instalado.** El solver oficial (el que va en el EXE) es **PuLP/CBC**, y ninguna prueba lo verifica | Todas las pruebas de oráculo con `backend='pulp'`. SciPy queda como comparación opcional, que se salta si no está instalado. **Se elimina casadi** | `pytest tests/planeamiento` en verde, con solo PuLP, openpyxl y pytest |
| C2 | Las **4 pruebas heredadas no se pueden recoger** (`No module named 'calculadora' / 'eventos' / 'lineas' / 'sintesis'`). Las 61 pruebas históricas no corren | Corregir las importaciones a `planeamiento.legado.*`. Si una prueba ya no aplica por el V3, retírala y anótala en una tabla «prueba heredada → reemplazada por …» | Cero errores de recolección |
| C3 | Falta la **identidad de conciliación** de N5: se prueba la utilidad correcta (1,166,325), pero no que vuelve al PDF | Prueba explícita: utilidad correcta + 144,718 (M-2) − 52,200 (M-1) = **1,258,843**, y lo mismo **partida por partida** del balance (4,427,588). En los entregables, la columna «Réplica PDF» debe llamarse «Correcto B» | Prueba de identidad al dólar |
| C4 | La caja de Marbell **solo cuadra con los préstamos impuestos**. Con la regla automática (caja mínima 18,000, múltiplos de 1,000) no se comprueba que salgan 38,000 / 228,000 / 80,000 / 109,000 | Implementar la regla exacta del caso: préstamo = faltante bajo el mínimo, redondeado hacia arriba al múltiplo de 1,000; amortizar cuando sobre caja. Si con esa regla no se reproduce, documentar la diferencia mes a mes | Préstamos y caja automáticos = cuadro 15, mes a mes |
| C5 | El código está muy comprimido: líneas de más de 300 caracteres con varias instrucciones separadas por `;`. No se puede revisar ni mantener | Reescribirlo legible: una instrucción por línea, funciones cortas con su docstring. La lógica no cambia | Las mismas pruebas en verde después del formateo |
| C6 | Trae su propio **servidor, lanzador, pantallas y EXE** (`servicio.py`, `lanzador.py`, `pantallas_B.html`, `construir_exe_B.bat`, `__main__.py`) y una **copia de `spec.py`** | **Quedan fuera del PR.** Las pantallas de B se integrarán después al servidor único del sistema. B se entrega como biblioteca: funciones + API interna. `spec.py` se lee del repositorio (`tools/mapa_b/spec.py`) | El PR solo contiene `src/planeamiento/` (biblioteca), `tests/planeamiento/` y `docs/planeamiento/` |
| C7 | Las decisiones empiezan en M64; se pidió desde M40 | Renumerar M64–M72 → M40–M48 | Numeración continua |
| C8 | Tiempo real: no se mide cuánto tarda en volver a resolver | Prueba de rendimiento: instancia de taller (20 OT, 3 recursos, 48 turnos); un evento («falla la máquina R2 desde el turno 5») vuelve a resolver el horizonte cercano en **≤ 10 s** con CBC. Reportar el tiempo real | Tiempo medido y aserción |
| C9 | Programación por COMPROMISO con un compromiso por actividad (decisión provisional «a»): no tiene prueba explícita | Prueba: una OT con DES, BOB y PRU genera 3 compromisos con su recurso y período; al aceptar el pedido nacen los 3 | Prueba nueva |
| C10 | Hacen falta pruebas adversariales mínimas (no todo N14) | 4 escenarios: el camión de materia prima no llega; clausura de 2 días; cancelación de un pedido grande; falla de una máquina. En cada uno: nueva solución factible, cambios mínimos y estado K4 pendiente | 4 pruebas |

## Lo que NO se hace
- N12–N19.
- Pantallas o EXE propios.
- Cualquier dato de A que dependa de C39: lo hace Claude.

## Entrega
Repositorio **correcto**: `patrickpaucara-eng/sistema-costos-consolidado`, **no** `sistema-costos-reyna`, que es el histórico de solo lectura. Rama `desarrollo/planeamiento-b`, creada desde `desarrollo/mono`, con un PR sin unir. Si git no llega a GitHub desde tu entorno, entrega un ZIP con la misma estructura.

En el PR, una tabla C1–C10 con el estado de cada punto y la salida de `pytest` (solo con PuLP).
