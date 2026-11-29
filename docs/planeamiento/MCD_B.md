# MCD de B · resumen de implementación provisional

**Fuente:** B_ENTIDADES_PRES.md y B_MODELO_CONSOLIDADO_V3.md. No reemplaza el MCD ni diccionario semántico completos de PRES (ausentes).

Misión: programar recursos comprometidos para cumplir objetivos. La síntesis presupuestal es vista del plan. Dos bases de control separadas: DEVENGADO y CAJA. A publica costos; B registra compras para caja y consume valores externos para estados. Un compromiso por actividad, recurso y período es [PENDIENTE DUEÑO].

## Funciones y eventos
- PT01–04/22: definir conceptos, políticas y parámetros con vigencia (parametros.py).
- PT05–06: leer A, prever volúmenes (contrato_a.py, plan_xlsx.py; incompletos).
- PT07–09: versión, simulación y optimización (versiones.py, simulacion.py, optimizador.py; no integrados).
- PT10–13: asignación, autorización, transferencia, referencia. Control del disponible en sintesis.py; transferencia y persistencia pendientes.
- PT14–17: comprometer, ejecutar, cobro/pago, financiamiento real. eventos.py provisional; no todos los eventos de PRES implementados.
- PT18–21: disponible del día, reproyección, desviación, síntesis. Versiones y consulta provisional.
- PT23–27: proyectos, evaluación y estados (finanzas.py, estados.py; falta cartera completa).

## Relaciones conceptuales (por validar contra MCD original)
CONCEPTO-PRESUPUESTAL + centro + período → CUENTA-PARTIDA → COMPROMISO. VERSIÓN-PRESUPUESTO → PROYECCIÓN-PARTIDA y compromisos versionados; la nueva versión referencia la anterior. COMPROMISO → DOCUMENTO-ABIERTO y CAJA-PROGRAMADA. CUENTA-TESORERÍA y CUENTA-LÍNEA soportan apertura y flujos. CORRIDA produce evidencia de programación, simulación y estados; K4 confirma reproyección antes de comunicarla. No se crea entidad LÍNEA persistente: es vista de consulta de PRES.
