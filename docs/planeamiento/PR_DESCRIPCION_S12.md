# PR propuesto · codex/B-S12 · no publicado

Delta acumulativo S8–S12 sobre S7/S8/S9 aceptado. Incluye los cambios previos S8/S9 y 35 pruebas nuevas S10/S11, sin editar pruebas heredadas. Ver CIERRE_S10_S12.md para tabla F01–F07 y salvedades. No se toca A, C39, servidor ni N12–N19. No abrir/aceptar PR sin `COMPUERTA: VERDE` según AGENTS.md.

| Etapa | Estado |
|---|---|
| S10 | Ensayo físico multinivel y coproductos, precedencias y continuidad temporal implementados y diagnosticados. C39 real contrastado para carro D1; falta método/datos de transferencias y montaje operativo. |
| S11 | Diagnóstico de conflictos por grupos, déficit por límite, cópula gaussiana, sensibilidad, recuperación y concurrencia probados. Falta CBC y calibración real. |
| S12 | Manual, informe, decisiones, guía, ZIP verificable y registro de tiempos. Pendiente aceptación oficial e integración. |

Pytest diagnóstico: `313 passed`. Oficial local: `67 failed, 246 passed, 2 errors` debido a PuLP ausente en rutas que lo requieren; 35 nuevas (23 pasan sin PuLP, 12 requieren CBC). Consultar salidas completas en evidencias/sesion12. 375 huellas de matrices antiguas iguales, 482 funciones ≤40 líneas, cero pruebas antiguas modificadas. No se garantiza verde en entorno oficial hasta ejecutarlo. No se modificó GitHub.
