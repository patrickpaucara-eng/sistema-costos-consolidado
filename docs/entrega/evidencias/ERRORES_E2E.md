# Errores de la prueba de punta a punta

| # | Paso | Esperado | Obtenido | Causa probable | Corrección propuesta | Estado |
|---|---|---|---|---|---|---|
| E1 | Cotizar sin periodo cerrado (Frenosa y SERVITEC) | Usar el último mes calculado con aviso | Antes 422; ahora los casos con actividades operativas devuelven una cotización y aviso | El servicio exigía cierre | Usar último resultado REAL disponible del libro y advertir tasas provisionales | Corregido; `tests/test_c25_cotizacion_provisional.py` |
| E2 | Frenosa: cotizar pedido especial en `tools/e2e_recorrido.py` | 200 | 422: «La actividad A-CC no tiene un inductor único» | El recorrido elige las dos primeras actividades, de apoyo P4E; el cotizador exige una regla P4C única | Acordar un caso válido de actividades operativas para el recorrido; no modificar la prueba para hacerla pasar ni cambiar el motor sin autorización | Pendiente; `tests/test_c25_cotizacion_provisional.py` confirma el rechazo |

**Cierre 25-nov (Claude):** E1 corregido en C25. El paso que quedó en error era del guion de prueba, no del sistema: pedía cotizar con actividades de apoyo (A-CC, A-ING), que no llegan a la orden. El guion ahora elige actividades operativas y termina con código 1 si algún paso falla. Resultado final: 30/30.

## Revisión del dueño en el EXE (25-nov 12:30) — validados por Claude, sin corregir aún
| # | Dónde | Qué ve el dueño | Validación (causa real) | Corrección propuesta | Quién |
|---|---|---|---|---|---|
| E2 | Barra superior | «Periodo» y «Desde/Hasta» juntos; no se sabe cuál manda | Confirmado: Periodo manda en todas las pantallas de costo; Desde/Hasta y Agrupar solo sirven a «Periodos», pero se muestran siempre | Mostrar Desde/Hasta/Agrupar solo dentro de «Periodos»; la barra deja solo Empresa, Síntesis y Periodo | Codex |
| E3 | Gráficos | Barras en gris aunque la leyenda tiene colores | Confirmado: el tema gris del esqueleto (C17) pisa los colores de los gráficos | Colores de datos fijos por elemento, independientes del tema; leyenda = barras | Codex |
| E4 | Planta del costo | No hay bloques clicables con detalle | Confirmado: C17 renombró el Dashboard a «Planta del costo», pero no construyó la planta (recursos → centros → actividades → órdenes con clic) | Construir el diagrama de flujo con clic por bloque (lee trazas del contrato) | Codex |
| E5 | Sello | «Sello: RESULTADO_ALTERADO» en el EXE | Confirmado en pantalla; causa por diagnosticar (resultado recalculado con hora distinta o libro empaquetado distinto) | Diagnosticar y corregir; el EXE recién instalado debe mostrar VIGENTE | Claude |
| E6 | Ruta / Órdenes (MOD) | Inductor «Minutos estándar»; Oria costea sobre lo efectivo; 380,414.02 igual en todas las filas | Parcial: el monto por orden es correcto (minutos reales = Te × kg × Fd con un solo Fd para toda la planta; Fd se cancela en la proporción), pero se muestra el minuto estándar y una tasa por minuto estándar. 380,414.02 es el total de minutos del mes (denominador común; por eso se repite) | Decisión del dueño (25-nov): el inductor de MOD es el MINUTO REAL registrado por actividad (parte de tiempos), sin factores auxiliares. En Frenosa la fuente solo trae horas reales totales, así que sus minutos reales por actividad quedan etiquetados ESTIMADO (repartidos según Te × kg); mostrar «tasa por minuto real»; mismo dinero por orden (prueba) | Claude (dato) + Codex (vista) |
| E7 | Órdenes (MOD) | No se ve el detalle por trabajador | Confirmado como límite de DATOS: el caso Frenosa solo trae la planilla total (59 operarios × 1,350). El sistema ya lo soporta si cada operario se registra como recurso | Declararlo en la pantalla («detalle por persona: registrar cada operario como recurso»); en SERVITEC mostrar el ejemplo con técnicos | Codex |
| E8 | Futuro | Proyección plana y banda de −373 mil a +424 mil sobre un margen de 25 mil: no sirve para decidir | Confirmado: con 12 meses volátiles el mejor modelo es el ingenuo (repite el último mes) y la banda honesta es enorme | En «Futuro», mostrar primero la proyección por hechos (C21) con su sensibilidad; la banda estadística solo si el modelo le gana al ingenuo (MASE < 1); si no, el aviso «historia insuficiente para pronosticar con confianza» | Codex |
| E9 | Propuestas | «Volver al costo unitario promedio de 6 meses (S/ 5.7544)…»: ¿de dónde sale? | Validado: es dinámico; compara el costo unitario del mes con el promedio de los 6 meses previos y valora la brecha en S/. Falta mostrar la fórmula | Mostrar «cómo se calculó» junto a cada propuesta | Codex |
| E10 | Prueba del sistema | El dueño quiere alterar datos para poner a prueba el sistema | Pedido válido: hoy solo se puede editando una copia del Excel e importándola | Modo «laboratorio»: copia del libro, editar hechos en pantalla, recalcular y comparar contra el original; el original nunca cambia | Codex |
| E11 | Periodos | No queda claro para qué sirve | Sirve para ver hechos y costos de cualquier rango (bimestre, trimestre, año); con «Día» solo hay hechos (el costo completo es mensual) | Texto de una línea en la pantalla + aviso cuando el grano no tiene costo | Codex |

