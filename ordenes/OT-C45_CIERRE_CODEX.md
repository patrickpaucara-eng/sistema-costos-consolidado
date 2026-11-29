# OT-C45 · Cierre MN 01 + B en el servidor · Codex · 29-nov-2026 · coordinador: Claude
**Base:** `desarrollo/mono`, que ya trae K1–K5 de costos y B S4–S12 de planeamiento con COMPUERTA VERDE.
**Rama:** `codex/C45`. Abre **un PR por tarea** contra `desarrollo/mono`. No unas nada.
**Reasignación (29-nov, Codex sin créditos hasta el miércoles 2-dic):** C45-2 (B en el servidor) y C45-4 (guía del dueño) pasan a la IA de costos dentro de OT-K6. A Codex le quedan C45-1 (EXE, 2-dic) y C45-3 (documentos, 7-dic); si la IA de costos no entregó C45-2 el 4-dic, Codex lo retoma.
**Tarea pesada:** sí. Hazla **en serie y sin preguntar**. Si algo te bloquea, anótalo en el PR y sigue con la siguiente.

Reglas de AGENTS.md (barreras):
- `python tools/verificar.py` debe dar VERDE antes de cada PR.
- Las pantallas solo leen el contrato o la API de B. No recalculan nada.
- No tocar el cálculo: `src/metodos`, `niveles.py`, `procesos.py`, `resultados.py`. Tampoco `src/planeamiento/*`, salvo el import.
- No editar pruebas que ya existen.
- Registra tu tiempo en `docs/entrega/tiempos/codex.csv`.
- Si `gh pr create` falla por GraphQL, usa `gh api` REST.

## C45-1 · EXE con PuLP/CBC (fecha: 2-dic, 12:00)
`tools/windows/build.py` y `requirements-build.txt`:
- Empaqueta `pulp` **con su binario CBC** (`pulp/solverdir/cbc/win/64/cbc.exe` en los `datas` de PyInstaller).
- Empaqueta `src/planeamiento`.
- Empaqueta los libros de `casos/libros` (ensambladora, ensambladora_wip, frenosa, segundo).

`tools/windows/smoke.py` amplía la prueba de humo con tres pasos:
1. Calcular la ensambladora 2025-03 y comprobar el CU de MOTOR_D1 = 8,695.02.
2. Publicar C39 y leerlo con `planeamiento.contrato_a.leer_a`.
3. Resolver con CBC la instancia (e) de V3: caja [1500, 2460, 8440].

Entrega:
- `tools/windows/LEEME.md`: cómo construirlo en Windows, paso a paso.
- El tamaño del EXE.
- La salida del smoke test. Si no tienes Windows, corre el smoke en Linux y deja escrito que el EXE de Windows lo construye el dueño con un solo comando.

## C45-2 · B montado en el servidor de la mono (fecha: 4-dic)
Usa **`planeamiento.api_servidor`** y **`planeamiento.puente.PuenteB`**, que ya existen. No crees otro servidor.

Rutas en `src/reyna_local/__main__.py`:
- `/api/plan/<accion>` para cada acción de `api_servidor.PERMISOS`: diagnostico, gerente, operario, cargar, inicial, evento, aprobar, ajustar, rechazar, rectificar, conciliar, excel, reintentar.
- El anfitrión pasa el `actor`. En local es un solo usuario, con un selector de rol en la barra: Gerente u Operario. Por defecto, Gerente.
- `cargar` toma el **C39 publicado por A** para la empresa y el período elegidos (`reyna_local.c39`) y un PLAN.xlsx que sube el usuario.

Pestaña **Planeamiento** en `web/index.html` (destino nuevo «planeamiento» en la navegación):
- **Vista Gerente** (`vista_gerente`):
  - caja mínima y días en riesgo;
  - compromisos en atraso;
  - propuesta pendiente con su lista de cambios y motivo;
  - botones Aprobar, Rechazar y Ajustar.
- **Vista Operario** (`vista_operario`): elegir recurso y turno, y mostrar qué hacer en lenguaje llano. Si no hay versión aprobada (K4), mostrar «Sin instrucción aprobada».
- **Exportar** Excel (`excel`).

Pruebas nuevas:
- `tests/test_c45_plan_api.py`, sin navegador: cargar el C39 de la ensambladora y un PLAN de prueba (`tests/planeamiento` tiene fixtures), resolver y aprobar.
- `tests/test_c45_plan_chromium.py`, por HTTP real: cargar, ver la propuesta, aprobar como Gerente, y ver la instrucción como Operario.

Actualiza `docs/diagramas/sistema-actual-reyna.html`: la caja Planeamiento queda conectada.

## C45-3 · Documentos de la monografía (fecha: 7-dic)
Usa los exportadores Word que ya existen (OT-C06), con las cifras leídas del contrato y de las evidencias. **No teclees números.**
- `docs/entrega/INFORME_MN01.docx`: el contenido lo entrega la IA de costos en `docs/entrega/contenido/MN01_*.md`. Si aún no está, deja la estructura con marcadores.
- `docs/entrega/INFORME_MN02.docx`: igual, desde `docs/entrega/contenido/MN02_*.md`.
- `docs/entrega/PRESENTACION_MN01.pptx`: 10–12 láminas.
  1. Problema.
  2. Método ABC Oria/Reyna.
  3. Fundamento R1 con su regresión.
  4. ABC contra tradicional (R4).
  5. Componentes y niveles.
  6. Procesos y producto en proceso.
  7. Cotizador C44.
  8. Hacer o comprar.
  9. Contrato A→B (C39).
  10. Limitaciones.
  11. Preguntas.
- `python tools/consolidar_tiempos.py` → `docs/entrega/TIEMPOS.xlsx` (entregable 13).

## C45-4 · Guía de prueba del dueño (fecha: 3-dic, 12:00)
`docs/entrega/GUIA_PRUEBA_DUENO_MN01.md` es **una página por capacidad**: qué abrir, qué teclear, la cifra que debe salir y dónde mirar.

Toma las cifras de las evidencias:
- K_INTEGRACION, K2_INTEGRACION, K3_ROBUSTEZ, K4_VALIDACION y K5_VALIDACION;
- GUIA_PRUEBA_COTIZADOR;
- R1, R4 y ATR.

Al final, una sección de **Planeamiento** basada en C45-2.
