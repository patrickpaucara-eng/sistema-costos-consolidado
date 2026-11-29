# Entidades de B (planeamiento): MCD de PRES, resumen fiel (01-nov-2026)

**Fuente completa:** proyecto claude.ai «Desarrollo de modelo de costos intento 2» → `claude/PRES_MCD_PARQUE.md` y `claude/PRES_DICCIONARIO_SEMANTICO_ONTOLOGICO.md`.

**Regla (dueño, 29-nov):** todo vive en estas entidades. No se crea una entidad por conveniencia. Los valores son datos con vigencia.

## Ideas base (Tino aplicado)
- **Ticket de Reyna:** un conjunto de recursos ya comprometidos para una fecha.
  - **CUENTA-PARTIDA** = concepto + centro + período. Guarda asignado, comprometido, ejecutado y disponible (disponible = asignado − comprometido − ejecutado).
  - **Regla del disponible:** se compromete solo si el disponible ≥ el monto.
- **Dos relojes:** cada CONCEPTO tiene su **Base-Control** (DEVENGADO o CAJA).
  - Un evento solo mueve partidas de su misma base.
  - Las síntesis nunca suman bases distintas.
  - **Monetario = N** marca la depreciación (no mueve caja).
- **Del sistema de costos se lee la compra (T14), no el consumo (T15).** El costo del consumo, para los estados, se lee del costo proyectado de A.
- **Tiempo real:** los compromisos, ejecuciones, cobros y pagos se registran en línea; simular, optimizar y reproyectar se calcula en lote, disparado por un evento.
- **Programación anidada:** primero el período y luego la fecha precisa.

## Catálogo (estático, con vigencia)
| Entidad | Atributos clave |
|---|---|
| CONCEPTO-PRESUPUESTAL | clase, Base-Control, Monetario, comportamiento (fijo, variable, semivariable), inductor, función, fuente del ejecutado, recurso enlazado |
| POLÍTICA-COBRANZA | tramos (0/30/60/90 días) y % por tramo, % incobrable (+ % y descuento por pago al contado: atributo leve) |
| POLÍTICA-PAGO | tramos y % |
| POLÍTICA-GASTO | modo de autorización (por política o por autorización previa), banda, umbral, aprobador |
| LÍNEA-FINANCIAMIENTO | tipo, financiador, moneda, límite, TEA, comisión, plazos, **esquema de amortización** (francés, bullet, a medida), prioridad (+ múltiplo de desembolso, tipo de tasa: leves) |
| PARÁMETRO-CAJA | colchón, α, objetivo de financiamiento, número de corridas, semilla, ventana |
| FACTOR-RIESGO | variable afectada, distribución, mín / moda / máx, fuente |
| TITULAR | persona, tipo, moneda, **régimen** (impuesto a la renta, arrastre de pérdidas A o B, IGV: atributos), empresa de referencia en costos |
| TIPO-PROYECTO, TASA-DESCUENTO (ke, kd, CPPC calculados), TIPO-CUENTA-TESORERÍA | — |

**Tabuladas:**
- CLASE-CONCEPTO: INGRESO, COBRANZA, EGRESO-ORDINARIO, EGRESO-DISCRECIONAL, INVERSIÓN, IMPUESTO, FINANCIAMIENTO, INTERÉS, APORTE, DIVIDENDO.
- BASE-CONTROL.
- TIPO-VERSIÓN: ORIGINAL, REPROYECCIÓN, REFERENCIA.
- TIPO-DESVIACIÓN: VOLUMEN, PRECIO-EFICIENCIA, OPORTUNIDAD.
- NIVEL-PROGRAMACIÓN: AÑO, MES, (SEMANA), DÍA, (TURNO). Los valores entre paréntesis son nuevos.
- RUBRO-ESTADO, TIPO-FLUJO.

## Parque (dinámico, nace de un evento)
| Entidad | Para qué |
|---|---|
| VERSIÓN-PRESUPUESTO | Foto de la proyección: tipo, fecha de corte, versión anterior (linaje), semilla, estado (borrador, vigente, referencia, sustituida) |
| PREVISIÓN | Volumen (mín, moda, máx) y precio por producto y período |
| CUENTA-PARTIDA | El ticket presupuestal |
| PROYECCIÓN-PARTIDA | Esperado, P10, P50, P90 por versión |
| COMPROMISO | Orden o contrato contra la partida: monto, fechas previstas de ejecución y de pago, estado. **Aquí vive el pedido aceptado en A (y su multa).** La programación por recurso y período queda **por decidir** (ver «Decisión pendiente») |
| DOCUMENTO-ABIERTO | Cuentas por cobrar y por pagar: monto, saldo, vencimiento. **También sirven de apertura** |
| CAJA-PROGRAMADA | Cobro o pago esperado por fecha |
| SIMULACIÓN-CAJA | P5/P50/P95 y probabilidad de perforar el colchón |
| PLAN-FINANCIAMIENTO | Desembolso, amortización e interés por línea y fecha |
| CUENTA-TESORERÍA, CUENTA-LÍNEA | Saldos de caja y de deuda (**apertura**) |
| DISPONIBLE-DÍA | mín(disponible de la partida, caja libre sobre el colchón) |
| DESVIACIÓN | Diferencia contra la versión de referencia, por tipo |
| PROYECTO-INVERSIÓN, FLUJO-PROYECTO, EVALUACIÓN-PROYECTO | Inversiones; VAN, TIR y período de recuperación |
| RESULTADO-SUPUESTO, ESTADO-PROYECTADO, CORRIDA | Evidencia, estados con cuadre, corridas del solver o de la simulación |

## Eventos (PT01–PT27, resumen)
- **Definir** (PT01–PT04, PT22).
- **Cargar desde A** (PT05).
- **Prever** (PT06).
- **Generar versión** (PT07).
- **Simular** (PT08).
- **Optimizar** (PT09).
- **Asignar, autorizar, transferir** (PT10–PT12).
- **Fijar la referencia** (PT13).
- **Comprometer, ejecutar, cobrar o pagar, financiamiento real** (PT14–PT17).
- **Disponible del día** (PT18).
- **Reproyectar** (PT19).
- **Desviaciones** (PT20).
- **Síntesis** (PT21).
- **Proyectos y cartera** (PT23–PT26).
- **Estados** (PT27).

## Decisión pendiente del dueño
Programación de cada OT por recurso y período (misión del 27-nov):
- **(a)**, recomendada: atributos de recurso y período en COMPROMISO, con un compromiso por actividad. Es leve.
- **(b):** una entidad de parque nueva, justificada por el cambio de misión. Es pesada.

**Hasta que decida:** se usa (a), marcada `[PENDIENTE DUEÑO]`.
