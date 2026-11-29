# Oráculo de NIVELES · K1 (componentes) · K2 (traza heredada) · K8 (estándar e ineficiencia)

Verificación independiente del costeo por niveles (OT-K, 29-nov-2026; decisiones M31–M33). Rehace **a mano, con fórmulas de
Excel visibles**, el costo de enero de 2026 de una ensambladora mínima de dos niveles (todo SUPUESTO):

- **Nivel 1** · `OT-NIV-CHA-2026-01` fabrica 10 chasis (`OBJ_TIPO = COMPONENTE`; recurso `CHASIS` con `REC_COMP = S`;
  `PRODUCTO_PT` CHASIS ↔ CHA). La entrada de los 10 chasis al kardex (T18, `EVE_OBJ` = la orden) trae un valor
  **provisional** de S/ 2,500 que el sistema reemplaza por el costo del mismo periodo.
- **Nivel 0** · `OT-NIV-CAR-2026-01` arma 8 carros: consume 8 chasis (T15) y 16 l de pintura.
- **K8**: soldadura con capacidad 50 h; el chasis usó 30 h con estándar sustentado 25 h (`MEDIDA` nivel `EST`). Ensamble: el carro
  usó 15 h con estándar estimado 12 h (`EST_E`) y una parada con causa de 120 min (`PARADA`, `CAUSA_INEF` FALLA_EQ).

| Hoja | Qué hace |
|---|---|
| DATOS | Los únicos números tecleados, cada uno con la hoja y fila del libro de donde salió |
| P1_MATERIAL | Kardex a promedio ponderado: acero al chasis, pintura al carro |
| P2_P4A | Personal y energía a actividades; administración al centro |
| P4C_K8 | Tasa = costo / capacidad; a la orden tasa × trabajo efectivo; ineficiencia; ocio; error de estimación; identidad M31 |
| P5_GASTOS | Administración a órdenes |
| K1_COMPONENTE | La orden del chasis se costea completa; su costo de producción entra a existencias; el carro lo consume abierto |
| RESULTADO | Costo por orden (REAL y CONTABLE), conservación y cifras a mano |
| K2_TRAZA | Tramos raíz del carro: los del chasis se heredan escalados (8 de 10); por elemento suman el elemento |
| COMPARACION_MOTOR | Oráculo frente a `calcular()` del motor: 42 cifras |

## Resultado (29/11/2026)

| Cifra | A mano | Motor |
|---|---|---|
| Carro (REAL) | 3,180.00 | 3,180.00 |
| Chasis (REAL, lo que queda en la orden) | 550.00 | 550.00 |
| Costo unitario del chasis | 205.00 | 205.00 |
| Carro (CONTABLE) | 2,850.00 | 2,850.00 |

- Carro: MD 1,040 (chasis 800 + pintura 240) · MOD 1,400 (chasis 640 + soldadura 240 + ensamble 520) · CIF 410 · administración 150 ·
  ocio 80 · ineficiencia 100 (2 h de parada × 50).
- Chasis: costo completo 2,600 = producción 2,050 (MD 1,000 · MOD 800 · CIF 250, pasa a existencias) + ineficiencia 160
  (5 h × 32) + ocio 240 + administración 150. Quedan 2 chasis en existencias: 410.
- Error de estimación del ensamble del carro: (13 − 12) h × 50 = 50, **se queda en la orden** (M33).
- Identidad M31: soldadura 32 × 50 = 1,600 = producto 1,120 + ineficiencia 160 + ocio 320; ensamble 50 × 20 = 1,000 = 900 + 100 + 0.
- Conservación: recursos consumidos 4,140 = carro 3,180 + chasis 550 + existencias de chasis 410.

## Verificación automática

`python -I verificar_niveles.py <repo>` (necesita LibreOffice). Recalcula el libro (224 fórmulas, 0 errores), exige que las hojas de
cálculo sean fórmulas, compara las 26 filas de DATOS con el libro, corre `calcular()` y compara las 42 cifras. Se probó al revés:
con el estándar del chasis alterado (25 → 24 h) y un número tecleado en K1_COMPONENTE, la verificación falló y nombró ambas cosas.
`tests/test_k1_niveles.py` lo corre en la compuerta (y, sin LibreOffice, compara el motor con los valores guardados del oráculo).

## Cómo se regenera

```
python -I _generador/hacer_libro.py <repo>/casos/plantilla_dbd.xlsx NIVELES_dos_niveles.xlsx
python -I motor_niveles.py <repo>/src NIVELES_dos_niveles.xlsx motor.json
python -I _generador/hacer_oraculo.py NIVELES_dos_niveles.xlsx motor.json oraculo_NIVELES.xlsx
soffice --headless --calc --convert-to xlsx --outdir <dir> oraculo_NIVELES.xlsx   # guarda los valores calculados
```

## Límite

Armado para este caso: un periodo, dos niveles, dos actividades. El método se repite igual con más niveles o periodos (las
pruebas cubren un segundo periodo que consume existencias del primero), pero las hojas habría que ampliarlas.