### Situación de los inductores por elemento (Frenosa) frente a «costear sobre lo efectivo»
| Elemento | Etapa | Inductor | ¿Efectivo? |
|---|---|---|---|
| Material directo | P1 | Consumo real del kardex (promedio ponderado) | Sí |
| Mano de obra | P2 | Minutos estándar × kg reales | **No en la presentación** (el dinero sí coincide); ver E6 |
| CIF: personal indirecto, servicios, operacionales, no operacionales, instalaciones | P4A | H-H, H-M y kg del caso | Sí (medidas del caso) |
| Soporte: mantenimiento, calidad, ingeniería | P4D/P4E | Distribución del caso entre actividades | Sí (escalonado entre niveles) |
| Actividades → órdenes | P4C | «Peso de producción/soporte» en % publicado por el caso | **Revisar**: es un % de la fuente, no una cantidad medida; aceptable si el caso no trae la cantidad |
| Administración / ventas / financieros | P5–P7 | Kg producidos, kg vendidos, ventas, kg de material | Sí |

## Brecha mayor detectada (25-nov 12:50): funciones calculadas que NO tienen pantalla
Claude declaró «100 % funcional» midiendo el cálculo, no lo que el usuario puede usar. Corrección del criterio: una función cuenta solo si se usa desde la pantalla.
| # | Función (pedida por el dueño) | Cálculo | Pantalla |
|---|---|---|---|
| E12 | Proyección por hechos (granular) | Sí, solo por producto | **No**. Falta además el desglose por recurso, centro, actividad y OT |
| E13 | Sensibilidad (tornado ±10 %) | Sí | **No** |
| E14 | Bloques (costo escalonado) | Solo por recurso | **No**; «por familia / proveedor de actividad» no está hecho |
| E15 | Cotizador de OT / pedido especial (TDABC + costo objetivo) | Sí | **No** |
| E16 | Aprendizaje (calibraciones, aprobar/rechazar) | Sí | **No conectada** («Lo que aprendió» no lee la capa) |
| E17 | Costeo variable, punto de equilibrio, no controlables | Sí (en el contrato) | **No** |
| E18 | Costo de calidad y gobierno del dato | Sí (en el contrato) | **No** |
| E19 | Rechazos como pérdida | Sí | **No** (solo en el estado de resultados) |
| E20 | Mensajes a departamentos (paquete sellado por área) | **No** | **No** |
| E21 | Tabla de tramos: «Tasa» muestra el total del recurso cuando el inductor es directo (1/1) y el monto es la parte de la orden | — | Confunde; mostrar «monto del tramo» y «parte de esta orden» por separado y explicar la tasa CIF en P4C |
| E22 | Barra lateral | Lista larga de enlaces | Pedido del dueño: menú por grupos (Definir, Estimar, Registrar, Entregar, Aprender) con ícono característico y nombre, que se despliega al hacer clic (estilo botones de Odoo) | Codex |
| E23 | Menú «Simulación» | Sigue visible | El dueño descartó la simulación que edita el pasado (23-nov); se reemplaza por Futuro (proyección por hechos) y por el modo laboratorio (E10) | Codex |
| E24 | Propuestas | Una sola lista | Mensajes a departamentos = solo filtrar: propuestas agrupadas por decisor (Compras, Producción, Ventas, Gerencia…) con su paquete descargable; sin envío ni API | Codex |
| E25 | ESTIMADO | Se estima sobre el costo final, sin pasar por el motor (sin ruta) | Rehacer: pronóstico por recurso → motor (decisión 25-nov) | Claude |
| E26 | Registrar | El dueño no puede abrir una OT ni registrar tiempos, paradas o rechazos: el sistema no reemplaza aún al registro diario (paso 2 del paradigma ERP: migrar → reemplazar) | El libro ya define (TRX + TRX_CAMPO + TOP) T09, T12, T13, T18.2–T18.7, T20.1, T21, T26, T29, T29.1, pero el formulario solo habilita 8 | Habilitar y probar: T13 abrir OT (con T09/T12 desde el cotizador), T18.3 tiempo real del personal (alimenta E6), T18.2 medidas, T18.4–T18.7 ineficiencias, T20.1 devolución de cliente, T29/T29.1 inventario | Claude (habilitar + prueba) / Codex (pantalla) |
| E27 | Prueba de estrés | Registrar una OT con costo elevadísimo y cambios bruscos | Pedido válido | Caso de prueba: OT con costo ×10 → el motor conserva; diagnóstico la marca; el aprendizaje la toma como atípica (MAD) y no mueve el estándar; la proyección no se dispara; la propuesta sale por causa | Claude |
## OT-C26 · límites de integración
| # | Paso | Esperado | Obtenido | Causa probable | Corrección propuesta | Estado |
|---|---|---|---|---|---|---|
| C26-E2 | Controles Desde/Hasta/Agrupar | Solo en Periodos | Siguen visibles en barra | `tests/test_esqueleto_navegacion.py` exige visibilidad global y sincronización | Actualizar la prueba de aceptación por cambio de requisito con autorización expresa | Bloqueado; no se editó prueba existente |
| C26-E21 | Tramos | Monto total y parte de la orden | Solo parte de orden disponible | `trazas` no publica monto total del tramo | Ampliar contrato y fuente por responsable de cálculo | Parcial: se explica tasa y límite |
| C26-E4 | Planta de costo | Grafo enlazado por bloques | Bloques filtran trazas observadas | No se construyó navegación encadenada por nodo | Completar interacción y verificar relaciones entre nodos | Parcial |
| C26-E15 | Cotizador | Varias actividades y materiales en un pedido | Un selector de actividad y uno de material por petición | Interfaz mínima de captura | Añadir varias líneas sin perder cantidades | Parcial |
| C26-E7 | Detalle por trabajador | Mostrar ejemplo de técnicos de SERVITEC | Se muestra el aviso de disponibilidad | Falta vista individual para el ejemplo | Incorporar detalle si el contrato lo identifica | Parcial |

