# R4 · ABC frente a costeo tradicional, con subvención cruzada

*Claude, 28-nov-2026. Rama `claude/R4-abc-tradicional` (desde `desarrollo/mono` 8585e95). Decisiones: M7, M19, M20.*

## Qué hace
`src/reyna_local/abc_vs_tradicional.py` → `comparar(libro, periodo, empresa, base="HR_PD", …)`. Corre el **mismo motor**
(`metodos.reparto_etapas`) dos veces sobre copias de los hechos; no reimplementa el reparto ni escribe el libro.

| Método | Cómo se arma |
|---|---|
| ABC | Reglas vigentes del libro (+ paquete opcional, como `P10_paquete_abc.json`) |
| Tradicional, tasa única | Mismo modelo; en P4A todo lo que termina como CIF va a un solo pozo productivo, que baja con **una** base: `HR_PD` (defecto), `HM`, `UNIDADES` o `CRITERIO` |
| Tradicional, departamental | Solo con 2+ centros productivos y una base por centro; P4A y P4B (apoyo, recíproco) quedan como en el libro |

Salida por producto: CIF unitario ABC y tradicional, diferencia (tradicional − ABC), % de distorsión y etiqueta
(«sobrecosteado por el tradicional» / «subcosteado por el tradicional»). Control: Σ ABC = Σ tradicional = CIF del periodo
(indirectos de las líneas − lo que va a administración, ventas o finanzas). Con varios meses: MAE y WAPE fuera de muestra (M20).

## P10 · Oria SEM07 (evidencia: oráculo Oria SEM07 P10)
Base: medida `HR_PD` del libro. Tasa de planta 27.1028 por hora PD. CIF del periodo 5,800,000 = Σ ABC = Σ tradicional.

| Producto | ABC (Oria) | Tradicional (Oria) | Diferencia | Distorsión | Subvención cruzada |
|---|---:|---:|---:|---:|---|
| TV19 | 89.7222 | 135.5140 | +45.7918 | +51.04 % | sobrecosteado por el tradicional |
| TV20 | 83.6364 | 54.2056 | −29.4308 | −35.19 % | subcosteado por el tradicional |
| TV25 | 234.5000 | 216.8224 | −17.6776 | −7.54 % | subcosteado por el tradicional |

Las 6 cifras coinciden con Oria a 4 decimales. El tradicional se arma **desde el modelo ABC** (no desde las reglas por
defecto del libro) y aun así reproduce a Oria. Precisión: `null` (un solo periodo).

## SERVITEC · agosto 2025 (evidencia: demostración, datos sintéticos)
CIF del periodo 7,000 (9,000 de indirectos − 2,000 de administración). Revisado a mano: recíproco MANT/CAL → TALLER 7,000 →
DES 2,100 · BOB 3,500 · PRU 1,400 (ocio 12 % = 168) → REB 5,775 · MPR 1,225. 11 unidades de cada producto.

| Base del tradicional | Producto | ABC unit. | Trad. unit. | Diferencia | Distorsión | Etiqueta |
|---|---|---:|---:|---:|---:|---|
| Horas PD (equivalentes) | REB | 525.0000 | 525.0000 | 0.0000 | 0.00 % | sin distorsión |
| Horas PD (equivalentes) | MPR | 111.3636 | 111.3636 | 0.0000 | 0.00 % | sin distorsión |
| Unidades | REB | 525.0000 | 318.1818 | −206.8182 | −39.39 % | subcosteado por el tradicional |
| Unidades | MPR | 111.3636 | 318.1818 | +206.8182 | +185.71 % | sobrecosteado por el tradicional |

Con horas PD no aparece subvención: el taller reparte a DES/BOB/PRU en 30/50/20, la misma proporción de las horas PD por
actividad, así que el CIF sigue a la PD. Es una propiedad de los datos sintéticos, no del método.

Precisión fuera de muestra (CIF del mes siguiente por producto; 7 meses × 2 productos = 14 filas; referencia = ABC):

| Base | MAE ABC | WAPE ABC | MAE trad. | WAPE trad. | Gana |
|---|---:|---:|---:|---:|---|
| Horas PD | 263.51 | 7.53 % | 263.51 | 7.53 % | empate |
| Unidades | 263.51 | 7.53 % | 2,275.00 | 65.00 % | ABC |

Los 8 meses corren y conservan. Departamental: no aplica (un solo centro productivo).

## Cómo reproducir
```
cd <repo> && PYTHONPATH=src python -m pytest -q tests/test_abc_vs_tradicional.py tests/test_regresion_oria.py
PYTHONPATH=src python -c "import json; from reyna_local.abc_vs_tradicional import comparar as c; \
print(json.dumps(c('casos/oria/P10.xlsx','2026-01','P10',paquete_abc=json.load(open('casos/oria/P10_paquete_abc.json'))),ensure_ascii=False,indent=1))"
PYTHONPATH=src python -c "from reyna_local.abc_vs_tradicional import comparar as c; r=c('casos/libros/segundo.xlsx','2025-08','SRV',base='UNIDADES'); print(r['productos'], r['precision']['abc'], r['precision']['tradicional'])"
```
Archivos (SHA-256, 16 primeros): `P10.xlsx` 9f0847fef88a1406 · `P10_paquete_abc.json` 090434d6edb7b718 · `segundo.xlsx` bd97371e3d59a33a.
Pruebas: 18 nuevas en `tests/test_abc_vs_tradicional.py` (6 cifras de Oria, etiquetas por signo, conservación, SERVITEC a
mano, precisión, base inexistente, tasa única y departamental a mano con el caso de muestra del motor).

## Límites
- **SERVITEC tiene un solo centro productivo:** tasa única = departamental. La departamental solo se prueba con el caso de
  muestra del motor (dos centros productivos, cifras a mano), no con un caso de Oria.
- **SERVITEC son datos sintéticos:** muestran que el cálculo funciona, no son evidencia estadística. Su CIF es fijo
  (7,000 al mes), y por eso el error de ambos métodos viene sobre todo del volumen.
- **Horas PD derivadas:** SERVITEC no mide horas PD por orden. Las horas equivalentes salen de la PD que asignó el motor
  (exactas con una sola tasa de PD). Esto se consulta con Oria (M19).
- **Referencia de la precisión = ABC** (M20): esto favorece al ABC por construcción. El número útil es cuánto se aleja el
  tradicional, no quién «gana».
- Ocio: el CIF ABC incluye la parte de ocio (columna `ocio_abc`). En el tradicional el ocio no se separa, porque el pozo no
  tiene capacidad declarada.
- Frenosa (no pedido; solo verificación de que corre): diciembre 2010 corre y conserva con un pozo sintético, porque su
  planta es un centro de actividad sin centro `PRO`. No forma parte de esta evidencia.
