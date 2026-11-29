# Guía de prueba del dueño — MN 01

Base 610db1b + K6. Abrir el EXE cuando Codex lo entregue; para prueba local usar el servidor único. Trabajar con copias, nunca editar el libro original. En la barra elegir empresa, período y síntesis REAL; en Costos → Inicio pulsar Calcular salvo indicación distinta. Las cifras de casos sintéticos son SUPUESTO; no representan costos de una empresa real. Los bloques separados por `<!-- pagebreak -->` son páginas lógicas para el exportador.

<!-- pagebreak -->

## CAP-01 · Importar un libro compatible a un espacio local

**Abrir:** Configuración → Cargar empresa

**Teclear / ejecutar:** Elegir 00_control_sin_defecto.xlsx y crear espacio; no reemplazar original

**Debe salir / dónde mirar:** Copia identificada por SHA-256; origen intacto. Fixture Ola 1.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-02 · Registrar compra T14 y consumo T15 con Python

**Abrir:** Operación → Registrar movimiento

**Teclear / ejecutar:** En la fixture de Ola 1 registrar las dos compras y el consumo de su caso T14/T15; consultar Existencia

**Debe salir / dónde mirar:** Dos compras y un consumo dejan 400 unidades, S/ 3,054 por unidad y S/ 1.221,60. Rechazo multilínea conserva las tablas de negocio.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-03 · Reabrir y consultar movimientos y saldos

**Abrir:** Configuración → Espacios de trabajo

**Teclear / ejecutar:** Cerrar y volver a abrir el EXE; elegir el mismo espacio; consultar saldo y movimientos

**Debe salir / dónde mirar:** Reinicio del proceso y lectura de XLSX confirman versión y saldo.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-04 · Reintentar sin duplicar

**Abrir:** Operación → Registrar movimiento

**Teclear / ejecutar:** Reintentar la misma captura sin cambiar identidad; no crear un nuevo evento para la prueba

**Debe salir / dónde mirar:** Misma identidad y contenido recuperan el recibo; otro contenido produce conflicto. Se probaron dos procesos cooperantes.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-05 · Operar compra, consumo y consultas desde HTML

**Abrir:** Operación → Registrar movimiento

**Teclear / ejecutar:** Elegir T15 y completar los campos del formulario guiado de la fixture

**Debe salir / dónde mirar:** Formulario guiado tipado generado por `/api/trx-campos`; listas filtrables, validación local y sin editor JSON. C37-1 agrega prueba de T15 en Chromium.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-06 · Cerrar el periodo mediante la cadena configurada del libro

**Abrir:** Operación → Cierre y aprobación

**Teclear / ejecutar:** Elegir período de la fixture 2026-04; verificar cadena de cierre antes de confirmar

**Debe salir / dónde mirar:** Cinco pasos se muestran desde HTML y se guardan con un reemplazo del XLSX. El fallo inyectado en T23.3 deja igual el estado de negocio y la versión; el rechazo queda anotado. No acredita D9, cuenta correcta ni método universal.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en alcance técnico. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-07 · Aislar completamente varias empresas dentro de un libro

**Abrir:** Configuración → Cargar empresa

**Teclear / ejecutar:** Intentar libro de la fixture con dos empresas activas; no forzar importación

**Debe salir / dónde mirar:** Se rechaza importar cuando usuarios con permisos para las transacciones habilitadas del piloto pertenecen a más de una empresa y ejecutar una operación con `EMP` distinta. No se probó equivalencia de costo entre libros separados y combinados; el MVP queda limitado a una empresa por espacio.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Pendiente; hay guardia. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-08 · Reconciliar costo integral de orden, cuentas y ventas contra MCD/DBD/ORIA

**Abrir:** Costos → Calidad y cuadre

**Teclear / ejecutar:** Consultar controles; contrastar cuentas contra fuente MCD/DBD; no firmar conciliación D9 integral

