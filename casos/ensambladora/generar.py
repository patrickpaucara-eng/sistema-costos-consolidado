"""K6 · ENSAMBLADORA: caso de prueba del costeo por componentes y procesos (MN 01, OT-K). Todo es SUPUESTO.

Construye `casos/libros/ensambladora.xlsx` (formato DBD, igual estructura que `casos/libros/segundo.xlsx`) con semilla fija
(SEMILLA) y 12 meses (2025-01 a 2025-12). Respeta la CONVENCIÓN de `ordenes/OT-K_COMPONENTES.md`; no crea entidades nuevas.

ESTRUCTURA
- Líneas: CARRO (CARRO_D1, CARRO_D2) y MOTOTAXI (MOTOTAXI_D1, MOTOTAXI_E1). OBJ_TIPO = PRODUCTO; se venden (VENTA).
- Componentes (OBJ_TIPO = COMPONENTE, no se venden): CARROCERIA_C, CARROCERIA_M, ELECTRICO_C, ELECTRICO_M, RECUBRIMIENTO y tres
  variantes de MOTOR: MOTOR_D1, MOTOR_D2 (≈ D1, mismas horas por unidad) y MOTOR_E1 (distinto: sin mecanizado, con bobinado,
  menos horas de armado y prueba). Cada componente tiene una OT por mes. Su recurso lleva REC_COMP = 'S' y código CMP_<código>
  (tipo PRODUCTO, inventariable); PRODUCTO_PT une recurso ↔ código de OT.
- Proceso (OBJ_TIPO = PROCESO): FUNDICION, una orden por mes (unidad = colada de 10 pares) con DOS productos conjuntos,
  CMP_BLOQUE_ALU y CMP_CULATA_ALU (PRODUCTO_PT, 10 de cada uno por colada). TARIFA tipo VNR (precio − gasto de venta) por mes y
  producto, para repartir el costo del proceso por VNR (≈ 68 % bloque / 32 % culata; por unidades físicas sería 50/50).
- Grafo (COMPONENTE): FUNDICION → MOTOR_D1/D2 → CARRO_D1/D2 y MOTOTAXI_D1;  RECUBRIMIENTO → CARROCERIA_C/M → productos;
  MOTOR_E1, ELECTRICO_C/M → productos. Tres niveles: proceso/recubrimiento (0), motor/carrocería (1), producto (2). Sin ciclos.
  El consumo del componente en la OT del padre es una línea T15 con su recurso CMP_*, sin valor (LIN_CU_DOC/LIN_MTO vacíos):
  el valor lo pone K1 con el costo unitario del componente del MISMO período.
- Actividades (11) en 6 centros productivos + CA_MANT (apoyo) + ADM_ENS + ALM_ENS. Cada actividad tiene 4 criterios candidatos con
  MEDIDA por OT y mes (nivel OBJ): <ACT>_N (n.º de veces), <ACT>_H (horas), <ACT>_P (personas) y <ACT>_HP (horas × personas).
  La regla vigente de reparto P4C usa <ACT>_H en todas; K9 debe poder proponer el cambio donde otro inductor explica mejor.
- Horas estándar (M31/M33): MEDIDA con MED_NIVEL = 'EST' (sustentado) o 'EST_E' (estimado) sobre el criterio <ACT>_H, por OT.
  EST: motores D1/D2 (mecanizado, armado, prueba), soldadura de CARROCERIA_C, ensamble de CARRO_D1/D2 y MOTOTAXI_D1.
  EST_E: todo lo de MOTOR_E1 y el ensamble de MOTOTAXI_E1 (productos nuevos: el estándar es una estimación y es menor que lo real).
  Ineficiencias sembradas (real > estándar en meses puntuales): ver INEFICIENCIAS.

CORRELACIONES SEMBRADAS (inductor verdadero por actividad; el costo de la actividad ∝ HORAS_MOD de ese mes, nivel ACT):
  N (transacción):  FUNDIR, PROBAR_MOT, RECUBRIR, INSPECCION
  H (duración):     BOBINAR, ARMAR_CAR, CABLEAR
  HP (intensidad):  MECANIZAR, ARMAR_MOT, SOLDAR, ENSAMBLAR   (P también correlaciona; H además en MECANIZAR y SOLDAR (R² > 0.3):
                    ahí sirve el compuesto B·C; en ARMAR_MOT y ENSAMBLAR solo P acompaña)
  El inductor verdadero explica R² ≥ 0.9 y supera al segundo mejor por ≥ 0.15 (lo verifica tests/test_k6_ensambladora.py).

LO QUE ESTE LIBRO ESPERA DE K1 (integración por niveles)
  1. Niveles derivados del grafo OBJETO.OBJ_PRO → COMPONENTE.CMP_REC → PRODUCTO_PT.PPT_REC/PPT_PRO, ciclo = error.
  2. La salida de cada OT COMPONENTE/PROCESO entra al kardex por su liquidación (T18 con valor provisional cero) y la T15 del padre
     (línea sin valor) se valora con el costo unitario del componente del mismo período; P1 usa CONSUMO también para CMP_*.
  3. Proceso con conjuntos: el costo de FUNDICION se reparte entre CMP_BLOQUE_ALU y CMP_CULATA_ALU; este libro NO declara el
     parámetro «VNR o unidades físicas» (K1/P1 define su nombre); los precios VNR están en TARIFA (TAR_TIPO = 'VNR').
  4. MEDIDA con MED_NIVEL 'EST'/'EST_E' no pertenece al reparto: no debe sumarse a las medidas reales del criterio.
  5. No hay INV_PROCESO ni PARADA/CAUSA_INEF sembrados: las ineficiencias son solo real − estándar.
"""
import calendar
import math
import random
import shutil
import sys
from pathlib import Path
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
EMP = 'ENS'
SEMILLA = 20261129
ANIO = 2025
SUPUESTO = 'SUPUESTO'

