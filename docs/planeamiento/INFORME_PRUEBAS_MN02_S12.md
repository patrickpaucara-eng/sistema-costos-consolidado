# Informe de pruebas MN 02 · S12

Fecha 29-11-2026. El último verde oficial comunicado por el coordinador fue S7, 252/252 en CBC (PR #71). El presente informe no equivale a aceptación S8–S12.

| Ejecución | Resultado | Observación |
|---|---:|---|
| Suite diagnóstica S9 | 278 aprobadas | HiGHS; 2 módulos legado excluidos |
| Suite diagnóstica S12 | 313 aprobadas | Mismos módulos excluidos; 35 nuevas |
| Solo S10/S11 sin solver disponible | 23 aprobadas, 12 fallidas | Falta PuLP para las 12 |
| Oficial local S12 | 246 aprobadas, 67 fallidas, 2 errores | PuLP ausente; no se declara verde |
| Huellas de matrices antiguas | 375/375 idénticas | Comparación por prueba de variables/cotas/filas/objetivos |
| Pruebas existentes editadas | 0 | Diferencia de bytes contra S9 local |
| Legibilidad | 482 funciones, 0 >40 líneas | AST de `src/planeamiento` |

## Casos de aceptación de S10/S11

- Multinivel con coproductos: una fundición, dos salidas, precedencia, saldo de inventario/caja, horas repartidas. Cuatro instancias infactibles y auditoría independiente de consumo temprano. Reprogramación con recurso fallado, protección de iniciada, cancelación explícita. Grupos completos; terminal única. C39 híbrido carro D1, rechazo de dato de stock/capacidad/receta/coproducto inventado.
- Conflictos: x>=5, x<=3, x<=10 redundante -> núcleo demanda/capacidad, déficit mínimo 2 si solo se amplía límite superior. Si otra causa persiste, déficit no certificado. Límite de solver no se declara infactibilidad. Modelo agregado con falta de material.
- Riesgo: correlación perfecta y marginales iguales -> diferencia cero; matriz no PSD rechazada; sensibilidad con escenario inviable no retorna cero.
- Persistencia: concurrencia de dos hilos, 50 reaperturas y reenvíos, fallo simulado antes del rename conserva snapshot original, proceso que sale abruptamente libera lock. No certifica operación sobre almacenamiento en red o corte eléctrico real.

## Reproducción

Desde la raíz: `PYTHONPATH=src python -m pytest tests/planeamiento -q` con PuLP/CBC. Después `python tools/verificar.py` sin cambios. Confirmar resultados nuevos y antiguos, ejecutar la aceptación HTTP real por roles y revisar datos de A. Los oráculos nuevos usan `backend='pulp'`; nunca reemplazarlo en la compuerta. Solo diagnóstico local (SciPy opcional): copiar el plugin de evidencia a un directorio temporal y usar `PYTHONPATH=src:/ruta/temporal python -m pytest -p diagnostico_s12 tests/planeamiento --ignore=tests/planeamiento/legado/test_calculadora.py --ignore=tests/planeamiento/legado/test_lineas.py -q`. El plugin no pertenece al conjunto oficial. Los resultados reales y comandos quedan en `evidencias/sesion12/`. El código de costos, el esquema C39 y las pruebas de A no se tocaron.
