# ORDEN K6 · última cola de la IA de costos · 29-nov-2026 · coordinador: Claude
**Estado:** K3, K4 y K5 están integrados en `desarrollo/mono`. Los apliqué en orden sobre sus bases, que verifiqué. Las 101 pruebas focales pasan y la compuerta completa corre en el árbol final. **Sin cambios que corregir.**

Esta cola cierra MN 01. Hazla en orden, sin preguntar. Entrega **un solo** `K6_RESULTADO.zip` con el formato de siempre.
- **Código:** K6-1 y K6-2, antes del **2-dic a las 12:00**. El código se congela el 6-dic.
- **Documentos:** K6-3 a K6-5, antes del **4-dic a las 12:00**.

Si no llegas, entrega lo que tengas.

Tu base es `desarrollo/mono` del remoto (lectura) o tu árbol con K5 aplicado: son idénticos en tus archivos.

## K6-1 · Apertura de producto en proceso antes del primer período · DECISIÓN DE CLAUDE
Autorizo esto: una fila `INV_PROCESO` con `IPR_PER` = el período anterior al primero del libro, y con `IPR_CAN` e `IPR_AVA`, **es** la apertura documentada. El origen es la propia fila, igual que la IIPP en `liquidacion.py`.

Se acepta si cumple tres condiciones:
1. El objeto existe.
2. Los elementos son válidos.
3. `IPR_CAN` es igual en todas las filas del objeto.

Si falta algo, se rechaza con un mensaje claro. No hay campos nuevos.

Prueba: la FUNDICION de `ensambladora_wip` con apertura en 2025-02 da lo mismo por el motor y por `procesos.py`. La conservación se cumple en 12 meses.

## K6-2 · Decidir: lo que la pantalla no expone
En el formulario Decidir, deja que el gerente teclee la **fracción fija evitable** y el **costo de oportunidad** (K3-03).

Por defecto, los mismos valores de hoy. Se muestran como SUPUESTO del gerente.

Prueba: una prueba de API.

## K6-3 · Contenido de la monografía MN 01 (lo convierte a Word Codex)
Escribe en `docs/entrega/contenido/` un archivo por capítulo:
1. `MN01_1_problema_y_alcance.md`.
2. `MN01_2_metodo.md`: ABC Oria/Reyna, P1–P7, recíproco, capacidad práctica, kardex promedio. Las decisiones M1–M33 van **citadas por número**, sin copiarlas.
3. `MN01_3_fundamento.md`: R1 con la regresión SEM 03 MINCUAD como oráculo, y R4 ABC contra tradicional (P10).
4. `MN01_4_componentes_y_procesos.md`: K1–K9, producto en proceso, VNR y hacer o comprar.
5. `MN01_5_cotizador.md`: C44 por escenarios y ATR.
6. `MN01_6_contrato_AB.md`: C39.
7. `MN01_7_validacion.md`: oráculos (SERVITEC, Frenosa, P10, Oria SEM 03/05/06/11, dos niveles) y la compuerta.
8. `MN01_8_limites.md`.

**Toda cifra sale de un script** en `tools/entrega/generar_contenido_mn01.py`, que lee el contrato y las evidencias, no del texto. Para leer cada decisión M, usa el `docs/metodologia/DECISIONES_METODOLOGICAS.md` que está en mono.

## K6-4 · Preguntas para Oria, consolidadas
Escribe `docs/entrega/PREGUNTAS_ORIA.md`: una sola lista, sin repetir.
- Une K3_PREGUNTAS_ORIA y K5_PREGUNTAS_ORIA.
- Agrega las abiertas de M1, M6, M7, M10, M31 y M33.

Cada pregunta lleva tres cosas: el contexto en 2 líneas, la opción que tomamos y qué cambia si Oria dice otra cosa. Máximo 12 preguntas, ordenadas por impacto.

## K6-5 · Índice de evidencias
Escribe `docs/entrega/evidencias/INDICE.md`. Va una fila por capacidad: capacidad, prueba, evidencia, cifra clave y estado (aceptado o SUPUESTO). Toma `REGISTRO_CAPACIDADES.md` como base y corrige lo que esté desactualizado.
