# S8 | Correcciones focalizadas sobre S7 (PR #71)

| Tarea | Estado | Evidencia / límite |
|---|---|---|
| 01 auditoría 12 medidas | Hecho documental/técnico | REVISION_MEDIDAS_S8.md; riesgos externos explícitos |
| 02 reserva | Implementada, prueba diagnóstica | S7 infactible vs S8 factible; saldo independiente; CBC pendiente |
| 03 faltantes C39 | Implementado | No inventa receta ni fecha; no degrada obligación |
| 04 ensambladora | Ensayo con publicación real | No hay OTs abiertas; 3 motores propuestos, no plan histórico ni plan completo de negocio |
| 05 rendimiento | Diagnóstico | 20/50/100 OT, cota de cambios; CBC pendiente |
| 06 adaptador | Implementado y probado en Python | Sin HTTP real ni credenciales; anfitrión conecta |
| 07 vistas | Plantilla y callback | Montaje/navegación pendientes |
| 08 adversariales | Ampliado | Eventos combinados y caja insuficiente; regresión; no matriz exhaustiva de los diez escenarios con A real |
| 09 documentación | Guía e informe técnico | Manual final y cifras del sistema integrado no certificados |
| 10 delta | Empaquetado | Preimágenes, hashes y registro tiempo |

Pruebas locales oficiales: 189 passed, 52 failed, 2 errors (PuLP ausente y fallos derivados). Diagnóstico HiGHS: 241 passed incluyendo 17 nuevas (dos módulos legado excluidos). No se cambian tests heredados. 418 funciones fuente, ninguna >40 líneas. Los estados no óptimos se retienen; no se inventa gap. CBC y compuerta integral pendientes. No merge, no publicación.
