# Consultas procesadas para la IA central

**Estado: no integrar como sistema final.** Solo se trabajó sobre PLANEAMIENTO_PARA_IA.zip y el avance N0. Se avanzó en módulos independientes aun con la compuerta N0 abierta, por autorización del dueño de continuar y anotar observaciones. No se accedió a repositorio ni a internet.

| ID | Prioridad | Hallazgo / evidencia | Decisión propuesta a la IA central |
|---|---|---|---|
| C01 | Crítica | V3 §1b prioriza atraso, (g) exige atraso con multa 10. SciPy reproduce 25 puntual vs 30 tardía. | Elegir objetivo operativo lexicográfico (por defecto vigente) o definir explícitamente cuándo se admite compensar tardanza con utilidad; (g) como prueba alternativa. |
| C02 | Crítica | B3 pide promedio por punto fijo, V3 §1a prohíbe recosteo. | A publica valor/tasa por período y componente, incluyendo costo de venta; B solo balancea unidades. Emulación Marbell queda fixture de prueba. |
| C03 | Crítica | PuLP 2.9.0 ausente; pytest integral falla en colección. SciPy/HiGHS permite probar matrices y soluciones, no certificar CBC. | Proveer rueda offline y ejecutar backend oficial + compuerta adaptada; decidir si se admite SciPy como backend de referencia. |
| C04 | Crítica | JSON SERVITEC carece de fundamento, C39, receta, capacidad certificada y proyección. BOB 17.272727 concuerda 9500/550; PRU 21.590909 ≠ 19.00. | Publicar C39 y ficha R1 versionados. No convertir tasa sobre uso en tasa sobre capacidad sin evidencia. Fecha entrega vive en B. |
| C05 | Alta | Cuadro 15 con préstamo mínimo real: 38k/226k/77k/106k, caja final 769,074. Con desembolsos PDF fijados: 38k/228k/80k/109k, caja final 768,950. | ¿Qué política genera los préstamos del texto? Mantener modo réplica con fijaciones y modo mínimo separado; no alterar regla para forzar coincidencia. |
| C06 | Alta | Marbell cuadro 15 narrativa usa 159k para deuda previa, cuadro 1 y pagos 129k; junio paga 52,440, marzo interés 3,440. Cuadro 15 declara proveedores 30 días, A9 anterior dice 7 días. | Confirmar deuda previa y plazos. En réplica se usaron cifras del cuadro 15 (30 días). |
| C07 | Alta | M1 81,950; PT 7,378.14 y CV 74,571.86. M2 206,740. Utilidad 1,166,325.62 vs objetivo redondeado 1,166,325; cierre activo 4,213,469.45, pasivo+patrimonio igual, usando pagos PDF intactos y CxP −81,950. | Confirmar calendario de pagos del CIF corregido. El resultado cambia si también cambian pagos; libros mensuales no tienen oráculo independiente en PDF (cuadros 14/16/18 anuales). |
| C08 | Alta | Superiora TIR y cuota reproducidas; VAN a CPPC/Ke 1,866,878.30 / 1,814,911.72 con flujos exactos (difiere del texto). | Confirmar tasas de descuento originales; no calibrar tasas para aparentar coincidencia. |
| C09 | Alta | N9 julio −20% no dice qué magnitud; fixture asume ventas reales de ambos productos, producción/compras ejecutadas intactas hasta julio. | Confirmar escenario y oráculo independiente de caja y estados ago–dic. La prueba actual verifica cantidades. |
| C10 | Alta | N8 instancias c/f solo publican resultados, no todos los datos; se reconstruyeron con [SUPUESTO] explícito. | Recuperar datos originales DeepSeek; probar casos exactos. |
| C11 | Alta | Receptor en memoria registra hechos y devuelve solicitud de reprogramación; no invoca solver ni persiste. Compra parcial, correcciones por replay, pagos con caja negativa y avance OT siguen pendientes. | Integrar con MCD/diccionario completo, transacciones idempotentes, reglas de corrección, flujo K4 y versiones. Un hecho real no debe perderse por una restricción de plan. |
| C12 | Alta | MILP agregado y scheduler cercano resuelven matrices separadas; no hay integración de caja, materiales y secuencias en tiempo real; no hay dominancia Marbell N8 (se necesita demanda/stock PT por producto, lotes y asignación de costos externos a la política). | Completar modelo de producción para stock y ventas diferenciados; importar política como fijaciones y probar dominancia con igual costeo, horizonte y objetivo. Medir latencia en tamaños reales. |
| C13 | Alta | N8 deuda vence dentro del horizonte por decisión provisional, no permite deuda terminal. IR por cohortes no integra pérdidas iniciales; IGV base no ajusta descuentos, y no se proyecta pasivo IGV fuera de horizonte. | Definir saldos terminales/aperturas y calendario fiscal. Agregar validación fuerte de cotas M y datos. |
| C14 | Media | N1 usa días inclusivos y promedio simple para cierre MEDIDO con n mínimo y aprobador explícitos; falta política por parámetro y calendario anidado completo. | Confirmar umbrales medidos, condiciones y vigencia intradía; mantener valores provisionales del dueño marcados. |
| C15 | Media | N11 triangular con semilla; dispersión cero reproduce N5 en mismo modo automático. La probabilidad bajo colchón será 0 si financiación ilimitada restaura caja. | Estimar riesgos con límites reales y reportar también caja antes de financiar e infactibilidades; falta integrar estocástico de A. |
| C16 | Alta | MCD/diccionario PRES completos no vienen; DBD y MCD entregados son resumen trazado, no esquema físico aprobado. | Aportar originales y revisar cada atributo, clave y cardinalidad. No crear nuevas entidades por conveniencia. |
| C17 | Media | Servidor/HTML local demostrativos; no auth ni persistencia. EXE no construido ni probado en Windows; piezas MN1 26–29/31–32 requieren fuentes fuera del ZIP. | Integrar en rutas src/tests/docs definidas por coordinador. Ejecutar build y pruebas navegador/Windows en entorno real. |

