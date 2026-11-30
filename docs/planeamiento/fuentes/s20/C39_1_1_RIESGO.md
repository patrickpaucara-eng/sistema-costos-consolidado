# C39-1.1 · Bloque opcional `riesgo` (A → B) · 29-nov-2026 · autor: Claude (coordinador)
La IA de costos lo **publica** y la de planeamiento lo **consume**. Las dos programan contra este texto, y ninguna lo cambia sin Claude. Es compatible con C39-1: si el bloque falta, todo sigue como hoy.

## Dónde va
`planeamiento.riesgo`, dentro del bloque `planeamiento` de C39. La huella de C39 se calcula como siempre, ahora incluyendo este bloque.

## Esquema
```json
"riesgo": {
  "version": "R-1",
  "calibracion": {"desde": "2023-01", "hasta": "2025-06", "meses": 30},
  "rho_comun": 0.31,
  "metodo_rho": "promedio de correlaciones de residuos estandarizados entre actividades con método REGRESION, acotado a [0, 0.9]",
  "actividades": [
    {"actividad": "MECANIZAR", "inductor": "HP", "metodo": "REGRESION", "n": 30,
     "fijo": 12345.67, "variable_por_unidad": 18.90, "se_residual": 310.5,
     "r2_ajustado": 0.98, "nivel": "sustentado", "triangular": null},
    {"actividad": "FUNDIR", "inductor": null, "metodo": "TRIANGULAR", "n": 30,
     "fijo": null, "variable_por_unidad": null, "se_residual": null,
     "r2_ajustado": 0.27, "nivel": "débil",
     "triangular": {"a": 21000.0, "m": 23100.0, "b": 25900.0, "fuente": "P5/P50/P95 del costo mensual histórico"}}
  ],
  "faltantes": []
}
```

## Reglas (M34, decisión del coordinador)
1. **REGRESION** solo si R1 da el nivel **sustentado**: R² ajustado ≥ 0.70, intervalo de confianza de la pendiente > 0 y n ≥ 6. Se usa el inductor que eligió R1/K9 entre los candidatos (N, H, P, HP, o el compuesto si corresponde). Para un volumen planificado X, el costo de la actividad se modela como Normal(fijo + variable_por_unidad × X, se_residual).
2. **TRIANGULAR** en cualquier otro caso (sin evidencia suficiente): T(a, m, b) con los cuantiles P5, P50 y P95 del costo mensual histórico. **No depende del volumen**: no hay evidencia de que lo haga. Con menos de 6 meses de historia, a, m y b son de **juicio** (como en el método de Oria) y `fuente` lo dice.
3. **Dependencia**: un factor común (cópula gaussiana, como Oria): Zᵢ = √ρ·Z_común + √(1−ρ)·Zᵢ_propio. ρ se estima de los datos (regla de arriba). El juicio solo vale si hay menos de 3 actividades con REGRESION, y entonces se declara en `faltantes`.
4. Todo número es finito. Se cumple a ≤ m ≤ b; se_residual > 0; n entero ≥ 1; nivel ∈ {sin datos suficientes, débil, moderado, sustentado}.
5. Nada de esto cambia el costo REAL ni el contrato de resultados: es una **predicción**, que se usa para presupuestar y cotizar con riesgo.

## Prueba común
Las dos IA trabajan con `tests/datos/c39/ensambladora36_riesgo.json`: el bloque calculado con la historia v3, calibrando con 2023-01 a 2025-06.
- La IA de costos lo genera.
- La IA de planeamiento lo consume. Mientras no llegue el de costos, usa uno propio con este esquema, marcado `[SUPUESTO: fixture B]`.
