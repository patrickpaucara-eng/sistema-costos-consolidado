# Prueba del mantenedor — mantenimiento ligero (Tino Reyna)

**Meta:** demostrar en diez minutos o menos modificaciones dentro del vocabulario ya admitido, solo mediante datos. No se ensaya una operación matemática nueva. Equipo local con dependencias instaladas; no requiere servidor ni solver. Tiempo de preparación del entorno no incluido. Ejecutar desde la raíz del árbol integrado:

```bash
PYTHONPATH=src python tools/entrega/prueba_mantenedor.py
```

En Windows PowerShell: `$env:PYTHONPATH='src'`; luego `python tools/entrega/prueba_mantenedor.py`. El guion crea un directorio temporal, copia los libros, utiliza las funciones vigentes y falla si cualquier aserción no se cumple. No sobrescribe los libros originales ni requiere editar código. El script automatiza las operaciones que haría el mantenedor; no pretende probar una interfaz gráfica de mantenimiento.

| Minutos de presentación | Acción sobre datos | Verificación |
|---|---|---|
| 0–1 | Explicar carpeta temporal, origen de libros y captura SHA-256 de código. | Misma versión del motor para toda la demo. |
| 1–3 | (a) Cambiar libro entre Frenosa julio 2010 (manufactura), SERVITEC julio 2025 (servicios de motores) y `ensambladora_wip.xlsx` marzo 2025 (ensamblaje multinivel y fundición con WIP); el guion valida DBD y calcula los tres REAL con la misma función. | Frenosa integral S/ 732,369.65; SERVITEC S/ 28,140.00 (MPR 5,165.00, REB 22,975.00). Ensambladora total de objetos S/ 521,542.54, 10 entradas de componentes, 18 consumos, nivel máximo publicado 2; transferido S/ 321,462.71. Reparto conciliado en los tres. |
| 3–5 | (b) Registrar calibración SUPUESTO de consumo REB/MAT_COBRE; aprobar el 15-jul-2025 con actor DEMO. Se modifica únicamente la capa JSON de aprendizaje, no el libro ni el motor. | Vigente desde 2025-08; estándar 10.05. Proyección julio antes/después S/ 29,427.71; agosto S/ 26,549.20 → S/ 24,545.27. Objetos REAL de julio idénticos. |
| 5–7 | (c) Agregar fila REB/DIAGNOSTICO en `FAMILIA_ATRIBUTO` y su regla en `FAMILIA_REGLA`: PRU, término DIAGNOSTICO, coeficiente 3 h, INGENIERIA, SUPUESTO. Cotizar el mismo motor con dos diagnósticos. | PRU 11 → 17 h; costo de cotización S/ 2,586.40 → S/ 2,700.40. El ensayo aísla ingeniería sin historia; no es cotización comercial. |
| 7–9 | Revisar el JSON y comprobar huellas antes/después. | Cero cambios de código durante la demo. |

**Datos (a), fundición:** S/ 20,834.71 a distribuir; S/ 13,532.80 terminadas, S/ 3,467.61 WIP, S/ 3,834.29 pérdida anormal y S/ 0.01 de ajuste visual (K5). Reparto global: S/ 843,005.24 de entrada y salida, diferencia cero. El total de objetos no equivale al total bruto del reparto: hay transferencias internas de componentes.

**Datos de entrada (b):** las observaciones `[10, 10.2, 9.9, 10.1, 15, 10]` y base de referencia `20` son SUPUESTO para forzar una aprobación; no se presentan como estudio de tiempos ni consumo real. Se comparan proyecciones granulares de un mes con el mismo corte, antes y después de aprobar. No se afirma que toda política arbitraria o todo horizonte multiperíodo tenga idéntica semántica temporal.

**Datos (c):** nueva fila `REB, DIAGNOSTICO, Diagnósticos extra, u, 0, 10, vacío, SUPUESTO`; nueva regla `REB, PRU, DIAGNOSTICO, 3, INGENIERIA, SUPUESTO`. El motor obtiene las cantidades del lector ATR y las valoriza con medidas y tasas del contrato REAL, sin agregar hojas ni entidades.

**Acta reproducida:** `evidencias/K6_MANTENEDOR.json` registra 18.99 s de ejecución automática, 337 archivos de código cotejados por SHA-256. El guion verifica un máximo de 600 s. La presentación estimada es de nueve minutos, no una medición de un usuario humano. Solo Frenosa trae datos de empresa; SERVITEC, ensambladora, calibración y atributo son ensayos SUPUESTO. Son tres contextos operativos (dos de manufactura con estructuras de costo distintas y uno de servicios); no se afirma que sean tres sectores económicos independientes. La demo prueba giros ya representables por el DBD, no extensibilidad universal. Las huellas cubren archivos fuente Python, JS, HTML, CSS y SQL en src, tools y tests.

**Conteo final de líneas de código editadas durante la demostración: 0.**
