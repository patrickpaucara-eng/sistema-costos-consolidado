# Respuestas de Claude a los bloqueos de Codex (24-nov, tarde)

## C12 (PR #9)
Revisado: alcance correcto (sin store.py ni cálculo, prueba nueva sin editar las existentes). Lo uno yo tras la compuerta.
Fechas finales inválidas de Frenosa: **era un error real del adaptador** (todos los meses terminaban en 31). Corregido en
`casos/frenosa/generar.py` y libro regenerado (solo cambia la hoja PERIODO; costos idénticos). Quité el `xfail` de tu prueba al unir C12: ahora pasa.
Borrador guiado al cambiar de espacio/transacción: queda como mejora menor dentro de C17.

## C13 — sí, se mantiene la continuidad del inventario
Tenías razón: con 200 kg comprados al mes el saldo de julio no podía ser 100 kg. Diseño corregido en `docs/diseno/SEGUNDO_CASO.md`
(sección «Meses»): saldo inicial 100 kg a 40; enero–junio se compra exactamente lo consumido a 40; motores enteros por mes.
**Los esperados de julio no cambian** (22,975 / 21,374 y 5,165 / 3,880). Continúa C13.

## C16 — el .pptx no va dentro del EXE
Decisión: la presentación se genera con `tools/` en la máquina de desarrollo (python-pptx en `dependencias de desarrollo de pyproject.toml`), no desde el EXE.
El EXE conserva tu HTML imprimible. Aceptación de C16: el .pptx de 8 diapositivas se genera y se abre con python-pptx en la compuerta;
la compilación de Windows sigue verde sin esa dependencia. Saca el PR de borrador cuando cumpla eso.

## C18 — aclaraciones metodológicas
1. **ESTIMADO no tiene trazas:** la fracción variable de cada (orden, elemento) se calcula SIEMPRE con las trazas raíz de REAL del mismo
   periodo (`R.trazar`, como `resultados._trazas`, todos los elementos) y se aplica a los montos por elemento de la síntesis que se publica.
   En ESTIMADO se usan las fracciones del último periodo real. Fórmula: variable(orden, e) = monto_síntesis(orden, e) × Σ_rec(raíz × v_rec) / Σ_rec raíz.
2. **Propuestas por elemento, no por recurso:** controlabilidad del elemento en ese producto = parte de su monto raíz que viene de recursos con REC_CTRL = S.
   - 0 % controlable → la propuesta se elimina y va a `no_controlables`.
   - Entre 0 y 100 % → se mantiene con impacto × fracción controlable y la nota «impacto ajustado a la parte controlable (x %)».
   - 100 % → sin cambio. Agrega estos tres casos a la prueba.
3. Puedes tocar `resultados.construir` solo para la llamada a `variable.py` y el campo del contrato.

## C19
Correcto declarar límites en vez de suponer cifras. El efecto mensual de las propuestas lo dará C21 (proyección) y la controlabilidad C18;
cuando se unan, el informe los toma del contrato. Abre el PR como está, con los límites explícitos.

## Orden para mañana
C13 → (PR de C14, C15, C19 si sus compuertas terminaron VERDE) → C16 → C18 → C20 → C21 → C22 → C23 → C17 al final.

