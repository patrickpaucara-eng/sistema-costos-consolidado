# Diseño de los módulos Futuro y Aprendizaje: flujo, vistas y justificación (28-nov-2026)

Estado: **propuesta**. Se basa en la crítica de DeepSeek (capas 0–7), revisada contra el código, y en las correcciones de esta semana (R1 ficha de fundamento, R4 ABC frente a tradicional, atributos con credibilidad, C41-5 método vigente).

## 1. Principio rector (Tino + realidad imperfecta)
- **Un dato, una pregunta.** Cada pantalla responde una pregunta de decisión. El **gerente** ve el dominio de información (qué pasará, qué decido). El **técnico** ve la inteligencia (con qué método, con cuánta evidencia, cuándo deja de servir).
- **Configuración, no programación** (Tino, TECNIA 26(1), Fig. 2: la implantación es «configuración paramétrica»). Umbrales, k de credibilidad, horizonte y métodos candidatos son parámetros con vigencia.
- **Pocos datos y honestidad.** Una PYME tiene entre 8 y 24 meses de historia. Se usan métodos simples con selección medida fuera de muestra. El sistema dice cuándo no le gana a lo ingenuo (C41).

## 2. Revisión de la crítica de DeepSeek (qué es de A, qué es de B, qué está mal)

| Nodo de DeepSeek | Veredicto | Va a |
|---|---|---|
| Calibración con n ≥ 3 «rota» | **Correcto.** Con n = 3 la MAD no es robusta | A · Aprendizaje: credibilidad n/(n+k) en lugar de un umbral de corte; se propone desde n ≥ 6 con validación móvil (rolling-origin) |
| Motivo humano sin estructura | **Correcto** | A · Aprendizaje: lista de motivos fija + medición de lo que el humano corrige al modelo |
| Champion/challenger «pendiente» | **Incorrecto:** C41-5 ya lo hace (vigente = menor WAPE, se reevalúa en cada cierre) | A · Futuro: se muestra como tal |
| Monte Carlo «pendiente» | **Incorrecto en parte:** ya existen 2,000 simulaciones. Es cierto que perturban factores sin dependencia entre ellos | A · Futuro: factor común de mercado (correlación simple) y declararlo; la cópula, después |
| Contratos «0 %» | **Incorrecto:** `contrato.py` valida la estructura; existen sello y registro de aprendizaje | A · técnico: se muestra la versión del contrato y el sello |
| Registro inmutable | **Correcto en parte** | A · Aprendizaje: registro solo de agregado, con «reemplaza a» (sin reescribir) |
| Descomposición de la variación | **Correcto** que falta en la pantalla. Método **clásico** (precio, cantidad o eficiencia, mezcla, volumen, capacidad; Horngren, R42), no Shapley | A · Futuro / Costos |
| Qué pasa si (contrafactual) | Existe el Laboratorio sobre copia; falta que sea simple | A · Futuro |
| Elastic net, MinT, cópula, ensembles, GBM | **Excesivo para n = 8–24** | Fuera; se reevalúa con más de 36 meses |
| Pricing dinámico y elasticidad | **Es de B** (decisión comercial con demanda) | B · Decidir con la calculadora |
| Mezcla óptima y producir o tercerizar con capacidad real | **Es de B** (la calculadora tiene capacidad y caja) | B |
| Pruebas de estrés (proveedor quiebra, inflación +20 %) | **Es de B** (efecto en caja) | B · N11 Monte Carlo |
| Reconciliación jerárquica | Consolidación: posterior | B / síntesis |
| «30 años» | Nunca se afirmó | — |

## 3. FUTURO: pregunta «¿qué va a pasar con mi costo y mi margen, y cuánto confío?»

**Flujo:**
1. Historia REAL sellada.
2. Candidatos: proyección del sistema (granular por recurso y criterio), último valor, promedio de 3 meses; ETS cuando n ≥ 24.
3. Evaluación con validación móvil: MAE, WAPE y sesgo.
4. **Método vigente** = el de menor WAPE (C41-5).
5. Proyección con **intervalo calibrado con los errores reales** (C42-2), informando la cobertura medida (PICP).
6. Explicación de la diferencia entre el mes proyectado y el actual: precio, cantidad, mezcla, eficiencia y capacidad.
7. Se publica en el contrato: **tasas proyectadas por actividad** (C39 → B).
8. Al cerrar el mes, el real frente a lo proyectado vuelve al paso 3.

**Vista del gerente (una pantalla):**
- Costo y margen de los próximos 3–6 meses: una cifra con su rango y un semáforo de confianza.
- «Qué lo mueve»: los 3 factores con mayor efecto (descomposición clásica).
- Aviso honesto: «hoy el pronóstico del sistema no supera a repetir el último mes; uso ese».
- Botón «Qué pasa si…» con 3 palancas: precio de un recurso, volumen y eficiencia de una actividad.

**Vista del técnico:**
- Tabla de métodos con MAE/WAPE/sesgo, n y la cobertura del intervalo.
- Supuestos y versión del contrato.
- Laboratorio sobre una copia.

## 4. APRENDIZAJE: pregunta «¿qué aprendió el sistema y lo aplico?»

**Qué aprende** (todo con la misma regla: **valor del libro o de ingeniería mezclado con la historia**, con peso w = n/(n+k)):
1. Estándares de material: consumo y merma.
2. Recetas y atributos: horas por actividad.
3. Proporcionalidad del criterio de reparto (ficha R1, Oria SEM 03).
4. Método de proyección vigente.

**Flujo:**
1. Cierre del mes.
2. Recalcular los candidatos.
3. Proponer solo si mejora el error fuera de muestra y n ≥ 6.
4. **Bandeja de propuestas del gerente** (K4: aceptar, rechazar o posponer, con motivo de lista).
5. Registro solo de agregado.
6. Vigencia desde el mes siguiente.
7. Se mide si las propuestas aceptadas mejoraron la precisión y cuánto corrige el humano al modelo.

**Vista del gerente:**
- Bandeja: qué cambia, en cuánto cambia el costo, la evidencia en una línea y el riesgo.
- Motivos posibles: evento conocido, error de dato, decisión estratégica, desconfianza, otro.
- Dos indicadores: precisión del mes frente al anterior y % de propuestas aceptadas que mejoraron.

**Vista del técnico:**
- Por cada cosa aprendida: n, w, error del libro frente al aprendido, atípicos, regla aplicada y la historia de versiones.

## 5. Por qué este modelo y no uno más complejo
- **Pocos datos:** con 8–24 observaciones, los modelos complejos se sobreajustan. En las competencias de pronóstico M3 y M4, los métodos simples y su selección o combinación compiten con los complejos (literatura general; hay que citar la fuente exacta antes de ponerlo en la monografía).
- **Credibilidad (Bühlmann):** permite empezar con el conocimiento del libro o de ingeniería y pasar de forma gradual a la historia, sin un umbral de corte arbitrario.
- **Validación móvil:** es la forma estándar de medir un pronóstico sin hacer trampa con datos futuros.
- **Explicación clásica de la variación:** es la que enseña la cátedra (Horngren/Oria) y la que entiende un gerente.
- **El humano decide (K4):** el sistema propone, mide y aprende también de las correcciones humanas.