PRODUCTOS = {   # código: (línea, precio, base mensual, crecimiento mensual, cliente)
    'CARRO_D1': ('CARRO', 36500, 9, 0.0, 'CLI_CONC'),
    'CARRO_D2': ('CARRO', 36500, 5, 0.0, 'CLI_CONC'),
    'MOTOTAXI_D1': ('MOTOTAXI', 14500, 12, 0.0, 'CLI_FLOTA'),
    'MOTOTAXI_E1': ('MOTOTAXI', 15200, 4, 0.9, 'CLI_FLOTA'),
}
# estructura: padre -> [(recurso, cantidad por unidad del padre, merma %)]
ESTRUCTURA = {
    'CARRO_D1': [('CMP_CARROCERIA_C', 1, 0), ('CMP_MOTOR_D1', 1, 0), ('CMP_ELECTRICO_C', 1, 0), ('KIT_INTERIOR', 1, 0)],
    'CARRO_D2': [('CMP_CARROCERIA_C', 1, 0), ('CMP_MOTOR_D2', 1, 0), ('CMP_ELECTRICO_C', 1, 0), ('KIT_INTERIOR', 1, 0)],
    'MOTOTAXI_D1': [('CMP_CARROCERIA_M', 1, 0), ('CMP_MOTOR_D1', 1, 0), ('CMP_ELECTRICO_M', 1, 0), ('KIT_ACC_M', 1, 0)],
    'MOTOTAXI_E1': [('CMP_CARROCERIA_M', 1, 0), ('CMP_MOTOR_E1', 1, 0), ('CMP_ELECTRICO_M', 1, 0), ('KIT_ACC_M', 1, 0)],
    'CARROCERIA_C': [('ACERO', 620, 4), ('CMP_RECUBRIMIENTO', 18, 0)],
    'CARROCERIA_M': [('ACERO', 160, 4), ('CMP_RECUBRIMIENTO', 6, 0)],
    'MOTOR_D1': [('KIT_MEC', 1, 0), ('CMP_BLOQUE_ALU', 1, 0), ('CMP_CULATA_ALU', 1, 0)],
    'MOTOR_D2': [('KIT_MEC', 1, 0), ('CMP_BLOQUE_ALU', 1, 0), ('CMP_CULATA_ALU', 1, 0)],
    'MOTOR_E1': [('KIT_ELEC', 1, 0), ('BATERIA', 1, 0)],
    'ELECTRICO_C': [('CABLE', 95, 5)],
    'ELECTRICO_M': [('CABLE', 28, 5)],
    'RECUBRIMIENTO': [('PINTURA', 0.30, 8)],
    'FUNDICION': [('ALUMINIO', 380, 3)],
}
COMPONENTES = ['CARROCERIA_C', 'CARROCERIA_M', 'ELECTRICO_C', 'ELECTRICO_M', 'RECUBRIMIENTO', 'MOTOR_D1', 'MOTOR_D2', 'MOTOR_E1']
PROCESO = 'FUNDICION'
CONJUNTOS = [('CMP_BLOQUE_ALU', 10, 1180, 60), ('CMP_CULATA_ALU', 10, 560, 30)]   # (recurso, por colada, VNR base, gasto de venta)
MATERIALES = {  # código: (descripción, unidad, precio base, variación del precio por mes, mes del escalón, escalón)
    'ACERO': ('Acero laminado', 'kg', 3.40, 0.012, 6, 0.06), 'ALUMINIO': ('Aluminio en lingote', 'kg', 9.80, 0.015, 9, 0.05),
    'PINTURA': ('Pintura anticorrosiva', 'l', 24.0, 0.010, 0, 0), 'CABLE': ('Cable eléctrico', 'm', 5.20, 0.010, 4, 0.04),
    'BATERIA': ('Batería de tracción', 'u', 4200.0, 0.008, 0, 0), 'KIT_MEC': ('Kit mecánico de motor', 'u', 7400.0, 0.006, 7, 0.03),
    'KIT_ELEC': ('Kit de motor eléctrico', 'u', 2600.0, 0.008, 0, 0), 'KIT_INTERIOR': ('Kit de interior y accesorios (carro)', 'u', 7800.0, 0.006, 0, 0),
    'KIT_ACC_M': ('Kit de accesorios (mototaxi)', 'u', 1350.0, 0.006, 0, 0)}
