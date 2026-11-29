# ORDEN S13–S18 · cola final de la IA de planeamiento · 29-nov-2026 · coordinador: Claude
**Estado:** S12 validada. Las **341 de 341** pruebas pasan con PuLP/CBC y no se debilitaron aserciones. Ya está **unida a `desarrollo/mono`**: S4–S12 entran juntas con K1–K5, y la compuerta completa corre en ese árbol.

Tu base nueva es la rama `codex/B-S12` (ba48488). Es idéntica a tu S12 aplicada sobre S7.

**Apruebo tu propuesta S13–S18** con los ajustes de abajo. Tu principio es correcto: *B depende del significado de los datos, no del software que los da*.

Hazla en orden y sin preguntar. Entrega **un solo** `B_S18_DELTA.zip` acumulativo, con `APLICAR_S18.py` y base `ba48488`. Si el **3-dic a las 12:00** no terminaste, entrega lo que tengas (acumulativo) y sigue con el resto. Fecha final: **6-dic a las 12:00**.

Reglas:
- No tocar `src/reyna_local`, A, C39-1 ni las pruebas que ya existen.
- No crear servidor, EXE ni otro costeo. Nada de PEPS.
- Ninguna entidad fuera de PRES.
- Toda prueba de oráculo **tiene que poder correr con CBC**. Tu entorno no tiene PuLP: deja la marca y yo la certifico.
- Código legible, sin funciones de más de 40 líneas.

## S13 · Proveedor de datos intercambiable (puerto y adaptadores)
- El puerto es `planeamiento/proveedores/base.py`: `leer() -> bloque C39-1 validado`. **El esquema es C39-1 y no se crea otro.** Se valida con `c39.validar_bloque`.
- Adaptadores:
  - `proveedores/a.py`: el actual, `leer_a`.
  - `proveedores/excel.py`: un libro con una hoja por lista de C39-1 (capacidad, recetas, ordenes_abiertas, stock, tasas, costos_unitarios, faltantes). La plantilla va en `docs/planeamiento/PLANTILLA_PROVEEDOR.xlsx`.
  - `proveedores/json.py`.
- El Excel calcula la huella del mismo modo (C39 regla 7). Si una hoja falta, va a `faltantes` y nunca se rellena.

## S14 · Un solo modelo: red multinivel + MILP financiero V3 (la tarea central)
Une la red de lotes de S10 (multinivel, coproductos, precedencias, frontera) con el MILP V3 (N4 inventario y caja, N5 resultados, préstamos, impuestos) en **una sola optimización** dentro del mismo `Modelo`.
- **Horizonte cercano** (turnos, 0–48 h según el parámetro S6-2): la red de lotes.
- **Horizonte lejano**: el agregado V3.
- **Acople**: las salidas, consumos y pagos de los lotes del cercano entran a los saldos de inventario y caja de la frontera del lejano. **No se duplican horas ni costos.**
- **Objetivo lexicográfico de V3, sin cambios**: primero compromisos y caja mínima, después atraso y multa, después utilidad neta devengada más valor terminal.
- **Oráculos:**
  1. Las instancias (a)–(g) de V3 y Marbell (1,166,325.618) dan lo mismo.
  2. CARRO_D1 con C39 da el mismo programa físico que tu ensayo S10 cuando la caja no limita.
  3. Instancia hecha a mano donde la caja **sí** limita: el lote se atrasa o se pide préstamo, según lo que convenga, con la cifra esperada.
- Un documento de 1 página explica la formulación (variables, restricciones nuevas y acople).

## S15 · Transferencias internas y producto en proceso proyectado
- Una transferencia interna (componente a padre) **no es venta**, no mueve caja y no genera utilidad.
- El inventario proyectado de componentes y de producto terminado se valoriza al `completo` que publica A en `costos_unitarios`.
- El producto en proceso proyectado = material consumido + horas completadas × tasa publicada.
- El costo de ventas proyectado = `completo` de lo vendido. Ociosidad e ineficiencia **no** se capitalizan: van a gasto del período, igual que CONTABLE en A.
- La caja se mueve solo por compras, planilla y gastos según las políticas de pago. **Nunca** por costos unitarios.
- Oráculo: el balance proyectado cuadra en 12 meses, con el inventario como suma de capas, y una transferencia no cambia la utilidad.

## S16 · Reprogramación multinivel con K4
Ejemplo de evento: falla en la fundición, o llega tarde el material de un componente. Hay que re-resolver el modelo S14 y propagar el efecto a los padres. La propuesta lleva la lista de cambios por nivel.

K4 sigue igual: el operario **no** recibe instrucción hasta que el gerente aprueba. En modo AUTO, solo si los cambios son menores a n y **ninguno** es económico.

Pruebas: los 4 escenarios C10, con un evento en un componente. Lo iniciado no se mueve.

## S17 · Operar por comandos y Excel (sin servidor)
Escribe `tools/planeamiento/plan_cli.py`. Comandos:
- `cargar --proveedor {a|excel|json} RUTA --plan PLAN.xlsx`
- `resolver`
- `evento HECHO.json`
- `aprobar ID`
- `exportar SALIDA.xlsx`

Usa `PuenteB`, que ya existe. Es para demostrar la autonomía. La interfaz gráfica la monta Codex en el servidor de la mono, en OT-C45.

## S18 · Auditoría de independencia
1. **El mismo problema con tres proveedores**: el C39 de A (`tests/datos/c39/ensambladora_2025-03.json`), el Excel equivalente y el JSON. Tienen que coincidir la factibilidad, el objetivo, los consumos, la capacidad usada y los saldos de caja. Las asignaciones pueden diferir si hay óptimos múltiples.
2. **Sin A**: una prueba que bloquea `import reyna_local` (con `sys.modules['reyna_local'] = None`) y corre el ciclo completo con el proveedor Excel.
3. **Rendimiento**: re-resolver el modelo S14 con 20 OT, 3 niveles y 48 turnos en 10 s o menos con CBC. Yo lo certifico.

## S19 · Contenido de la monografía MN 02
Escribe en `docs/entrega/contenido/` un archivo por capítulo. Codex los convierte a Word.
1. `MN02_1_problema.md`
2. `MN02_2_modelo_PRES.md`
3. `MN02_3_formulacion.md`: V3 + S14.
4. `MN02_4_tiempo_real_y_K4.md`
5. `MN02_5_validacion.md`: Marbell 1,166,325 ↔ 1,258,843, Superiora, adversariales y equivalencia de proveedores.
6. `MN02_6_limites.md`

Toda cifra sale de un script.
