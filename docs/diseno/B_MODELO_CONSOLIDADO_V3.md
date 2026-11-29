# B (MN 02) · Modelo consolidado V3 (29-nov-2026)

Consolida V2, V2.1, V2.2 y la entrega de DeepSeek «V2.2 completa», **después de verificar cada cifra** con Python contra los textos de Marbell y Superiora. **Es la única especificación vigente de B:** reemplaza a las anteriores cuando se contradigan.

## 0. Qué se corrigió de la entrega de DeepSeek (verificado)

| Punto | Veredicto | Motivo |
|---|---|---|
| M-1 = 81,950, reparto 7,378 inventario de PT / 74,572 costo de ventas | **Aceptado como cálculo**, con un matiz de interpretación | El balance del PDF cuadra. Eso significa que el PDF trata el CIF como 0.20 × HH: lo incurrido es igual a lo aplicado. **La anomalía es conceptual:** el cuadro 6 declara un fijo de 1,084,300, pero el caso lo hace variar con el volumen. B registra el fijo como fijo y concilia por diferencia |
| M-2 incobrable 206,740 | **Aceptado** | Se corrige de los dos lados: activo −206,740; superávit −144,718; impuesto por pagar −62,022 |
| **M-3 «hueco de 81,950 en el balance»** | **Rechazado** | Es un artificio: corrigió solo un lado del asiento. Si la corrección es completa (inventario, costo de ventas, impuesto por pagar y superávit), el balance cuadra. La identidad se prueba **partida por partida**, con los libros completos de B |
| Tasa de Marbell nominal mensual (8 %/12) | **Aceptado** | Verificado: enero 38,000 × 0.08/12 = 253.33 |
| Superiora: cuota, flujos después de impuestos, Kd, CPPC | **Aceptado** | Kd = (1 + 5 % × 0.70)² − 1 = **7.1225 %**; CPPC 7.34 % |
| Superiora: «VANE se descuenta al CPPC y VANF a Ke» con margen ±100 | **Rechazado: no reproduce el caso** | Con los flujos de los cuadros 7 y 8, el VANE al 7.34 % da 1,867,205 (el caso dice 1,739,189) y el VANF al 8 % da 1,815,523 (el caso dice 1,680,474). Las tasas implícitas son ≈ 8.09 % y ≈ 9.10 %. **Las TIR sí cuadran** (25.24 % y 49.44 % frente a 49.42 %). Queda **FALTA: el caso no declara la tasa de descuento del VAN.** La compuerta usa la cuota, los flujos y las TIR; el VAN se prueba con una tasa declarada por nosotros |
| Instancia (a), arrastre de pérdidas | **Error de cálculo** | Compensó 60 cuando la pérdida era 50. Con pérdida 50 y renta 120, los sistemas A y B dan lo mismo (base 70). Se rediseña la instancia |
| Instancia (b), IGV | **Error** | La caja de t1 queda en −118 con caja mínima 0, así que es infactible. La comparación «sin IGV» mezcla montos brutos. Se rediseña |
| Instancia (e), préstamo | **Error** | Amortiza en el mismo período del desembolso y no demuestra que sea el mínimo. Se rediseña |
| Instancia (g), multa | Márgenes arbitrarios | Se rediseña para que la decisión cambie con la multa |
| MILP B1b: x = z para toda actividad | **Error grave** | Obliga a que todas las actividades usen el mismo recurso. BOB y PRU usan recursos distintos |
| MILP B6: amortización L/k | **Error** | Superiora es cuota constante (sistema francés). Con L/k la prueba de Superiora falla |
| MILP B8: impuesto con max y min | **No es lineal, y la base es incorrecta** | Resta 0.5 × pérdida aunque no haya renta. Además el impuesto es **anual** (por ejercicio), no mensual |
| **Objetivo con +aporte y −dividendo** | **Error grave** | Con el aporte en el objetivo, el modelo no tiene límite: aportaría capital sin fin. Aportes y dividendos son caja y patrimonio, **no utilidad** |
| Objetivo mezcla cobros (caja) con costo de ventas (devengo) | **Inconsistente** | Se fija abajo |

## 1a. Regla de entidades (dueño, 29-nov): todo vive en las entidades del MCD de PRES (`claude/PRES_MCD_PARQUE.md`)
Cada valor es un dato con vigencia; los valores de arranque solo sirven para que el sistema empiece a funcionar. No se crea una entidad por conveniencia.