CENTROS = [('C_FUND', 'Fundición'), ('C_MOTOR', 'Motores'), ('C_CARR', 'Carrocería'), ('C_PINT', 'Recubrimiento'),
           ('C_ELEC', 'Eléctrico'), ('C_ENSAM', 'Ensamble final')]
# actividad: (código, descripción, centro, inductor verdadero, personas habituales, σ de horas por unidad)
ACTIVIDADES = [
    ('FUNDIR', 'Fundición de bloques y culatas', 'C_FUND', 'N', 3, 0.07),
    ('MECANIZAR', 'Mecanizado de bloque', 'C_MOTOR', 'HP', 2, 0.0),
    ('ARMAR_MOT', 'Armado de motor', 'C_MOTOR', 'HP', 3, 0.0),
    ('PROBAR_MOT', 'Prueba en banco del motor', 'C_MOTOR', 'N', 2, 0.0),
    ('BOBINAR', 'Bobinado del motor eléctrico', 'C_MOTOR', 'H', 3, 0.07),
    ('SOLDAR', 'Soldadura de carrocería', 'C_CARR', 'HP', 4, 0.07),
    ('ARMAR_CAR', 'Armado de carrocería', 'C_CARR', 'H', 5, 0.07),
    ('RECUBRIR', 'Recubrimiento anticorrosivo', 'C_PINT', 'N', 2, 0.07),
    ('CABLEAR', 'Cableado eléctrico', 'C_ELEC', 'H', 3, 0.07),
    ('ENSAMBLAR', 'Ensamble final', 'C_ENSAM', 'HP', 6, 0.07),
    ('INSPECCION', 'Inspección final', 'C_ENSAM', 'N', 2, 0.07)]
# actividad: [(código de OT, horas por unidad, transacciones por unidad, nivel del estándar, horas estándar por unidad)]
RUTAS = {
    'FUNDIR': [('FUNDICION', 14.0, 1.0, None, None)],
    'MECANIZAR': [('MOTOR_D1', 5.0, 1.0, 'EST', 5.0), ('MOTOR_D2', 5.0, 1.0, 'EST', 5.0)],
    'ARMAR_MOT': [('MOTOR_D1', 4.0, 1.0, 'EST', 4.0), ('MOTOR_D2', 4.0, 1.0, 'EST', 4.0), ('MOTOR_E1', 2.4, 1.0, 'EST_E', 2.0)],
    'PROBAR_MOT': [('MOTOR_D1', 1.5, 1.15, 'EST', 1.5), ('MOTOR_D2', 1.5, 1.15, 'EST', 1.5), ('MOTOR_E1', 1.0, 1.15, 'EST_E', 0.85)],
    'BOBINAR': [('MOTOR_E1', 3.5, 1.0, 'EST_E', 3.0)],
    'SOLDAR': [('CARROCERIA_C', 6.0, 1.0, 'EST', 6.0), ('CARROCERIA_M', 2.4, 1.0, None, None)],
    'ARMAR_CAR': [('CARROCERIA_C', 7.0, 1.0, None, None), ('CARROCERIA_M', 2.5, 1.0, None, None)],
    'RECUBRIR': [('RECUBRIMIENTO', 0.35, 1 / 25, None, None)],
    'CABLEAR': [('ELECTRICO_C', 3.5, 1.0, None, None), ('ELECTRICO_M', 1.2, 1.0, None, None)],
    'ENSAMBLAR': [('CARRO_D1', 9.0, 1.0, 'EST', 9.0), ('CARRO_D2', 9.0, 1.0, 'EST', 9.0),
                  ('MOTOTAXI_D1', 3.2, 1.0, 'EST', 3.2), ('MOTOTAXI_E1', 3.6, 1.0, 'EST_E', 3.0)],
    'INSPECCION': [('CARRO_D1', 1.6, 1.1, None, None), ('CARRO_D2', 1.6, 1.1, None, None),
                   ('MOTOTAXI_D1', 0.7, 1.1, None, None), ('MOTOTAXI_E1', 0.7, 1.1, None, None)],
}
INEFICIENCIAS = {   # (actividad, OT) -> {mes: exceso de horas reales sobre el estándar}
    ('ENSAMBLAR', 'CARRO_D1'): {3: 0.14, 8: 0.10, 11: 0.09},
    ('ENSAMBLAR', 'MOTOTAXI_D1'): {4: 0.08},
    ('SOLDAR', 'CARROCERIA_C'): {6: 0.18, 7: 0.12},
    ('INSPECCION', 'MOTOTAXI_D1'): {9: 0.15},
}
SIGMA_P, SIGMA_R, SIGMA_OT, SIGMA_ETA = 0.22, 0.30, 0.025, 0.03   # personas, veces, ruido por OT, ruido del costo
SUFIJO = {'N': ('N', 'Nº de veces', 'veces'), 'H': ('H', 'Horas', 'h'), 'P': ('P', 'Personas', 'pers'), 'HP': ('HP', 'Horas × personas', 'h·pers')}