## OT-C27 · bloque D: registro y MOD (pendiente)

`tests/test_capacidad_inicial.py` exige una lista exacta de ocho transacciones. Habilitar T09/T12/T13/T18.2–T18.7/T20.1/T21/T26/T29/T29.1 contradice esa prueba, que no está entre las autorizadas para modificación. No se habilitaron transacciones ni se cambió la semántica MOD sin completar sus casos por operación y la verificación de costos REAL/CONTABLE. E27 queda pendiente de prueba integrada.

## OT-C27 · bloque A: pronóstico único (pendiente)

El pronóstico granular completo, la precisión retrospectiva y las trazas por recurso/centro/actividad/OT requieren adaptar el motor de proyección y el contrato de forma integrada y demostrar que REAL y CONTABLE son idénticos. Retirar la síntesis histórica antes de contar con ese reemplazo dejaría sin servicio a consumidores y reportes; se mantiene pendiente el bloque completo. La compuerta de banda MASE en la vista también sigue pendiente.

## OT-C27 · bloque B: cotización por intervalos (parcial)

Están comprobadas como funciones aisladas la suma de intervalos, la sugerencia según rangos móviles y las variaciones de tasa y cantidad, con los tres casos manuales. No están conectadas al cotizador ni implementan aún curvas, contratos, persistencia/aprobación de intervalos, bloques, P05–P95 o apertura T13. No es una capacidad activa de usuario.

## OT-C27 · bloque C: suficiencia (parcial)

Se dispone de un inventario de tablas y encabezados del DBD sin alterar el libro. No detecta niveles, no genera plantillas o reglas, no importa datos y no etiqueta procedencia: no debe presentarse como suficiencia operativa. Falta el caso sintético de nivel 0 y la clasificación de Frenosa/SERVITEC.

## OT-C27 · bloque E: laboratorio (parcial)

Una prueba confirma que el mecanismo existente crea una copia físicamente separada y que modificarla no altera el SHA del original. No existen todavía edición de hechos en pantalla, recálculo controlado ni comparación original/copia por orden y elemento. No se anuncia un laboratorio funcional.

## OT-C27 · bloque F: pantallas (parcial)

E2 implementado y verificado en Chromium: fechas y agrupación solo en Periodos. La prueba existente se actualizó con autorización expresa en OT-C27. E4, E15, E21, E7 y E13 conservan los límites identificados en OT-C26; falta probar decisiones de aprendizaje con calibraciones pendientes y verificar el sello en un EXE recién instalado en Windows.

## OT-C27b · continuación parcial

