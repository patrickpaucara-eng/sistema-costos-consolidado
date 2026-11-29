# Validación
Oráculos independientes: SERVITEC (aritmética del caso), Frenosa (cuadros de fuente empresarial), P10 y SEM03/05/06/11 de Oria, oráculo de dos niveles. SEM11 respalda parcialmente pedidos especiales; no extrapolar recargos no acreditados. La compuerta de la base integrada fue comunicada VERDE por Claude; no se repite en K6 por reparto de responsabilidades. Las pruebas focales y sus logs acompañan la entrega; no equivalen a aceptación en Windows ni a validación comercial.

## Frenosa julio
| Orden | MD | MOD | CIF | Total | C. unit. | Proyecto pasado | Dif. |
|---|---:|---:|---:|---:|---:|---:|---:|
| OT001 SW50 | 122,328.58 | 35,842.50 | 51,251.88 | 209,422.96 | 5.4860 | 209,149.73 | +273.23 |
| OT002 FRE9000 | 241,377.76 | 41,418.00 | 59,207.66 | 342,003.42 | 7.7659 | 341,687.69 | +315.73 |
| OT003 FRE9002 | 80,286.91 | 2,389.50 | 6,780.46 | 89,456.87 | 5.6593 | 89,438.66 | +18.21 |
| **Total** | 443,993.25 | 79,650.00 | 117,240.00 | **640,883.25** | | 640,276.08 | +607.17 |

Pruebas: `tests/test_segundo_caso.py`, `test_frenosa_julio.py`, `test_regresion_oria.py`, `test_modelo3_oria.py`, `test_r1_fundamento.py`, `test_k1_niveles.py`, `test_procesos.py`, `test_k6a.py` y `test_c45_plan_api.py`. Ver índice de evidencias. Las cifras de Frenosa no acreditan los datos complementarios simulados del libro.