def ot_de(codigo, per):
    return f'PRC-{EMP}-{codigo}-{per}' if codigo == PROCESO else f'OT-{EMP}-{codigo}-{per}'


def tipo_ot(codigo):
    return 'PROCESO' if codigo == PROCESO else 'PRODUCTO' if codigo in PRODUCTOS else 'COMPONENTE'


def _fin(mes):
    return calendar.monthrange(ANIO, mes)[1]


def simular():
    """Parte pura y determinista: volúmenes, consumos, medidas candidatas y costo base. No toca Excel."""
    rng = random.Random(SEMILLA)
    g = lambda s: math.exp(rng.gauss(0, s))
    meses = []
    for m in range(1, 13):
        estacional = 1 + 0.22 * math.sin(2 * math.pi * (m - 4) / 12)
        cant = {}
        for prod, (_, _, base, crec, _) in PRODUCTOS.items():
            cant[prod] = max(2, round((base + crec * (m - 1)) * (estacional + rng.gauss(0, 0.04))))
        n = dict(cant)
        n['MOTOR_D1'] = cant['CARRO_D1'] + cant['MOTOTAXI_D1']; n['MOTOR_D2'] = cant['CARRO_D2']; n['MOTOR_E1'] = cant['MOTOTAXI_E1']
        n['CARROCERIA_C'] = cant['CARRO_D1'] + cant['CARRO_D2']; n['CARROCERIA_M'] = cant['MOTOTAXI_D1'] + cant['MOTOTAXI_E1']
        n['ELECTRICO_C'] = n['CARROCERIA_C']; n['ELECTRICO_M'] = n['CARROCERIA_M']
        n['RECUBRIMIENTO'] = 18 * n['CARROCERIA_C'] + 6 * n['CARROCERIA_M']
        n[PROCESO] = math.ceil((n['MOTOR_D1'] + n['MOTOR_D2']) / 10)
        meses.append({'mes': m, 'n': n})
    filas = []          # una por (mes, actividad, OT)
    esfuerzo = {}       # (mes, actividad) -> horas-persona reales (base del costo de la actividad)
    for mes in meses:
        m, n = mes['mes'], mes['n']
        for act, _, _, motor, p0, sg in ACTIVIDADES:
            gm, pm, rm = g(sg), g(SIGMA_P), g(SIGMA_R)
            total = 0.0
            for ot, hu, tx, nivel, hstd in RUTAS[act]:
                u = n[ot]
                ineficiencia = 1 + INEFICIENCIAS.get((act, ot), {}).get(m, 0.0)
                H = round(u * hu * gm * ineficiencia * g(SIGMA_OT), 2)
                P = round(max(1.0, p0 * pm * g(0.04)), 1)
                N = max(1, round(u * tx * rm * g(0.03)))
                HP = round(H * P, 2)
                # base del costo: N → horas-persona por transacción × N; H → horas × personas habituales; HP → horas × personas
                base = N * (hu / tx) * p0 if motor == 'N' else H * p0 if motor == 'H' else HP
                E = base * g(SIGMA_ETA)
                total += E
                filas.append({'mes': m, 'act': act, 'ot': ot, 'N': N, 'H': H, 'P': P, 'HP': HP, 'E': E,
                              'est': None if nivel is None else (nivel, round(u * hstd, 2))})
            esfuerzo[(m, act)] = total
    return {'meses': meses, 'filas': filas, 'esfuerzo': esfuerzo, 'rng': rng}