- D: autorización E26 recibida. Se agregó únicamente una inspección preliminar que identifica operaciones con TRX, TRX_CAMPO y TOP; aún no habilita ejecución, formulario, pruebas de operaciones ni E6/E27. La prueba histórica de lista permanece intacta.
- A: pendiente pronóstico granular único y retiro de ESTIMADO.
- B/G: pendientes integración de intervalos, familias y casos estadísticos obligatorios.
- F/C/E: pendientes los alcances funcionales de pantallas, niveles y laboratorio.

**E26 (Claude, 25-nov 17:20):** habilitadas por libro T18.2–T18.7, T20.1, T21, T26, T29, T29.1 (prueba `tests/test_registro_completo.py`). T09/T12/T13 dependen de TARIFA/ESTIMACION: se conectan al aceptar una cotización del cotizador nuevo (C28).
## OT-C29 · avance parcial
La vista de sensibilidad sitúa los cambios a ambos lados de cero. Una prueba Chromium confirma aprobar y rechazar calibraciones usando el servidor real y datos temporales. E4 (nodos enlazados) y E7 (detalle por persona SERVITEC) siguen pendientes; no se consideran aceptados.
## OT-C30 · avance parcial
Se probó una comparación aislada de resultados por orden y elemento. No existe aún la copia y recálculo desde una pantalla, ni detección de suficiencia o plantillas por nivel. La función no constituye un laboratorio operativo.

## OT-C29b · alcance parcial

La planta permite seleccionar nodos y consultar las conexiones presentes en las trazas, con el monto del tramo. La interacción y la clasificación completa por niveles requieren revisión visual. E7 pendiente: el resultado publicado de SERVITEC contiene el recurso agregado «Técnicos», sin identificar personas en `modelo.recursos`; falta una fuente o contrato de detalle individual. No se atribuyeron importes a trabajadores ficticios.
## C28 · avance parcial del cotizador
Se probó el caso de seis meses con intervalos parejos y tasas suministradas. Falta integrar tasas proyectadas y parámetros aprobados, curvas, familias, bandas, pantalla y aceptación T09→T13. No es una capacidad activa.
| E8 | (cerrado 25-nov, Claude) Futuro muestra primero el costo proyectado por hechos con desglose por orden, recurso, centro y actividad; la banda estadística solo si MASE < 1 y su ancho no supera el doble del margen; si no, aviso. | Claude |
| B/G/E15 | (cerrado 25-nov, Claude) Cotizador: varias actividades y materiales; costo proyectado de la OT por intervalos (mes medio, curva, contrato) con tasas del costo proyectado por el motor; familias con lógica de bloques (receta, pertenencia, ANOVA) en Python puro. Pendiente: aceptar cotización → T09/T13 (requiere TARIFA/ESTIMACION) y pantalla de familias. | Claude |
| E28 | Cotizador en Frenosa | Las actividades operativas de Frenosa usan inductores en % (pesos publicados), no cantidades físicas: cotizar «1000 de FO-1» no tiene sentido | Aviso en la cotización; Frenosa queda como límite de datos (nivel de suficiencia). SERVITEC (horas) cotiza bien | Claude |

## OT-C31 punto 1 · revisión pendiente

La vista representa aristas observadas con flechas y botones de detalle; no es todavía un diagrama por capas consolidado. Falta revisión visual de legibilidad con todo el caso y trazas repetidas.
| C31-3 | (cerrado 26-nov, Claude) Aceptar cotización → T09 + T13 en una sola escritura atómica; el sistema completa la TARIFA EST con el costo del saldo sin pisar tarifas cargadas; no duplica OT; idempotente. Pantalla en el cotizador. | Claude |
| C31-LAB-1 | Registrar FECHA como texto y recalcular | Calcular sin error | Al mezclar fechas texto y numéricas, el orden de KARDEX falla | Los campos guiados envían texto aunque el libro usa fechas numéricas | Normalización de FECHA numérica en el formulario del laboratorio; revisar los demás formularios con Claude | Parcial |

## C32-1 · estado completado por C32-1b

La aceptación de cotización asigna el código dentro del bloqueo de escritura y conserva el código en el recibo idempotente. C32-1b extiende el poka-yoke al formulario guiado: detecta por TOP→OME→MET/MCA qué transacciones crean OBJETO, deriva el producto de los datos del formulario o de una lectura DBD previa y muestra el siguiente código como campo de solo lectura. La prueba Chromium ejecuta T13 dos veces con estimaciones pendientes y verifica los códigos consecutivos `OT-FRE-SW50-0001` y `OT-FRE-SW50-0002`, además de la persistencia en el libro. La sugerencia es informativa y no reserva un correlativo; la escritura sigue protegida por la clave única del objeto. Ver [evidencia C32-1b](C32_1b_FORMULARIO_OT.md).

## C32-2 · estado inicial de la revisión de clave

La guarda preliminar comprueba las columnas K de MCA o la primera columna. Pendiente comprobar la transacción T13 directa y revisar posibles creaciones legítimas con claves repetidas antes de aceptar el cambio.

