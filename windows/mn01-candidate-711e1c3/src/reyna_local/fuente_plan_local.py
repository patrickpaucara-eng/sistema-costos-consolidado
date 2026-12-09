"""Frontera del dueño local: constancias externas declaradas, nunca datos HTTP.
El fichero de configuración es un sobre de intercambio, no un saldo ni un DBD.
"""
import json
from calendar import monthrange
from datetime import date
from hashlib import sha256
from pathlib import Path
from planeamiento.enlace_pres import FuenteA, _fecha_a
from planeamiento.adaptador_sync import AdaptadorSincronizacion


def ambito_libro(empresa, libro):
    if empresa.startswith('esp_'):
        ambito = libro.parent.name
        if empresa != 'esp_'+ambito[:12] or len(ambito)!=32:
            raise ValueError('Ámbito del espacio inválido')
        return ambito
    raise ValueError('Operación real: utilice un espacio empresarial, no un libro de ensayo')


def ruta_fuentes(carpeta, ambito):
    return Path(carpeta)/'planeamiento'/'fuentes'/f'{ambito}.json'


def _pares(pares):
    d = {}
    for k,v in pares:
        if k in d:
            raise ValueError('Clave de constancia duplicada')
        d[k] = v
    return d


def _constante(_):
    raise ValueError('Constancia no finita')


def _leer_sobre(carpeta, ambito):
    p = ruta_fuentes(carpeta,ambito)
    x = p.with_suffix('.xlsx')
    if p.is_file() and x.is_file():
        raise ValueError('Dos fuentes PRES activas: conserve una sola (JSON o XLSX)')
    if x.is_file():
        from .fuentes_excel import leer
        return leer(x)
    if not p.is_file():
        raise ValueError('Falta sobre de fuentes PRES del responsable local')
    if p.stat().st_size > 8*1024*1024:
        raise ValueError('Sobre PRES excede límite')
    return json.loads(p.read_bytes(),object_pairs_hook=_pares,parse_constant=_constante)


def leer_fuentes(carpeta, ambito, contenido):
    d = _leer_sobre(carpeta,ambito)
    campos = {'ambito','real_sha256','autoridades','cobertura','plan','apertura','pendientes','constancias'}
    if not isinstance(d,dict) or set(d)!=campos or d['ambito']!=ambito:
        raise ValueError('Sobre PRES inválido o de otro ámbito')
    if d['real_sha256'] != sha256(contenido).hexdigest():
        raise ValueError('Sobre PRES desactualizado: no acredita la captura REAL actual')
    if not isinstance(d['plan'],dict) or not isinstance(d['constancias'],list) or not isinstance(d['pendientes'],list):
        raise ValueError('Sobre PRES incompleto')
    _validar_constancias(d['constancias'])
    return d


def _validar_constancias(constancias):
    from planeamiento.enlace_pres import CLASES, _fuente_declarada
    vistos = set()
    for x in constancias:
        if not isinstance(x,dict) or set(x)!={'hecho','constancia'}:
            raise ValueError('Constancia de hecho inválida')
        ref = x['hecho']
        if not isinstance(ref,dict) or set(ref)!={'clase','referencia'}:
            raise ValueError('Referencia de constancia inválida')
        if not all(isinstance(v,str) and v.strip() for v in ref.values()) or ref['clase'] not in CLASES:
            raise ValueError('Clase o referencia de constancia inválida')
        clave = (ref['clase'],ref['referencia'])
        if clave in vistos:
            raise ValueError('Constancia duplicada')
        vistos.add(clave)
        _fuente_declarada(x['constancia'])


def _validar_cobertura(d, f):
    cobertura = d['cobertura']
    if not isinstance(cobertura,dict) or set(cobertura)!={'responsable','corte','autoridades_revisadas','referencia'}:
        raise ValueError('Falta constancia de cobertura de las fuentes')
    if not all(isinstance(cobertura[k],str) and cobertura[k].strip() for k in ('responsable','referencia')):
        raise ValueError('Falta responsable o referencia de cobertura')
    revisadas = cobertura['autoridades_revisadas']
    exigidas = {v for v in f.autoridades.values() if v is not None}
    if not isinstance(revisadas,list) or any(not isinstance(v,str) for v in revisadas) or set(revisadas)!=exigidas:
        raise ValueError('No se acreditó revisión de todas las autoridades declaradas')
    if cobertura['corte']!=d['plan'].get('fecha_corte'):
        raise ValueError('Cobertura no corresponde al corte PLAN')
    f.comprobar_corte(cobertura['corte'])


