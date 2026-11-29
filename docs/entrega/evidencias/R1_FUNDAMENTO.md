# R1 · Ficha de fundamento (28-nov-2026)
Nuevo bloque opcional `fundamento` en el contrato de resultados (`src/reyna_local/fundamento.py`), solo lectura: por actividad publica tasa y su base (capacidad práctica u uso), ocio, relevancia (>10 %) y la prueba de proporcionalidad del criterio (regresión mes a mes, R², R² ajustado, F, IC 95 % de la pendiente, nivel); por material, estándar del libro frente al aprendido (mediana/MAD, regla «≤ 20 % y mejor error»).

**Oráculo:** caso MINCUAD de Oria (SEM 03): horas máquina R² 0.9655036 / ajustado 0.9639356 / b 6.0001206 → «sustentado»; horas MOD R² 0.3018999 / ajustado 0.2701681 → «débil». Reproducido al 1e-8.

**SERVITEC agosto 2025:** Pruebas 19.00 S/h sobre capacidad práctica 200 h (ocio 24 h); Bobinado y Desarmado 17.27 S/h sobre uso porque el libro no declara su capacidad. Nivel de las tres: «sin datos suficientes», porque su costo mensual no varía (se comporta como fijo) y la proporcionalidad no se puede medir; los materiales no tienen hoja DIFERENCIA para calibrar. Es honesto: SERVITEC demuestra el mecanismo; la estadística se demuestra con MINCUAD.

Prueba: `tests/test_r1_fundamento.py` (4). Pantalla: pendiente (R2, Codex).