| Lo que el V3 había agregado | Dónde vive en PRES (ya existe) | Tipo de cambio |
|---|---|---|
| «Línea de ticket» con dos fechas | CUENTA-PARTIDA (concepto + centro + período) + CAJA-PROGRAMADA. El reloj sale de la **Base-Control del CONCEPTO** (devengado o caja) | Ninguno |
| Clase DEPRECIACION | CONCEPTO con **Monetario = N** | Ninguno |
| Partición: venta, descuento, incobrable | POLÍTICA-COBRANZA (tramos, % por tramo, % incobrable) | Atributo de descuento por contado (leve) |
| Versión del plan, aprobación, linaje | VERSIÓN-PRESUPUESTO (tipo, estado, versión anterior) + PT13 | Ninguno |
| Apertura | DOCUMENTO-ABIERTO (cuentas por cobrar y por pagar), CUENTA-TESORERÍA (saldo inicial), CUENTA-LÍNEA (deuda), ESTADO-PROYECTADO del período 0 | Ninguno |
| Perfiles de préstamo | LÍNEA-FINANCIAMIENTO (esquema de amortización, TEA, plazo, límite) + PLAN-FINANCIAMIENTO | Atributos Múltiplo-Desembolso y Tipo-Tasa (leve) |
| Impuesto anual, arrastre A/B, IGV | TITULAR (Régimen) + CONCEPTO IMPUESTO en base caja | Atributos del régimen (leve) |
| Prioridades del objetivo, zona congelada, umbral, período | Parámetros del método OPTIMIZA (MÉTODO-ATRIBUTO del kit) + PARÁMETRO-CAJA + NIVEL-PROGRAMACIÓN (agregar el valor SEMANA) | Valores (leve) |
| Kardex propio en B | **Se elimina.** B lee el costo proyectado del consumo desde A (regla de separación: B no recalcula costos) | Simplifica |
| Catálogo de síntesis en PLAN.xlsx | Consultas PT21 sobre RUBRO-ESTADO | Ninguno |
| CPPC, Monte Carlo | TASA-DESCUENTO (calculada) · FACTOR-RIESGO + SIMULACIÓN-CAJA + CORRIDA | Ninguno |
| **Programación de la OT por recurso y período** (misión del 27-nov) | **No tiene entidad en PRES.** La más cercana es COMPROMISO (Fecha-Prevista-Ejecución), pero una OT usa varias actividades | **Decisión del dueño:** (a) atributos Recurso y Período en COMPROMISO, con un compromiso por actividad (leve), o (b) una entidad de parque nueva, justificada por el cambio de misión (pesada) |

## 1. Modelo de datos (sin cambios desde V2)
- La línea, el ticket, la versión del plan, la apertura y «disponible» son los de `B_PLAN_V2_RESPUESTA_CRITICA.md`, Parte 2.
- La partición de evento a líneas es la tabla de DeepSeek (crítica 2, sección 4) **más** las dos líneas de conciliación M-1 y M-2. Ambas son solo de conciliación: **B no las registra como hechos**.

## 1c. Tiempo real (dueño, 29-nov; corrige el V3 por contaminación de Marbell)
La misión (definida con el dueño) exige **replanificar en el momento en que llega un dato** que afecta una restricción (se cae el camión de materia prima, clausuran la planta, falla una máquina). El operario recibe qué hacer sin tener que preguntar.

**Dos horizontes en la misma calculadora:**
- **Cercano (horas o turno, 0–48 h):** programación fina por recurso y secuencia (formulación indexada en el tiempo). Se vuelve a resolver **en segundos** con cada evento.
- **Lejano (días, semanas y meses):** el plan agregado. Se vuelve a resolver cada noche o ante eventos grandes.

**Estabilidad:** se **penaliza cambiar** lo ya comunicado o iniciado. No se congelan semanas enteras: lo único fijo es la operación en curso. La penalización es un parámetro.

**Autonomía (K4):** al inicio, cada ajuste lo confirma el gerente, porque con pocos datos el margen de error es grande. Cuando la precisión medida lo justifica, la instrucción va directo al operario, por tipo de evento y con habilitación escrita del dueño.

## 1b. Corrección por contaminación de los ejercicios (29-nov, pedido del dueño)
Los casos de Marbell y Superiora son pruebas, no el diseño. En operación:
- **Prioridades lexicográficas del objetivo:**
  1. cumplir lo comprometido y la caja mínima (restricciones duras);
  2. minimizar el atraso y la multa;
  3. maximizar la utilidad.

  La utilidad no puede comprarse a costa de un compromiso.
- **Período configurable:** días o semanas cerca, meses lejos.
- **Políticas fijas de Marbell:** solo en el modo réplica (prueba).
- **Ciclo hecho → desviación → versión nueva con zona congelada:** es el núcleo del sistema.

Mapa visual vigente: `docs/diagramas/mapa-detalle-mn02.html` (generado desde `tools/mapa_b/spec.py`).

## 2. MILP V3 (plan agregado por períodos)

**Índices:** t (período), y (ejercicio: un conjunto de períodos), o (OT), a (actividad), r ∈ R(a) (recursos que pueden hacer la actividad a), m (material), s (préstamo tomado en el período s) con su perfil de pago, k (inversión).

