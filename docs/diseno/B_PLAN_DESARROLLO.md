# B (MN 02): plan de desarrollo detallado y oráculos (Claude, 28-nov)

## 1. Qué aportan los dos casos del colega de Oria (validados)
| Caso | Qué es | Lógica de cuadre (verificada) | Sirve para decidir | Uso en B |
|---|---|---|---|---|
| **Marbell (Marco Bellavista)** | Presupuesto maestro de 12 meses: ventas → producción (inv. final PT = 50 % ventas del mes siguiente) → compras MP (inv. final = usos del mes siguiente) → MO → CIF fijo/variable con cuota por HH → costo unitario → cobranzas (20 % contado con 4 % desc., crédito, 2 % incobrable) → caja (mínima 18,000; préstamo en múltiplos de 1,000 al 8 %) → impuestos 30 %, dividendos → estado de resultados y balance | Balance final 4,427,588 = 4,427,588; caja final 768,950; utilidad neta 1,258,843 | **No**: las políticas son fijas (50 %, usos del mes siguiente); no compara alternativas | **Oráculo 1** del modo «política fija»: B debe reproducir sus cuadros 8–18 |
| **Superiora** | Presupuesto de inversión y financiamiento: 2,000,000 (80 % activo fijo, 20 % intangible), 500,000 en acciones (dividendo 10 %, premio 25 %) y 1,500,000 de préstamo al 10 % anual, cuotas constantes semestrales a 5 años, impuesto 30 % | Cuota 194,257 = 1.5 M × 0.05 / (1 − 1.05⁻¹⁰); flujo neto de deuda = cuota − interés × 0.30 (171,757 en el semestre 1) | En parte: costo efectivo de cada fuente | **Oráculo 2**: deuda con escudo fiscal, depreciación y amortización, VAN/TIR del proyecto |

**Crítica (coincide con Oria):** ambos casos **cuadran**, pero **no deciden**. Las políticas (cuánto inventario, cuándo prestarse) son datos dados, no se optimizan, y no hay incertidumbre ni reprogramación con hechos. B hace lo mismo **y** decide: la calculadora elige producción, compras y financiamiento respetando caja mínima, capacidad y fechas.

## 2. Principio de diseño: dos modos con la misma base
- **Modo política** (como el colega): las reglas (inv. final = 50 % de ventas siguientes, préstamo en múltiplos de 1,000, etc.) son **parámetros con vigencia** que fijan decisiones. Sirve para reproducir Marbell y Superiora y probar que B **cuadra**.
- **Modo óptimo** (lo que pide Oria y el dueño): las mismas reglas pasan a ser **restricciones o límites** y la calculadora (PuLP/CBC) elige. Sirve para **decidir**.
- **Ambos modos producen las mismas líneas** (ticket, recurso, monto, devengo, caja, clase, estado, sentido) y los presupuestos salen de `sintesis.py`. Así el cuadre de Marbell valida también el modo óptimo.
- **Material a promedio ponderado** (decisión 28-nov). Marbell valora MP a costo estándar fijo; con precio constante da lo mismo, así que el oráculo sirve.

## 3. Construcción en orden (cada pieza con su prueba-oráculo)
| # | Pieza | Archivos | Prueba de aceptación |
|---|---|---|---|
| N1 | Parámetros con vigencia + políticas | `src/planeamiento/parametros.py` | Cambiar caja mínima cierra el valor viejo; consultar a fecha da el vigente |
| N2 | Plantilla PLAN.xlsx + lector | `plantilla_PLAN.xlsx`, `lector_plan.py` | Cargar los datos de Marbell (cuadros 1–6) sin error; hoja o columna faltante → mensaje |
| N3 | Modo política | `politicas.py` | Reproduce los cuadros 8 a 10 de Marbell (producción, usos y compras de MP) al unidad |
| N4 | Cobranzas, pagos y caja con préstamo automático | `caja.py` (usa `sintesis`) | Cuadro 15 de Marbell: caja final 768,950 y préstamos 38,000 / 228,000 / 80,000 / 109,000 |
| N5 | Estados proyectados | `estados.py` (usa `sintesis`) | Utilidad neta 1,258,843; balance 4,427,588 = 4,427,588 |
| N6 | Deuda, depreciación y evaluación | `deuda.py`, `evaluacion.py` | Superiora: cuota 194,257; flujo neto 171,757 (semestre 1); tabla de amortización completa; VAN y TIR |
| N7 | Lector de costos (C39) | `lector_costos.py` + `contrato.py` | Con SERVITEC, costo por actividad y capacidad = las publicadas por A |
| N8 | Modo óptimo con los datos de Marbell | `calculadora.py` (ya existe) | Utilidad ≥ la del modo política, respetando caja mínima 18,000; si no la supera, explica por qué |
| N9 | Desviación y recálculo | `desviacion.py` | Marbell con ventas de julio −20 %: recalcula agosto–diciembre desde el estado real |
| N10 | Prueba de punta a punta + salida Excel | `integracion.py` | De la plantilla al Excel con programa, caja, estados y VAN, en una corrida |
| — | Después (anillo 2) | pantallas, servidor, EXE de B, documentos | — |

**Mínimo vital para el 16-dic:** N1–N6 (cuadra igual que el colega) + N8 (decide mejor) + N9 (se corrige con los hechos). Es la diferencia que Oria valora: el sistema no solo cuadra, también decide y se reprograma.

## 4. Riesgos que no controlo (dichos de frente)
- **Enunciado oficial de la MN 02:** no lo tenemos. Si Oria pide otra cosa el 16-dic, se ajusta.
- **Ritmo de Codex y créditos:** el plan es de Codex más relevos de Claude.
- **Cifras de Marbell:** las tomé del PDF. Al construir N3–N5 pueden aparecer errores de redondeo o del propio caso. Si pasa, se documentan, no se esconden.
- **Rendimiento del modo óptimo** con 12 meses y 2 productos: debería ir bien, pero falta medirlo.
