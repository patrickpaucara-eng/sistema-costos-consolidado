# ARCHIVO — PEPS (no operativo)

**Decisión del dueño, 29-nov-2026:** el sistema MN 01 utiliza exclusivamente promedio ponderado. PEPS no se recomienda ni se habilita en la aplicación, en el cierre, en las cotizaciones ni en C39.

- En `resultados.previos` la lectura operativa de PARAMETRO admite únicamente `METODO_PROCESO=PROMEDIO` (o ausencia, que significa promedio). Un libro que declare PEPS u otro valor se rechaza con un mensaje de corrección; no se cambia silenciosamente de método. No hay selector PEPS en las vistas.
- Se conservan para auditoría histórica el cálculo teórico de `procesos.py`, el argumento explícito de investigación `previos(..., metodo_proceso="PEPS")`, las pruebas históricas y el informe K3. Este argumento Python no se ofrece a través de las rutas de operación; no emplearlo en scripts de producción. Se mantienen los ensayos antiguos sin reescribir sus oráculos.
- `tools/entrega/generar_k3_robustez.py` y la comparación PEPS de K3 son documentos históricos. Para cifras vigentes usar `tools/entrega/generar_k4_evidencia.py`, que calcula únicamente PROMEDIO. El kardex continúa valorizado por promedio ponderado.

No se altera el DBD, no se cambia R-50 y no se elimina historia. El archivo metodológico no es una segunda modalidad operativa.
