# Aplicación y uso (S13–S19)

1. En una rama de trabajo `codex/…` limpia cuyo HEAD sea exactamente `ba48488`, descomprimir el delta fuera del repositorio y ejecutar `python <zip-extraido>/APLICAR_S18.py <repo>`. No aplica sobre `desarrollo/mono` ni sobre preimágenes distintas. No crea commits ni PR.
2. Ejecutar `python -m pytest tests/planeamiento -q` con `PYTHONPATH=src`, PuLP/CBC y las dependencias existentes; ejecutar `python tools/verificar.py` en el árbol integrado. Revisar las pruebas nuevas y el informe; no sustituir CBC. S14 se conserva apagado por defecto.
3. Abrir `docs/planeamiento/evidencias/sesion18/MARBELL_CEDULAS.xlsx`: ventas, producción, compras, consumo, MOD, CIF, gastos, caja, ER y balance; los dos puentes reconstruyen el PDF sin contabilizarlo. Regenerar mediante `python tools/planeamiento/evidencia_mn02.py docs/planeamiento/evidencias/sesion18 --capitulo docs/entrega/contenido/MN02_5_validacion.md`.
4. Llenar `PLANTILLA_PROVEEDOR.xlsx` según C39-1. META debe tener período AAAA-MM real, no el marcador. Columnas numéricas admiten números Excel o texto JSON, `pendiente_h` es objeto JSON. Usar `planeamiento.plan_proveedor.escribir_plan` para las políticas complementarias. Los datos genéricos sin desglose quedan no publicados. C39 no se cambia.
5. Ejecución independiente de demostración (desde raíz, no es instrucción real):

```
python tools/planeamiento/plan_cli.py --estado sesion.json cargar --proveedor excel PROVEEDOR.xlsx --plan PLAN.xlsx
python tools/planeamiento/plan_cli.py --estado sesion.json resolver
python tools/planeamiento/plan_cli.py --estado sesion.json aprobar V-0 --actor GERENTE
python tools/planeamiento/plan_cli.py --estado sesion.json evento HECHO.json
python tools/planeamiento/plan_cli.py --estado sesion.json aprobar V-1 --actor GERENTE
python tools/planeamiento/plan_cli.py --estado sesion.json exportar SALIDA.xlsx
```

El hecho que cambia la proyección incluye `hecho` y `publicacion` producida por `puente.paquete_publicacion` con el C39, PLAN actualizado, huella anterior y huella A+PLAN anterior. No se deduce costo o impacto de una descripción de evento. El CLI es anfitrión de ensayo, no una interfaz productiva autenticada. Los seis capítulos de `docs/entrega/contenido/MN02_*.md` se pasan a Word por el coordinador; no se crea otro mapa ni servidor.

## Revisión final: presupuesto maestro y PLAN común

Ejecutar desde la raíz del repositorio integrado, con PuLP/CBC instalado:

```
python tools/planeamiento/certificar_cbc.py
```

Corre las 25 pruebas originales S13–S18 y las cuatro de esta revisión, mide el taller 20 OT/3 niveles/48 turnos (límite 10 s), compara S14 apagado/activado y regenera las evidencias y MN02_5. Por defecto usa una copia temporal de `casos/libros/ensambladora.xlsx` y el motor A existente para obtener `resultados.construir(..., periodo='2025-03', sintesis='REAL')`. Alternativamente, `--resultado-a <publicación REAL completa.json>` evita recalcular A. La huella C39 debe ser la del caso de marzo. No modificar A para adaptar la prueba. Después, `python tools/verificar.py`. S14 permanece apagado hasta autorización expresa.

**PLAN compartido para la pestaña Planeamiento y guía del dueño:** `docs/planeamiento/PLAN_ENSAMBLADORA_PRUEBA.xlsx`. Usar C39 2025-03 del caso de ensambladora; es demanda didáctica de 1 CARRO_D1 (20-mar), 1 CARRO_D2 (25-mar), 1 MOTOTAXI_D1 (31-mar). Precios de venta supuestos S/30,000, 30,000 y 16,000. Los componentes sin stock se abastecen por ofertas supuestas a los valores completos publicados; no se cambia C39 ni se fabrican internamente con S14 apagado. Caja inicial 50,000; mínimo 500; impuestos cero como hipótesis didáctica. Los tres pedidos se programan en marzo; no son pedidos aceptados reales, ni instrucciones operativas.

Oráculos diagnósticos: ventas 76,000.00; costo de ventas 54,421.291023; utilidad 21,578.708977; compras 35,560.837673; pagos 38,060.837673; caja final 87,939.162327. Las tres fuentes C39 producen la misma solución económica e inventarios. El `ENSAMBLADORA_CEDULAS.xlsx` incluido está generado con el bloque C39 publicado: **no contiene aún el desglose monetario REAL MD/MOD/CIF**; falta el objeto completo de A en este entorno. `certificar_cbc.py` lo obtiene en el árbol integrado y regenera ese Excel. Los elementos se distribuyen proporcionalmente a la suma de MD, MOD y CIF de las OT REAL del producto y mes (no promedio simple de porcentajes), sobre el costo publicado utilizado por B; no se recalcula el costeo. Sin desglose completo, se registra faltante. El balance y gasto operativo separado requieren sus propios datos y no se inventan.

Marbell: consultar las dos series de caja en la misma cédula; 768,950.44 corresponde exclusivamente a cuadro 15 PDF; 769,073.94 a la regla automática con el mismo calendario de pagos. M-1, M-2 y M-3 rechazada están en CIF/CONCILIACION y MN02_5.