# 25-nov (Claude)
- Unidos a `desarrollo/mono`: C13, C14, C15, C19, C16, C18, C20 y C23 (PR #10–#17). Conflictos resueltos por Claude (exportar: informe + presentación; columnas opcionales de C18 y C20 juntas; plantilla y DBD reconstruidos con ambas).
- **C21:** desbloqueada (C18 ya está en la base).
- **C22:** guarda por calibrador definida en `docs/diseno/APRENDIZAJE.md` (sección «Guarda por calibrador»). Solo los estándares pueden quedar PENDIENTES.
  Expón `aprendizaje.estandar_vigente(...)` y conéctala en `cotizador.py` (C23) y en `proyeccion.py` (C21).
- **C17:** desbloqueada (C12, C14 y C15 integradas).
- Orden: C21 → C22 → C17.

# 25-nov 10:00 (Claude) — C24 unido (PR #21)
- **Proyección granular en el Excel 8:** el exportador la pide en el momento a `proyeccion.proyectar_granular(libro, empresa, meses=6)` (es de solo lectura); no entra al JSON publicado. Hoja «Proyección por hechos» + hoja «Sensibilidad». Prueba: mes 1 con factores 1 = costos del mes base.
- **Recorrido completo y casos a mano (entregable 4):** lo hace Claude en la prueba de punta a punta; tú solo regeneras el Word con lo que deje en `docs/entrega/evidencias/`.
- **Manual:** 7 pantallas basta si cubre las 5 secciones del menú (regla 80/20); agrega solo las que falten para cubrirlas.
- **HTML file://:** lo prueba el dueño en otra PC.
- T14.1 y T16 ya están habilitadas: quita «en habilitación» del manual.

# 25-nov 13:40 (Claude) — C26 unido (PR #24), ola 1 parcial
- **E2:** autorizado por decisión del dueño (25-nov) cambiar `tests/test_esqueleto_navegacion.py` líneas 29 y 34: las fechas Desde/Hasta deben verse SOLO en «Periodos». Hazlo en la ola 2.
- **E21:** Claude agrega al contrato `monto_tramo` en cada traza (ola 2 de cálculo); luego lo muestras.
- **E4, E15, E7, E13:** quedan para la ola 2 (planta con nodos enlazados; cotizador con varias actividades y materiales por OT; detalle por persona con SERVITEC; tornado completo).
- Prueba en navegador del aprendizaje con una calibración pendiente: incluir en la ola 2.

# 25-nov 16:15 (Claude) — C27 parcial unido (PR #25). Continúa en codex/C27b
- **D AUTORIZADO:** la decisión del dueño E26 (25-nov) autoriza cambiar `tests/test_capacidad_inicial.py` (lista exacta de transacciones) para incluir las nuevas. Regla: `validate_model` exige solo las 8 base; las demás se habilitan si el libro las define (TRX + TRX_CAMPO + TOP) y se listan por libro.
  Si una transacción necesita maestros vacíos en Frenosa (ESTIMACION, PERSONA), la prueba los crea en la copia temporal (como en C12). Prioridad: T13, T18.3, T18.7, T20.1; el resto con prueba de humo (campos + rechazo limpio).
- **Prioridad para el 9-dic:** D → A → B integrado al cotizador + G → F → C → E. Si el tiempo no alcanza, C y E quedan con lo mínimo (detección de nivel con aviso; laboratorio = copia + recalcular + comparar).
- Lo que ya pasó (casos de B, E2, inventario DBD, copia de espacio) se conserva; no lo rehagas.

# 26-nov 15:00 (Claude) — C31 puntos 2, 4, 5 y 6 unidos (PR #32–#35). Autorización para C32-1
- **C32-1 AUTORIZADO** (decisión del dueño 26-nov, poka-yoke): actualizar `tests/test_aceptar_cotizacion.py` para el comportamiento nuevo:
  el código de la OT lo asigna el sistema; el campo `objeto` enviado se ignora y la respuesta informa el asignado. Mantén en la prueba:
  atomicidad (T13 simulado que falla → nada se escribe), idempotencia por identificador, y que la OT nace con su costo proyectado.
  Cita la decisión en el comentario de la prueba. Ninguna otra prueba se edita.
- Sigue de corrido con C32 puntos 2 → 5. Base: desarrollo/mono último (ya incluye C31).

# 26-nov 15:30 (Claude) — C32-1 unido (PR #36). C32-2: corrección
- La clave única NO es la primera columna: es la clave del DBD de cada tabla. Para LINEA es (LIN_EVE, LIN_NUM); en general usa las columnas
  con rol K del método CREAR en MCA, o la clave primaria declarada en el DBD (`fuente/DBD_Fuente.xlsx`, hoja del modelo interno). Si una tabla
  no tiene clave declarada, no se valida (y se lista en REGLAS_APRENDIDAS.md). Con eso la compuerta debe volver a VERDE.
- C32-1 pendiente: precargar y bloquear el código de OT en el formulario guiado (T13).

# 27-nov — C34-5, integración de tramos en Pedido
- La interfaz guiada calcula cantidades técnicas y aplica el costo REAL de las actividades/materiales identificados por la receta. La hoja opcional `COSTO_TRAMO` de C34-3 no se aplica automáticamente en este flujo: el pedido no define si `COD_RECURSO` se compara con el código de recurso, material, actividad o inductor, ni cómo distribuir una cantidad entre tarifas marginales cuando el costo se proyecta por intervalos.
- Hasta acordar la clave y la interacción con proyección, se conserva C34-3 como capacidad de cálculo aislada; el Pedido deja visible el costo con tasa REAL y documenta este límite. No se inventa una conversión de códigos ni se aplica una tasa por tramo a una base distinta.
# C34-4 · aclaraciones de implementación (27-nov)

- **Curva S para un número distinto de seis intervalos:** la OT fija los seis pesos `1-2-3-3-2-1` pero no define cómo reducirlos o ampliarlos. Implementación provisional: interpolar linealmente los seis puntos en una malla uniforme con el número de intervalos requerido y normalizar; seis intervalos conservan exactamente los pesos del caso manual. Revisar si Oria prefiere otra discretización.
- **Capacidad y plazo:** la OT no define calendario, turnos ni un esquema validado para traducir una OT abierta a carga pendiente diaria. El cálculo recibe capacidad práctica y carga comprometida por actividad/día, ambas en la misma unidad; no infiere automáticamente carga pendiente desde el estado de OBJETO ni trata datos históricos como reservas. El resultado expresa días de capacidad, no fecha de calendario. C34-5 debe integrar una fuente con semántica aprobada antes de presentar una fecha empresarial.

# 27-nov — bloqueo de C35-2 por flujo de acciones

- La compuerta única de `codex/C35-2` dio ROJA: 521 pruebas pasaron, 1 falló, 15 subpruebas pasaron y el contrato de resultados cumplió. Falló `tests/test_pantalla_modelo_costeo.py::test_modelo_y_avisos_en_chromium` antes de sus aserciones de datos: entra a `#modelo` y espera visible «Resultados actualizados.»; C35-2 mueve consulta/estado a Inicio.
- El dueño autorizó (DECISIONES_DUENO.md, 27-nov) cambiar solo los pasos de navegación: Inicio → consultar → volver a Modelo; las aserciones se conservan. La prueba también usa destino → pestaña para ir a Calidad.
- Las tres pruebas focalizadas de cabecera y Chromium pasan. La segunda compuerta completa quedó VERDE: 564 pruebas, 1 advertencia, 26 subpruebas y contrato válido; C35-2 puede abrir su PR.

# C35-3 — decisión requerida sobre pruebas funcionales heredadas

- La interfaz `#cotizador` ahora separa el flujo en tres pasos y mueve políticas, preparación y adicionales a Definir. La única compuerta completa ejecutada quedó **ROJA: 65 pasaron, 1 falló, 1 advertencia; el contrato cumple**. El primer fallo es `tests/test_c26_interaccion.py::test_pantallas_c26_en_chromium`: todavía busca `#cot-precio`, retirado al centralizar el precio en el paso Resultado. La orden autorizó cambios solo de navegación; adaptar esa interacción va más allá de selectores/pasos del menú.
- La compuerta se detuvo antes de `tests/test_c34_5_pedido.py::test_pedido_guiado_en_chromium_hasta_abrir_ot`, que también usa campos antiguos (`#pedido-dias`, `#pedido-lote-unidades`, `#pedido-preparacion`, entre otros). Solicito autorización para adaptar la preparación e interacción de ambas E2E a Pedido → Definir → Resultado → Aceptar, conservando sus aserciones de costo, P05–P95, plazo, adicionales, lotes, `Costo:` y T09/OBJETO. No cambiaría cifras ni pruebas de cálculo.
- Cinco pruebas propias de C35-3 y cuatro casos esperados de C34-6 pasan. Sin ajustar las E2E afectadas no se puede obtener una compuerta verde ni abrir PR C35-3/C35-4.
- Límite de contrato: `condicion_pago` entra a la solicitud y al valor predeterminado local, pero no tiene columna persistente en T09/T13. `store.py` sigue excluido; la condición de pago no se declara persistida en el libro. Ver `docs/entrega/evidencias/C35_3_PEDIDO.md`.

# 28-nov — respuestas de Claude a los bloqueos E45, E46, C37-3, C37-4, C37-5
Ver `docs/planificacion/DECISIONES_DUENO.md` (28-nov, «respuestas a bloqueos»): E45 autorizado cambiar solo esa aserción; E46 → C38-11; factor 1.5 → C38-12; **C37-4 cortado y declarado como límite**; C37-5 aceptado como está. Sigue con C37-6, C37-7 y luego C38 (incluye C38-11 y C38-12).
# 28-nov — bloqueos E45 y E46 antes de C37-3
- **E45:** `tests/test_c37_2_matrices_ruta.py::test_ruta_servitec_reproduce_importe_terminal_y_matrices_en_chromium` exige literalmente «Σ = origen DIFERENCIA» y «Diferencia S/ -9,600» en la matriz `PD|OCIO` P2. E45 exige que esa matriz no muestre una diferencia; la instrucción vigente prohíbe editar aserciones. Para corregirlo y conservar una compuerta válida se requiere autorización expresa para actualizar únicamente esas dos aserciones y verificar el cuadre correcto. No se ocultó ni maquilló el resultado para superar la prueba.
- **E46:** el contrato publicado contiene `datos_libro.medidas`, reglas P4B y trazas colapsadas `+RECIPROCO`, pero no expone los costos recíprocos ni los importes enviados por cada centro. `AGENTS.md` prohíbe recalcular costos en la interfaz y requiere ampliar el contrato para datos ausentes. Solicitar un detalle por centro (costo propio, medidas entre centros/productivos, costo recíproco y reparto) producido por el motor existente, con su caso de dos centros productivos; después la vista puede mostrar ecuaciones y cifras sin modificar el motor. La orden vigente permite tocar cálculo solo en C38, por lo que no se inventaron ni codificaron los importes de SERVITEC en la vista.
- **C37-3:** la pantalla siempre envía demanda por producto basada en ventas o digitada, sin el factor 1,5. `decidir.asignar_recurso` conserva el valor por defecto `venta * 1.5` para clientes de la API que omiten demanda; corregir ese cálculo requiere autorización para este punto o incorporarlo a C38. La cantidad de unidades desplazadas por un nuevo pedido tampoco está publicada en el contrato: una capacidad ociosa aislada no identifica el consumo del pedido ni la producción desplazada. El formulario duplicado se retiró y enlaza a Pedido, sin afirmar que este último ya calcule el costo de oportunidad.
# 28-nov — C37-4 y compatibilidad de C37-5
- **C37-4:** la hoja `COSTO_TRAMO` identifica un recurso, mientras `pedido._mapear_inductores` y `cotizador` valoran actividades y materiales agregados. No está definido cómo identificar la parte de un recurso dentro de una actividad, evitar doble cómputo o proyectar tasas marginales a lo largo de intervalos. La misma duda figura en la aclaración de C34-5 y no se resuelve con el caso aislado de soldadura. Queda pendiente una correspondencia y regla de proyección con caso mixto; no se modificó el cálculo ni se declaró aceptado el caso de S/ 6.600 en Pedido.
- **C37-5:** `tests/test_c31_4_familias.py::test_cotizacion_proyectada_por_familia` exige que la API `/api/cotizar` siga aceptando directamente la receta de bloques para producir un importe. La orden indica que bloques sea solo diagnóstico y prohíbe cambiar aserciones existentes. Se elimina esa ruta de la pantalla, pero queda activo el contrato antiguo de la API; su retiro y la actualización de la prueba requieren una decisión expresa.

# 28-nov — C37-7, validación de entorno hostil

- `codex/C37-7` comprueba claves del DBD, fechas invertidas y números escritos como texto; `tests/test_entorno_hostil.py` cubre libros hostiles, dos cálculos simultáneos, consulta HTML sin red y oráculo. La prueba del **EXE** sin red en Windows sigue pendiente: esta ejecución es Linux y el HTML offline no sustituye al ejecutable.
- Un criterio cuyas medidas suman cero se detecta en `libro_dbd.advertencias()`, sin rechazar automáticamente criterios de periodos que podrían no tener costos. Queda pendiente conectar ese aviso a la carga y a la pantalla: la tarea paralela C41-3 tiene exclusividad de `web/index.html` y `calculo_local.py` no figura entre los archivos asignados a C37-7. El cálculo sigue rechazando el caso I8 cuando hay un costo sin destino.
- `tests/datos/libros_hostiles/verificar_pieza24.py` conserva expectativas históricas de que los libros 04 y 05 sean aceptados; corregir esos defectos lo hará fallar. No se cambiaron sus aserciones ni cifras. La nueva prueba comprueba los nueve casos con sus expectativas vigentes; actualizar el verificador histórico requiere una autorización explícita para cambiar esas expectativas.
- Las capturas de Chromium de carga hostil se generaron en `/tmp/reyna-c37-7-capturas` en esta sesión; no son evidencia del EXE Windows.
- La primera compuerta de C37-7 quedó **ROJA: 87 pruebas pasaron, 1 falló; contrato válido**. `tests/test_c31_p5_laboratorio.py::test_pantalla_crea_lab_y_edita_copia` registra T15 y el formulario guardaba `LINEA.LIN_CAN` como texto «1»; la nueva validación lo rechazaba al recalcular. La rama incorpora como dependencia el PR #63 de C41-3, que envía cantidades numéricas; falta verificar la compuerta conjunta. No se debilitó la validación ni se editó la prueba existente. Rama respaldada en `codex/C37-7`.
- `codex/C37-7`: validación y pruebas hostiles rebasadas sobre C41-3; pruebas focalizadas interrumpidas por prioridad de respaldo; faltan compuerta y PR.
- `codex/C41-2`: escenarios guardados en base antigua; primera compuerta roja; faltan aislar el fallo, rebasar, C41-5, compuerta y PR.
- `codex/C41-3`: formulario numérico, margen y decisiones; PR #63 abierto, compuerta verde de 580 pruebas; pendiente revisión de Claude.
- `codex/C38-1`: validación y normalización de elementos en base anterior a C38; faltan rebase, comprobar rutas, oráculo, compuerta y PR.
- `codex/C40`: PR #61 integrado; `codex/ot-c08`: respaldo histórico de exportadores sin validar, requiere revisión antes de usarlo.