def generar(plantilla, salida, con_wip=False):
    sim = simular(); rng = sim['rng']
    shutil.copyfile(plantilla, salida)
    w = load_workbook(salida)
    nombres = ['EMPRESA', 'PERIODO', 'OBJETO', 'RECURSO', 'EVENTO', 'LINEA', 'KARDEX', 'REGLA_REPARTO', 'CRITERIO', 'MEDIDA', 'CENTRO',
               'ACTIVIDAD', 'VENTA', 'CLIENTE', 'COMPONENTE', 'INV_PROCESO', 'ASIGNACION', 'EXISTENCIA', 'KARDEX_SALDO', 'PRODUCTO_PT', 'TARIFA']
    for nom in nombres:
        if w[nom].max_row > 1: w[nom].delete_rows(2, w[nom].max_row - 1)
    cabeceras = {}
    def put(hoja, **fila):
        if hoja not in cabeceras: cabeceras[hoja] = [c.value for c in w[hoja][1]]
        cols = cabeceras[hoja]
        for col in cols:
            if col and col.endswith('_EMP') and col not in fila: fila[col] = EMP
        w[hoja].append([fila.get(c) for c in cols])
    put('EMPRESA', EMP_COD=EMP, EMP_NOM='ENSAMBLADORA SUPUESTO SAC', EMP_MON_FUN='PEN')
    tipos = {r[0] for r in w['TIPO_RECURSO'].iter_rows(min_row=2, values_only=True)}
    if 'MAT_DIR' not in tipos: put('TIPO_RECURSO', TRE_COD='MAT_DIR', TRE_ELE='MAT', TRE_CAP=0, TRE_INV='S')
    # recursos
    for cod, (des, uni, *_r) in MATERIALES.items():
        put('RECURSO', REC_COD=cod, REC_DES=des, REC_TRE='MAT_DIR', REC_UNI=uni, REC_ACTIVO='S', REC_COMPORT='V')
    recursos_cmp = {}
    for cod in COMPONENTES: recursos_cmp[cod] = f'CMP_{cod}'
    for cod in recursos_cmp.values(): put('RECURSO', REC_COD=cod, REC_DES=f'Componente {cod[4:]} (fabricado)', REC_TRE='PRODUCTO', REC_UNI='u', REC_COMP='S', REC_ACTIVO='S')
    for cod, _, _, _ in CONJUNTOS:
        put('RECURSO', REC_COD=cod, REC_DES=f'Conjunto de fundición {cod[4:]}', REC_TRE='PRODUCTO', REC_UNI='u', REC_COMP='S', REC_ACTIVO='S')
    for cod, des, tre, uni in [('MOD', 'Personal directo de planta', 'PERS_DIR', 'S/'), ('ALQ', 'Alquiler de planta', 'INDIRECTO', 'S/'),
                               ('ENE', 'Energía: cargo fijo', 'INDIRECTO', 'S/'), ('ENE_VAR', 'Energía: consumo variable', 'INDIRECTO', 'S/'), ('DEP_MAQ', 'Depreciación de maquinaria', 'INDIRECTO', 'S/'),
                               ('SUP', 'Supervisión', 'INDIRECTO', 'S/'), ('ADM01', 'Administración', 'INDIRECTO', 'S/')]:
        put('RECURSO', REC_COD=cod, REC_DES=des, REC_TRE=tre, REC_UNI=uni, REC_ACTIVO='S',
            REC_COMPORT='V' if cod in ('MOD', 'ENE_VAR') else 'F')
    # centros y actividades
    for cod, _ in CENTROS: put('CENTRO', CEN_COD=cod, CEN_TIPO='PRO', CEN_FUN='PRD', CEN_ORD=2, CEN_ACTIVO='S')
    for cod, tipo, fun, orden in [('CA_MANT', 'APR', 'PRD', 1), ('ADM_ENS', 'ADM', 'ADM', 2), ('ALM_ENS', 'ALM', 'ALM', 0)]:
        put('CENTRO', CEN_COD=cod, CEN_TIPO=tipo, CEN_FUN=fun, CEN_ORD=orden, CEN_ACTIVO='S')
    for cod, des, *_ in ACTIVIDADES: put('ACTIVIDAD', ACT_COD=cod, ACT_DES=des, ACT_UNI='h', ACT_NIVEL='O')
    # estructura: COMPONENTE, PRODUCTO_PT, valoración
    for padre, lineas in ESTRUCTURA.items():
        for rec, cant, merma in lineas: put('COMPONENTE', CMP_PRO=padre, CMP_REC=rec, CMP_CAN_EST=cant, CMP_MERMA=merma)
    for cod, rec in recursos_cmp.items(): put('PRODUCTO_PT', PPT_REC=rec, PPT_PRO=cod, PPT_UPT=1)
    for rec, por_colada, _, _ in CONJUNTOS: put('PRODUCTO_PT', PPT_REC=rec, PPT_PRO=PROCESO, PPT_UPT=por_colada)
    put('ASIGNACION', ASI_TIPO='TRE', ASI_OBJ='MAT_DIR', ASI_PROP='INV', ASI_ALG='ALG-PROM', ASI_DESDE=19000101)
    put('ASIGNACION', ASI_TIPO='TRE', ASI_OBJ='PRODUCTO', ASI_PROP='INV', ASI_ALG='ALG-PROM', ASI_DESDE=19000101)
    put('CLIENTE', CLI_COD='CLI_CONC', CLI_NOM='Red de concesionarios', CLI_CANAL='CONCESIONARIO')
    put('CLIENTE', CLI_COD='CLI_FLOTA', CLI_NOM='Flotas de mototaxis', CLI_CANAL='DIRECTO')
    # criterios y reglas
    criterios = {}
    def criterio(cod, des, uni):
        if cod not in criterios:
            criterios[cod] = 1; put('CRITERIO', CRI_COD=cod, CRI_DES=des, CRI_UNI=uni, CRI_ACTIVO='S')
    def regla(etapa, origen, crit, fuente='Diseño K6 (SUPUESTO)'):
        put('REGLA_REPARTO', RRE_ETAPA=etapa, RRE_ORIGEN=origen, RRE_CRIT=crit, RRE_DESDE=19000101, RRE_FUENTE=fuente); criterio(crit, crit, 'h')
    for mat in list(MATERIALES) + list(recursos_cmp.values()) + [r[0] for r in CONJUNTOS]:
        regla('P1', mat, 'CONSUMO')
    regla('P2', 'MOD', 'HORAS_MOD')
    for rec, crit in [('ALQ', 'DIST_ALQ'), ('ENE', 'DIST_ENE'), ('ENE_VAR', 'DIST_ENE'), ('SUP', 'DIST_SUP'), ('DEP_MAQ', 'DIST_DEP'), ('ADM01', 'DIR_ADM')]: regla('P4A', rec, crit)
    regla('P4B', 'CA_MANT', 'MANT')
    for cen, _ in CENTROS: regla('P4D', cen, f'USO_{cen[2:]}')
    for act, des, *_ in ACTIVIDADES:
        regla('P4C', act, f'{act}_H')
        for suf, (_, nombre, uni) in SUFIJO.items():
            criterio(f'{act}_{suf}', f'{nombre} · {des}', uni)
    regla('P5', 'ADM_ENS', 'ADM_OT')
    # eventos
    contador = 0
    def evento(per, dia, trx, obj=None):
        nonlocal contador
        contador += 1
        fecha = int(per.replace('-', '') + f'{dia:02d}')
        put('EVENTO', EVE_NUM=contador, EVE_TRX=trx, EVE_FEC=fecha, EVE_PER=per, EVE_OBJ=obj, EVE_MON='PEN', EVE_TC=1)
        return contador, fecha
    def medida(per, crit, nivel, dest, cant): put('MEDIDA', MED_PER=per, MED_CRIT=crit, MED_NIVEL=nivel, MED_DEST=dest, MED_CAN=cant)
    def precio(mat, m):
        _, _, base, vol, mes_esc, esc = MATERIALES[mat]
        return round(base * (1 + vol * math.sin(m * 1.7 + len(mat))) * (1 + (esc if mes_esc and m >= mes_esc else 0)), 2)
    # consumos por OT y mes (T15): materiales con ruido de rendimiento, componentes exactos
    consumos = {}                                   # (mes, OT código) -> [(recurso, cantidad)]
    total_mat = {}                                  # (mes, material) -> cantidad
    for mes in sim['meses']:
        m, n = mes['mes'], mes['n']
        for ot, lineas in ESTRUCTURA.items():
            filas = []
            for rec, cant, merma in lineas:
                q = n[ot] * cant * (1 + merma / 100)
                if rec in MATERIALES and merma: q = round(q * math.exp(rng.gauss(0, 0.012)), 3)
                else: q = round(q, 3)
                filas.append((rec, q))
                if rec in MATERIALES: total_mat[(m, rec)] = total_mat.get((m, rec), 0.0) + q
            consumos[(m, ot)] = filas
    for mes in sim['meses']:
        m, n = mes['mes'], mes['n']; per = f'{ANIO}-{m:02d}'
        put('PERIODO', PER_COD=per, PER_INI=int(f'{ANIO}{m:02d}01'), PER_FIN=int(f'{ANIO}{m:02d}{_fin(m)}'), PER_EST='A')
        fin = int(f'{ANIO}{m:02d}{_fin(m)}')
        for ot in [PROCESO] + COMPONENTES + list(PRODUCTOS):
            termina = fin if ot in PRODUCTOS else int(f'{ANIO}{m:02d}{12 if ot in (PROCESO, "RECUBRIMIENTO") else 20}')
            iniciadas = n[ot] + (2 if con_wip and ot == PROCESO and m in (3, 4) else 0)
            if con_wip and ot == PROCESO and m == 5: iniciadas -= 1
            put('OBJETO', OBJ_NUM=ot_de(ot, per), OBJ_PRO=ot, OBJ_CAN=iniciadas, OBJ_EST='T', OBJ_TIPO=tipo_ot(ot), OBJ_FEC_TER=termina)
        if con_wip and m in (3, 4):
            # SUPUESTO de prueba: una colada en proceso al cierre; avance por elemento.
            for elemento, avance in [('MD', 1), ('PD', .5), ('CIF', .5)]:
                put('INV_PROCESO', IPR_PER=per, IPR_OBJ=ot_de(PROCESO, per), IPR_ELE=elemento,
                    IPR_CAN=1, IPR_AVA=avance, IPR_VAL=0)
        for i, (prod, (linea, pvp, *_r, cli)) in enumerate(PRODUCTOS.items(), 1):
            put('VENTA', VTA_EVE=m, VTA_LIN=i, VTA_PER=per, VTA_CLI=cli, VTA_REC=prod, VTA_CAN=n[prod],
                VTA_ING=round(n[prod] * pvp * math.exp(rng.gauss(0, 0.01)), 2), VTA_CANAL='DIRECTO' if cli == 'CLI_FLOTA' else 'CONCESIONARIO')
        # compras (T14) y saldo inicial
        for mat in MATERIALES:
            if m == 1:
                eid, fecha = evento(per, 1, 'T14'); q = round(0.3 * total_mat[(1, mat)], 3); p = round(precio(mat, 1) * 0.97, 2)
                put('LINEA', LIN_EVE=eid, LIN_NUM=1, LIN_REC=mat, LIN_CAN=q, LIN_CU_DOC=p, LIN_MTO=round(q * p, 2), LIN_EXC=0)
                put('KARDEX', KDX_EVE=eid, KDX_LIN=1, KDX_ALM='ALM_ENS', KDX_PER=per, KDX_FEC=fecha, KDX_TRX='T14', KDX_CPB='SALDO', KDX_REC=mat, KDX_CAN=q, KDX_VAL=round(q * p, 2))
            eid, fecha = evento(per, 3, 'T14'); q = round(total_mat[(m, mat)] * 1.03, 3); p = precio(mat, m)
            put('LINEA', LIN_EVE=eid, LIN_NUM=1, LIN_REC=mat, LIN_CAN=q, LIN_CU_DOC=p, LIN_MTO=round(q * p, 2), LIN_EXC=0)
            put('KARDEX', KDX_EVE=eid, KDX_LIN=1, KDX_ALM='ALM_ENS', KDX_PER=per, KDX_FEC=fecha, KDX_TRX='T14', KDX_CPB='COMPRA', KDX_REC=mat, KDX_CAN=q, KDX_VAL=round(q * p, 2))
        # T15 y T18: los niveles inferiores terminan antes del consumo de sus padres.
        for ot in [PROCESO, "RECUBRIMIENTO"] + [c for c in COMPONENTES if c != "RECUBRIMIENTO"] + list(PRODUCTOS):
            dia = 8 if ot in (PROCESO, "RECUBRIMIENTO") else 24 if ot in PRODUCTOS else 15
            eid, fecha = evento(per, dia, 'T15', ot_de(ot, per))
            for k, (rec, q) in enumerate(consumos[(m, ot)], 1):
                put('LINEA', LIN_EVE=eid, LIN_NUM=k, LIN_REC=rec, LIN_CAN=q, LIN_EXC=0)
                put('KARDEX', KDX_EVE=eid, KDX_LIN=k, KDX_ALM='ALM_ENS', KDX_PER=per, KDX_FEC=fecha, KDX_TRX='T15', KDX_REC=rec, KDX_CAN=-q)
            if ot not in PRODUCTOS:
                # Horngren / K1: registrar producción física; el motor fija el valor.
                salidas = [(r, n[ot] * u) for r, u, _, _ in CONJUNTOS] if ot == PROCESO else [(recursos_cmp[ot], n[ot])]
                eid, fecha = evento(per, 12 if dia == 8 else 20, 'T18', ot_de(ot, per))
                for k, (rec, q) in enumerate(salidas, 1):
                    put('LINEA', LIN_EVE=eid, LIN_NUM=k, LIN_REC=rec, LIN_CAN=q, LIN_CU_DOC=0, LIN_MTO=0, LIN_EXC=0)
                    put('KARDEX', KDX_EVE=eid, KDX_LIN=k, KDX_ALM='ALM_ENS', KDX_PER=per, KDX_FEC=fecha,
                        KDX_TRX='T18', KDX_CPB='PRODUCCION', KDX_REC=rec, KDX_CAN=q, KDX_VAL=0)
        # TARIFA VNR de los conjuntos
        for rec, _, vnr, gasto in CONJUNTOS:
            put('TARIFA', TAR_REC=rec, TAR_TIPO='VNR', TAR_PER=per, TAR_VAL=round(vnr * (1 + 0.01 * math.sin(m + len(rec))), 2), TAR_GAS=gasto,
                TAR_INDICE='SUPUESTO: precio de mercado del conjunto')
        # gastos del mes (T17)
        filas_m = [f for f in sim['filas'] if f['mes'] == m]
        horas_h = sum(f['H'] for f in filas_m)
        salario = 17.5 if m < 7 else 18.4
        mod = round(sum(sim['esfuerzo'][(m, a[0])] for a in ACTIVIDADES) * salario, 2)
        gastos = [('MOD', mod), ('ALQ', 21000 if m < 10 else 22050), ('ENE', round(5500 + 4.0 * horas_h, 2)), ('DEP_MAQ', 26000),
                  ('SUP', 15500), ('ADM01', 19000)]
        for rec, monto in gastos:
            eid, _ = evento(per, 28, 'T17')
            # La función de energía sembrada ya distingue cargo fijo y consumo.
            # Dos recursos, una factura, idéntico criterio de distribución.
            if rec == 'ENE':
                for i, (codigo, valor) in enumerate((('ENE', 5500), ('ENE_VAR', round(monto - 5500, 2))), 1):
                    put('LINEA', LIN_EVE=eid, LIN_NUM=i, LIN_REC=codigo, LIN_CAN=1, LIN_CU_DOC=valor, LIN_MTO=valor)
            else:
                put('LINEA', LIN_EVE=eid, LIN_NUM=1, LIN_REC=rec, LIN_CAN=1, LIN_CU_DOC=monto, LIN_MTO=monto)
        # medidas de distribución a centros
        cen_dist = [c for c, _ in CENTROS] + ['CA_MANT']
        base_ene = (900, 380, 520, 300, 180, 650, 70)
        for crit, vals in [('DIST_ALQ', (1200, 2600, 2200, 900, 700, 3100, 600)), ('DIST_SUP', (2, 3, 3, 1, 1, 3, 1)), ('DIST_DEP', (30, 28, 14, 10, 4, 12, 2))]:
            for cen, v in zip(cen_dist, vals): medida(per, crit, 'CEN', cen, v)
        estac = 1 + 0.22 * math.sin(2 * math.pi * (m - 4) / 12)
        for cen, v in zip(cen_dist, base_ene): medida(per, 'DIST_ENE', 'CEN', cen, round(v * estac * math.exp(rng.gauss(0, 0.03)), 1))
        for cen, v in zip([c for c, _ in CENTROS], (40, 120, 60, 30, 20, 50)): medida(per, 'MANT', 'CEN', cen, round(v * (0.8 + 0.4 * rng.random()), 1))
        medida(per, 'DIR_ADM', 'CEN', 'ADM_ENS', 1)
        # actividades: horas-persona (P2), uso del centro (P4D)
        for act, _, cen, *_r in ACTIVIDADES:
            e = sim['esfuerzo'][(m, act)]
            medida(per, 'HORAS_MOD', 'ACT', act, round(e, 1))
            medida(per, f'USO_{cen[2:]}', 'ACT', act, round(e * math.exp(rng.gauss(0, 0.06)), 1))
        # candidatos por OT, estándar y capacidad
        for f in filas_m:
            ot = ot_de(f['ot'], per)
            for suf in ('N', 'H', 'P', 'HP'): medida(per, f"{f['act']}_{suf}", 'OBJ', ot, f[suf])
            if f['est']: medida(per, f"{f['act']}_H", f['est'][0], ot, f['est'][1])
        for prod in PRODUCTOS: medida(per, 'ADM_OT', 'OBJ', ot_de(prod, per), n[prod])
    for act, *_ in ACTIVIDADES:                    # capacidad práctica (horas) por actividad, constante: 1.3 × el máximo mensual
        mx = max(sum(f['H'] for f in sim['filas'] if f['mes'] == m and f['act'] == act) for m in range(1, 13))
        for mes in sim['meses']: medida(f"{ANIO}-{mes['mes']:02d}", f'{act}_H', 'CAP', act, round(1.3 * mx / 10) * 10)
    for fila in w['USUARIO'].iter_rows(min_row=2):
        if fila[0].value: fila[3].value = EMP
    w.save(salida); w.close()
    return salida


if __name__ == '__main__':
    print(generar(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'casos/plantilla_dbd.xlsx',
                  Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'casos/libros/ensambladora.xlsx',
                  con_wip='--wip' in sys.argv[3:]))