## Recomendación de integración
1. Resolver C01–C04; aprovisionar PuLP. Ejecutar pruebas en Python 3.11 y compuerta histórica adaptada sin perder expectativas.
2. Integrar contratos y entidades reales antes de habilitar optimización operativa. Usar fixtures separados; no incorporar Marbell como política general.
3. Cerrar C05–C10 con oráculos, luego C11–C15 con pruebas extremo a extremo (hecho → versión → confirmación → programación → estados).
4. Emitir versión aprobada únicamente cuando el coordinador confirme todas las compuertas.

## Actualización sesión 3 (no elimina consultas originales)
- C03: mitigación CBC vía CasADi + SciPy; ambos superan a–g y dominancia fixture; PuLP oficial sigue ausente. H52.
- C04: C38 original pasa, hash de archivo separado de sello; C39 y R1 siguen ausentes. H60.
- C09: reproyección de caja y libros disponible con historia preservada; resultado sigue supuesto, sin oráculo independiente. H57.
- C11: entregas parciales, pagos negativos, snapshot, revisiones y K4 probados; falta adaptador real, corrección/replay, seguridad y MCD. H58–H59/H63.
- C12: matriz integrada de turnos/agregado y dominancia Marbell fixture probadas, sin capacidad real; queda caja y material por slot, generalización y líneas PRES. H55–H56.
- C13: cotas derivadas, pérdidas de apertura y pasivos terminales probados; descuento IGV y valor futuro de deuda no cerrados. H53–H54.
- C15: riesgo con crédito limitado y cuantiles condicionados; parámetros de sensibilidad no calibrados. H62.
- C17: XLSX técnico de entrada/salida general probado; falta servidor persistente y seguridad/EXE. H61.
- C01, C02, C05–C08, C10, C14, C16: mantienen su alcance original.

Calificar medidas H52–H63 individualmente en `REVISION_MEDIDAS_SESION3.md`.

## Actualización sesión 4 — prevalece sobre descripciones previas
- C04: R1 **sí está como código** en `fuentes/contrato_A/fundamento.py`. El JSON C38 carece de la ficha calculada; C39 a cargo de Claude; no inferir tasa PRU 19. Marcador [SUPUESTO: falta C39]. M40.
- C03/N0: nombres y máquinas V3 explícitos; 34 pruebas sin solver pasan. PuLP y revisión íntegra de equivalencias V2/V3 pendientes. M41.
- C05–C07: tres políticas separadas con 12 conciliaciones; variante CIF incurrido a 30 días es supuesto verificable, no reemplaza oráculo PDF; balance final verificado por cada rubro. M42–M43.
- C11/C12: replay de rectificación, reconstrucción del modelo, flujos de matriz y vistas PRES conectados; queda adaptador C39, detalle intra-slot y restricciones reales. M44–M45.
- C17: servidor conectado al coordinador y exportación de versiones probados; EXE no probado en Windows. M46.
- N5/N10: balance genérico disponible si A/B entrega partidas completas; sin ellas se declara la salvedad. M47.
- Publicación: la base solicitada no se resuelve en GitHub (404); no se creó rama desde otra base. M48.

### Actualización S5 (29-nov-2026)
Repositorio correcto `sistema-costos-consolidado`. Rama `codex/B-S5` creada desde `desarrollo/planeamiento-b`, sin publicación. C1–C10 y sus evidencias en `PR_DESCRIPCION_S5.md`. No se requiere decisión para adaptar datos sintéticos C9/C10; no se deben tomar como contrato A. Claude conserva C39 y corre la compuerta con PuLP/CBC. La documentación histórica sobre servidor/EXE y CasADi ya no describe el producto S5.
