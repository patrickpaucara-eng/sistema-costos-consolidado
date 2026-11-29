# Decisiones metodológicas para validar con Oria (creado 28-nov-2026)

**Para qué sirve:** reunir en un solo lugar las decisiones de método tomadas durante el desarrollo. Así se pueden consultar con el profesor Oria sin tener que buscarlas en el código, las órdenes (OT) o las evidencias.

**Por qué no existía:** hasta hoy, las decisiones se anotaban según quién las tomaba, y no según quién debía validarlas:
- `docs/planificacion/DECISIONES_DUENO.md`: lo que decidió el dueño;
- `ordenes/`: lo que se encargó a Codex;
- `docs/entrega/evidencias/`: lo que se probó;
- `claude/DECISIONES_VALIDADAS.md` del proyecto: lo validado en la etapa anterior.

Las decisiones de método que tomó la IA dentro de una OT o del código no quedaban listadas en ningún lado.

**Regla desde hoy:** toda decisión de método nueva se agrega aquí, en la misma sesión en que se toma.

**Principio rector (dueño, 28-nov):** el material de Oria es académico: muestra el nivel 0–1 de lo que él aplica en la práctica. El sistema debe acercarse al nivel ideal que esos fundamentos implican, no copiar la simplificación del caso (igual que la regla R-01 del proyecto: los fundamentos definen el mecanismo, los números del caso son el oráculo y sus simplificaciones no son reglas). Por eso cada decisión distingue lo que muestra el caso (nivel académico) de lo que hace el sistema (nivel ideal).

**Fundamento verificado de Oria sobre el criterio de reparto** (SEM 03, hoja «Apuntes», filas 160–191, y caso «02 Caso MINCUAD»; leído del archivo el 28-nov):
1. El criterio de reparto define la precisión del costo indirecto.
2. Debe ser una magnitud **directamente proporcional**; se demuestra con el índice de correlación de la regresión (caso: horas máquina R = 0.983 y R² = 0.966 frente a horas MOD R = 0.549 y R² = 0.302, con la nota «la MOD no es una magnitud directamente proporcional»; 24 observaciones).
3. Si dos criterios simples correlacionan alto, se combinan en un **criterio compuesto** (si A ∝ B y A ∝ C, entonces A ∝ B × C), que da mayor precisión.
4. Los valores deben ser **fáciles de conseguir**.
5. El criterio importa cuando el indirecto es **relevante (más del 10 % de la estructura)**.
6. Cada costo indirecto debe tener su criterio. A falta de uno, en este orden: directo, % de dedicación (personas), % de asignación (bienes y servicios), «flat» (1 por parte).

Oria no fija un umbral numérico de R²: dice «alto índice». Los umbrales 0.5 y 0.7 son nuestros.

**Columna «Respaldo»:**
- **Oria-caso:** reproducido en un caso de Oria del repositorio (`casos/oria`, prueba que pasa).
- **Norma:** NIC 2 u otra norma.
- **Nuestra:** propuesta propia que hay que consultar.

R-02 del proyecto sigue vigente: una afirmación de una IA sin fuente verificable no es fuente. Ninguna fila se apoya en frases del tipo «Oria dice» que haya generado una IA.

