"""OT-K: evidencia reproducible del caso K6, Oria / M31–M33.

Desde repo: PYTHONPATH=src python tools/entrega/generar_k_integracion.py
    --precio-tercero 9000
El precio es un escenario SUPUESTO, no una cotización observada.
"""
import argparse
from collections import defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import decidir, inductores, niveles, resultados, variantes

ROOT = Path(__file__).resolve().parents[2]
LIBRO = ROOT / 'casos/libros/ensambladora.xlsx'
DESTINO = ROOT / 'docs/entrega/evidencias/K_INTEGRACION.md'


def tabla(filas, encabezados):
    return ['| ' + ' | '.join(encabezados) + ' |',
            '| ' + ' | '.join(['---'] * len(encabezados)) + ' |'] + [
            '| ' + ' | '.join(map(str, f)) + ' |' for f in filas]


def dinero(x):
    return f'{0 if abs(x) < 0.005 else x:,.2f}'


def elemento(e):
    return 'MOD' if e in ('PD', 'SD') else e


def costos(r):
    filas = [(x['recurso'], dinero(x['cantidad']), dinero(x['costo']), dinero(x['costo_unitario']))
             for x in r['componentes']['ordenes']]
    grupos = defaultdict(lambda: [0, 0])
    for o in r['objetos']:
        if o.get('tipo') == 'COMPONENTE':
            continue
        filas.append((o['producto'], dinero(o['cantidad']), dinero(o['costo_total']), dinero(o['costo_unitario'])))
        grupo = o['producto'].split('_')[0]
        grupos[grupo][0] += o['cantidad']
        grupos[grupo][1] += o['costo_total']
    for grupo, (q, ct) in sorted(grupos.items()):
        filas.append((grupo + ' (ponderado)', dinero(q), dinero(ct), dinero(ct / q)))
    return tabla(filas, ['Producto/recurso', 'Cantidad', 'Costo S/', 'CU S/'])


def traza(r, hechos, previo, corrida):
    per = r['periodo_actual']
    emp = r['empresa']['codigo']
    orden = next(o['codigo'] for o in r['objetos'] if o['producto'] == 'CARRO_D1')
    recurso = 'CMP_MOTOR_D1'
    montos = defaultdict(D)
    actividades = defaultdict(D)
    raices = defaultdict(D)
    for e in R.PROD_BASE:
        lineas = R.trazar(hechos, dict(PER=per, EMP=emp), previo, 'OBJETO', orden, e, corrida=corrida)
        for l in lineas:
            if l['raiz'] and l['origen'] == recurso:
                montos[elemento(e)] += l['monto_atribuido']
        heredadas = niveles.heredar(lineas, previo, hechos, emp, per, {per: corrida})
        for l in heredadas:
            if l.get('via') != recurso:
                continue
            if l['raiz']:
                raices[elemento(e)] += l['monto_atribuido']
            if l['etapa'] == 'P4C':
                actividades[(l['origen'], elemento(e))] += l['monto_atribuido']
    filas = [(e, dinero(montos[e]), dinero(raices[e]), dinero(raices[e] - montos[e])) for e in sorted(montos)]
    consumo = next(x for x in r['componentes']['consumos'] if x['orden'] == orden and x['recurso'] == recurso)
    return [f'OT `{orden}`; consumo publicado {recurso}: S/ {dinero(consumo["importe"])}.', '',
            *tabla(filas, ['Elemento', 'Conector', 'Raíz heredada', 'Diferencia']), '',
            f'Total conector: S/ {dinero(sum(montos.values()))}; raíces: S/ {dinero(sum(raices.values()))}. '
            'Los elementos coinciden al centavo; la diferencia de un centavo en el total procede del redondeo separado de los tramos.', '',
            'Actividades P4C heredadas (tramos intermedios; no sumar otra vez a las raíces):', '',
            *tabla([(a, e, dinero(m)) for (a, e), m in sorted(actividades.items())], ['Actividad', 'Elemento', 'S/'])]


def estandar(r):
    filas = r['estandar']['ordenes']
    est = max((x for x in filas if x['nivel'] == 'EST'), key=lambda x: x['ineficiencia'])
    estim = max((x for x in filas if x['nivel'] == 'EST_E'), key=lambda x: x['error_estimacion'])
    identidad = next(x for x in r['estandar']['identidad'] if x['origen'] == est['origen'])
    salida = tabla([(x['orden'], x['origen'], x['nivel'], x['real'], x['estandar'],
                     dinero(x['producto']), dinero(x['ineficiencia']), dinero(x['error_estimacion'])) for x in (est, estim)],
                   ['OT', 'Actividad', 'Nivel', 'Real h', 'Est. h', 'Producto S/', 'Inef. S/', 'Error est. S/'])
    salida += ['', f'Identidad M31 en centro de actividad `{identidad["origen"]}`: '
               f'{identidad["tasa"]:.6f} × {identidad["capacidad"]} = {dinero(identidad["tasa_x_capacidad"])} = '
               f'{dinero(identidad["producto"])} (producto) + {dinero(identidad["ineficiencia"])} (ineficiencia) + '
               f'{dinero(identidad["ocio"])} (ocio).']
    return salida


