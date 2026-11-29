# OT-C43 · Pantallas de cierre de A (R2, R3, R5, E52, E53) — Codex o agente

Base: `docs/diseno/PROPUESTA_CIERRE_A.md`. Solo pantalla (`index.html`) y su E2E; **no recalcular**: todo sale del contrato (`resultado.fundamento`, R1) y de `/api/pedido/cotizar` (atributos, PR #68).

1. **R2 · Ficha en la orden:** en Órdenes/Ruta, por actividad: tasa, base (capacidad práctica o uso, con aviso), ocio, relevancia, nivel de proporcionalidad con n/R²/R² ajustado o su `motivo`; por material: libro vs aprendido y por qué. E2E: SERVITEC 2025-08 muestra «Pruebas 19.00 · capacidad 200 h · ocio 24 h» y «Bobinado … sobre uso (falta capacidad)».
2. **R3 · Cotizador:** (a) si hay `familias_atributos`, pedir atributos (kW, polos, fases…) y mostrar por línea «ingeniería X % · historia Y % (n, k)», R² y avisos de extrapolación; (b) escenarios de capacidad: piso (variable + fijos específicos), costo completo ABC y, si faltan horas, margen sacrificado (si el contrato no trae horas libres, mostrar «falta dato» — Claude amplía el contrato en C39); (c) **E52**: el modo por actividades recorre los tres pasos (Resultado y Aceptar). E2E: los 5 casos de `docs/entrega/GUIA_PRUEBA_COTIZADOR.md` dan el mismo costo; el motor de 15 kW/4 polos/trifásico da S/ 2,192.97 PRELIMINAR.
3. **R5 · E53 Planta:** dos zonas con título «Explorar el costo (tu selección)» y «Resumen del mes (empresa, síntesis, periodo)»; al elegir una orden, resaltar su barra en Composición y sus hallazgos.
Compuerta VERDE; no editar pruebas existentes.