def _pendientes_periodo(f, corte, constancias):
    """DBD de calidad/paradas solo acredita mes. Un corte intramensual no
    permite suponer que el evento ocurrió antes de la apertura."""
    for tabla,clase,prefijo in [('RECHAZO','RECHAZO','RCZ'),('PARADA','PARADA','PDA')]:
        for e in f.tablas.get(tabla,[]):
            mes = str(e.get(prefijo+'_PER'))
            if e.get(prefijo+'_EMP')!=f.empresa or not corte[:7]<=mes<=f.periodo:
                continue
            ref = dict(clase=clase,referencia=str(e[prefijo+'_NUM']))
            fechas = [x['constancia']['datos'].get('fecha_hecho') for x in constancias
                      if x.get('hecho')==ref]
            ultimo = monthrange(int(mes[:4]),int(mes[5:]))[1]
            if len(fechas)==1 and fechas[0] is not None:
                fecha = date.fromisoformat(fechas[0]).isoformat()
                if fecha[:7]!=mes:
                    raise ValueError('Fecha de constancia no concilia período del parte')
                if fecha<=corte:
                    continue
            elif mes==corte[:7] and int(corte[-2:])==ultimo:
                continue
            yield dict(autoridad='MN01',**ref)


def _pendientes_constancias(f, corte, constancias):
    # Una fuente externa conocida no puede desaparecer por omisión de pendientes.
    for x in constancias:
        ref = x['hecho']; d = x['constancia']['datos']
        externo = d.get('hecho_externo')
        if not isinstance(externo,dict):
            continue
        if (externo.get('ambito'),externo.get('empresa'),externo.get('moneda')) != (f.ambito,f.empresa,f.moneda):
            raise ValueError('Constancia externa de otro ámbito')
        fecha = date.fromisoformat(externo['fecha_hecho']).isoformat()
        if fecha>corte:
            yield dict(autoridad=externo['autoridad'],**ref)


def _referencias(f, corte_apertura, pendientes, constancias=()):
    vistos = list(pendientes)
    for e in f.tablas['EVENTO']:
        clase = e.get('EVE_TRX')
        if e.get('EVE_EMP')!=f.empresa or clase not in ('T14','T15','T17','T18','T19','T20'):
            continue
        if corte_apertura < _fecha_a(e['EVE_FEC']) and str(e['EVE_PER'])<=f.periodo:
            vistos.append(dict(autoridad='MN01',clase=clase,referencia=str(e['EVE_NUM'])))
    vistos.extend(_pendientes_periodo(f,corte_apertura,constancias))
    vistos.extend(_pendientes_constancias(f,corte_apertura,constancias))
    propios = {str(o['OBJ_NUM']) for o in f.tablas.get('OBJETO',[]) if o.get('OBJ_EMP')==f.empresa}
    for r in f.tablas.get('_ReynaRecibos',[]):
        resp, cmd = json.loads(r['response']), json.loads(r['command'])
        if r['status']==200 and resp.get('transaction')=='T09+T13' and cmd.get('operation')=='aceptar_cotizacion':
            if str(resp.get('objeto')) in propios and corte_apertura < _fecha_a(cmd['fecha']):
                vistos.append(dict(autoridad='MN01',clase='PEDIDO',referencia=str(resp['objeto'])))
    return vistos


def montar(puente, carpeta, ambito, libro, contenido, *, otros, plan_importado=None):
    if contenido is None:
        raise ValueError('Falta publicación REAL vigente')
    d = leer_fuentes(carpeta,ambito,contenido)
    f = FuenteA(libro.read_bytes(),contenido,ambito=ambito,autoridades=d['autoridades'])
    _validar_cobertura(d,f)
    from .plan_local import _validar_credito_disponible, _CONTROLES
    if _CONTROLES & d['plan'].keys():
        raise ValueError('Control económico no procede de constancia declarada')
    _validar_credito_disponible(d['plan'])
    if plan_importado is not None and plan_importado != d['plan']:
        raise ValueError('PLAN importado difiere del PLAN acreditado por responsable PRES')
    def lectura(accion, ref):
        if accion=='diagnostico':
            return dict(fuente=f)
        if accion=='cargar':
            if d['pendientes']:
                raise ValueError('Apertura con hechos pendientes: concilie primero')
            return dict(fuente=f,plan=d['plan'],constancia=d['apertura'])
        estado = puente._abrir().estado()
        apertura = estado['modelo_apertura']['pres_apertura']
        if apertura['autoridades'] != f.autoridades:
            raise ValueError('Autoridades cambiaron: requiere conciliación de apertura')
        if accion=='vigencia':
            return dict(fuente=f,plan=d['plan'],
                        referencias_pendientes=_referencias(f,apertura['corte'],d['pendientes'],d['constancias']))
        matches = [x for x in d['constancias'] if isinstance(x,dict) and x.get('hecho')==ref]
        if len(matches)!=1 or set(matches[0])!={'hecho','constancia'}:
            raise ValueError('Falta constancia única vinculada a la referencia')
        return dict(fuente=f,plan=d['plan'],constancia=matches[0]['constancia'])
    return AdaptadorSincronizacion(puente,lectura,otros=otros)