| # | Decisión | Qué elegimos | Alternativa descartada | Respaldo | Dónde | Pregunta para Oria |
|---|---|---|---|---|---|---|
| M1 | Base de la tasa de actividad | Costo ÷ **capacidad práctica**; el ocio va aparte (PRU 160 de 200 h → 20 % de ocio). Nivel ideal: práctica para gestión (REAL y cotización); normal para CONTABLE (NIC 2 §13) | Una sola base para todo | Norma (NIC 2 §13 habla de capacidad **normal**) + Nuestra (práctica, Kaplan) | `cotizador.py`, oráculo SERVITEC P4C | ¿Práctica o normal para separar el ocio? |
| M2 | Valuación del material | Promedio ponderado (kardex); igual en A y en B | PEPS | Norma (NIC 2 §25) | P1, `B_TRES_DECISIONES` | — |
| M3 | Merma | Consumo sobre el estándar = pérdida en una columna propia (REB: 3 kg × 42 = 126) | Cargarla a la orden | Norma (NIC 2 §16) | P1, oráculo SERVITEC | ¿Tolerancia de merma normal por producto? |
| M4 | Servicios mutuos | Recíproco como sistema lineal N = (I − P)⁻¹ entre pares del mismo nivel; se muestran la forma clásica y la efectiva | Solo el escalonado | Oria-caso (`tests/test_modelo3_oria.py`) | P4B | ¿Exige el recíproco siempre que hay servicios mutuos? |
| M5 | Orden del escalonado | Estratégico → apoyo → operativo (P4E) | Orden libre | Oria-caso | P4E | — |
| M6 | Administración a la orden | Llega a la orden en REAL (P5); CONTABLE la separa como gasto | No asignarla nunca | Nuestra + Norma (NIC 2 §16 la excluye del inventario) | P5–P7, síntesis REAL/CONTABLE | ¿El costo integral para decidir incluye administración? |
| M7 | Sistema tradicional para comparar con ABC | **Tasa única de planta sobre horas de personal directo** | Tasas departamentales; base de horas máquina | Oria-caso: `casos/oria/P10.xlsx` (regla P4C PLANTA con HR_PD) y `tests/test_regresion_oria.py` (tradicional TV19 135.5140 frente a ABC 89.7222) | C43-2 | ¿Usar también la tasa departamental (después del prorrateo secundario) cuando hay varios centros productivos? |
| M8 | Tasas de la cotización | Las del último mes REAL calculado; el material, al último costo promedio del kardex | Tasas proyectadas | Nuestra | `cotizador.py` | ¿Cotizar con lo real del último mes o con la tasa predeterminada? |
| M9 | Precio por escenario de capacidad | Con ocio: piso = variable + fijos específicos. Sin capacidad: + margen sacrificado. Recurrente: costo completo ABC | Una sola cifra | Oria-caso **parcial**: SEM 11 casos 11 y 13 (pedido especial por única vez con capacidad ociosa). No se encontró en SEM 11 el recargo de horas extra 25 %/35 % que citó otra IA | `decidir.pedido_especial`; C44 planteado | ¿Ese es su criterio? ¿Cómo trata las horas extra (R35)? |
| M10 | Proporcionalidad del inductor y separación fijo/variable | Regresión como en Oria SEM 03. Fracción variable solo si R² ≥ 0.7; alerta de «inductor débil» si R² < 0.5. Nivel ideal: se recalcula en cada cierre y se mide también fuera de muestra | Clasificación a juicio | **Oria-caso (método)**: SEM 03 MINCUAD. Umbrales: Nuestra | `variable.py`, `aprendizaje.py` | Usted usa «alto índice»: ¿acepta 0.7 / 0.5, o prefiere R² ajustado con prueba F? |
| M11 | Evidencia del inductor | Escalera: mes 1, causal por juicio; 6+ meses, R² y pendiente con intervalo; 12+ meses, comparación de inductores por error fuera de muestra | Exigir R² > 0.9 desde el inicio | Nuestra | C43 planteado | ¿Acepta esta escalera para la monografía? |
| M12 | Método de proyección vigente | El de menor WAPE fuera de muestra (hoy gana «último valor») | Siempre el del sistema | Nuestra (C41-5, dueño) | `/api/precision` | — |
| M13 | Demanda en Decidir | Sin demanda explícita, la API responde «falta demanda» | ventas × 1.5 (supuesto inventado, eliminado) | Nuestra (C38-12) | `decidir.asignar_recurso` | — |
| M14 | Receta de familia | Mínimos cuadrados sobre la historia REAL | Bloques (la API los conserva solo por compatibilidad) | Nuestra (C37-5) | `recetas_pedido.py` | — |
| M15 | Presupuesto (B) | Es una síntesis del plan de tickets: devengo al consumir, caja al pagar, campo `sentido` en financiamiento | Presupuestos como tablas aparte | Nuestra, con decisión del dueño | `docs/diseno/B_PLAN_DESARROLLO.md` | ¿Cubre lo que pedirá la MN 02? |