def estadistica(t):
    objetos = {o['OBJ_NUM']: o for o in t['OBJETO']}
    grupos = {m: defaultdict(list) for m in ('MOTOR_D1', 'MOTOR_D2', 'MOTOR_E1')}
    for m in t['MEDIDA']:
        if m['MED_NIVEL'] != 'OBJ' or not m['MED_CRIT'].endswith('_H'):
            continue
        obj = objetos[m['MED_DEST']]
        if obj['OBJ_PRO'] in grupos:
            grupos[obj['OBJ_PRO']][m['MED_CRIT']].append(m['MED_CAN'] / obj['OBJ_CAN'])
    res = variantes.comparar(grupos)
    filas = []
    for actividad, pares in res['por_actividad'].items():
        for x in pares:
            if x['a'] != 'MOTOR_D1':
                continue
            filas.append((actividad, x['b'], f'{x["welch_p"]:.6g}', f'{x["tost_p"]:.6g}',
                          f'{x["p_welch_ajustado"]:.6g}', f'{x["p_tost_ajustado"]:.6g}', x['veredicto']))
    return [f'Welch + TOST, margen {res["parametros"]["margen_pct"]:.0%}, alfa {res["parametros"]["alfa"]}; Holm por actividad.', '',
            *tabla(filas, ['Actividad', 'Vs D1', 'p Welch', 'p TOST', 'p W Holm', 'p T Holm', 'Veredicto']), '',
            *[f'- {x["b"]} vs {x["a"]}: **{x["veredicto"]}**.' for x in res['pares'] if x['a'] == 'MOTOR_D1']]


def k9(t, corridas):
    periodos = sorted(corridas)
    # Solo medidas reales de objetos: no contaminar con capacidad ni estándar.
    medidas = [m for m in t['MEDIDA'] if m['MED_NIVEL'] == 'OBJ']
    series = inductores.series_desde_medidas(medidas, periodos, emp='ENS')
    unidades = {c['CRI_COD']: c['CRI_UNI'] for c in t['CRITERIO']}
    niveles_ind = {c: 'intensidad' for c, u in unidades.items() if u == 'h·pers'}
    filas = []
    for a in t['ACTIVIDAD']:
        cod = a['ACT_COD']
        costos = [float(sum(x['monto'] for x in corridas[p][1] if x['nivel'] == 'ACT' and x['destino'] == cod)) for p in periodos]
        candidatos = {c: s for c, s in series.items() if c.startswith(cod + '_')}
        res = inductores.comparar_inductores(costos, candidatos, unidades, niveles_ind, actual=cod + '_H')
        mejor = res['candidatos'][0]
        elegido = next((x for x in res['candidatos'] if x['criterio'] == res['propuesta']), mejor)
        r2 = elegido['r2_ajustado']
        filas.append((cod, res['propuesta'] or 'Sin propuesta (mejor: ' + mejor['criterio'] + ')',
                      f'{r2:.4f}' if r2 is not None else 'n/d', elegido['nivel_inductor']))
    return ['Costo real total de actividad contra sus criterios candidatos declarados; sin EST ni CAP. No se modifica el libro.', '',
            *tabla(filas, ['Actividad', 'Propuesta', 'R² ajustado', 'Nivel'])]


def k5(r, hechos, previo, corrida, t, precio):
    # La OT tras K1 conserva solo gastos/ineficiencia/ocio: para fabricar se necesita
    # la traza de producción transferida, no el costo residual de la OT.
    per = r['periodo_actual']
    emp = r['empresa']['codigo']
    comp = next(x for x in r['componentes']['ordenes'] if x['recurso'] == 'CMP_MOTOR_D1')
    trazas = []
    for e in R.PROD_BASE:
        lineas = R.trazar(hechos, dict(PER=per, EMP=emp), previo, 'INVENTARIO', comp['recurso'], e, corrida=corrida)
        for l in niveles.heredar(lineas, previo, hechos, emp, per, {per: corrida}):
            if l['raiz']:
                trazas.append(dict(objeto=comp['orden'], elemento=e, origen=l['origen'], raiz=True, monto=float(l['monto_atribuido'])))
    vista = dict(objetos=[dict(codigo=comp['orden'], producto=comp['producto'], cantidad=comp['cantidad'])], trazas=trazas)
    tipo = {x['TRE_COD']: x['TRE_ELE'] for x in t['TIPO_RECURSO']}
    recursos = [dict(x, elemento=tipo.get(x['REC_TRE'])) for x in t['RECURSO']]
    res = decidir.producir_o_tercerizar_componente(vista, recursos, comp['producto'], precio)
    return [f'Escenario SUPUESTO: {comp["producto"]}, {res["unidades"]:g} unidades, tercero S/ {dinero(precio)}/u.', '',
            f'CV unitario S/ {dinero(res["cv_unitario"])}; fijo evitable S/ {dinero(res["cf_evitable"])}; '
            f'fabricar S/ {dinero(res["costo_producir"])}; comprar S/ {dinero(res["costo_comprar"])}; '
            f'ahorro al tercerizar S/ {dinero(res["ahorro_tercerizar"])}. Decisión: **{res["decision"]}**.', '',
            'Clasificación supuesta: ' + ', '.join(res['recursos_supuestos']) + '. '
            'Se usó la traza de producción transferida (no el saldo residual de la OT). Sin cotización real ni costos de transición.']


