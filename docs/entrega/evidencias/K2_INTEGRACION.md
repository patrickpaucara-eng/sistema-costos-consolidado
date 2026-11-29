# K2 · Evidencia del motor y límites (29-nov-2026)

Base: `COMPONENTES_PARA_IA/repo` + `K_RESULTADO/archivos`. No se ha verificado una copia remota de `integ/K-zip`. Ejecución con `PYTHONPATH=src`.

## Reproducción

- `PYTHONPATH=src python casos/ensambladora/generar.py` (base histórica); añadir `--wip` genera la variante con inventario en proceso. Misma semilla, salidas y valores originales; clasificación explícita de recursos del caso sintético.
- `PYTHONPATH=src python -m pytest -q tests/test_k2_wip.py tests/test_c39_publica.py`.
- C39 se verifica regenerando exactamente el JSON del período 2025-03 con `resultados.construir`.
- `test_trazas_centavo_doce_meses` verifica todos los consumos de los doce períodos, cada raíz y elemento en Decimal; la traza de consumo es la autoridad para conciliar el componente. La traza general de la OT conserva sus propios totales por elemento.
- P02 PR2 y SEM06 P05: se usa la etapa real `_liquidar_componentes` con entradas de `oria_procesos.csv`, se compara con `procesos.costear_objeto_proceso` al centavo; no se ha recreado el libro transaccional completo de cada ejercicio.

## Salida histórica de la primera entrega (Python, sin editar montos; K5 y huella sustituidos por el cierre de abajo)

```text
C39 8bd90026e91f0feb1b70667fee753e0a376fd549333b0b403c6181f225f2fcd6 []
K5 {'componente': 'CMP_MOTOR_D1', 'unidades': 8, 'variable': 8067.846864, 'fijo_especifico': 0.0, 'completo': 8695.019112, 'costo_producir': 64542.77, 'costo_comprar': 72000.0, 'ahorro_tercerizar': -7457.23, 'ahorro_unitario': -932.15, 'decision': 'producir', 'umbral': 0.0, 'horas_liberadas': {'ARMAR_MOT': 30.3958, 'MECANIZAR': 40.9011, 'PROBAR_MOT': 11.8947}, 'estado': 'PRELIMINAR', 'faltantes': ['clasificación variable de ENE: sin REC_COMPORT ni regresión sustentada']}
K4 127486.68 127448.94 {'ARMAR_CAR': 27.48209299, 'SOLDAR': 25.15162793, 'RECUBRIR': 22.35824316, 'CABLEAR': 12.59627908, 'ARMAR_MOT': 44.0, 'MECANIZAR': 55.0, 'PROBAR_MOT': 16.5, 'FUNDIR': 15.378000000000002, 'ENSAMBLAR': 35.2, 'INSPECCION': 7.77096771} []
WIP 2025-03 {'inicial': 0.0, 'iniciadas': 5.0, 'recibidas': 0.0, 'anadidas': 0.0, 'terminadas': 3.0, 'final': 1.0, 'perdida_normal': 0.15, 'perdida_anormal': 0.85, 'a_distribuir': 5.0, 'distribuidas': 5.0} 3467.6136999777123 3834.293003708879 3467.61 159510.34 True []
WIP 2025-04 {'inicial': 1.0, 'iniciadas': 5.0, 'recibidas': 0.0, 'anadidas': 0.0, 'terminadas': 3.0, 'final': 1.0, 'perdida_normal': 0.15, 'perdida_anormal': 1.85, 'a_distribuir': 6.0, 'distribuidas': 6.0} 3408.549491172175 8154.080710001812 3408.55 169442.52 True []
```

## Límites explícitos

