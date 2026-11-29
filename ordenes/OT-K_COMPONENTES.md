# OT-K · Costeo por componentes y procesos (MN 01) · 29-nov-2026
Diseño: `docs/diseno/COSTEO_POR_COMPONENTES.md`. Decisiones: M31–M33 en `docs/metodologia/DECISIONES_METODOLOGICAS.md`.
Reglas: no crear entidades nuevas; no editar pruebas existentes; SERVITEC (oráculo julio 22,975 / 5,165), Frenosa y P10 deben dar EXACTAMENTE lo mismo; `python tools/verificar.py` = COMPUERTA: VERDE antes del PR; PR contra `desarrollo/mono` (si `gh pr create` falla por GraphQL, usar `gh api` REST); no unir. Commits terminan con:
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_011Ct9XZM8aPXddCrB4peGgp

## CONVENCIÓN (contrato común; nadie la cambia sin Claude coordinador)
- `OBJETO.OBJ_TIPO`: vacío o `PRODUCTO` = se vende; `COMPONENTE` = subproducto fabricado (no se vende); `PROCESO` = proceso continuo del período.
- `RECURSO.REC_COMP = 'S'`: el recurso representa un componente fabricado (entra al kardex por la liquidación de su OT; T23.3/T23.5 y `PRODUCTO_PT`).
- `PRODUCTO_PT`: `PPT_REC` = recurso componente · `PPT_PRO` = código de producto/componente de la OT (`OBJ_PRO`) · `PPT_UPT` = unidades de recurso por unidad de OT.
- `COMPONENTE`: `CMP_PRO` (padre) → `CMP_REC` (recurso: material o componente) · `CMP_CAN_EST` por unidad del padre. El **nivel** se deriva de este grafo (componente antes que su padre); ciclos = error.
- Consumo del componente en la OT del padre: línea T15 con el recurso componente (como cualquier material).
- Horas estándar (M31): `MEDIDA` con `MED_NIVEL='EST'` (estándar sustentado) o `'EST_E'` (estimado, M33) por OT y criterio; sin filas EST la OT usa la real (no cambia nada).
- Productos conjuntos de un proceso: reparto por VNR (`AJUSTE_VNR` si aplica) o por unidades físicas, parámetro.

## K1+K2+K8 (agente Opus alto, worktree /home/claude/wt-k1, rama claude/K1-niveles)
K1: cálculo por niveles en el período (componentes y procesos antes que sus padres); el consumo T15 del componente se valora con el costo unitario del componente del MISMO período. K2: en trazas/ruta, el monto del componente en la OT padre se abre en sus elementos (MD/MOD/CIF) y actividades de origen (traza heredada, suma igual al elemento). K8: si hay MEDIDA EST, a la OT va estándar × tasa; (real − estándar) × tasa = ineficiencia (sustentado, M31) o, si EST_E, queda en la OT salvo causas registradas (M33); identidad tasa×capacidad = producto + ineficiencia + ocio. Oráculo: un libro de dos niveles hecho a mano en `tests/datos/oraculo_niveles/` (Excel con fórmulas visibles + verificación como `tests/datos/oraculo_servitec`). Contrato: publicar `ineficiencia` por OT y la traza heredada.

## P1 procesos (agente Opus alto, worktree /home/claude/wt-p1, rama claude/P1-procesos)
Función pura de costeo por procesos continuos: producción equivalente (promedio ponderado; PEPS opcional), merma normal/anormal, costo unitario, inventario final en proceso; salida única o conjuntos por VNR / unidades físicas. Oráculo: casos resueltos de Oria SEM 05 y SEM 06 (copiar a `tests/datos/oria_procesos/` con su celda de origen; archivos en /tmp/oria/a/ — si no están, pedirlos). Dejar listo el punto de enlace para K1 (OBJ_TIPO=PROCESO); NO tocar resultados.py ni el motor (lo integra K1/Claude).

## K3+K5+K9 (agente Sonnet alto, worktree /home/claude/wt-k3, rama claude/K3-estadistica)
K3: `src/reyna_local/variantes.py`: Welch (diferencia) + TOST (equivalencia, margen parámetro 5 %) por actividad entre variantes; >2 variantes con corrección de Holm; veredicto distintas/equivalentes/sin evidencia. Oráculo a mano: D1=[12.0,13.0,11.0,12.5,13.5,12.2], E1=[9.0,10.0,9.5,8.5,10.5] → Welch p≈0.000294; D2=[12.4,12.8,11.9,12.1,13.0,12.6] vs D1 → Welch p≈0.806, TOST(±1 h) p≈0.0271. Sin scipy en el EXE: implementar la t de Student (o verificar que scipy ya está en el EXE). K5: `decidir.producir_o_tercerizar` alimentado por componente (costo variable + fijo evitable). K9: comparar inductores candidatos por actividad (todos los CRITERIO con MEDIDA en la historia; R² ajustado; compuesto B·C si ambos correlacionan; nivel transacción/duración/intensidad; propone, no cambia). Reutiliza `fundamento.regresion`.

## K6 caso de prueba (agente Sonnet alto, worktree /home/claude/wt-k6, rama claude/K6-caso)
`casos/ensambladora/generar.py` → `casos/libros/ensambladora.xlsx` (formato DBD, copiar estructura de `casos/libros/segundo.xlsx`), semilla fija, 12 meses, todo marcado SUPUESTO: líneas CARRO y MOTOTAXI; componentes CARROCERIA, MOTOR (variantes D1, D2≈D1, E1 distinta), ELECTRICO, RECUBRIMIENTO; un PROCESO (p. ej. pintura o fundición) con un producto conjunto; actividades con varios inductores candidatos (n.º de veces, horas, horas×personas) con correlaciones distintas; horas EST para algunas OT. Respetar la CONVENCIÓN. Prueba: el libro se carga y valida; Claude lo usará al integrar K1.