## OT-C32 punto 2 · compuerta roja

La guarda por primera columna rechaza una creación legítima de LINEA: T20 usa varias líneas con el mismo `LIN_EVE` y `LIN_NUM` diferente; MCA no marca esas columnas con K. `tests/test_d9_event_accounts.py::D9EventAccounts::test_t20_acumula_ingreso_costo_y_respeta_saldo_de_otra_empresa` falla con «ya existe LINEA (1,)». Debe incorporarse la clave compuesta de LINEA sin debilitar la guarda de OBJETO y volver a verificar; no se modificó la prueba existente.

### C32-2 · primeras excepciones legítimas identificadas

La segunda ejecución focalizada mostró el mismo falso positivo en `VENTA`: varias líneas de T20 comparten `VTA_EVE`, pero tienen distinto `VTA_LIN`. La primera corrección identificó sus claves compuestas y movió la validación antes de anexar la fila; después se descubrió que esas claves debían derivarse del modelo interno del DBD y no mantenerse como mapeos codificados. La primera compuerta completa encontró además que el rechazo correcto de una rebaja VNR repetida debía conservar el diagnóstico «no concilia». Las pruebas focalizadas tras la aclaración DBD y ese diagnóstico pasan 16.

### C32-2 · fuente de las claves (aclaración 26-nov 15:30)

La aclaración incorporada en `ordenes/RESPUESTAS_CODEX_24NOV.md` exige obtener la PK de `fuente/DBD_Fuente.xlsx` (hoja `DBD_4_Modelo_Interno`), y no suponerla por la primera columna. El motor prioriza K de MCA y usa la PK declarada en el DBD cuando MCA no marca clave; si falta en ambos, no aplica el control por heurística. El inventario encontró 16 métodos CREAR en la fuente y todos sus destinos declaran PK. `AJUSTE_VNR` declara solo `AVN_REC`; un duplicado conserva `ya existe AJUSTE_VNR (...)` y añade «no concilia» para mantener el diagnóstico esperado de T23.5. Se corrigió el mapeo inferido previo. Pruebas focalizadas y compuerta tras rebase: pendientes.

La primera compuerta tras el rebase detectó que C32-1 repetía `ESR_REF=COTIZADOR`; la segunda aceptación chocaba con la PK de `ESCENARIO_REF` y devolvía 422. `store.aceptar_cotizacion` ahora identifica la referencia como `COT-<EST>`, única por estimación y dentro del campo DBD de 10 caracteres. No se modificó la prueba existente, que comprueba la segunda aceptación. Verificación focalizada y compuerta final tras esta corrección: pendientes.


## E29 · Rediseño del cotizador como «pedido» (registrado 26-nov, SIN implementar)

**Hallazgo.** El cotizador pide datos internos (actividades, inductores) y no los del cliente. Lo realista: el cliente declara su necesidad, el técnico especifica, y el sistema detecta la familia, explota la receta aprendida, revisa capacidad y plazo, proyecta el costo con rango, compara con el mercado y emite propuesta; al aceptar, abre la OT.

**Brechas que destapó la simulación en 4 rubros** (metalmecánica, construcción, imprenta, servicios):
1. Plantillas de parámetros obligatorios por familia.
2. Conceptos adicionales: subcontratos, transporte, gastos generales, contingencia.
3. Preparación por lote separada del costo por unidad.
4. Curva S como cuarta forma de reparto (además de pareja, inicio, final).
5. Capacidad contra fecha requerida: llega o cuántos días tarde.

**No linealidad y escalonado (hallazgo 26-nov).** El diseño asume costo variable lineal y pedido aislado. Faltan: tramos de cantidad (horas extra, descuento por volumen, merma por tamaño de lote); interacción entre pedidos simultáneos (se cubre con Exportar a Solver, no se programa); tope de demanda en recurso escaso (OT-C33-2). Declarados como «Límites del modelo» (OT-C33-3 y sección de la monografía).

**Ideas rescatadas de la charla con Meta AI (26-nov), baja prioridad:**
- «Fundamento» en cada resultado de cotizador, Futuro y Decidir: fórmula, supuesto, dato usado, límite. (Entra en E29.)
- Las 4 rupturas (precio, cantidad, tiempo, demanda) como índice de lectura; hoy cubiertas salvo tiempo, que es la brecha 5.
- Costo hundido como nota en Decidir; costo de dinero detenido y lucro cesante: trabajo futuro, fuera de costo de producto.
- Matriz problema por método, armada desde el catálogo de métodos actual, como anexo de trabajo futuro. Usar «grupo de datos», no «familia» (choca con familia DBCA).
- Descartado: clasificar por cómputo (Monte Carlo no necesita GPU), diagnóstico por texto libre, límites numéricos sin base, citar QFD/TRIZ/DSM como respaldo de costos.

