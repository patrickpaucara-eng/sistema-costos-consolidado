"""Cotejo de real mensual declarado contra el último cierre interno de Costos.
No convierte un cierre de gestión en estados auditados ni acredita caja/IR ausentes.
"""
import json
from pathlib import Path
from math import isclose, isfinite
from decimal import Decimal
from collections import defaultdict
from . import cierre
from .presentacion_resultados import revisar


_PREFIJOS_GASTO = ('Costo de ventas', 'Gastos de administración', 'Gastos de ventas',
                   'Gastos financieros', 'Costo de capacidad ociosa', 'CIF variable sin actividad',
                   'Personal directo sin actividad', 'Servicios directos sin actividad',
                   'Pérdida anormal', 'Pérdidas anormales', 'Ajustes de compra', 'Ineficiencia:', 'Costos')
_ELEMENTOS = ('md', 'mod', 'cif')


def desglose_elementos_real(r):
    """Devuelve MD/MOD/CIF publicados por A, sin inferir ni doble contar componentes.

    Los objetos COMPONENTE solo muestran el costo transferido y pueden tener sus
    elementos en cero; por eso se excluyen y se leen `componentes.ordenes`.
    """
    if not isinstance(r, dict) or r.get('sintesis') != 'REAL':
        return dict(estado='NO DISPONIBLE', filas=[], faltantes=['Falta resultado REAL de Costos'])
    montos = defaultdict(Decimal)
    faltantes = []

    def agregar(producto, valores, referencia):
        if not isinstance(producto, str) or not producto.strip():
            faltantes.append(f'{referencia}: falta producto/recurso')
            return
        for elemento in _ELEMENTOS:
            valor = valores.get(elemento) if isinstance(valores, dict) else None
            if isinstance(valor, bool) or not isinstance(valor, (int, float, Decimal)):
                faltantes.append(f'{producto}/{elemento}: falta importe publicado')
                continue
            importe = Decimal(str(valor))
            if not importe.is_finite():
                faltantes.append(f'{producto}/{elemento}: importe no finito')
                continue
            montos[(producto, elemento)] += importe

    objetos = r.get('objetos')
    if not isinstance(objetos, list):
        faltantes.append('Falta tabla de objetos REAL')
    else:
        for i, objeto in enumerate(objetos):
            if not isinstance(objeto, dict):
                faltantes.append(f'Objeto {i + 1}: fila inválida')
                continue
            if objeto.get('tipo') == 'COMPONENTE':
                continue
            agregar(objeto.get('producto'), objeto, f"Objeto {objeto.get('codigo', i + 1)}")

    componentes = r.get('componentes')
    ordenes = componentes.get('ordenes') if isinstance(componentes, dict) else None
    if ordenes is not None and not isinstance(ordenes, list):
        faltantes.append('componentes.ordenes: formato inválido')
        ordenes = []
    for i, orden in enumerate(ordenes or []):
        if not isinstance(orden, dict):
            faltantes.append(f'Orden de componente {i + 1}: fila inválida')
            continue
        agregar(orden.get('recurso'), orden, f"Orden {orden.get('orden', i + 1)}")

    filas = [dict(producto=producto, elemento=elemento, importe=float(importe))
             for (producto, elemento), importe in sorted(montos.items())]
    estado = 'NO DISPONIBLE' if not filas else 'PARCIAL' if faltantes else 'DISPONIBLE'
    return dict(estado=estado, filas=filas, faltantes=sorted(set(faltantes)))


def partidas_reconocidas(r):
    """Conservar la separación entre ingresos y gastos, incluidas reversiones.
    El vocabulario del ER vigente distingue gastos de ventas, pérdidas, ocio,
    ajustes de compra e ineficiencia. No interpretar gastos financieros como interés.
    Si aparece una partida desconocida, abstenerse en vez de asignarla por su signo.
    """
    ventas = []; ingresos = []; gastos = []
    for f in r['estado_resultados']:
        if f['categoria'] == 'IMPUESTOS':
            continue
        x = Decimal(str(f['importe'])); k = f['concepto']
        if k in ('Ventas netas', 'Ventas') and f['categoria'] == 'OPERACION': ventas.append(x)
        elif k.startswith(_PREFIJOS_GASTO): gastos.append(-x)
        elif k.startswith(('Otros ingresos', 'Ingresos por')): ingresos.append(x)
        else: return None
    if len(ventas) != 1 or not gastos:
        return None
    return dict(ventas_a=float(ventas[0]), ingresos_a=float(sum(ingresos)), gastos_a=float(sum(gastos)))


