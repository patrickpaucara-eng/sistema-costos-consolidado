# Adenda documental al MCD congelado — INV_PROCESO

**Fecha de documentación:** 29-nov-2026. **Autorización:** coordinador Claude, K2-1 (incorporación de IPR_CAN e IPR_AVA; ver `docs/entrega/evidencias/K2_INTEGRACION.md`) y K6-1 (`ORDEN_K6_SERIE.md`, 29-nov-2026: apertura documentada del período inmediatamente anterior). El registro K2 no contiene fecha de aprobación independiente de esa entrega; no se inventa. Esta adenda formaliza la entidad ya existente y no autoriza tablas, campos, migraciones o nuevas reglas. No se encontró un MCD de costos congelado único; `docs/metodologia/LECTURA_MCD.md` es lectura metodológica y `docs/planeamiento/MCD_B.md` pertenece a B.

**Significado:** saldo valorizado de producción en proceso al cierre de un período para un objeto y elemento de costo; en apertura, fila de origen valorizado del período inmediatamente anterior. Pertenece al parque de datos, no a un catálogo ni a producción terminada. Grano: una fila por período, objeto, empresa y elemento. Clave primaria compuesta según `reyna_local.motor_espejo.claves_primarias_dbd()`: `(IPR_PER, IPR_OBJ, IPR_EMP, IPR_ELE)`.

| Atributo existente | Semántica y dominio |
|---|---|
| IPR_PER | Código de período AAAA-MM; cierre o mes inmediatamente anterior al primero para apertura autorizada. |
| IPR_OBJ | Referencia al objeto de costo existente; en apertura debe corresponder al primer período de actividad, no a una orden futura. |
| IPR_EMP | Empresa propietaria del saldo. |
| IPR_ELE | Elemento de costo productivo admitido por el motor (dominio PROD_BASE). |
| IPR_VAL | Importe valorizado de ese elemento; finito, no negativo, moneda del libro. |
| IPR_CAN | Unidades físicas en proceso; finitas y no negativas; se repiten iguales por elemento, **no** se suman entre filas. |
| IPR_AVA | Avance del elemento, proporción entre 0 y 1. Apertura exige cantidad, avance e importe explícitos. |

**Relaciones conceptuales:** EMPRESA 1:N INV_PROCESO; OBJETO 1:N INV_PROCESO (mismo ámbito de empresa); PERIODO 1:N INV_PROCESO para los cierres ordinarios; para apertura, la referencia temporal puede ser el mes inmediatamente anterior que no tiene fila PERIODO, excepción autorizada, no un período ficticio. ELEMENTO/dominio de costo 1:N INV_PROCESO: no se crea una entidad física distinta. El cierre valorizado se relaciona con el siguiente período del proceso por continuidad del producto; el motor conserva trazas por objeto y elemento, sin mezclar empresas. No se presupone una FK física adicional.

**Invariantes:** unicidad de clave; cantidad común por objeto/empresa/período; avance por elemento; importe sin unidades positivas no procede en apertura; conservación del flujo físico y monetario. El saldo se arrastra por promedio ponderado, único método operativo. La apertura aporta costo inicial sin fabricar T18 ni duplicar kardex; trazabilidad `APERTURA_DOCUMENTADA`. Los libros históricos sin cantidades/avances conservan su alcance previo; no se interpreta importe aislado como apertura nueva. R-50 permanece vigente.

**Comprobación:** `tests/test_k6a.py` verifica apertura y conservación multiperíodo contra `procesos.py`; `tests/test_k2_wip.py` y `tests/test_k5_resistencia.py` cubren WIP y validaciones. No modifica código ni DBD.
