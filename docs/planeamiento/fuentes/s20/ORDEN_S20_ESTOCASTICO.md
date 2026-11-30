# ORDEN S20 · Bloque estocástico y predictivo de B · IA de planeamiento · 29-nov-2026
**Estado:** S13–S19 integradas en `desarrollo/mono`. Pasan **371/371 con PuLP/CBC** y la compuerta está VERDE (1,138 pruebas). El recorrido HTTP C39 → B → aprobación → Excel funciona con CBC.

**Correcciones del coordinador (léelas en `docs/planificacion/REGLAS_APRENDIDAS.md`):**
- **RA-S18-1:** las cotas y la caja ahora usan tolerancia escalada a la precisión de CBC. Toda tolerancia nueva tuya debe escalarse igual: 1e-5 + 1e-7 × escala.
- **RA-S18-2:** el MD/MOD/CIF de los componentes se toma de `componentes.ordenes` del contrato de A.

**Hallazgo sobre S14** (tu `certificar_cbc.py`): con caja limitante y sin crédito, S14 encendido da **Infactible**, mientras que V3 da Óptimo (48). Lo correcto es atrasar o no tomar la orden. S14 sigue apagado. Ver S20-6.

**Nueva base:** `desarrollo/mono` en **1bda80a** (en `comun/MONO_1bda80a/repo`). Ya **no** uses `codex/B-S18`: las correcciones están en mono. Tu APLICAR debe verificar esta base.

Haz la cola **en serie y sin preguntar**.
- Entrega parcial (S20-1 a S20-3): **2-dic a las 18:00**.
- Entrega final: **4-dic a las 18:00**, en `B_S20_DELTA.zip` acumulativo.

Reglas de siempre: no tocar `src/reyna_local`, no crear servidor, EXE ni otro costeo, nada de PEPS, ninguna entidad fuera de PRES. **Tu entorno no tiene PuLP:** marca las pruebas que lo requieren con skip y motivo. Yo las certifico.

El esquema compartido con costos es `comun/C39_1_1_RIESGO.md`, y **no se cambia**.

## S20-1 · Pronóstico de demanda validado (estilo ALPROSA de Oria)
**Datos:** `comun/HISTORIA_ENSAMBLADORA_36M_v3.zip`, hoja DEMANDA. Calibración 2023-01 a 2025-06; prueba 2025-07 a 2025-12. **Prohibido** usar `verdad.json` para ajustar.

**Modelo `src/planeamiento/pronostico.py`:** ridge sobre ln(demanda) con tendencia, armónicos anual y semestral, y lanzamiento (para MOTOTAXI_E1). El λ se elige por validación temporal con **orígenes expandidos** dentro de la calibración. Referencia: hoja «Validacion» de `comun/ORIA_CLEIN/ALPROSA_Modelo_ABC_Montecarlo.xlsx`.

**Vara a superar:** el WAPE del ingenuo estacional en la ventana de prueba, que trae `controles.txt` de v3 (≈ 11.3 / 11.8 / 12.6 / 36.2 %). **Se reporta tal como salga.** Si no le gana en algún producto, se dice; no se ajusta mirando la prueba.

**Intervalos de predicción:** P10–P90, con la cobertura real en la ventana de prueba.

## S20-2 · Recuperar la verdad (parámetros)
Con la calibración, estima:
- φ (AR(1) de los residuos de demanda);
- σ_D;
- ρ dentro de cada línea y entre líneas;
- la volatilidad de precios de materiales y su factor común.

Compáralos con `verdad.json` (aquí sí se usa la verdad, **solo para comprobar**) en una tabla: estimado, verdadero, IC 95 % y si cae dentro. El generador eligió ρ_D = 0.55 en la línea y 0.25 entre líneas; φ = 0.45; σ_D = 0.12.

## S20-3 · Monte Carlo calibrado
`simular_riesgo` alimentado por:
- (a) el pronóstico de S20-1 con su error (AR(1) estimado y correlaciones estimadas);
- (b) el bloque `riesgo` de A, con la regla M34: REGRESION es Normal según el volumen y TRIANGULAR es T(a, m, b);
- (c) los precios de materiales con su factor común.

N = 10,000, semilla fija, PCG64.

Salidas, en el estilo del informe de Oria:
- media, P10, P50, P90 y P95 de la utilidad y de la caja por mes;
- **P(caja < mínimo)** por mes y **reserva al P95**;
- aporte de cada fuente de riesgo (Cov/Var);
- sensibilidad a ρ;
- convergencia (2k, 5k y 10k, con el error estándar).

## S20-4 · Backtest
Calibrando con los meses 1–30 y simulando los meses 31–36, reporta qué fracción de lo realizado (demanda, caja y utilidad mensual de la historia) cae dentro del P10–P90. Lo ideal es ≈ 80 %. Se reporta tal como salga.

## S20-5 · Presupuesto prospectivo con bandas
Las cédulas del presupuesto maestro (S13b) llevan una columna P10 / P50 / P90 para ventas, caja y utilidad. La hoja de la decisión dice: «Presupuestar con S/ X (P50); reservar S/ Y para cubrir el 95 %».

## S20-6 · S14: infactible donde debería atrasar
Caso: el de tu `certificar_cbc.py`, «Caja limitante, sin crédito». Con S14 encendido, el modelo debe dar Óptimo, atrasando o sin tomar la orden opcional, con la misma utilidad que V3 (48) o mejor. Si la orden es un compromiso firme, debe salir **atraso con multa**, no infactible.

Corrígelo y conviértelo en prueba. S14 sigue **apagado por defecto** hasta que yo lo certifique con CBC.

## S20-7 · Monografía
Escribe `docs/entrega/contenido/MN02_7_estocastico_predictivo.md`:
- el marco DIEP de Oria;
- el pronóstico frente al ingenuo;
- la recuperación de parámetros;
- el Monte Carlo y el backtest;
- los límites.

Las cifras salen de `tools/planeamiento/evidencia_s20.py`.