- WIP: el libro base se conserva sin WIP físico para que la regresión previa de 12 meses no cambie de significado. La variante `ensambladora_wip.xlsx` conserva semilla y salidas, modifica unidades iniciadas de tres meses para sembrar WIP en marzo y abril y pérdidas. `IPR_VAL` de las filas sembradas es provisional (0); los importes reales los deriva el motor al cierre. La capacidad de abrir un proceso con WIP previo al primer período del libro, procesar períodos sin T18 y procesos simultáneos de un mismo producto requiere otra prueba de integración. No se publican cantidades/avances inventados desde importes; avances por defecto únicamente conforme K2-1.
- C39: no se simulan tasas PROYECTADA; período base REAL. La receta de FUNDICION es única, no se duplica en cada coproducto. El consumidor B necesita considerar los ratios PRODUCTO_PT para planificar las salidas conjuntas; no se amplió C39. K4 sí usa dichos ratios para calcular demanda de coladas, sin redondear a un lote entero ni descontar stock (SUPUESTO: fabricar toda la cantidad solicitada). No hay OTs abiertas en marzo; no se verificó una OT abierta real con ingreso comprometido, carga y vencimiento. C44 devuelve NO_DISPONIBLE ante ausencia de datos, no inventa margen. Para varios cuellos usa desplazamiento fraccionario ordenado por actividad y menor MC/h, evitando duplicación; no es optimizador global de varios cuellos simultáneos.
- [SUPERADO EN CIERRE] ENE es mixto en el generador; no se declara una proporción fija de CV y la regresión disponible en marzo es insuficiente. Se informa en faltantes y las cifras relevantes son provisionales (CV conocido/estimado, el residual se trata como fijo en la clasificación existente); no se recomienda precio mínimo incremental mientras falte clasificación. Fijo específico refleja la porción fija del costo normal imputado a actividades exclusivas; no pretende probar que se evite todo el ocio, alquiler o contrato. Umbral K5 = parámetro UMBRAL_HACER_COMPRAR, defecto 0 si no existe.
- K4: costo ABC normal de producción, no costo integral (administración, ocio, pérdidas e ineficiencia excluidos). 11 mototaxis: S/ 127486.68 frente a S/ 127448.94, diferencia S/ 37.74; cotización usa CU corriente y estándar/medida histórica, OT usa consumo promedio móvil y medidas reales. No se descompuso toda la diferencia por línea. ATR queda preliminar por naturaleza; ver prueba integrada del cierre.
- K7: familia inferida por prefijo de OBJ_PRO (SUPUESTO, no campo nuevo), comparación de horas unitarias, no prueba de igualdad de precio. Se muestran p y TOST-Holm; no se cambia el inductor. Árbol de órdenes usa el período publicado; no muestra productoras de otros períodos como nodos independientes (traza conserva el período). API HTTP probada; ver prueba Chromium DOM en el cierre.
- No se ejecuta tools/verificar.py. No se editan pruebas heredadas ni se modifica R-50.

## Cierre de los pendientes K2

- Energía: el generador original definía un cargo fijo de S/ 5,500 y S/ 4 por hora real. Se conserva esa función, semilla y reparto DIST_ENE: una factura T17 con dos líneas, ENE (F) y ENE_VAR (V). No hay campo ni entidad nuevos; son registros RECURSO. Los 14 costos ABC completos de marzo son idénticos al paquete anterior. La clasificación no se extrapola a otros libros.
- La prueba de K5 creada durante K2 cambia su expectativa numérica por la corrección de datos (no se modifica ninguna prueba preexistente del paquete COMPONENTES/K). La separación de energía se verifica además contra las horas del libro en los 12 meses.
- La prueba integrada ATR utiliza una copia temporal del libro, reglas y atributos SUPUESTO; el caso usa ingeniería 2x e historia 3x con tres OT, k=5, dos unidades. El peso 3/8 y las 47.5 horas se verifican por API HTTP real.
- Chromium: la política administrada URLBlocklist bloqueó la navegación al servidor local. Sin alterar la política, se probó el HTML y las funciones originales de K7 en un DOM aislado con el contrato real, incluyendo clics y trazas. La API real se prueba aparte en pytest. No se afirma recorrido HTTP en Chromium.
- `tools/verificar.py` se reserva expresamente a Claude por ORDEN_K2_SERIE; no se ejecuta ni se declara compuerta verde.