**Debe salir / dónde mirar:** Requiere oráculos independientes, D9, flete y D14. La fixture no verifica el costo de `OS-01` contra una fuente ORIA.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Pendiente. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-09 · Conservar una instancia histórica de costo reproducible

**Abrir:** Operación → Cierre y aprobación

**Teclear / ejecutar:** Consultar huella y versión publicada; no confundir recibo y publicación

**Debe salir / dónde mirar:** Debe fijar entradas, fecha, reglas, revisión del motor y resultado. El recibo de un movimiento o cierre no representa una publicación inmutable del costo.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Pendiente. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-10 · Analítica con aprendizaje y autonomía

**Abrir:** Aprendizaje → Lo que aprendió

**Teclear / ejecutar:** Revisar propuestas; comprobar que no se aplican sin autorización

**Debe salir / dónde mirar:** Requiere resultados aprobados, medición de calidad, trazabilidad, controles, posibilidad de reversión y permisos por capacidad.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Pendiente. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-11 · Registrar costos de centro T17, pérdidas T19 y ventas T20

**Abrir:** Operación → Registrar movimiento

**Teclear / ejecutar:** Usar los casos T17/T19/T20 del registro de evidencia D9; consultar saldo por cada evento

**Debe salir / dónde mirar:** T17 y T19 usan escenarios de la fixture; T20 prueba dos líneas con saldo inicial sintético explícito. Cada evento persiste su cuenta y pasa por `PERFIL_TRX`; esto no concilia `RESULTADO_METODO` ni valida producción real de producto terminado.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en el servicio/API y formulario guiado. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-12 · Producir una orden con T18 y liquidar T23.3/T23.5 por la ruta base

**Abrir:** Operación → Registrar movimiento

**Teclear / ejecutar:** Usar fixture OS-01 y su cierre T23.3/T23.5; comprobar saldo y no repetir la producción

**Debe salir / dónde mirar:** `OS-01` (10 t) produce 2.500 cajas según la tarifa de producto de la fixture; el caso compara transferencia, costo unitario, rebaja VNR y existencia con aritmética independiente, mantiene aislada la fila A, repite sin duplicar y revierte el cierre si falla T23.5. En esta ruta base, `RESULTADO_METODO` permanece vacío. La ruta externa sintética se documenta por separado en CAP-15.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en un caso de control aislado. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-13 · Auditar recibos y versión del XLSX

**Abrir:** Configuración → Espacios de trabajo

**Teclear / ejecutar:** Consultar auditoría de recibos y huella de la versión después de la captura

**Debe salir / dónde mirar:** `GET /api/workspaces/{id}/audit` comprueba SHA-256 del comando, ID único, coherencia de la respuesta y versión acumulada. Las pruebas cubren importación, éxitos, rechazos, cierre multipaso, respaldo anterior y ediciones de control en copias. Su alcance es la coherencia interna de una captura.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en el servicio/API. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-14 · Conservar la traza de un evento confirmado y del rechazo tras reinicio

**Abrir:** Configuración → Consultar tablas

**Teclear / ejecutar:** Abrir LOG_TRX y BITACORA de la copia tras reiniciar; cotejar recibo y rechazo

**Debe salir / dónde mirar:** La prueba reabre el XLSX y comprueba `LOG_TRX`, `BITACORA`, enlaces `BIT_LOG`, conteos, reintento idempotente y rechazo sin cambio de versión. No cierra D2 completa: R02/DIARIO, D3 y D4 siguen pendientes.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada para T14/T15 en el recorrido D2. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-15 · Recibir y seleccionar una corrida VNR externa mediante T25.4/T23.5

**Abrir:** Operación → Cierre y aprobación

**Teclear / ejecutar:** Usar caso sintético T25.4/T23.5 según D9_PUERTO_VNR.md; no sustituir proveedor externo