| M16 | Varios factores en un inductor | **Criterio compuesto** de Oria (horas × peso, por ejemplo), aceptado solo si correlaciona más que cada criterio simple. No se usa una regresión con n variables, que con pocos datos se sobreajusta | GBM / regresión de n factores | Oria-caso (método): SEM 03, Apuntes 172–177. Uso en el sistema: Nuestra (C43-5) | planteado | ¿El criterio compuesto vale para cotizar pedidos (atributos del cliente → horas)? |
| M17 | Relevancia | Solo se exige y se mide un criterio fino cuando el indirecto pesa más del 10 % | Afinar todo | Oria-caso: SEM 03, Apuntes 180 | `decidir.relevancia_10` | — |
| M18 | Sin criterio medido | Orden de respaldo: directo → % de dedicación → % de asignación → flat, con aviso de baja precisión | Bloquear el cálculo | Oria-caso: SEM 03, Apuntes 184–191. **Falta verificar** si el sistema implementa los cuatro | por verificar | — |
| M19 | Cómo se arma el tradicional que se compara con el ABC (R4) | Se parte del **mismo modelo ABC** y solo se cambian reglas en una copia: todo indirecto que termina como CIF se junta en P4A en un solo pozo productivo y baja con **una** base (horas PD por defecto; horas máquina, unidades u otro criterio, a elección). Lo que va a administración, ventas o finanzas no se toca. Si el libro no mide horas PD por objeto, se usan **horas equivalentes** = PD que el motor ya asignó al objeto ÷ tasa de PD. Departamental: solo con 2+ centros productivos y una base por centro (con la misma base en todos da lo mismo que la tasa única) | Tomar el tradicional de las reglas por defecto del libro; derivar horas PD de los inductores de actividad | Oria-caso: reproduce las 6 cifras de SEM07 P10 armado desde el ABC. Horas equivalentes y regla departamental: Nuestra | `abc_vs_tradicional.py` | Sin horas PD medidas por orden, ¿acepta horas equivalentes desde el costo de PD? |
| M20 | Precisión ABC frente a tradicional (R4) | Pronóstico de cada método = su CIF unitario del mes t × unidades del mes t+1; referencia = CIF del mes t+1 **según ABC**; MAE y WAPE como en C41. Se declara que con la referencia tradicional el resultado se invierte por construcción | Medir cada método contra sí mismo (mide estabilidad, no precisión) | Nuestra | `abc_vs_tradicional.precision_fuera_de_muestra` | ¿Qué referencia de «costo causado» usaría usted para medir la precisión del tradicional? |

## Pendiente de completar
Faltan por revisar las decisiones antiguas que puedan estar dentro de las OT C01–C36. Hay que leer `ordenes/` y agregar aquí cualquier decisión de método que no figure (por ejemplo: costo normal, tramos, NIIF 18).

## Agregadas el 28-nov (R1, ficha de fundamento)
| M30 | Prueba de proporcionalidad por actividad | Regresión costo de la actividad ~ cantidad del criterio, mes a mes, con R² ajustado e intervalo 95 % de la pendiente; nivel «sustentado» exige R² ajustado ≥ 0.70 y pendiente positiva con certeza 95 %; si el costo no varía entre meses (fijo) se informa que no se puede medir | Asumir proporcionalidad | Oria-caso (método): SEM 03 MINCUAD, reproducido al 1e-8 en `tests/test_r1_fundamento.py`. Umbrales: Nuestra | `fundamento.py` | Si el costo de la actividad es fijo en el mes, ¿cómo prueba usted la proporcionalidad del criterio? |
