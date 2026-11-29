# Fundamento empírico
La proporcionalidad se contrasta con regresión, pendiente, intervalo y R² ajustado; un costo fijo sin variación no acredita un inductor. Los umbrales son decisiones del proyecto, no citas normativas.

**Oráculo:** caso MINCUAD de Oria (SEM 03): horas máquina R² 0.9655036 / ajustado 0.9639356 / b 6.0001206 → «sustentado»; horas MOD R² 0.3018999 / ajustado 0.2701681 → «débil». Reproducido al 1e-8.
**SERVITEC agosto 2025:** Pruebas 19.00 S/h sobre capacidad práctica 200 h (ocio 24 h); Bobinado y Desarmado 17.27 S/h sobre uso porque el libro no declara su capacidad. Nivel de las tres: «sin datos suficientes», porque su costo mensual no varía (se comporta como fijo) y la proporcionalidad no se puede medir; los materiales no tienen hoja DIFERENCIA para calibrar. Es honesto: SERVITEC demuestra el mecanismo; la estadística se demuestra con MINCUAD.

## ABC frente al tradicional
Mismos hechos y motor; cambia la base de asignación, conservando CIF.

Base: medida `HR_PD` del libro. Tasa de planta 27.1028 por hora PD. CIF del periodo 5,800,000 = Σ ABC = Σ tradicional.

| Producto | ABC (Oria) | Tradicional (Oria) | Diferencia | Distorsión | Subvención cruzada |
|---|---:|---:|---:|---:|---|
| TV19 | 89.7222 | 135.5140 | +45.7918 | +51.04 % | sobrecosteado por el tradicional |
| TV20 | 83.6364 | 54.2056 | −29.4308 | −35.19 % | subcosteado por el tradicional |
| TV25 | 234.5000 | 216.8224 | −17.6776 | −7.54 % | subcosteado por el tradicional |

Las 6 cifras coinciden con Oria a 4 decimales. El tradicional se arma **desde el modelo ABC** (no desde las reglas por
defecto del libro) y aun así reproduce a Oria. Precisión: `null` (un solo periodo).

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

Decisiones: M7, M10, M16, M19, M20, M23, M30. Véase `docs/metodologia/DECISIONES_METODOLOGICAS.md`.