**Debe salir / dónde mirar:** 26 pruebas distinguen huellas textuales (`001`/`1`), método y versión vigentes, aíslan existencias por empresa, aplican permisos y vigencia, persisten `RESULTADO_METODO`, concilian el periodo completo (existencia, CPU, `AJUSTE_VNR` y `CTA_GASTO`) y revierten cuando falta un escritor o la rebaja excede el saldo. La revisión independiente confirmó que T25.4 recibe un método aprobado y efectivo y T23.5 consume la versión vigente al inicio del periodo. No valida proveedor comercial, método ORIA ni toda la conciliación D9.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada con método sintético en XLSX temporal. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-16 · Calcular y descargar reportes del caso Frenosa

**Abrir:** Costos → Reportes

**Teclear / ejecutar:** Frenosa julio 2010, calcular REAL y CONTABLE y descargar Excel de resultados

**Debe salir / dónde mirar:** Conecta el productor existente a REAL, CONTABLE y ESTIMADO; guarda el contrato y permite descargar exportaciones. Faltan empaquetado Windows y aceptación con datos de operación. Ver [OT-C04](evidencias/OT-C04/ENTREGA.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en entorno Linux y navegador local. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-17 · Exportar un modelo de mezcla para Solver desde resultados REAL

**Abrir:** Futuro → Decidir

**Teclear / ejecutar:** Caso A/B de C32-3; exportar Solver y verificar restricciones antes de resolver

**Debe salir / dónde mirar:** El libro incluye objetivo, restricciones, rangos de demanda SUPUESTO y nombres definidos `solver_*`; el caso manual A/B arroja 20/60 unidades y S/ 1,800 con `linprog`. No se probó el complemento Solver en Excel nativo. Frenosa 2010-07 no declara medidas CAP; el libro informa que queda sin restricción de capacidad. Ver [OT-C32 punto 3](evidencias/C32_3_SOLVER.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada por pruebas Python. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-18 · Asignar una capacidad escasa desde Decidir

**Abrir:** Futuro → Decidir

**Teclear / ejecutar:** Caso de recurso escaso C32-4; elegir capacidad e ingresar demanda del caso

**Debe salir / dónde mirar:** Selecciona una capacidad REAL, ordena por margen de contribución por unidad de recurso y asigna hasta los máximos editables. Caso exacto: B=70, A=15 y MC S/ 1,850. Es una sola restricción y no incorpora costos de oportunidad de otros recursos. Ver [OT-C32 punto 4](evidencias/C32_4_RECURSO_ESCASO.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada con caso manual, API y Chromium. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-19 · Comparar procesamiento adicional con venta en el punto de separación

**Abrir:** Futuro → Decidir

**Teclear / ejecutar:** Procesar más o vender: ingresar precio actual, precio final y costo incremental del caso C32-5

**Debe salir / dónde mirar:** La calculadora del panel muestra ingreso incremental, costo incremental y beneficio neto por unidad; procesa solo cuando el neto es positivo. Caso exacto: S/ 14 − S/ 10 − S/ 3 = S/ 1; PROCESAR. Ver [OT-C32 punto 5](evidencias/C32_5_PROCESAR_VENDER.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada con caso manual, API y Chromium. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-20 · Precargar el siguiente código de OBJETO en formularios guiados

**Abrir:** Operación → Registrar movimiento

**Teclear / ejecutar:** Elegir T13 en la fixture Frenosa y crear las órdenes consecutivas del caso C32-1b

**Debe salir / dónde mirar:** Descubre la creación por la secuencia DBD, muestra el correlativo como solo lectura y registra dos órdenes consecutivas `OT-FRE-SW50-0001` y `OT-FRE-SW50-0002`. La vista previa no reserva el código: en uso concurrente, la PK única del DBD debe rechazar la colisión para que se reintente. Ver [C32-1b](evidencias/C32_1b_FORMULARIO_OT.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada para T13 con DBD y Chromium. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-21 · Mostrar límites del modelo en las vistas que los usan

**Abrir:** Futuro → Familias / Decidir

**Teclear / ejecutar:** Leer avisos de extrapolación y de restricción única sin confirmar un pedido

**Debe salir / dónde mirar:** Futuro y cotizador declaran la proyección lineal dentro del rango observado; Familias avisa que un cambio de proceso exige reiniciar la historia; Decidir explica la restricción única y la alternativa Solver; Registrar advierte uso de un usuario a la vez. Ver [C33-3](evidencias/C33_3_AVISOS_LIMITES.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en Chromium. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-22 · Definir parámetros obligatorios por familia y aprender recetas lineales con OT reales

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** Caso Tolva C34-1, introducir peso del ejemplo

**Debe salir / dónde mirar:** Hoja opcional `FAMILIA_PARAM`; QR en Python estándar; Tolva 1.300 kg → 75 h; verifica parámetros obligatorios y rango predictivo P05–P95 si la historia aporta grados de libertad. Ver [C34-1](evidencias/C34_1_RECETAS_PARAMETRIZADAS.md) y [C34-5](evidencias/C34_5_PEDIDO.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en cálculo y pedido guiado en Chromium. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-23 · Separar preparación fija por lote, costo variable y conceptos fuera del ABC

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** Caso de cajas C34-2; comparar los tamaños de lote de evidencia

**Debe salir / dónde mirar:** 50.000 cajas: un lote S/ 18.900; dos lotes S/ 20.100; diferencia S/ 1.200. La pantalla permite comparar dos tamaños de lote, muestra la preparación y calcula subcontrato, transporte, gastos generales y contingencia. Ver [C34-2](evidencias/C34_2_CONCEPTOS_Y_LOTES.md) y [C34-5](evidencias/C34_5_PEDIDO.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada por cálculo y pantalla de pedido en Chromium. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-24 · Valorar recursos con tramos marginales configurables por cantidad

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** Caso de soldadura C34-3; solo prueba focal si la tarifa por tramos no está configurada

**Debe salir / dónde mirar:** Soldadura 200 h → S/ 6.600; sin tabla conserva `cantidad × tasa` lineal. Hoja opcional `COSTO_TRAMO`; falta acordar la clave/granularidad del recurso y su aplicación a pedidos proyectados. Ver [C34-3](evidencias/C34_3_TRAMOS_CANTIDAD.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada por cálculo aislado; contrato de integración pendiente. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-25 · Distribuir costo con curva S y estimar días de capacidad para una nueva OT

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** Caso C34-4 de capacidad y curva S; verificar días y aviso; cálculo aislado

**Debe salir / dónde mirar:** Curva de seis intervalos produce pesos 1-2-3-3-2-1; 85 h con 6 h libres/día requiere 15 días y llega 3 días tarde frente a 12. La fuente de carga de OTs abiertas y calendario aún no se integra. Ver [C34-4](evidencias/C34_4_CURVA_S_CAPACIDAD.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada como cálculo aislado. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-26 · Guiar un pedido desde sus datos técnicos hasta la aceptación atómica de una OT

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** Caso Frenosa modificado C34-5; completar los pasos y aceptar solo en copia

**Debe salir / dónde mirar:** Muestra costo, intervalo P05–P95, plazo en días de capacidad, precio sugerido frente a mercado, fundamento de cuatro líneas, preparación/adicionales y comparación de tamaños de lote. La aceptación usa el flujo T09→T13 y deja ESTIMACION/OBJETO. La fecha laboral exacta, la carga de OTs y el rango agregado siguen siendo supuestos documentados. Ver [C34-5](evidencias/C34_5_PEDIDO.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en Chromium con libro Frenosa modificado en espacio temporal. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-27 · Comprobar el flujo de cálculo del pedido en metalmecánica, construcción, imprenta y servicios

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** Usar las cuatro fixtures C34-6 de la evidencia, no un pedido comercial

**Debe salir / dónde mirar:** Importes esperados escritos a mano: S/ 900,00; S/ 962,50; S/ 110,00; S/ 260,00. Comprueba recursos actividad/material, preparación, transporte, generales, contingencia y subcontrato. Los fixtures no representan verificación de un proveedor real. Ver [C34-6](evidencias/C34_6_CUATRO_RUBROS.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada con cuatro libros temporales de receta y resultados sintéticos acotados. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-28 · Guiar la cotización en 3 pasos y distinguir datos del cliente, derivados y técnicos

**Abrir:** Pedido → Cotizar pedido / Ruta de la orden

**Teclear / ejecutar:** Usar SERVITEC para revisar los pasos y abrir Ver matrices en una orden

**Debe salir / dónde mirar:** El recorrido sin familias conserva el modo Avanzado; los resultados muestran plazo, fundamento y comparación de lotes que ya calcula el motor. Las pruebas C26/C34-5 siguen el menú y Pedido nuevos sin cambiar las aserciones ni los valores que afectan el costo; C34-5 crea la OT en un libro temporal. Políticas/últimos valores solo se guardan en navegador; el pago no queda persistido en T09/T13. Ver [C35-3](evidencias/C35_3_PEDIDO.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Implementada; compuerta VERDE (569 pruebas). Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-28 (matrices) · Reproducir el reparto por tramo y revisar matrices por etapa

**Abrir:** Pedido → Cotizar pedido / Ruta de la orden

**Teclear / ejecutar:** Usar SERVITEC para revisar los pasos y abrir Ver matrices en una orden

**Debe salir / dónde mirar:** La ficha separa base, medida/total, monto asignado al destino y parte que llega a la OT por los tramos posteriores. Las matrices muestran configuración por origen/destino y cálculo por etapa; los descuadres quedan explícitos. No cambia el motor ni concilia la metodología completa. Ver [C37-2](evidencias/C37_2_RUTA_MATRICES.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en Chromium con la publicación sintética SERVITEC. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-29 · Preparar la asignación de capacidad con datos propios

**Abrir:** Futuro → Decidir

**Teclear / ejecutar:** SERVITEC abril 2025; elegir recurso, comprobar demanda y asignar capacidad; repetir con fixture sin CAP

**Debe salir / dónde mirar:** Usa las ventas y CAP del resultado REAL; no decide la asignación si falta CAP y solicita la demanda ausente. El pedido se evalúa en su pantalla. El cálculo de unidades desplazadas y el valor por defecto de la API quedan pendientes; ver [C37-3](evidencias/C37_3_DECIDIR.md).

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada en Chromium para SERVITEC y copias con datos ausentes. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## CAP-K1 · Costeo por componentes: niveles (K1), traza heredada (K2) y estándar con ineficiencia (K8)

**Abrir:** Pedido → Órdenes / Ruta de la orden

**Teclear / ejecutar:** ensambladora, marzo 2025; abrir CARRO_D1 y árbol de componentes, seleccionar el motor

**Debe salir / dónde mirar:** | CMP_MOTOR_D1 | 19.00 | 165,205.36 | 8,695.02 |; OT `OT-ENS-CARRO_D1-2025-03`; consumo publicado CMP_MOTOR_D1: S/ 69,560.15.; traza por elemento conciliada según K2.

**Evidencia:** REGISTRO_CAPACIDADES.md y su enlace original. Verificada con oráculo a mano de dos niveles (`tests/datos/oraculo_niveles`, 42 cifras al céntimo; LibreOffice) y 10 pruebas. Si solo se probó por código, no declarar prueba de pantalla.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## K1/K2 · Niveles y traza

**Abrir:** Pedido → Órdenes / Ruta de la orden

**Teclear / ejecutar:** ensambladora, marzo 2025; abrir CARRO_D1 y MOTOR_D1

**Debe salir / dónde mirar:** | CMP_MOTOR_D1 | 19.00 | 165,205.36 | 8,695.02 |; OT `OT-ENS-CARRO_D1-2025-03`; consumo publicado CMP_MOTOR_D1: S/ 69,560.15.

**Evidencia:** K_INTEGRACION.md / K2_INTEGRACION.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## Procesos y WIP

**Abrir:** Costos → Inventarios y pérdidas

**Teclear / ejecutar:** ensambladora_wip, marzo 2025, elegir FUNDICION y consultar proceso

**Debe salir / dónde mirar:** Terminadas S/ 13,532.80; WIP S/ 3,467.61; pérdida S/ 3,834.29; total S/ 20,834.71. Ajuste de presentación según K5.

**Evidencia:** K4_VALIDACION.json / K5_VALIDACION.json. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## K3/K9 · Variantes e inductores

**Abrir:** Pedido → Órdenes; árbol, variantes y propuestas de inductores

**Teclear / ejecutar:** ensambladora, marzo 2025; contrastar D2/E1 con D1

**Debe salir / dónde mirar:** | ARMAR_MOT_H | MOTOR_D2 | 0.384731 | 0.00112638 | 0.384731 | 0.00337915 | equivalentes | (historia del ensayo original; el corte por período puede reducir respaldo, consultar K3).

**Evidencia:** K_INTEGRACION.md / K3_ROBUSTEZ.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## K5 · Fabricar o comprar

**Abrir:** Futuro → Decidir → Fabricar y comprar un componente

**Teclear / ejecutar:** ensambladora marzo 2025; CMP_MOTOR_D1; Precio tercero 9000; demanda 8, máximo fabricar 4, 25% fijo evitable, horas residuales declaradas en caso sintético; horas {"ARMAR_MOT": 17.0976, "MECANIZAR": 23.0068, "PROBAR_MOT": 6.6908}

**Debe salir / dónde mirar:** Fabricar 4, comprar 4, costo relevante S/ 68,387.86.

**Evidencia:** K4_VALIDACION.json. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## C44 · Capacidad

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** Seleccionar escenario; para ensayo multi-restricción reproducir caso manual K3 (no hay formulario de carga A/B de la fixture)

**Debe salir / dónde mirar:** | 10 | 10 | 100.0 | 100 | 200.0 |

**Evidencia:** K3_ROBUSTEZ.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## K4 · Cotizar componentes

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** ensambladora marzo 2025, pedir MOTOTAXI_D1 de la evidencia K3

**Debe salir / dónde mirar:** 11 mototaxis: cotización S/ 127486.68; producción normal S/ 127448.94; diferencia S/ 37.74 (0.0296 %). Comparación contemporánea, no predicción fuera de muestra.

**Evidencia:** K3_ROBUSTEZ.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## R1 · Fundamento

**Abrir:** Pedido → Ruta de la orden

**Teclear / ejecutar:** segundo, agosto 2025; ver fundamento de tasas

**Debe salir / dónde mirar:** **SERVITEC agosto 2025:** Pruebas 19.00 S/h sobre capacidad práctica 200 h (ocio 24 h); Bobinado y Desarmado 17.27 S/h sobre uso porque el libro no declara su capacidad. Nivel de las tres: «sin datos suficientes», porque su costo mensual no varía (se comporta como fijo) y la proporcionalidad no se puede medir; los materiales no tienen hoja DIFERENCIA para calibrar. Es honesto: SERVITEC demuestra el mecanismo; la estadística se demuestra con MINCUAD.

**Evidencia:** R1_FUNDAMENTO.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## R4 · ABC vs tradicional

**Abrir:** Futuro → Comparar síntesis; revisar comparación ABC/tradicional

**Teclear / ejecutar:** segundo, agosto 2025; elegir unidades como base tradicional

**Debe salir / dónde mirar:** | Unidades | REB | 525.0000 | 318.1818 | −206.8182 | −39.39 % | subcosteado por el tradicional |; | Unidades | MPR | 111.3636 | 318.1818 | +206.8182 | +185.71 % | sobrecosteado por el tradicional |

**Evidencia:** R4_ABC_VS_TRADICIONAL.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## ATR · Atributos

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** segundo, agosto 2025, REB; introducir atributos según ejemplo ATR_ATRIBUTOS.md

**Debe salir / dónde mirar:** | **Total** | | | | | | **2,192.97** | |

**Evidencia:** ATR_ATRIBUTOS.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## Cotizador sin familias

**Abrir:** Pedido → Cotizar pedido

**Teclear / ejecutar:** segundo, agosto 2025; añadir actividades/materiales y cantidades del caso 1

**Debe salir / dónde mirar:** | 1 | **2 rebobinados**: Desarmado 40 h, Bobinado 100 h, Pruebas 20 h, Cobre 29.4 kg | vacío | Costo **S/ 4,059.71** y aviso «sin precio de mercado: indícalo para ver objetivo y brecha» |

**Evidencia:** GUIA_PRUEBA_COTIZADOR.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## K5 · Carga segura

**Abrir:** Configuración → Cargar empresa

**Teclear / ejecutar:** Probar archivos defectuosos de tests/datos/libros_hostiles; consultar mensaje

**Debe salir / dónde mirar:** Rechazar duplicados, archivos corruptos y macros sin reemplazar la versión vigente.

**Evidencia:** tests/test_k5_resistencia.py. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## C39 · Publicación

**Abrir:** Costos → Inicio; resultado REAL de ensambladora marzo 2025

**Teclear / ejecutar:** Calcular y consultar diagnóstico de Planeamiento una vez integrada K6B

**Debe salir / dónde mirar:** C39-1 idéntico a fixture: `71c4538e46843209ee84054cdbd0c27930b2dd7fd02cd6a28a34ce672b535170`. Faltantes conservados: ['FUNDICION: coproductos CMP_BLOQUE_ALU, CMP_CULATA_ALU; no hay receta independiente de cada salida', 'fecha_compromiso: no registrada en el libro'].

**Evidencia:** K3_ROBUSTEZ.md. SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.

<!-- pagebreak -->

## Planeamiento · C45-2

**Abrir:** Barra global: ensambladora, REAL, marzo 2025. Costos → Inicio → Calcular; luego pestaña Planeamiento, rol Gerente.

**Teclear / ejecutar:** 1. Pulsar Diagnóstico C39 / recursos. No adjuntar un C39 externo: A publica el REAL y el servidor lo lee. 2. Adjuntar `docs/entrega/evidencias/PLAN_ENSAMBLADORA_C39_ENSAYO.xlsx` y marcar Solo ensayo (SUPUESTO); pulsar Cargar C39 y PLAN. 3. Cambiar a Operario, consultar el primer recurso, turno 1: no hay instrucción aprobada. 4. Volver a Gerente, Resolver inicial, consultar propuesta, verificar id/revisión e indicadores y pulsar Aprobar. 5. Cambiar a Operario, Diagnóstico C39 / recursos, primer recurso, turno 1, Consultar instrucción. 6. Volver a Gerente y pulsar Exportar Excel aprobado; abrir el XLSX descargado.

**Debe salir / dónde mirar:** Diagnóstico sin error; C39 publicado con 11 filas de capacidad y dos faltantes declarados (receta independiente de coproductos y fecha de compromiso). Antes de resolver: propuesta vacía. Antes de aprobar: «Sin instrucción aprobada». Estado de referencia S8: Optimal; utilidad S/ 6,517.75, caja final S/ 33,100.00 (evidencia histórica scipy, no prueba CBC del anfitrión). La certifica Claude con CBC: estado Optimal, utilidad/caja, propuesta id y revisión, aprobación y versión vigente. Después de aprobar, la prueba debe mostrar «Datos de prueba: no ejecutar instrucciones», cero instrucciones ejecutables; la certifica Claude con CBC. Exportación: Excel válido del plan aprobado (no borrador); la certifica Claude con CBC.

**Evidencia:** docs/planeamiento/evidencias/sesion8/ENSAMBLADORA_RESULTADO.json; tests/test_c45_plan_api.py; tools/entrega/probar_c45_plan_http.py. No ejecutar como instrucción productiva. Con CBC: correr el script HTTP y guardar su acta; la prueba Chromium HTTP corresponde a integración.

Resultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.
