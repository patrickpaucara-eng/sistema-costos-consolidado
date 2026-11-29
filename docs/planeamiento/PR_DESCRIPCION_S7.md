# S7 — preparación de MN 02 para integración

Base de distribución acumulativa: `822cee6` (S5 + parche coordinador); alternativamente S6 cierre ya aplicado y confirmado sin cambios en los archivos afectados. S7 fue autorizado por el dueño como continuación de MN 02, no como ampliación de certificación industrial. No toca A, su esquema C39, pruebas de A ni servidor/EXE; no inicia N12–N19. No se ha publicado un PR.

| Tarea | Estado | Evidencia / aceptación pendiente |
|---|---|---|
| S7-01 Auditoría | Hecho local, salvedad CBC | 388 funciones ≤40 líneas, sin `;` separador; pruebas anteriores intactas; control de concurrencia CAS, recuperación y replay. |
| S7-02 Frontera A–B | Implementado con fixture | PuenteB recibe publicación + PLAN, huella, cadena de hechos y rectificación. Contrato real y mapeo A por verificar. |
| S7-03 Horizontes | Implementado con salvedad | Calendario contiguo, techo mensual, plazos en días y reservas conservadoras por slot. 4 combinaciones enumeradas a mano; CBC pendiente. No equivale a optimización exacta del calendario financiero intra-slot. |
| S7-04 Hechos adversariales | Probado parcialmente | CAS de dos escritores, interrupción tras persistencia, duplicados, obsolescencia, camión + parada (CBC pendiente). Se mantienen C10 S5/S6. No se han ejecutado todos los nueve escenarios propuestos inicialmente. |
| S7-05 Conciliación | Hecho local, salvedad | Valida ingresos y gastos brutos contra óptimo, separados de caja; plazos explícitos y compra con oferta. Contabilidad real depende de A/PLAN. |
| S7-06 API servidor único | Hecho local, salvedad | PuenteB sin HTTP, datos gerente/operario, exportación desde snapshot, actor del anfitrión. Falta cableado y pruebas del servidor único. |
| S7-07 Casos diversos | Parcial de aceptación | Ensambladora sintética, taller, comercio y servicios; oráculos CBC preparados. No se certifican todos los rubros. |
| S7-08 E2E | Implementado, pendiente CBC | Carga, aprobación, cambio stock, infactibilidad, rectificación, nueva aprobación y exportación; fixture jamás emite instrucciones. |
| S7-09 Documentación | Hecho | Guía, manual breve, matriz de decisiones y pendientes; no pretende sustituir los documentos oficiales de Oria. |
| S7-10 Paquete | Hecho local | Delta acumulativo con preimágenes S5/S6, hashes, tiempos y prueba de aplicación sintética. |

## Ejecución real
`PYTHONPATH=src python -m pytest tests/planeamiento -q --continue-on-collection-errors`: **177 passed, 47 failed, 2 errors**. Base S6 repetida: 157 passed, 41 failed, 2 errors. Veinte controles nuevos pasan; seis nuevos requieren PuLP/CBC. Mismos IDs de fallos anteriores; las salidas no certifican que todo fallo futuro sea solo dependencia. La invocación oficial sin `--continue-on-collection-errors` se detiene en 2 errores de importación por PuLP. No hay compuerta verde ni sustitución de solver. Ver `evidencias/sesion7/`.

## Aceptación obligatoria (Claude)
1. Aplicar sobre rama nueva limpia; leer guía y decisiones. Revisar diff limitado a B y fila de tiempos.
2. `PYTHONPATH=src python -m pytest tests/planeamiento -q` con PuLP/CBC real. Revisar C8 ≤10 s; nuevas pruebas de reserva, desagregación, combinación de hechos, puente, comercio y servicios.
3. Probar C39 real y políticas PLAN autorizadas, contrastar con A (sin recostear). Probar el servidor único y retención de instrucciones, incluida identidad de empresa.
4. `python tools/verificar.py` hasta COMPUERTA: VERDE. Corregir los defectos que aparezcan antes de merge. Este paquete no certifica un porcentaje global.
