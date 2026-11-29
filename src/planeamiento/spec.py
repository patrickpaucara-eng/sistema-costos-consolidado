# Especificación de B (MN 02) · V3 alineada al MCD de PRES (01-nov) · 29-nov-2026.
# Regla: todo es dato con vigencia en una entidad que YA existe en PRES_MCD_PARQUE.md; no se crea una entidad por conveniencia.
# Todo valor marcado (S) es solo un VALOR DE ARRANQUE guardado como dato: se cambia sin programar.
EXT = {  # lo que B lee de afuera (referencia externa de solo lectura, PT05)
 'A.ficha':'Tasa por actividad, base (capacidad práctica o uso) y ocio: ficha de fundamento (R1)',
 'A.capacidad_practica':'Capacidad práctica por actividad y recurso (C39)',
 'A.recetas':'Horas por actividad y material por unidad, también por atributos (ATR)',
 'A.ordenes_abiertas':'Órdenes abiertas, avance y estado (C39)',
 'A.costo_proyectado':'Costo proyectado del consumo (kardex a promedio ponderado de A): B no recalcula costos',
 'A.precision':'Precisión medida de la proyección de A (C41)',
 'N.hechos':'Hechos reales: compromiso, ejecución, cobro, pago, desembolso (PT14–PT17)',
 'U.gerente':'Decisión del gerente: aprobar la versión, autorizar, cambiar un parámetro',
}
EVENTOS=[ # nombre, dato que trae, a qué entidad afecta, qué recalcula
 ('Pedido aceptado (nace en el Cotizador de A)','OT, cliente, fecha de entrega, precio, multa','COMPROMISO','agrega el compromiso; reprograma recursos y caja'),
 ('Llega material','proveedor, material, cantidad, fecha real','COMPROMISO','ejecuta la compra (PT15); crea el documento por pagar'),
 ('Se para / reinicia una planta','recurso, desde, hasta','COMPROMISO','capacidad 0 esos días; reprograma las OT afectadas'),
 ('Se cobra o se paga','monto, fecha, documento','DOCUMENTO-ABIERTO','salda el documento; mueve la cuenta de tesorería'),
 ('No conformidad','OT, cantidad mala','COMPROMISO','reproceso: más horas y material en esa OT'),
 ('Cambia un parámetro','entidad, valor, fecha de vigencia','—','cierra el valor viejo y abre el nuevo con vigencia'),
]
# PRES: dos relojes por Base-Control del CONCEPTO (DEVENGADO / CAJA); depreciación = concepto con Monetario = N.
LINEA_TICKET=['ticket','version_plan','concepto','centro','periodo','recurso','base_control','monetario','monto','fecha_devengo','fecha_caja','clase','estado']   # vista de CUENTA-PARTIDA + CAJA-PROGRAMADA
CLASES=['INGRESO','COBRANZA','EGRESO-ORDINARIO','EGRESO-DISCRECIONAL','INVERSION','IMPUESTO','FINANCIAMIENTO','INTERES','APORTE','DIVIDENDO']
SINTESIS=[ # nombre, reloj, filtro de clases, agrupación (consulta PT21 sobre RUBRO-ESTADO; se agregan como filas)
 ('Presupuesto operativo','devengo',['INGRESO','EGRESO-ORDINARIO','EGRESO-DISCRECIONAL'],'centro y periodo'),
 ('Presupuesto de efectivo','caja','todas','periodo (día cerca, mes lejos)'),
 ('Presupuesto de inversiones','devengo',['INVERSION'],'proyecto y periodo'),
 ('Presupuesto financiero','caja',['FINANCIAMIENTO','INTERES','APORTE','DIVIDENDO','IMPUESTO'],'línea y periodo'),
 ('Control de ejecución','ambos','todas','partida: asignado, comprometido, ejecutado, disponible'),
 ('Estados proyectados','devengo + caja','todas','rubro (ESTADO-PROYECTADO, con cuadre)'),
]
TICKETS=[ # ticket de Reyna = conjunto de recursos comprometidos para una fecha
 ('COMPROMISO (OT o compra)','documento origen, partida, actor, monto, fecha prevista de ejecución y de pago, multa por atraso','propuesto → comprometido → en ejecución → ejecutado / cancelado'),
 ('CUENTA-PARTIDA','concepto + centro + periodo: asignado, comprometido, ejecutado, disponible','abierta → bloqueada → cerrada'),
 ('PLAN-FINANCIAMIENTO (sobre LÍNEA-FINANCIAMIENTO)','línea, fecha, desembolso, amortización, interés (esquema de la línea)','propuesto → desembolsado → pagado'),
 ('PROYECTO-INVERSIÓN','tipo, inversión, vida útil, residual, capacidad que agrega','propuesto → elegido → aprobado → en ejecución → cerrado'),
]
MODS=[
 dict(id='B0',n='Definir (catálogos y políticas)',para='Conceptos, políticas de cobranza y pago (tramos, % contado, descuento, incobrable), líneas de financiamiento (esquema, tasa, múltiplo), parámetros de caja, factores de riesgo, titular (régimen: IR, arrastre A/B, IGV), horizonte y niveles: todo con vigencia (PT01–PT04, PT22).',
  inp=['U.gerente'],out=['P.horizonte','P.parametros'],pantalla='Definir'),
 dict(id='B1',n='Receptor de hechos',para='Registra en línea compromiso, ejecución, cobro/pago y financiamiento real; cada hecho dice a qué entidades afecta (PT14–PT17).',
  inp=['N.hechos','P.parametros'],out=['H.hechos_validos'],pantalla='Registrar'),
 dict(id='B2',n='Lectura de costos (puerto)',para='Lee de A la ficha, las recetas, la capacidad, las órdenes abiertas y el costo proyectado del consumo. No copia ni recalcula (PT05).',
  inp=['A.ficha','A.capacidad_practica','A.ordenes_abiertas','A.recetas','A.costo_proyectado','A.precision'],out=['C.costos','C.capacidad','C.carga','C.recetas'],pantalla='(interno)'),
 dict(id='B3',n='Estado del plan (cuentas)',para='Saldos de CUENTA-PARTIDA, COMPROMISO, DOCUMENTO-ABIERTO, CUENTA-TESORERÍA y CUENTA-LÍNEA: lo asignado, comprometido, ejecutado y disponible.',
  inp=['H.hechos_validos','C.carga','X.plan'],out=['T.tickets','T.estado'],pantalla='Plan'),
 dict(id='B4',n='Calculadora del plan (OPTIMIZA)',para='Decide cuándo y en qué recurso hacer cada OT, qué comprar y cuánto prestar. Prioridades: 1° compromisos y caja mínima, 2° menor atraso y multa, 3° mayor utilidad. Evidencia en CORRIDA.',
  inp=['T.estado','C.costos','C.capacidad','C.recetas','P.horizonte','P.parametros','F.caja_real','V.inversiones'],out=['X.plan','X.caja_plan','X.tardanzas'],pantalla='Plan'),
 dict(id='B5',n='Caja y financiamiento',para='CAJA-PROGRAMADA por día cerca y por mes lejos, SIMULACIÓN-CAJA (riesgo de perforar el colchón) y PLAN-FINANCIAMIENTO con el esquema de cada línea.',
  inp=['X.plan','H.hechos_validos','P.parametros'],out=['F.caja_real','F.flujo','F.deuda'],pantalla='Caja'),
 dict(id='B6',n='Inversiones',para='PROYECTO-INVERSIÓN como opción de la calculadora; EVALUACIÓN-PROYECTO con VAN, TIR y recuperación; TASA-DESCUENTO calculada (ke, kd, CPPC).',
  inp=['P.parametros','C.costos'],out=['V.inversiones'],pantalla='Inversión'),
 dict(id='B7',n='Desviación y reproyección',para='Compara lo programado con lo ejecutado (por volumen, precio o eficiencia, y oportunidad). Si un hecho toca una restricción, propone una VERSIÓN nueva desde hoy; solo fija la operación en curso y penaliza cambios comunicados (PT19, PT20).',
  inp=['T.estado','H.hechos_validos','P.parametros'],out=['D.desviacion','D.disparo'],pantalla='Plan'),
 dict(id='B8',n='Estados y síntesis',para='ESTADO-PROYECTADO (resultados con impuesto anual y arrastre de pérdidas, flujo y balance con cuadre, desde la apertura) y cualquier presupuesto como consulta (PT21, PT27).',
  inp=['X.plan','F.flujo','F.deuda','C.costos','V.inversiones','P.parametros'],out=['E.estados','E.evaluacion'],pantalla='Reportes'),
 dict(id='B9',n='Aprobar y aprender',para='El gerente aprueba la VERSIÓN (vigente o de referencia, PT13). El sistema solo propone (K4) y mide cuánto acierta.',
  inp=['X.plan','T.tickets','D.desviacion','E.estados','U.gerente','A.precision'],out=['R.programa','R.aprendizaje'],pantalla='Decidir'),
]
RESTR=[
 ('R1','Capacidad por actividad: cada OT ocupa horas en TODAS las actividades de su receta; horas en cada recurso y periodo ≤ capacidad (+ la que agrega una inversión).',['C.capacidad','C.recetas'],'P.parametros'),
 ('R2','Material como balance: inicial + llegadas + compras − consumo ≥ 0 (las compras son decisión).',['T.estado','C.recetas'],'P.parametros'),
 ('R3','Compromisos: toda OT comprometida se programa; una propuesta puede rechazarse.',['T.estado'],None),
 ('R4','Entrega: atraso = máx(0, fin − fecha comprometida); multa por atraso del COMPROMISO.',['T.estado'],'P.parametros'),
 ('R5','Secuencia: desfase entre productos incompatibles (por par).',['C.recetas'],'P.parametros'),
 ('R6','Ventanas: el proveedor entrega solo ciertos días; la planta o la luz no están ciertas horas.',['T.estado'],'P.parametros'),
 ('R7','Caja como balance: saldo anterior + cobros + desembolsos + aportes − pagos − cuotas − impuestos − IGV − dividendos ≥ colchón.',['F.caja_real'],'P.parametros'),
 ('R8','Financiamiento según la LÍNEA: límite, múltiplo, esquema de amortización (francés, bullet, revolvente).',['F.caja_real'],'P.parametros'),
 ('R9','Capacidad futura: un activo aprobado suma capacidad desde su instalación.',['V.inversiones'],None),
 ('R10','Impuesto anual por ejercicio, con arrastre de pérdidas según el régimen del titular (sistema A o B).',['C.costos'],'P.parametros'),
 ('R11','IGV: débito − crédito − saldo a favor; se paga al período siguiente (tasa 0 si no aplica).',['C.costos'],'P.parametros'),
]
PARAMS=[ # nombre, unidad, valor de ARRANQUE (dato), entidad PRES donde vive, regla de cierre
 ('Horizonte y niveles','periodos',"turno ≤ 48 h · día ≤ 2 sem · semana ≤ 3 m · mes después (S) [PENDIENTE DUEÑO]",'NIVEL-PROGRAMACIÓN + PARÁMETRO-CAJA','Decisión del gerente'),
 ('Estabilidad de la programación','penalización',"solo operación en curso fija; penalización sin valor declarado (S)",'MÉTODO-ATRIBUTO','Calibración con evidencia y aprobación'),
 ('Multa por atraso','S/ por día y OT',"la del contrato; si no hay, 0 (S)",'COMPROMISO','Dato de cada pedido'),
 ('Colchón de caja','S/ o días de egreso',"1 mes de fijos (S)",'PARÁMETRO-CAJA','Cambio de política de liquidez'),
 ('Línea de financiamiento','tasa, esquema, múltiplo, límite',"según el banco (S)",'LÍNEA-FINANCIAMIENTO','Al vencer o cambiar la línea'),
 ('Tasas de descuento','% por periodo',"calculadas (ke, kd, CPPC) (S)",'TASA-DESCUENTO','Se recalcula con la estructura real'),
 ('Umbral de desviación','% sobre lo programado',"10 % (S)",'PARÁMETRO-CAJA','Se ajusta para no reprogramar de más'),
 ('Cobranza y pago','tramos y %',"contado / 30 / 60 / 90 (S)",'POLÍTICA-COBRANZA / POLÍTICA-PAGO','Se reemplaza con lo medido'),
 ('Régimen tributario','IR, arrastre, IGV',"29.5 % · sistema A · 18 % (legal)",'TITULAR (Régimen)','Cierra con la norma'),
 ('Factores de riesgo','distribución',"mín / moda / máx (S)",'FACTOR-RIESGO','Se calibra con la historia'),
]
SALIDAS=['R.programa','R.aprendizaje','E.estados','E.evaluacion','F.deuda','D.disparo','X.caja_plan','X.tardanzas']
DELAYED={('B3','X.plan'),('B4','F.caja_real')}