def desglose_acreditable(r, partidas):
    """Desglose declarado en el cierre, nunca inferido de gasto financiero neto.

    La revelación vigente solo descompone partidas netas de gasto. Una reversión
    positiva no desglosada impide deducir la depreciación neta por diferencia.
    """
    vals = {}
    er = r['estado_resultados']
    fin = [x['importe'] for x in er if x['categoria'] == 'FINANCIACION']
    if fin and all(x == 0 for x in fin):
        vals['interes_devengado'] = 0
        rg = r.get('revelacion_gastos') or {}
        reversion = any(x['importe'] > 0 and x['concepto'].startswith(_PREFIJOS_GASTO) for x in er)
        if rg.get('estado') == 'CONCILIADO_DECLARADO' and not reversion:
            dep = sum(Decimal(str(x['importe'])) for x in rg['filas'] if x['naturaleza'] == 'DEPRECIACION')
            vals['depreciacion'] = float(dep)
            vals['costos_y_gastos'] = float(Decimal(str(partidas['gastos_a'])) - dep)
    imp = [x['importe'] for x in er if x['categoria'] == 'IMPUESTOS']
    if imp:
        vals['ir_devengado'] = float(-sum(Decimal(str(x)) for x in imp))
    return vals


def cotejar(carpeta, empresa_id, publicado):
    cierres = cierre.listar(carpeta, empresa_id)
    controles = []
    for f in publicado['filas']:
        mes = f['mes']
        cs = [c for c in cierres if c['periodo'] == mes]
        fila = dict(mes=mes, cierre=None, ventas_a=None, ventas_declaradas=f['ventas'],
                    resultado_a=None, resultado_declarado=f['ventas']+f['ingresos_externos']-f['costos_y_gastos']-f['depreciacion']-f['interes_devengado'],
                    ingresos_a=None, ingresos_declarados=f['ingresos_externos'], gastos_a=None,
                    gastos_declarados=f['costos_y_gastos']+f['depreciacion']+f['interes_devengado'],
                    depreciacion_a=None, depreciacion_declarada=f['depreciacion'],
                    interes_a=None, interes_declarado=f['interes_devengado'],
                    costos_y_gastos_a=None, costos_y_gastos_declarados=f['costos_y_gastos'],
                    ir_a=None, ir_declarado=f['ir_devengado'],
                    estado='SIN CIERRE APROBADO', nota='Caja e impuesto no acreditados por este cotejo. No separa depreciación ni intereses sin fuente específica.')
        if cs:
            c = max(cs, key=lambda x: x['version'])
            fila['cierre'] = c['id']
            if c['estado'] == 'APROBADO':
                if cierre.verificar(carpeta, c['id'])['estado'] != 'INTEGRO':
                    fila['estado'] = 'CIERRE ALTERADO'
                else:
                    p = json.loads((Path(carpeta)/'resultados'/'cierres'/f"{c['id']}.json").read_text(encoding='utf-8'))
                    r = p['resultados']['CONTABLE']
                    identidad = (r['empresa']['codigo'], r['moneda'], r['periodo_actual'])
                    if identidad != (publicado['empresa'], publicado['moneda'], mes):
                        fila['estado'] = 'IDENTIDAD INCOMPATIBLE'
                    else:
                        rev = revisar(r)
                        fila['ventas_a'] = r['kpi'].get('ventas')
                        fila['resultado_a'] = rev['subtotales'][2]['importe']
                        real = (p.get('resultados') or {}).get('REAL')
                        detalle_elementos = desglose_elementos_real(real)
                        fila['desglose_elementos_estado'] = detalle_elementos['estado']
                        fila['desglose_elementos_a'] = detalle_elementos['filas']
                        fila['desglose_elementos_faltantes'] = detalle_elementos['faltantes']
                        fila['desglose_elementos_fuente'] = c['id'] + ':' + c['huella']
                        revelacion = r.get('revelacion_gastos') or {}
                        revelacion_estado = revelacion.get('estado', 'NO DISPONIBLE')
                        detalle_gastos = revelacion.get('filas') or []
                        fila['desglose_gastos_estado'] = revelacion_estado
                        fila['desglose_gastos_a'] = [
                            dict(categoria=x.get('categoria'), partida=x.get('partida'),
                                 naturaleza=x.get('naturaleza'), funcion=x.get('funcion'),
                                 importe=x.get('importe'))
                            for x in detalle_gastos if isinstance(x, dict)
                        ]
                        fila['desglose_gastos_faltantes'] = list(revelacion.get('pendientes') or [])
                        fila['desglose_gastos_fuente'] = c['id'] + ':' + c['huella']
                        partidas = partidas_reconocidas(r)
                        pares = [(fila['ventas_a'], fila['ventas_declaradas']), (fila['resultado_a'], fila['resultado_declarado'])]
                        if partidas is not None:
                            fila['ingresos_a'] = partidas['ingresos_a']; fila['gastos_a'] = partidas['gastos_a']
                            pares.extend([(partidas['ventas_a'], fila['ventas_a']), (fila['ingresos_a'], fila['ingresos_declarados']), (fila['gastos_a'], fila['gastos_declarados'])])
                            desglose = desglose_acreditable(r, partidas)
                            for campo, etiqueta in [('depreciacion', 'depreciacion'), ('interes_devengado', 'interes'), ('costos_y_gastos', 'costos_y_gastos'), ('ir_devengado', 'ir')]:
                                if campo in desglose:
                                    fila[etiqueta+'_a'] = desglose[campo]
                                    pares.append((desglose[campo], f[campo]))
                            if desglose:
                                fila['nota'] = ('Caja no acreditada. Solo se cotejan los desgloses publicados; '
                                                'no acredita contabilidad externa. ' +
                                                ('IR publicado en el cierre.' if 'ir_devengado' in desglose else 'IR no publicado.'))
                        else:
                            fila['nota'] += ' No se pudo separar ingresos y gastos por partidas reconocidas.'
                        if partidas is None or not all(type(x) in (float,int) and isfinite(x) for par in pares for x in par) or any(x['estado'] != 'CONCILIA' for x in rev['controles']):
                            fila['estado'] = 'PARTIDAS INSUFICIENTES'
                        else:
                            fila['estado'] = 'COINCIDE PARCIAL' if all(isclose(a,b,rel_tol=0,abs_tol=.01) for a,b in pares) else 'DIFERENCIA'
        controles.append(fila)
    return dict(publicado, control_cierre_a=controles)


