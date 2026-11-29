# Diccionario de B · borrador trazable

Ver DBD_B.xlsx (catálogo PRES transcrito). Los atributos son conceptos de la fuente, no DDL definitivo. Campos de vistas de N0: ticket, version_plan, concepto, centro, periodo, recurso, base_control, monetario, monto, fecha_devengo, fecha_caja, clase, estado. Una sola fecha por fila y una base por concepto/versión; monto no negativo; estado programado/comprometido/ejecutado. Sentido solo financiamiento y aporte.

Los campos de `optimizador.py` y `plan_xlsx.py` son DTO de cálculo, no entidades del parque. El historial de parámetros se representa con desde, hasta inclusive, valor y opcional condición MEDIDO, n, aprobador. El receptor en memoria conserva evidencia del hecho por id externo. No se fija aquí clave física ni cardinalidad no confirmada por el MCD fuente.
