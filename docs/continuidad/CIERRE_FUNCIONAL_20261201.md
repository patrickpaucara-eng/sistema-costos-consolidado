# Punto de continuidad REYNA — 01/12/2026

Esta rama parte del histórico Claude 2638ef847cadb233bc0a02e1871e15b2274666c0. Es un registro de recuperación, no una publicación del árbol V4 completo ni una fusión a desarrollo/mono o main.

## Respaldo verificable local
- V4 base: 0d6de88ed4b54ff96a0800a51ee3b896781fb118.
- SHA256 del ZIP V4: d2d710b94d70623d61c59360080212890b5ba570fc0e94540aae269240b1f51b.
- Rama Git local cierre/p4-respaldo-20261201: a75deb44a0f568182160d6d16f6e72b2f5ed23df (nueve parches P4; no incluye binario ni JSONL recuperado en Windows).
- Rama Git local cierre/usabilidad-mn01-mn02-20261201: f2f47e8d3147ad3d41750a073181e9b6f3ebfa20.
- REYNA_CIERRE_FUNCIONAL_DELTA.bundle: SHA256 6dd2d2032443d1de3fa35f0294c2cd6e4edd2891c6d557fccd7912e37a1ccb5d; requiere el commit V4. git bundle verify aprobado.
- EXE P4 ZIP (en equipo del dueño): f52493900c694dc5117c729532e1d9ef456f950244965914c76ede2f3be1baf2. Autopruebas Windows aprobadas; dueño confirma apertura.
- JSONL original: blob 52b46f6190f3f3713d40a29ef552ea96e47a9fb6; verificado en Windows.
- Exportación original de Claude: SHA256 ffb6de838050a172d13ffca35b7c5a75fba949255889d438aad74e6150d8615b; 807 mensajes del usuario y 807 del asistente. Preservada localmente, no publicada aquí; referencias a adjuntos no equivalen a sus bytes.

## Estado y criterios
P5 + focal: 1486 aprobaciones, 3 fallos, 2 omitidas, 1 XFAIL de 1492 registros consolidados; no es compuerta verde ni corrida conjunta. C04/C05 permanecen abiertos. Tres giros y ocho escenarios pasaron P1. El HTML autónomo es de consulta: no recalcula por sí mismo.
Matriz local: A=13/17 MN01, B=10/17 MN02, I=3.5/4 integración; entrega documental preparación 8/13 cada mono. Índice interno (80% funcionalidad y 20% preparación): MN01 73.48%, MN02 59.37%; sistema 26.5/38=69.74%. No es nota ni índice histórico 16/18.
Nuevo candidato: 3 grupos de navegación, 7 destinos, 27 rutas; DuPont desde estados conciliados, cédula Excel, abstención ante denominadores inválidos; 12 pruebas focalizadas Linux aprobadas. Dos recorridos Chromium bloqueados por política HTTP del entorno antes de cargar. No recompilado en Windows.
Pendientes prioritarios: 12 meses + tres años, forecast trimestral, comparación real/presupuesto, NIIF18 y conclusión DuPont, HTML offline, recorrido de un mes, 13 entregables por mono. No ampliar a ERP, seguridad empresarial o escalabilidad; mantener P4, M34 y R-50, S14 apagado, no cambiar oráculos congelados.
Para retomar, importar el bundle incremental en el repositorio local que contiene V4. No aplicar los cambios sobre la rama histórica como si fuera V4. La matriz completa, evidencias y pruebas están en docs/entrega/cierre_funcional/ del candidato local.
