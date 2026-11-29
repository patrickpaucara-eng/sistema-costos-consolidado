# Planeamiento (B, MN 02): paquete para una IA sin contexto (29-nov-2026)

Construyes el **sistema de planeamiento B**. No tienes acceso al repositorio, así que todo lo necesario está aquí. Trabajas **en serie**: una pieza a la vez, cada una con su prueba en verde. Al final de cada sesión devuelves un ZIP; Claude (el coordinador) lo integra y corre la compuerta.

## 1. Orden de autoridad (si dos documentos se contradicen, manda el de más arriba)
1. `diseno/B_MODELO_CONSOLIDADO_V3.md`. Lee primero las secciones 1a (entidades), 1c (**tiempo real**) y 1b (contaminación por los ejercicios).
2. `diseno/B_ENTIDADES_PRES.md`: **las únicas entidades permitidas**. No crees entidades por conveniencia. Los valores de arranque son datos con vigencia.
3. `diseno/B_V2_2_DECISIONES.md` y `diseno/B_V2_1_DECISIONES_ATAQUE.md`: oráculos, anomalías de Marbell, instancias.
4. `diseno/B_PLAN_V2_RESPUESTA_CRITICA.md`: orden N0–N11 (su modelo de datos queda **reemplazado** por el punto 2).
5. `diseno/DECISIONES_METODOLOGICAS.md` (M1–M33) y `diseno/COSTEO_POR_COMPONENTES.md` (lo que A publicará por componente).
6. `piezas/`: el prototipo existente (61 pruebas). Su modelo de líneas se adapta a las entidades del punto 2.

Visual: `mapa/mapa-sistema.html` → pestañas «Planeamiento (B)» y «Frontera A ↔ B».

## 2. Lo que no se negocia
- **Misión:** entregar la programación de los recursos comprometidos para cumplir los objetivos. Los presupuestos son **vistas** (síntesis) del plan.
- **Tiempo real:** cada evento que toca una restricción vuelve a resolver el horizonte cercano (0–48 h, por turno) en segundos; el lejano, cada noche o ante eventos grandes. Se penaliza cambiar lo ya comunicado. Al inicio, el gerente confirma cada ajuste (autonomía K4).
- **Prioridades del objetivo:** 1° compromisos y caja mínima; 2° atraso y multa; 3° utilidad. Aportes y dividendos nunca entran al objetivo.
- **B no recalcula costos:** los lee de A por el contrato (`contrato_A/`: ficha de tasas, atributos, resultado de ejemplo). Del sistema de costos se lee la **compra**, no el consumo, para la caja.
- **Marbell y Superiora son pruebas, no diseño.** Sus números se reproducen; sus simplificaciones no son reglas.
- **No inventes cifras ni fuentes.** Si falta un dato, usa un parámetro marcado `[SUPUESTO]`.

## 3. Orden de trabajo
- N0–N11, según V2 con las correcciones de V3.
- Cada pieza cierra con su oráculo **mes por mes** (Marbell, cuadros 8–18; Superiora, cuadros 4–8) o con las instancias (a)–(g) del V3, resueltas a mano.
- `oraculos/*.txt` son los textos de los PDF.
- **N7 (lector de A) espera C39:** mientras tanto, usa lo que trae `segundo_2025-08_REAL.json` y marca lo que falte como `[SUPUESTO: falta C39]`.

## 4. Decisiones del dueño aún pendientes (usa estos valores y márcalos `[PENDIENTE DUEÑO]`)

| Tema | Valor provisional |
|---|---|
| Dónde vive la programación por recurso y período | Atributos de recurso y período en COMPROMISO, con un compromiso por actividad |
| Período base | Turno ≤ 48 h · día ≤ 2 semanas · semana ≤ 3 meses · mes después |
| Arrastre de pérdidas por defecto | Sistema A (100 %, 4 años) |
| Margen de equivalencia y umbral de desviación | 5 % y 10 % |

## 5. Entrega de cada sesión
Devuelve `B_SESION_<fecha>_<pieza>.zip` con:
- `planeamiento/` y `tests/planeamiento/`;
- la salida de `pytest -q`;
- `BITACORA_B.md`, con lo hecho, las inconsistencias y un apartado «Cómo retomar»;
- `DECISIONES_METODOLOGICAS.md`, si tomaste decisiones (numera desde M40).

Si te cortas a mitad de una pieza, entrega lo que tengas marcado **INCOMPLETO**.

**Entorno:** Python 3.11+, `pulp==2.9.0` (trae CBC), `openpyxl`, `pytest`. Sin internet en tiempo de ejecución.
