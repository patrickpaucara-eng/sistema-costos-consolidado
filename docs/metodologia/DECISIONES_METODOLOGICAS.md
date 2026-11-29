# Decisiones metodológicas para validar con Oria (creado 28-nov-2026)

**Para qué sirve:** reunir en un solo lugar las decisiones de método tomadas durante el desarrollo. Así se pueden consultar con el profesor Oria sin tener que buscarlas en el código, las órdenes (OT) o las evidencias.

**Por qué no existía:** hasta hoy, las decisiones se anotaban según quién las tomaba, y no según quién debía validarlas:
- `docs/planificacion/DECISIONES_DUENO.md`: lo que decidió el dueño;
- `ordenes/`: lo que se encargó a Codex;
- `docs/entrega/evidencias/`: lo que se probó;
- `claude/DECISIONES_VALIDADAS.md` del proyecto: lo validado en la etapa anterior.

Las decisiones de método que tomó la IA dentro de una OT o del código no quedaban listadas en ningún lado.

**Regla desde hoy:** toda decisión de método nueva se agrega aquí, en la misma sesión en que se toma.

**Columna «Respaldo»:**
- **Oria-caso:** reproducido en un caso de Oria del repositorio (`casos/oria`, prueba que pasa).
- **Norma:** NIC 2 u otra norma.
- **Nuestra:** propuesta propia que hay que consultar.

R-02 del proyecto sigue vigente: una afirmación de una IA sin fuente verificable no es fuente. Ninguna fila se apoya en frases del tipo «Oria dice» que haya generado una IA.

| # | Decisión | Qué elegimos | Alternativa descartada | Respaldo | Dónde | Pregunta para Oria |
|---|---|---|---|---|---|---|
| M1 | Base de la tasa de actividad | Costo ÷ **capacidad práctica**; el ocio va aparte (PRU 160 de 200 h → 20 % de ocio) | Capacidad normal o uso real | Norma (NIC 2 §13 habla de capacidad **normal**) + Nuestra (práctica, Kaplan) | `cotizador.py`, oráculo SERVITEC P4C | ¿Práctica o normal para separar el ocio? |
| M2 | Valuación del material | Promedio ponderado (kardex); igual en A y en B | PEPS | Norma (NIC 2 §25) | P1, `B_TRES_DECISIONES` | — |
| M3 | Merma | Consumo sobre el estándar = pérdida en una columna propia (REB: 3 kg × 42 = 126) | Cargarla a la orden | Norma (NIC 2 §16) | P1, oráculo SERVITEC | ¿Tolerancia de merma normal por producto? |
| M4 | Servicios mutuos | Recíproco como sistema lineal N = (I − P)⁻¹ entre pares del mismo nivel; se muestran la forma clásica y la efectiva | Solo el escalonado | Oria-caso (`tests/test_modelo3_oria.py`) | P4B | ¿Exige el recíproco siempre que hay servicios mutuos? |
| M5 | Orden del escalonado | Estratégico → apoyo → operativo (P4E) | Orden libre | Oria-caso | P4E | — |
| M6 | Administración a la orden | Llega a la orden en REAL (P5); CONTABLE la separa como gasto | No asignarla nunca | Nuestra + Norma (NIC 2 §16 la excluye del inventario) | P5–P7, síntesis REAL/CONTABLE | ¿El costo integral para decidir incluye administración? |
| M7 | Sistema tradicional para comparar con ABC | **Tasa única de planta sobre horas de personal directo** | Tasas departamentales; base de horas máquina | Oria-caso: `casos/oria/P10.xlsx` (regla P4C PLANTA con HR_PD) y `tests/test_regresion_oria.py` (tradicional TV19 135.5140 frente a ABC 89.7222) | C43-2 | ¿Usar también la tasa departamental (después del prorrateo secundario) cuando hay varios centros productivos? |
| M8 | Tasas de la cotización | Las del último mes REAL calculado; el material, al último costo promedio del kardex | Tasas proyectadas | Nuestra | `cotizador.py` | ¿Cotizar con lo real del último mes o con la tasa predeterminada? |
| M9 | Precio por escenario de capacidad | Con ocio: piso = variable + fijos específicos. Sin capacidad: + margen sacrificado. Recurrente: costo completo ABC | Una sola cifra | Nuestra; coincide con R40. Las clases de Oria no fueron verificadas | `decidir.pedido_especial`; C44 planteado | ¿Ese es su criterio? ¿Cómo trata las horas extra (R35)? |
| M10 | Separar fijo y variable | Regresión: fracción variable solo si R² ≥ 0.7; alerta de «inductor débil» si R² < 0.5 | Clasificación a juicio | Nuestra (umbrales propios) | `variable.py`, `aprendizaje.py` | ¿Qué umbral acepta? |
| M11 | Evidencia del inductor | Escalera: mes 1, causal por juicio; 6+ meses, R² y pendiente con intervalo; 12+ meses, comparación de inductores por error fuera de muestra | Exigir R² > 0.9 desde el inicio | Nuestra | C43 planteado | ¿Acepta esta escalera para la monografía? |
| M12 | Método de proyección vigente | El de menor WAPE fuera de muestra (hoy gana «último valor») | Siempre el del sistema | Nuestra (C41-5, dueño) | `/api/precision` | — |
| M13 | Demanda en Decidir | Sin demanda explícita, la API responde «falta demanda» | ventas × 1.5 (supuesto inventado, eliminado) | Nuestra (C38-12) | `decidir.asignar_recurso` | — |
| M14 | Receta de familia | Mínimos cuadrados sobre la historia REAL | Bloques (la API los conserva solo por compatibilidad) | Nuestra (C37-5) | `recetas_pedido.py` | — |
| M15 | Presupuesto (B) | Es una síntesis del plan de tickets: devengo al consumir, caja al pagar, campo `sentido` en financiamiento | Presupuestos como tablas aparte | Nuestra, con decisión del dueño | `docs/diseno/B_PLAN_DESARROLLO.md` | ¿Cubre lo que pedirá la MN 02? |

## Pendiente de completar
Faltan por revisar las decisiones antiguas que puedan estar dentro de las OT C01–C36. Hay que leer `ordenes/` y agregar aquí cualquier decisión de método que no figure (por ejemplo: costo normal, tramos, NIIF 18).