**B1 · Asignación de la OT**
- `z[o,t]` ∈ {0,1}: la OT o se produce en t.
- Si la OT está comprometida, Σ_t z[o,t] = 1. Si está propuesta, Σ_t z[o,t] ≤ 1.

**B1b · Varias actividades por OT (A7)**
- `x[o,a,r,t]` ≥ 0, con Σ_{r∈R(a)} x[o,a,r,t] = z[o,t], para cada actividad a de la receta de o.
- Cada actividad ocupa **su propio** recurso. Si una actividad tiene un solo recurso, x = z.

**B2 · Capacidad**
- Σ_{o,a} h[o,a] · q[o] · x[o,a,r,t] ≤ cap[r,t] + Σ_k capk[k,r] · y[k] · act[k,t].
- h viene de la receta de A (C39). act[k,t] = 1 si la inversión k está operativa en t.

**B3 · Unidades de material y kardex**
- inv[m,t] = inv[m,t−1] + lleg[m,t] + compra[m,t] − Σ_o mu[o,m] · q[o] · z[o,t], con inv ≥ 0.
- El valor del consumo usa `cprom[m,t]`, un **parámetro** calculado por punto fijo: se resuelve, se recalcula el promedio y se vuelve a resolver hasta que cambie menos de 0.01. Si el costo de compra es constante (Marbell), el valor es exacto desde la primera vez.

**B4 / B5 · Ventanas y desfase entre productos:** como en `calculadora.py`, con el desfase (`lag`) por par.

**B6 · Deuda con perfil de pago (A2, A8)**
- `l[s,p]` ∈ ℤ≥0 y préstamo L[s,p] = 1,000 · l[s,p] para cada perfil p (revolvente mensual al 8 %/12 de Marbell; cuota constante de Superiora; otros).
- Cada perfil trae los coeficientes por unidad de capital: amort_p(j) e int_p(j) para j = 1..n_p (precalculados: sistema francés o capital constante).
- amort[t] = Σ_{s,p} L[s,p] · amort_p(t−s) e int[t] = Σ_{s,p} L[s,p] · int_p(t−s). Todo es **lineal**.
- El revolvente de Marbell se modela como perfil de un período renovable.

**B7 · Caja**
- caja[t] = caja[t−1] + cobros[t] + Σ L[t,·] + aporte[t] − pagos[t] − amort[t] − int[t] − imp_caja[t] − igv_pago[t] − div[t] − capex[t].
- caja[t] ≥ caja_min[t].
- Los cobros vienen de las ventas con la regla contado/crédito/descuento/incobrable y su plazo (A3, A9). Los pagos a proveedores van con su plazo.
- **El aporte es un parámetro de política** (o una variable con costo explícito, Ke, si se autoriza). Nunca es una variable libre.

**B8 · Impuesto anual con arrastre de pérdidas (A1, A6)**
- Por ejercicio y: U[y] = Σ_{t∈y} (ventas − costo de ventas − gastos − int − depreciación − incobrable − descuento).
- Partes positiva y negativa: U[y] = U⁺[y] − U⁻[y], con U⁺ ≤ M·b[y] y U⁻ ≤ M·(1−b[y]), b binaria.
- Compensación: comp[y] ≤ P[y−1]. **Sistema A:** comp[y] ≤ U⁺[y]. **Sistema B:** comp[y] ≤ 0.5 · U⁺[y].
- P[y] = P[y−1] − comp[y] + U⁻[y] (sistema A: con vencimiento de 4 años por cohorte).
- imp[y] = tasa · (U⁺[y] − comp[y]). Devengo en el ejercicio; caja según el calendario (Marbell: el saldo anterior se paga en junio).

**B9 · IGV (apagado si la tasa es 0)**
- deb[t] = τ · ventas_base[t] y cred[t] = τ · compras_base[t].
- fav[t] − pago[t] = cred[t] + fav[t−1] − deb[t], con fav ≥ 0 y pago ≥ 0. El pago va a caja en t+1.
- Con descuento > 0 nunca conviene que fav y pago sean positivos a la vez. Con descuento 0 se agrega una binaria.

**B10 · Dividendos y aportes:** parámetros de política (Marbell: 20 % × 1,065,000 = 213,000 en mayo). Afectan caja y patrimonio, **nunca el objetivo**.

**B11 · Depreciación:** dep[k,t] = costo_k / vida_k · y[k] · act[k,t]. Es un gasto devengado sin caja que entra en U[y].

**Objetivo (único, consistente):**

max  Σ_y UN[y] + Σ_k VT_k · y[k]

