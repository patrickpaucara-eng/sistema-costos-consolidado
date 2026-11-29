# N0 — INCOMPLETO (29-11-2026)

**No integrar como versión vigente ni ejecutar en producción.** Paquete de continuación, no sistema B final. No se accedió al repositorio ni a internet. Fuente única: PLANEAMIENTO_PARA_IA.zip.

## Qué ejecutar
Desde la raíz del ZIP descomprimido, con Python 3.11+ y dependencias de `requirements.txt` aprovisionadas antes de la ejecución:

```sh
python planeamiento/validar.py
python -m pytest -q tests/planeamiento/test_n0.py
python -m pytest -q
```

La última orden no pasó en el entorno de esta sesión: falta PuLP 2.9.0. No se sustituye el solver ni se simula su salida. `resultado_pytest.txt` registra el error real. `resultado_legado_sin_solver.txt` conserva el fallo de incompatibilidad de nombres del receptor anterior; 33 pruebas históricas pasan. `resultado_n0.txt` contiene 17 pruebas nuevas aprobadas; `validacion_spec.txt` 11 comprobaciones estructurales aprobadas. No sumarlas como si fueran la compuerta de 61 pruebas adaptadas.

## Qué contiene
- `planeamiento/spec.py`: especificación ajustada al horizonte y estabilidad V3; contrato de vista por concepto, versión y base de control.
- `planeamiento/sintesis.py`, `lineas.py`: vistas de consulta, validación, control del disponible; no persistencia, no recosteo, no motor de planificación.
- `planeamiento/eventos.py`: catálogo V3 y proyección de pedido con origen A; no recepción transaccional, deduplicación, ni disparo del solver.
- `planeamiento/legado/`: prototipo anterior sin cambios, aislado como referencia; contiene PEPS, financiación simplificada, eventos y objetivo anteriores que NO son válidos como implementación V3.
- `tests/planeamiento/legado/`: pruebas históricas conservadas, sin cambiar cifras esperadas ni ocultar fallos. `conftest.py` fija la spec actual para exponer la discrepancia histórica.
- `fuentes/`: documentos, oráculos, contrato A, mapa, Excel y Word originales; spec original.

## Siguiente paso obligatorio
Aprovisionar PuLP offline; ejecutar y registrar la línea base completa. Adaptar el receptor y su máquina de estados a las entidades PRES (incluidos DOCUMENTO-ABIERTO, CUENTA-PARTIDA, COMPROMISO, VERSIÓN-PRESUPUESTO); integrar las vistas nuevas con el receptor y con la salida del motor, eliminando su recosteo PEPS y exigiendo importes de A. Adaptar las 61 pruebas con trazabilidad de cada expectativa cambiada. Cerrar N0 únicamente con la compuerta verde. No se inició N1–N11 por regla de trabajo en serie.

## Conflictos de fuente a resolver antes del optimizador
1. V3 §1a y B_ENTIDADES_PRES prohíben recosteo en B; V3 B3 describe recalcular promedio por punto fijo. Prevalece la frontera de A (LEEME y V3 §1a); no implementar un recosteo local por defecto. C39 falta.
2. V3 §1b ordena minimizar atraso y multa antes de utilidad, pero la instancia (g) espera elegir atraso con multa 10 por mayor utilidad. Un objetivo lexicográfico que minimiza atraso primero no reproduce esa instancia. Requiere aclaración de precedencia y criterio de tardanza antes de N8.
3. La fuente no proporciona MCD/diccionario PRES completos ni tasa VAN original de Superiora. No completar de memoria.
4. Mapa HTML original y prototipo anterior no se regeneraron; no presentarlos como mapa de la implementación nueva.
5. Período de la vista se recibe explícitamente: aún falta calendario anidado y validación de turno/periodo. La fecha en N0 se limita a días; no afirmar tiempo real.
