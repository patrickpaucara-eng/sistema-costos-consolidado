# Contrato A → B
A publica C39-1 a partir del REAL del período 2025-03; capacidad, recetas, stock, tasas, costos y faltantes viajan con huella. B valida y usa esa publicación sin recalcular el costo. El servidor único delega en PuenteB y API B; la propuesta requiere aprobación del gerente antes de instruir al operario. El PLAN de ensayo no autoriza ejecución.

| Bloque | Filas |
|---|---:|
| capacidad | 11 |
| recetas | 57 |
| ordenes_abiertas | 0 |
| stock | 19 |
| tasas | 11 |
| costos_unitarios | 14 |
| faltantes | 2 |

Motor D1 costo completo normal S/ 8695.02. Faltantes explícitos: FUNDICION: coproductos CMP_BLOQUE_ALU, CMP_CULATA_ALU; no hay receta independiente de cada salida; fecha_compromiso: no registrada en el libro. El anexo de conjuntos no sustituye C39 sin acuerdo. Fuente: `tests/datos/c39/ensambladora_2025-03.json`. La prueba con CBC del nuevo anfitrión queda pendiente en el entorno de integración.