**Contexto monografía 2 (presupuestos).** Los parámetros de tiempo, capacidad y calendario que E29 incorpora son los mismos que necesitará el presupuesto. Se construyen en la Base compartida (ver DECISIONES_DUENO 26-nov).

## E30-E32 · Usabilidad (dueño, 27-nov, EXE con C34; validados en `web/index.html`, SIN corregir)

**E30 · Navegación aglomerada.** Validado: 5 grupos y 26 opciones en la barra lateral (Entregar tiene 9, Estimar 5, Registrar 5, Aprender 4, Definir 3). «Planta del costo» muestra a la vez cuatro bloques, unas 16 fichas y la lista completa de conexiones. Esperado: ver solo lo necesario para la tarea. Propuesta: abrir un solo grupo a la vez; menú principal de ~7 destinos con el resto como pestañas dentro de cada pantalla; en Planta del costo, un bloque a la vez y conexiones plegadas.

**E31 · «Cotizar pedido» no sirve para el día a día.** Validado: la sección tiene 37 campos, 4 botones y 2 plegables en una sola pantalla. Esperado: pedido en 3 pasos (Cliente → Técnico → Resultado), 6 campos visibles, valores propuestos desde el último pedido de la misma familia, opción «partir de una OT existente»; el resto en «Avanzado».

**E32 · La cabecera ocupa espacio útil.** Validado: `.selector-global` es `position:sticky` y contiene empresa, síntesis, periodo, aviso de nivel, plantilla de nivel, sello, Consultar y Calcular (~190 px en 1650 px de ancho). Propuesta: una barra de una línea (empresa · periodo · síntesis · sello · Calcular); aviso de nivel y plantilla de nivel pasan a Definir.

## E33 · El Pedido pide datos que el cliente no tiene (dueño, 27-nov; validado, SIN corregir)

**Validado en `web/index.html`:** el Pedido pide actividades, cantidad por actividad, días de capacidad disponibles, preparación fija por lote, subcontrato, transporte, gastos generales, contingencia, intervalo, curva de reparto y margen; varios campos (contrato, intervalo, curva, margen, precio, cliente) aparecen dos veces (pedido y modo avanzado). Un cliente (p. ej. un arquitecto) solo sabe qué necesita, cuánto, dónde, para cuándo y cómo pagaría; y el estimador de la empresa no debe intervenir en cada pedido.

**Esperado:** cada parámetro de la familia declara **quién lo sabe**: cliente (lo pide al cliente, en sus términos), derivado (el sistema lo calcula con relaciones aprendidas de la historia, p. ej. kg por m²) o técnico (solo si no se puede derivar). Capacidad, intervalo, curva, preparación por lote, margen y conceptos adicionales salen de políticas de la empresa (Definir), no del formulario. Dos salidas: pre-cotización inmediata con rango ancho y marca «preliminar», y cotización firme cuando una persona confirma por excepción (rango demasiado ancho, monto sobre umbral o parámetro no derivable).

## E34 · Submenús desplegables al pie de cada pantalla (dueño, 27-nov; validado, SIN corregir)
Al actualizar la pantalla el desplazamiento se pierde y el usuario debe recorrer con el ratón. **Esperado:** cada módulo con sus sub-opciones como pestañas/barra fija en la parte superior de la unidad, que sobrevive a la actualización (la pestaña activa se conserva en la URL o en memoria local), de modo que la navegación se haga con teclado y pocos clics. Se suma a C35-1.

## E35 · Decidir pregunta datos que el sistema ya tiene (dueño, 27-nov; validado, SIN corregir)
La pantalla Decidir pide «¿Hay capacidad ociosa?», unidades, precio, costo de mantener, transición y unidades desplazadas, con 0 por defecto. La capacidad máxima es un parámetro del libro; la ociosa se calcula (máxima − comprometida). **Esperado:** precargar desde el libro y las OT abiertas todo lo que sea dato (capacidad, costos, unidades); el usuario solo ingresa lo que es de la decisión (precio ofrecido, cantidad). Valores en 0 por defecto sin aviso no son aceptables: marcar «falta dato».

## E36 · Falta un mapa de módulo a detalle con prueba de estrés (dueño, 27-nov; en curso)
El dueño exige, antes de cerrar la MN 01, un mapa detallado de cada módulo (para qué sirve, qué dato usa, de dónde viene, qué teoría de Oria aplica, qué decisión permite) y someterlo a cinco pruebas: autosuficiencia de datos, aplicación coherente de Oria, practicidad, decisiones ágiles y UIX con formato estándar (patrones reconocibles, mínimo uso de ratón). Se trata en OT-C36.