- UN[y] = U[y] − imp[y]: utilidad neta **devengada y nominal**.
- VT_k = VAN, a la tasa declarada, de los flujos de la inversión k posteriores al horizonte, más su valor residual.
- La caja es una **restricción**, no está en el objetivo. Con esto, la comparación de N8 se hace con la misma métrica que N5.

**N8 (aprobado o fallido):** se fijan las variables de la política y debe salir un punto factible. Luego Z* ≥ Z_política − 1e-6; si no, es un error del modelo.

## 3. Oráculos consolidados

**Marbell (N3–N5):**
- Cuadros 8–15 mes por mes, tal como los transcribió DeepSeek. La tabla de DeepSeek se acepta **solo después de que la otra IA la compare celda por celda con el texto**.
- Identidad de N5, **partida por partida:**
  - libros de B (correctos) = PDF + M-1 + M-2;
  - utilidad neta: 1,258,843 + 52,200 − 144,718 = **1,166,325**.
- Si queda una diferencia, es un hallazgo, no se fuerza.

**Superiora (N6, N6b):**
- Cuota **194,257** y los 10 flujos después de impuestos (±1).
- Kd **7.1225 %**, Ke **8.00 %**, CPPC **7.34 %** (±0.01 pp).
- TIRE **25.24 %** y TIRF **49.4 %** (±0.05 pp, porque los flujos están redondeados a miles).
- VAN: FALTA la tasa del caso (implícitas ≈ 8.09 % y 9.10 %). Se prueba el VAN con una tasa declarada y se reporta la diferencia.

**Instancias pequeñas (rediseñadas y resueltas a mano por Claude):**

| # | Datos | Óptimo / esperado | Qué distingue |
|---|---|---|---|
| (a) Arrastre de pérdidas | Ejercicio 1: ingreso 100, costo 200 (pérdida 100). Ejercicio 2: ingreso 200, costo 80 (renta 120). IR 30 % | **Sistema A:** compensa 100, base 20, IR 6, utilidad neta total **14**. **Sistema B:** compensa min(100, 60) = 60, base 60, IR 18, utilidad **2**, pérdida que queda 40. Sin arrastre: IR 36, utilidad −16 | Los tres sistemas dan cifras distintas |
| (b) IGV | Caja inicial 300, mínima 0, un solo ejercicio, IGV 18 % pagado en el mismo período. t1: venta 100 + 18, compra 200 + 36. t2: venta 200 + 36 | IGV t1: a favor 18, pago 0. t2: pago 36 − 18 = **18**. Utilidad 100, IR 30, utilidad neta **70**. Caja: t1 = 300 + 118 − 236 = **182**; t2 = 182 + 236 − 18 − 30 = **370** = 300 + 70 | El IGV es neutro en la utilidad y en la caja final; afecta la caja intermedia |
| (c) Descuento e incobrable | DeepSeek (correcta) | Caja 19.20 + 78.40 = **97.60**; utilidad 97.60 | — |
| (d) Varias actividades | 2 unidades demandadas. BOB: 1 h por unidad, capacidad 2 h por período, 10 por h. PRU: 1 h por unidad, capacidad **1 h** por período, 20 por h. Precio 200 en t1 y 190 en t2 | 1 unidad en t1 (margen 170) y 1 en t2 (160): **330** | Un modelo que elige un solo recurso (solo BOB) haría 2 en t1 y daría 340: **incorrecto** |
| (e) Préstamo de varios períodos | Caja inicial 0, mínima 1,000. Gasto de 2,500 en t1, cobros de 3,000 en t2 y 8,000 en t3. Préstamo en t1 en múltiplos de 1,000, 1 % mensual sobre saldo, capital en 2 cuotas iguales en t2 y t3. IR 0 | El mínimo factible es **4,000** (con 3,000 la caja de t1 queda en 500, por debajo de 1,000). Caja: t1 1,500; t2 1,500 + 3,000 − 2,000 − 40 = **2,460**; t3 2,460 + 8,000 − 2,000 − 20 = **8,440**. Utilidad 8,440 | Un modelo con préstamo de un período tendría que pagar 4,040 en t2: caja 460, infactible sin renovar |
| (f) Plazos 30/60/90 | DeepSeek (correcta) | Caja final **50**, cuentas por cobrar 100 | — |
| (g) Multa | OT de precio 100 con entrega en t1. Hacerla en t1 cuesta 75 (horas extra); en t2 cuesta 60. Multa por período de atraso: **20** (variante 10) | Multa 20: t1 = 25, t2 = 100 − 60 − 20 = 20 → **t1**. Multa 10: t2 = 30 → **t2**, con la multa pagada | Sin multa en el modelo elegiría t2 (40) también con multa 20: **decisión incorrecta** |

## 4. Orden de construcción (sin cambios)
- N0–N11 de V2.
- Cada pieza cierra con su instancia o su cuadro **mes por mes**.
- La otra IA programa. Claude integra y corre la compuerta.
