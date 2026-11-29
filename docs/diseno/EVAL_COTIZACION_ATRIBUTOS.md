# Evaluación: «Modelo de cotización inteligente v4» (DeepSeek, 28-nov) frente a nuestro sistema
**Veredicto:** la **idea central es correcta y coincide con lo nuestro**: cotizar a partir de **atributos que el cliente o el técnico sí conocen** (área, luz, material, inspección), no adivinando actividades. Las **cifras son inventadas**: las 142 OT, el MAPE de 6.8 % y los SHAP de un «caso demostrativo». No se usan como hechos.

| Afirmación | Veredicto | Por qué |
|---|---|---|
| «El ABC tradicional no escala; el sistema no necesita conocer las actividades» | **Exagerada** | Su propia tabla de costo vuelve a las actividades (horas de soldadura, END, pasivado). Además, las actividades son imprescindibles para el **costo real** (MN 01) y para **programar capacidad** (MN 02). Lo correcto es: atributos → **horas por actividad** (receta) → tasas ABC. Eso es lo que ya hace nuestra receta de familia |
| Atributos observables, sin imputar los faltantes, y el faltante ensancha el intervalo | **Válida, adoptar** | Coincide con E33 (cada dato con «quién lo sabe») y con «falta dato ≠ 0» |
| Material determinístico (kg × precio del mes) separado de la conversión aprendida | **Válida, adoptar** | Evita contar dos veces la volatilidad del precio. Nuestro motor ya separa el material por kardex |
| LightGBM cuantílico + SHAP con 142 OT | **No para nosotros** | SERVITEC tiene unas 16 OT y 2 productos. Su propia tabla muestra que la regresión lineal (9.4 %) no es significativamente peor. Con pocos datos, lo lineal es lo correcto. Requiere un científico de datos |
| Intervalos P10/P90 con **cobertura medida** (PICP) y «conformal prediction» | **Válida, barata** | Se puede hacer sin ML: con los residuos fuera de muestra de la receta lineal, el intervalo es el cuantil de esos errores. Mide cuántos reales caen dentro. Complementa C41 |
| Aviso de **extrapolación** cuando un atributo sale del rango histórico | **Válida, barata** | Ya está declarado como límite («lineal dentro del rango observado»); falta el aviso automático por pedido |
| Registrar quién cotizó, supuestos y ajuste manual para medir el **sesgo humano** | **Válida** | Encaja con el aprendizaje (C) y con K4 |
| Comparar siempre contra un baseline | **Válida, ya hecho** | C41-1/C41-5 |
| **Cold start** con intervalos amplios | **Válida** | Es nuestro nivel de suficiencia; y E48 (cotizar por actividades el día 1) |
| Horizonte de 6 a 24 meses, prerequisito: costeo real por OT | **Válida** | Nuestro sistema ya costea por OT: es exactamente su «Fase 0» |

## Qué adoptar y cuándo
- **Antes del 6-dic (pequeño, si hay tiempo):** aviso de extrapolación en el Pedido cuando un parámetro esté fuera del rango observado de la familia.
- **Después de la MN 01 (E48 c + C42):**
  1. **Familias propuestas desde la historia:** agrupar órdenes terminadas por producto y atributos; proponer la receta lineal; el dueño confirma.
  2. **Intervalo por residuos con cobertura medida (PICP)**, reemplazando el supuesto de independencia.
  3. **Registro del cotizador:** quién cotizó, ajuste manual y motivo.
- **No adoptar:** GBM, SHAP, BIM, GNN, datos sintéticos (el propio documento los descarta a esta escala).