## E37 · Tabla de tramos de la orden mezcla dos niveles (dueño, 27-nov; validado en captura, SIN corregir)
En «Ver todos los tramos», las columnas Cantidad del destino × Tasa dan el monto del **centro** (10 × 30 = 300), pero «Parte de esta orden» muestra 49.8 (la proporción de la orden dentro de ese monto). El usuario no puede reproducir la cifra con las columnas visibles. **Esperado:** mostrar la cadena completa en una fila (monto del tramo → % que toma la orden → parte de la orden) o una línea de verificación «Σ partes = total del origen» visible en pantalla. Entra en C36 (criterios 1 y 2).

## E38–E43 · Hallazgos del mapa a detalle (Claude, 27-nov; leídos del código, SIN corregir)
- **E38** Registrar movimiento y Espacios de trabajo son el mismo formulario y exigen escribir cabecera y líneas en JSON: no apto para un usuario de planta. Importar libro duplica Cargar empresa.
- **E39** `tramos_cantidad.py` (C34-3) tiene pruebas pero no está conectado al Pedido ni a ninguna pantalla.
- **E40** Dos mecanismos de familia sin regla de cuál manda: bloques (`familias.py`) y mínimos cuadrados (`recetas_pedido.py`).
- **E41** «Pedido especial» de Decidir repite la evaluación del Pedido; además Decidir usa demanda máxima = ventas × 1.5 (supuesto inventado) y pregunta capacidad ociosa que `resultado["capacidad_ociosa"]` ya trae (amplía E35).
- **E42** La sección Simulación existe pero ningún enlace del menú lleva a ella.
- **E43** 38 de 89 módulos de `src/` no se alcanzan desde el ejecutable (analitica/, analitica2/, cuatro métodos «cáscara» sin cálculo, métodos sueltos). Decisión del dueño: archivar o conservar.

## E44 · Defectos del libro que pasan sin aviso (otra IA, pieza 24, 28-nov; SIN corregir)
Con `tests/datos/libros_hostiles/` (copias de SERVITEC): `validar()` acepta sin aviso (04) fechas al revés, (05) clave duplicada — la segunda fila pisa a la primera, cantidad 10 → 12 —, (06) criterio que suma 0 (falla recién al calcular, regla I8), números escritos como texto («30000») y no revisa montos de LINEA. **Decisión del dueño: corregir antes del 9-dic dentro de C37-7.**

## E45 · Matriz de ocio con base equivocada (Claude, 28-nov; diagnosticado, SIN corregir)
La diferencia «PD|OCIO P2 −9,600» que muestra C37-2 **no es un error de cálculo**. MOD cuesta 12,000 (1,000 h × 12); en P2 va a PRU 200 h = 2,400 y el resto (9,600) a otras actividades sin capacidad ociosa, que no llevan etiqueta OCIO. El cálculo cuadra: PRU usa 160 de 200 h → ocio 40/200; personal 2,400 × 0.2 = 480 (MPR 180 + REB 300) y CIF 1,400 × 0.2 = 280 (105 + 175); total 760 = `capacidad_ociosa.importe`. **Defecto de pantalla:** la matriz de una naturaleza (OCIO, PERDIDA) toma como base el monto total del origen en lugar de la parte del origen en esa naturaleza, o debe mostrar todos los destinos del origen. Corregir en la vista de C37-2 (sin tocar el motor); la prueba: con SERVITEC, ninguna matriz de SERVITEC muestra diferencia.

## E46 · El recíproco no se ve como en Oria (Claude, 28-nov; revisión metodológica del oráculo, SIN corregir)
Cálculo correcto: P4A deja Mantenimiento 1,250, Calidad 950 y Taller 4,800. Recíproco a mano: M = 1,250 + 0.10 C; C = 950 + 0.20 M → M = 1,372.45, C = 1,224.49; a Taller 0.8 M + 0.9 C = 1,097.96 + 1,102.04 = 2,200; Taller = 7,000 → DES 2,100, BOB 3,500, PRU 1,400 (coincide con el motor y el oráculo). **Pero** la traza y la matriz P4B muestran «MANT → TALLER 1,250» y «CAL → TALLER 950» con criterio «+RECIPROCO 1/1» (costo propio colapsado), no el reparto de Oria (1,097.96 y 1,102.04 con sus costos recíprocos). El total cuadra solo porque SERVITEC tiene un único centro productivo: **SERVITEC no prueba el recíproco**; lo prueba `tests/test_modelo3_oria.py` (dos productivos, a mano). Esperado: la matriz de P4B muestra el sistema de ecuaciones, los costos recíprocos y el reparto por centro de apoyo; la monografía cita `test_modelo3_oria` como prueba del recíproco.

## E47 · Planta del costo saturada y sin montos (dueño, 28-nov, EXE final; SIN corregir)
Con Frenosa, la pantalla lista decenas de botones (todos los recursos, centros, actividades y órdenes) y debajo una lista larga de «Conexiones registradas» donde cada tramo dice **«P1: S/ —»**, sin el monto. Esperado: vista inicial con 4 bloques (Recursos → Centros → Actividades → Órdenes) y totales; al elegir uno se despliegan solo sus conexiones, con su monto. «S/ —» es un dato faltante que debe mostrarse o explicarse, no un guion.