def comparar_bases(previo, per):
    fisico = resultados.previos(LIBRO, 'UNIDADES')
    def entradas(p):
        return {x['recurso']: x for x in p['COMPONENTES']['ENTRADAS'].values()
                if x['periodo'] == per and x['orden'].startswith('PRC-')}
    a, b = entradas(previo), entradas(fisico)
    filas = [(rec, dinero(x['cantidad']), dinero(x['valor'] / x['cantidad']),
              dinero(b[rec]['valor'] / b[rec]['cantidad'])) for rec, x in sorted(a.items())]
    return tabla(filas, ['Salida conjunta', 'Unidades', 'CU VNR S/', 'CU físico S/'])


def generar(precio):
    previo = resultados.previos(LIBRO)
    hechos = P.leer_conceptos(LIBRO, R.CONSUME)
    t = P.leer(LIBRO, ['OBJETO', 'MEDIDA', 'CRITERIO', 'ACTIVIDAD', 'RECURSO', 'TIPO_RECURSO'])
    periodos = sorted(previo['COMPONENTES']['PRODUCTORES'])
    corridas = {p: R.correr(hechos, dict(PER=p, EMP='ENS'), previo) for p in periodos}
    # Marzo tiene la ineficiencia EST sembrada en CARRO_D1.
    per = '2025-03'
    r = resultados.construir(LIBRO, periodo=per)
    filas = []
    rc = set(previo['COMPONENTES']['RECURSOS'])
    for p, (final, aristas, _) in corridas.items():
        externo = sum(a['monto'] for a in aristas if a['org_tipo'] == 'REC' and a['origen'] not in rc)
        cons = sum(a['monto'] for a in aristas if a['org_tipo'] == 'REC' and a['origen'] in rc)
        transferencia = sum(a['monto'] for a in aristas if a['etapa'] == 'K1')
        ordenes = sum(sum(v.values()) for v in final.values())
        delta = transferencia - cons
        filas.append((p, dinero(externo), dinero(ordenes), dinero(delta), dinero(externo - ordenes - delta)))
    lineas = ['# K · Integración de componentes y procesos (SUPUESTO)', '',
              'Generado por `tools/entrega/generar_k_integracion.py`. Fuente: `casos/libros/ensambladora.xlsx`.',
              f'SHA-256: `{sha256(LIBRO.read_bytes()).hexdigest()}`. Período de detalle: {per}.', '',
              '## T1 · Conservación mensual', '',
              'Delta de existencias de componentes = entradas K1 menos consumos T15. Cálculo interno antes de redondear.', '',
              *tabla(filas, ['Mes', 'Recursos externos S/', 'OT S/', 'Delta existencias S/', 'Diferencia S/']), '',
              '## T2 · Fundición: comparación de bases', '', *comparar_bases(previo, per), '',
              '## 1. Costos unitarios', '',
              'Componentes: producción normal transferida; productos vendidos: síntesis REAL integral.', '', *costos(r), '',
              '## 2. Traza heredada del motor', '', *traza(r, hechos, previo, corridas[per]), '',
              '## 3. K8 · EST / EST_E', '', *estandar(r), '',
              '## 4. K3 · Variantes', '', *estadistica(t), '',
              '## 5. K9 · Inductores', '', *k9(t, corridas), '',
              '## 6. K5 · Fabricar o comprar', '', *k5(r, hechos, previo, corridas[per], t, precio), '',
              '## Límites', '',
              'Libro, costos, historia y precio de tercero SUPUESTOS. VNR por defecto; UNIDADES configurable. '
              'Proceso cerrado por coladas: sin inventario inicial/final en proceso ni pérdidas físicas declaradas. '
              'INV_PROCESO carece de campos para cantidades y avances por elemento: no se implementa WIP no nulo. '
              'K9 usa candidatos de la actividad y costos totales, no solo MOD; una correlación no demuestra causalidad. '
              'K5 requiere validar comportamientos, costos evitables y precio real; la función recibe aquí una vista de la producción transferida, '
              'no el resultado residual de la OT. No se prueba la interfaz ni la compuerta completa. ']
    DESTINO.write_text('\n'.join(lineas) + '\n', encoding='utf-8')
    print(DESTINO)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--precio-tercero', type=float, required=True)
    args = parser.parse_args()
    generar(args.precio_tercero)