def plantilla_cierres(carpeta, empresa_id, corte):
    """Prellena solo los importes acreditables por los cierres internos.

    Las celdas no acreditadas quedan vacías, con comentarios. El usuario
    aporta tesorería, IR y desglose no publicado; no se genera un real ficticio.
    """
    from datetime import date
    from io import BytesIO
    from openpyxl import load_workbook
    from openpyxl.comments import Comment
    from planeamiento.archivos_usuario import plantilla
    from planeamiento.forecast_trimestral import CAMPOS
    from .calculo_local import ruta_libro
    from .semillas import ficha_espacio
    fecha = date.fromisoformat(corte+'-01')
    if fecha.isoformat()[:7] != corte: raise ValueError('Corte inválido')
    libro = ruta_libro(carpeta, empresa_id)
    cs = cierre.listar(carpeta, empresa_id)
    meses = [f'{fecha.year}-{i:02d}' for i in range(1, fecha.month+1)]
    filas = {}; ident = None; huellas = []
    for mes in meses:
        candidatos = [c for c in cs if c['periodo']==mes]
        if not candidatos: continue
        c = max(candidatos, key=lambda x:x['version'])
        if c['estado']!='APROBADO' or cierre.verificar(carpeta,c['id'])['estado']!='INTEGRO':continue
        p = json.loads((Path(carpeta)/'resultados'/'cierres'/f"{c['id']}.json").read_text(encoding='utf-8'))
        r=p['resultados']['CONTABLE']; clave=(r['empresa']['codigo'],r['moneda'])
        if r['periodo_actual']!=mes or (ident is not None and ident!=clave):raise ValueError('Identidad incompatible entre cierres')
        rev=revisar(r); partidas=partidas_reconocidas(r)
        if partidas is None or any(x['estado']!='CONCILIA' for x in rev['controles']):continue
        ident=clave; huellas.append(c['id']+':'+c['huella'])
        vals=dict(ventas=partidas['ventas_a'], ingresos_externos=partidas['ingresos_a'])
        vals.update(desglose_acreditable(r, partidas))
        filas[mes]=(vals,c['id'])
    if ident is None:raise ValueError('No hay cierres CONTABLE aprobados, íntegros y conciliados en el año seleccionado')
    w=load_workbook(BytesIO(plantilla('real_mensual')))
    prueba=not empresa_id.startswith('esp_') or ficha_espacio(libro) is not None
    fuente='Cierres CONTABLE internos; completar importes no publicados. '+ '; '.join(huellas)
    control=dict(empresa=ident[0],moneda=ident[1],corte=corte,fuente=fuente,solo_prueba='SI' if prueba else 'NO')
    for a,b in w['CONTROL'].iter_rows(min_row=2): b.value=control[a.value]
    s=w['REAL_MENSUAL']
    for mes in meses:
        vals,referencia=filas.get(mes,({},'Sin cierre aprobado'))
        s.append([mes,*[vals.get(k) for k in CAMPOS]])
        for k,cell in zip(CAMPOS,list(s[s.max_row])[1:]):
            cell.comment=Comment(referencia if k in vals else 'Completar desde fuente acreditada; ausencia no significa cero. '+referencia,'REYNA')
    out=BytesIO();w.save(out);w.close();return out.getvalue()