## E48 · El Pedido no se puede usar el primer día (dueño, 28-nov; SIN corregir)
Sin hoja FAMILIA_PARAM el Pedido no tiene familias («Configura una hoja FAMILIA_PARAM») y la cantidad arranca en 0.001. El usuario no sabe qué hacer. Esperado: (a) sin familias, el paso 1 ofrece directamente la cotización por actividades (hoy oculta en «Avanzado»), con las tasas del último mes; (b) cantidad vacía, no 0.001; (c) el sistema **propone familias desde la historia** de órdenes terminadas del mismo producto (hoy hay que declararlas a mano), y el dueño solo las confirma.

## E49 · Códigos sin significado en el Pedido (dueño, 28-nov; SIN corregir)
El desplegable de actividades muestra «DES», «BOB», «PRU» y la lista «Actividad BOB 7». El usuario no puede deducir qué son. El libro ya trae el nombre (ACT_DES: Desarmado, Bobinado, Pruebas) y la unidad (h). **Esperado:** en toda pantalla, nombre + unidad («Bobinado (horas)»), con el código solo como dato secundario; lo mismo para productos (REB = rebobinado de motor, MPR = mantenimiento preventivo), que hoy no tienen descripción en el libro → agregar nombre de producto al DBD/plantilla. Además, el mensaje «Indica el precio de mercado en el paso Resultado antes de usar Avanzado» obliga a ir y volver: el precio debe pedirse en el mismo bloque. Esta descripción (actividad, unidad, horas por motor) es también la que usará B para programar recursos.

## E50 · Lista del Pedido avanzado: el material se suma con cada «Agregar» y no se puede quitar (dueño, 28-nov; SIN corregir)
Con «Material opcional» elegido una vez, cada «Agregar a la lista» de una actividad vuelve a sumar el material (29.4 → 88.2 tras 3 actividades). No hay botón para quitar una línea ni para vaciar la lista. Y «Cotizar manualmente» exige el precio de mercado, que está en el paso «Resultado» (bloqueo circular). **Esperado:** una línea = una cosa (actividad O material); cada línea con «quitar»; botón «vaciar lista»; el precio se pide en el mismo bloque (o se cotiza sin precio y el precio solo afecta el margen).

## E51 · Bloqueo circular del Pedido sin FAMILIA_PARAM (orden del dueño, 28-nov; CORREGIDO con E47–E50)
Sin familias, «Ver resultado» exigía familia/campos inexistentes y «Avanzado» exigía el precio que está en «Resultado». **Corrección (rama `claude/E47-E51`, solo interfaz/servidor):** sin familias el paso 1 muestra directamente «Cotizar por actividades y materiales» con su propio «Precio de mercado (opcional)»; `/api/cotizar` acepta precio vacío (devuelve el costo; objetivo y brecha quedan nulos con aviso). E48 (a, b) y E49–E50 corregidos en la misma rama: una línea por «Agregar», «Quitar» y «Vaciar lista»; nombre + unidad del libro con el código secundario; cantidades vacías. E47: Planta en 4 bloques con total → elementos → conexiones; causa del «S/ —»: el resultado publicado de Frenosa (p. ej. `web/frenosa_2010-07_REAL.json`) es anterior a E21 y no trae `monto_tramo`; se muestra tasa × medida indicándolo. E48 (c) (proponer familias desde la historia) queda pendiente. SERVITEC 2025-08, 2 rebobinados (DES 40, BOB 100, PRU 20, cobre 29.4): S/ 4,059.71 sin precio y con precio 6000 (objetivo 4,200; brecha −140.29). Prueba: `tests/test_e47_e51_pedido_planta.py`.

## E52 · Pasos sobrantes del Pedido sin familias (dueño, 28-nov; SIN corregir)
Sin FAMILIA_PARAM, el indicador «Qué pide el cliente · Resultado · Aceptar» sigue visible, pero la cotización por actividades da su resultado en el paso 1 y no recorre Resultado ni Aceptar. Esperado: los mismos tres pasos en ambos modos (ver `docs/diseno/PROPUESTA_CIERRE_A.md` §3).

## E53 · Planta del costo: los gráficos parecen enlazados a la selección y no lo están (dueño, 28-nov; SIN corregir)
Evolución, Composición, Relevancia y Hallazgos dependen solo de empresa, síntesis y período; elegir un bloque o una orden no los cambia, pero están debajo del explorador sin separación. Esperado: dos zonas con título («Explorar el costo» y «Resumen del mes») y, al elegir una orden, resaltar su barra y sus hallazgos (PROPUESTA_CIERRE_A §4).
