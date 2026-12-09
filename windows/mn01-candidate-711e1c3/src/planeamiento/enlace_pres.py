"""K7K: frontera de hechos acreditados A/PRES, sin tablas ni cambios a C39.
Objetos de transporte internos, NO aceptables como JSON del navegador.
La autenticidad de documentos externos corresponde al anfitrión/responsable.
"""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from .sintesis import monto
from .eventos import PEDIDO, TIPOS_EVENTO, DATO_MAESTRO

CONSUMO = 'Consumo acreditado'
CLASES = {'PEDIDO','COMPRA','T14','T15','T17','T18','T19','T20','RECHAZO','PARADA','REINICIO','PAGO','REVERSA_PAGO','MAESTRO','PUBLICACION'}
ACTIVOS = {'comprometido', 'en_ejecucion'}
CAMPOS = {'compromisos', 'documentos', 'tesoreria', 'partidas', 'parametros', 'recursos'}
_RESERVADOS_RECEPTOR = {'id', 'tipo', 'fecha', 'fuente_a', 'constancia_pres',
    'publicacion_c39', 'bloqueo_pres', 'fecha_corte_publicacion', 'rectificacion',
    'intercambio_c02'}


def _texto(x):
    if not isinstance(x, str) or not x.strip():
        raise ValueError('Referencia o evidencia explícita requerida')
    return x


def _fecha(x):
    if not isinstance(x, str) or date.fromisoformat(x).isoformat() != x:
        raise ValueError('Fecha ISO requerida')
    return x


def _fecha_a(x):
    if isinstance(x, datetime):
        return x.date().isoformat()
    if isinstance(x, date):
        return x.isoformat()
    return datetime.strptime(str(x), '%Y%m%d').date().isoformat()


def _hash(x):
    from .coordinador import _huella
    return _huella(x)


def _json(x):
    # Las filas A se conservan sin convertir identificadores numéricos en floats.
    return json.loads(json.dumps(x, ensure_ascii=False, allow_nan=False,
        default=lambda v: v.isoformat() if isinstance(v, (datetime, date)) else str(v)))


def _igual(a, b, tolerancia=Decimal('0.00000001')):
    if isinstance(a, bool) or isinstance(b, bool):
        raise ValueError('Valor numérico inválido')
    x, y = Decimal(str(a)), Decimal(str(b))
    if not x.is_finite() or not y.is_finite() or abs(x-y) > tolerancia:
        raise ValueError(f'No concilia: {a} frente a {b}')


def _una(filas, **clave):
    r = [x for x in filas if all(str(x.get(k)) == str(v) for k, v in clave.items())]
    if len(r) != 1:
        raise ValueError('Referencia A inexistente o ambigua: '+str(clave))
    return r[0]


def _fuente_declarada(d):
    """Constancia estructurada del proveedor servidor: no es firma bancaria.
    Conservar la referencia, responsable y contenido exacto, sin inferirlo de A.
    """
    if not isinstance(d, dict) or set(d) != {'referencia', 'responsable', 'fecha', 'datos'}:
        raise ValueError('Falta constancia acreditada: referencia, responsable, fecha y datos')
    _texto(d['referencia']); _texto(d['responsable']); _fecha(d['fecha'])
    if not isinstance(d['datos'], dict):
        raise ValueError('Datos de constancia inválidos')
    # JSON estricto, independiente de objetos mutables del anfitrión.
    return json.loads(json.dumps(d, allow_nan=False))


def validar_identidad(meta, bloque):
    if not isinstance(meta,dict) or set(meta)!={'empresa','moneda','ambito','proveedor','periodo','referencia'}:
        raise ValueError('Identidad externa incompleta')
    for v in meta.values(): _texto(v)
    if meta['periodo']!=bloque['periodo_base']: raise ValueError('Período externo no concilia C39')
    return deepcopy(meta)


def _autoridades(proveedor, autoridades):
    a={k:proveedor for k in CLASES}
    if proveedor=='MN01':
        # A no acredita por sí solo órdenes de compra, tesorería ni reinicios.
        for k in ('COMPRA','PAGO','REVERSA_PAGO','REINICIO','MAESTRO'): a[k]=None
    if autoridades is not None:
        if not isinstance(autoridades,dict) or set(autoridades)-CLASES: raise ValueError('Autoridad desconocida')
        a.update({k:_texto(v) for k,v in autoridades.items()})
    return a


def identidad_hecho(f):
    return 'A:'+_hash([f['ambito'],f['empresa'],f.get('autoridad','MN01'),f['clase'],f['clave']])


def _validar_constancia_apertura(c, corte):
    if c['fecha']!=corte: raise ValueError('Constancia de apertura no corresponde al corte')
    s=deepcopy(c['datos'])
    if set(s)!=CAMPOS or any(not isinstance(s[k],dict) for k in CAMPOS):
        raise ValueError('Apertura requiere seis colecciones PRES, incluso vacías declaradas')
    return s


def _armar_hecho(fuente, plan, snapshot, clase, clave, c, h, evidencia, fecha, *, autoridad):
    from .puente import paquete_publicacion
    a=snapshot['modelo_apertura'].get('pres_apertura') or {}; actual=snapshot['modelo']['fuente_c39']
    if (fuente.empresa,fuente.moneda,fuente.ambito)!=(a.get('empresa'),a.get('moneda'),a.get('ambito')):
        raise ValueError('Hecho de otro ámbito/empresa/moneda')
    if autoridad!=a.get('autoridades',{}).get(clase,a.get('proveedor','MN01')):
        raise ValueError('Fuente no autorizada para la clase')
    corte=_fecha(plan['fecha_corte']); _fecha(fecha)
    if fecha>corte or c['fecha']>corte or c['fecha']<fecha: raise ValueError('Fechas de hecho, constancia y publicación incompatibles')
    if fecha<=a['corte']: raise ValueError('Hecho anterior o incluido en apertura; no duplicar')
    if corte<actual['corte']: raise ValueError('Corte de publicación retrocede')
    f=dict(empresa=fuente.empresa,moneda=fuente.moneda,ambito=fuente.ambito,autoridad=autoridad,clase=clase,clave=str(clave),
           fecha=fecha,archivo_sha256=sha256(fuente.contenido).hexdigest(),datos=evidencia,datos_sha256=_hash(evidencia))
    if hasattr(fuente,'libro_sha'): f['libro_sha256']=fuente.libro_sha
    h.update(id=identidad_hecho(f),fecha=fecha,fecha_corte_publicacion=corte,fuente_a=f,constancia_pres=c)
    pub=paquete_publicacion(fuente.contenido,plan,snapshot['modelo']['c39_huella'],anterior_publicacion=actual['huella_publicacion'],identidad=getattr(fuente,'identidad',None))
    return HechoAcreditado(h,pub)


# Los nombres T14/T15 y origen_a se preservan como alias históricos de PRES.
# El receptor no requiere que el emisor sea MN01.
_CAMPOS_HECHO={
 'PEDIDO':('ot','cliente','producto','cantidad','compromiso','partida','importe_comprometido','fecha_entrega','precio','multa'),
 'COMPRA':('compromiso','partida','material','proveedor','cantidad','importe_comprometido','saldo_pago_pendiente','fecha_prevista','fecha_pago'),
 'T14':('lineas_a','vinculos','documento','proveedor','comprobante','vencimiento','fecha_programada','importe_documento','diferencia_documento'),
 'T15':('ot','lineas_a','compromiso'),
 'T17':('lineas_a','partida','importe_ejecutado','tratamiento_pres','referencia_devengo'),
 'T18':('ot','lineas_a','compromiso','terminado'),
 'T19':('lineas_a',),
 'T20':('lineas_a','compromiso','cliente','comprobante','documento','vencimiento','fecha_programada','importe_documento','diferencia_documento'),
 'RECHAZO':('ot','cantidad_mala','compromiso'),
 'PARADA':('recurso','desde','hasta','inicio','fin'),
 'REINICIO':('recurso','desde','hasta','inicio','fin','parada'),
 'PAGO':('documento','tesoreria','monto','sentido'),
 'REVERSA_PAGO':('documento','tesoreria','monto','sentido','rectifica'),
 'MAESTRO':('entidad','vigencia','valor'),
 'PUBLICACION':('motivo_publicacion',),
}
_TIPOS={'PEDIDO':PEDIDO,'COMPRA':'Compromiso compra acreditado','T14':TIPOS_EVENTO[1], 'T15':CONSUMO,
 'T17':'Costo suministrado acreditado','T18':'Terminación acreditada','T19':'Pérdida acreditada','T20':'Venta acreditada',
 'RECHAZO':TIPOS_EVENTO[4],'PARADA':TIPOS_EVENTO[2],'REINICIO':TIPOS_EVENTO[2], 'PAGO':TIPOS_EVENTO[3],
 'REVERSA_PAGO':'Contrapartida de tesorería','MAESTRO':DATO_MAESTRO,'PUBLICACION':'Publicación actualizada'}


class FuenteExterna:
    """Puerto normalizado de hechos y apertura. Solo el proveedor autenticado
    por el anfitrión puede instanciarlo; no autentica documentos por sí mismo.
    El C39 se obtiene de los proveedores existentes (Excel, JSON, etc.).
    """
    def __init__(self, proveedor, *, identidad, autoridades=None):
        from .c39 import validar_bloque
        self.bloque=validar_bloque(proveedor.leer())
        self.identidad=validar_identidad(identidad,self.bloque)
        self.empresa=self.identidad['empresa']; self.moneda=self.identidad['moneda']; self.ambito=self.identidad['ambito']
        self.proveedor=self.identidad['proveedor']; self.periodo=self.identidad['periodo']
        self.autoridades=_autoridades(self.proveedor,autoridades)
        self.contenido=json.dumps(self.bloque,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()

    def apertura(self, plan, constancia):
        from .puente import preparar_publicacion
        c=_fuente_declarada(constancia); corte=_fecha(plan['fecha_corte']); s=_validar_constancia_apertura(c,corte)
        if self.periodo>corte[:7]: raise ValueError('Publicación posterior al corte')
        m=preparar_publicacion(self.contenido,plan,identidad=self.identidad)
        validar_estado(s,m)
        ev=dict(empresa=self.empresa,moneda=self.moneda,ambito=self.ambito,proveedor=self.proveedor,autoridades=self.autoridades,
                corte=corte,publicacion=m['fuente_c39']['huella_publicacion'],constancia=c,estado_sha256=_hash(s),identidad=self.identidad)
        return AperturaPRES(s,ev)

    def hecho(self, plan, snapshot, *, clase, clave, constancia, registro):
        """Registro normalizado del sistema de origen, separado de imputación PRES.
        No se acepta una afirmación del navegador como documento acreditado.
        Campos económicos/físicos de origen deben estar en registro, no solo en el vínculo.
        """
        if clave is None or isinstance(clave,bool): raise ValueError('Clave de fuente inválida')
        c=_fuente_declarada(constancia); d=c['datos']; k=_texto(str(clave))
        r=_json(registro)
        if clase not in CLASES or not isinstance(r,dict) or (r.get('empresa'),r.get('moneda'),r.get('ambito'),r.get('clase'),r.get('clave'))!=(self.empresa,self.moneda,self.ambito,clase,k):
            raise ValueError('Registro externo ajeno o clase inválida')
        autoridad=_texto(r.get('autoridad')); fecha=_fecha(r.get('fecha_hecho'))
        datos=r.get('datos')
        if not isinstance(datos,dict): raise ValueError('Registro externo sin datos')
        # Las referencias/valores de origen se conservan y no se pueden sobreescribir.
        if any(x in datos and datos[x]!=y for x,y in d.items() if x!='motivo_atraso'):
            raise ValueError('Imputación contradice registro externo')
        if _RESERVADOS_RECEPTOR & (r.keys()|datos.keys()|d.keys()):
            raise ValueError('Campos internos reservados')
        h=dict(tipo=_TIPOS[clase]); h.update(datos); h.update(d)
        # Exigir valores primarios en el documento, no permitir inventarlos mediante imputación.
        origen={'PEDIDO':('ot','cliente','producto','cantidad','precio'), 'COMPRA':('material','proveedor','cantidad','saldo_pago_pendiente'),
          'T14':('lineas_a','proveedor','comprobante','importe_documento','diferencia_documento'), 'T15':('ot','lineas_a'),
          'T17':('lineas_a',), 'T18':('ot','lineas_a','terminado'), 'T19':('lineas_a',),
          'T20':('lineas_a','cliente','comprobante','importe_documento','diferencia_documento'), 'RECHAZO':('ot','cantidad_mala'),
          'PARADA':('recurso','inicio','fin'), 'REINICIO':('recurso','inicio','fin','parada'),
          'PAGO':('monto','sentido','referencia_documento','contraparte','cuenta'), 'REVERSA_PAGO':('monto','sentido','referencia_documento','contraparte','cuenta','rectifica'),
          'MAESTRO':('entidad','vigencia','valor'),'PUBLICACION':('motivo_publicacion','huella_c39')}[clase]
        if any(x not in datos or datos[x] is None for x in origen): raise ValueError('Registro externo incompleto en dato de origen')
        if clase=='PUBLICACION' and datos['huella_c39']!=self.bloque['huella']: raise ValueError('Huella publicada no concilia')
        if clase in ('PARADA','REINICIO'): h['accion']='parar' if clase=='PARADA' else 'reiniciar'
        if clase=='T14': h.update(proveedor_a=datos['proveedor'],comprobante_a=datos['comprobante'])
        faltan=[x for x in _CAMPOS_HECHO[clase] if x not in h or h[x] is None]
        if faltan: h['bloqueo_pres']='Faltan vínculos/datos acreditados: '+', '.join(faltan)
        return _armar_hecho(self,plan,snapshot,clase,k,c,h,r,fecha,autoridad=autoridad)


@dataclass(frozen=True)
class AperturaPRES:
    estado: dict
    evidencia: dict


@dataclass(frozen=True)
class HechoAcreditado:
    hecho: dict
    publicacion: dict | None


class FuenteA:
    """Lee la misma captura XLSX sellada por REAL. Ruta elegida por el anfitrión.
    No lee sobres, no modifica el libro. `ambito` es el identificador estable del
    espacio A (en libros gestionados se contrasta con _ReynaEspacio).
    """
    def __init__(self, libro, contenido, *, ambito, autoridades=None):
        from openpyxl import load_workbook
        from reyna_local.calculo_local import huella_resultado
        from .contrato_a import leer_a_contenido
        self.ambito = _texto(ambito)
        self.proveedor='MN01'; self.autoridades=_autoridades(self.proveedor,autoridades)
        self.contenido = bytes(contenido)
        r = json.loads(self.contenido)
        lectura = leer_a_contenido(self.contenido)
        if r.get('sintesis') != 'REAL' or lectura.get('fixture') or not lectura.get('empresa') or 'planeamiento' not in lectura:
            raise ValueError('Se exige publicación REAL completa de A')
        self.empresa = _texto(lectura['empresa']['codigo']); self.moneda = _texto(lectura['moneda'])
        self.periodo = lectura['periodo']; self.bloque = lectura['planeamiento']
        if self.periodo != self.bloque['periodo_base']:
            raise ValueError('Corte C39 no coincide con REAL')
        raw = Path(libro).read_bytes() if not isinstance(libro, bytes) else libro
        self.libro_sha = sha256(raw).hexdigest()
        sello = r.get('sello') or {}
        if sello.get('huella_libro') != self.libro_sha or sello.get('huella_resultado') != huella_resultado(r):
            raise ValueError('Libro y publicación REAL no concilian sus sellos')
        self.tablas = {}
        w = load_workbook(BytesIO(raw), read_only=True, data_only=True, keep_links=False)
        try:
            for n in ('EMPRESA','EVENTO','LINEA','OBJETO','RECURSO','ESTIMACION','ESCENARIO_REF','RECHAZO','PARADA','VENTA','_ReynaEspacio','_ReynaRecibos'):
                if n not in w: continue
                it = iter(w[n].values); cab = next(it, ())
                if len(set(cab)) != len(cab): raise ValueError('Cabecera A duplicada: '+n)
                self.tablas[n] = [dict(zip(cab, f)) for f in it if any(v is not None for v in f)]
        finally:
            w.close()
        empresa = _una(self.tablas['EMPRESA'], EMP_COD=self.empresa)
        if empresa.get('EMP_MON_FUN') not in (None, self.moneda):
            raise ValueError('Moneda de libro distinta de publicación')
        if '_ReynaEspacio' in self.tablas:
            meta = {x['key']:x['value'] for x in self.tablas['_ReynaEspacio']}
            if meta.get('id') != self.ambito or meta.get('company_code') != self.empresa:
                raise ValueError('Espacio A no coincide con sesión')

    def comprobar_corte(self, corte):
        _fecha(corte)
        if self.periodo > corte[:7]:
            raise ValueError('Publicación de período posterior al corte')
        for e in self.tablas['EVENTO']:
            if e.get('EVE_EMP') == self.empresa and str(e.get('EVE_PER')) <= self.periodo:
                if _fecha_a(e['EVE_FEC']) > corte:
                    raise ValueError('Publicación contiene hechos posteriores al corte declarado')

    def objeto(self, ot):
        return _una(self.tablas['OBJETO'], OBJ_NUM=ot, OBJ_EMP=self.empresa)

    def pedido(self, ot):
        """Recibo T09+T13 exitoso, objeto y estimación aceptada por claves exactas."""
        o = self.objeto(ot)
        est = _una(self.tablas.get('ESTIMACION', []), EST_OBJ=ot, EST_EMP=self.empresa, EST_ESTADO='ACEPTADA')
        er = _una(self.tablas.get('ESCENARIO_REF', []), ESR_OBJ=ot)
        recibos = []
        for x in self.tablas.get('_ReynaRecibos', []):
            resp = json.loads(x['response']); cmd = json.loads(x['command'])
            if resp.get('objeto') != ot or cmd.get('operation') != 'aceptar_cotizacion': continue
            if (x['status'] != 200 or resp.get('result') != 'OK' or resp.get('transaction') != 'T09+T13'
                    or resp.get('request_id') != x['request_id'] or sha256(x['command'].encode()).hexdigest() != x['digest']):
                raise ValueError('Recibo T09/T13 no acreditado')
            recibos.append((x,cmd))
        if len(recibos) != 1: raise ValueError('Falta recibo único T09/T13 de A')
        rec, c = recibos[0]
        if (c['producto'], c['cliente'], c['periodo']) != (o['OBJ_PRO'], est['EST_CLI'], est['EST_PER']):
            raise ValueError('Pedido no concilia objeto/estimación/recibo')
        if est['EST_PRO'] != o['OBJ_PRO'] or str(o['OBJ_EST_ORI']) != str(est['EST_NUM']):
            raise ValueError('Pedido sin relación explícita EST_NUM/OBJ_EST_ORI')
        _igual(c['cantidad'], o['OBJ_CAN']); _igual(c['cantidad'], est['EST_CAN'])
        _igual(c['monto'], er['ESR_MONTO'])
        # ESR_MONTO es el importe que T13 congela; no se presume que sea el precio contractual.
        return dict(ot=ot, cliente=c['cliente'], producto=c['producto'], cantidad=c['cantidad'],
                    fecha=_fecha_a(c['fecha']), importe_t13=c['monto'], recibo=rec['request_id'],
                    evidencia=_json(dict(objeto=o, estimacion=est, escenario=er, recibo=rec)))

    def evento(self, numero, trx):
        e = _una(self.tablas['EVENTO'], EVE_NUM=numero, EVE_EMP=self.empresa, EVE_TRX=trx)
        if _fecha_a(e['EVE_FEC'])[:7]!=str(e['EVE_PER']): raise ValueError('Fecha/período del evento A inconsistente')
        if str(e['EVE_PER']) > self.periodo:
            raise ValueError('Evento A fuera de publicación')
        ls = [l for l in self.tablas['LINEA'] if str(l['LIN_EVE']) == str(e['EVE_NUM'])]
        if len([x for x in self.tablas['EVENTO'] if str(x['EVE_NUM'])==str(e['EVE_NUM'])])!=1:
            raise ValueError('Clave EVENTO ambigua entre empresas')
        if not ls or len({l['LIN_NUM'] for l in ls}) != len(ls):
            raise ValueError('Líneas A ausentes o duplicadas')
        return e, ls

    def apertura(self, plan, constancia):
        """Constancia del responsable con las seis colecciones PRES existentes."""
        from .puente import preparar_publicacion
        c = _fuente_declarada(constancia); corte = plan['fecha_corte']; self.comprobar_corte(corte)
        if c['fecha'] != corte: raise ValueError('Constancia de apertura no corresponde al corte')
        s = deepcopy(c['datos'])
        if set(s) != CAMPOS or any(not isinstance(s[k], dict) for k in CAMPOS):
            raise ValueError('Apertura requiere las seis colecciones PRES, incluso vacías declaradas')
        m = preparar_publicacion(self.contenido, plan)
        filas = {}
        for k, o in s['compromisos'].items():
            if o.get('tipo') == 'COMPRA':
                r=_una(self.tablas['RECURSO'],REC_COD=o['material'])
                if r.get('REC_EMP') not in (None,'',self.empresa): raise ValueError('Compra de recurso ajeno')
                filas[k]=_json(r)
            if o.get('tipo') == 'OT':
                ob = self.objeto(o['origen_a']); _igual(ob['OBJ_CAN'], o['cantidad'])
                if o.get('cliente'):
                    p = self.pedido(o['origen_a'])
                    if p['cliente'] != o['cliente'] or p['fecha'] > corte: raise ValueError('Cliente/fecha no conciliado con A')
                    filas[k] = p['evidencia']
                else:
                    # OT interna: no se fabrica una venta ni un cliente.
                    if monto(o['monto']) != 0: raise ValueError('OT sin cliente no acredita venta')
                    filas[k] = _json(ob)
        validar_estado(s, m)
        ev = dict(empresa=self.empresa, moneda=self.moneda, ambito=self.ambito, proveedor=self.proveedor, autoridades=self.autoridades, corte=corte,
                  libro_sha256=self.libro_sha, publicacion=m['fuente_c39']['huella_publicacion'],
                  constancia=c, fuentes_ot=filas, estado_sha256=_hash(s))
        return AperturaPRES(s, ev)

    def hecho(self, plan, snapshot, *, clase, clave, constancia):
        """Extrae hechos por PK/recibo; las asignaciones faltantes provienen de constancia.
        Si una fuente existe pero falta un vínculo, se devuelve un hecho rechazable
        que el coordinador conserva; no se crea una cuenta ni se inventa un saldo.
        """
        from .puente import paquete_publicacion
        c = _fuente_declarada(constancia); d = c['datos']; actual = snapshot['modelo']['fuente_c39']
        apertura = snapshot['modelo_apertura'].get('pres_apertura') or {}
        if _RESERVADOS_RECEPTOR & d.keys():
            raise ValueError('Evidencia A/PRES usa campos reservados del receptor')
        if (self.empresa, self.moneda, self.ambito) != (apertura.get('empresa'), apertura.get('moneda'), apertura.get('ambito')):
            raise ValueError('Hecho de otro ámbito A/PRES')
        if clave is None or isinstance(clave,bool): raise ValueError('Clave de fuente inválida')
        k = _texto(str(clave)); h = {}; evidencia = None
        if clase == 'PEDIDO':
            p = self.pedido(k); evidencia = p.pop('evidencia'); f = p['fecha']
            h = dict(tipo=PEDIDO, ot=p['ot'], cliente=p['cliente'], producto=p['producto'], cantidad=p['cantidad'],
                     importe_t13=p['importe_t13'])
            # Precio contractual no se identifica con costo congelado T13.
            requeridos = ('compromiso','partida','importe_comprometido','fecha_entrega','precio','multa')
        elif clase in ('T14','T15','T17','T18','T19','T20'):
            from reyna_local.flujo import valor_linea
            e, ls = self.evento(k, clase); f = _fecha_a(e['EVE_FEC']); k = str(e['EVE_NUM'])
            evidencia = _json(dict(evento=e,lineas=ls)); h = dict(tipo=_TIPOS[clase])
            h['lineas_a'] = [dict(linea=str(l['LIN_NUM']), material=l['LIN_REC'], cantidad=l['LIN_CAN'], almacen=e.get('EVE_ALM')) for l in ls]
            if clase == 'T14':
                if e.get('EVE_MON') != self.moneda and not e.get('EVE_TC'):
                    raise ValueError('Compra sin tipo de cambio acreditado')
                for q,l in zip(h['lineas_a'],ls):
                    q['importe_a'] = valor_linea(l,tc=e['EVE_TC'],decimal=True)
                h.update(proveedor_a=e.get('EVE_RUC'), comprobante_a=e.get('EVE_CPB'))
                requeridos = ('vinculos','documento','proveedor','comprobante','vencimiento','fecha_programada','importe_documento','diferencia_documento')
            elif clase=='T15':
                h['ot'] = _texto(e['EVE_OBJ']); requeridos = ('compromiso',)
                for q,l in zip(h['lineas_a'],ls): q['exceso']=l.get('LIN_EXC') or 0  # misma regla de A para exceso vacío
            elif clase=='T17':
                for q,l in zip(h['lineas_a'],ls): q['importe_a']=valor_linea(l,tc=e['EVE_TC'],decimal=True)
                requeridos=('partida','importe_ejecutado','tratamiento_pres','referencia_devengo')
            elif clase=='T18':
                h['ot']=_texto(e['EVE_OBJ']); ob=self.objeto(h['ot']);
                h['terminado']=ob.get('OBJ_EST')=='T' and ob.get('OBJ_FEC_TER') is not None and _fecha_a(ob['OBJ_FEC_TER'])==f and sum(x.get('EVE_TRX')=='T18' and x.get('EVE_OBJ')==h['ot'] and _fecha_a(x['EVE_FEC'])==f for x in self.tablas['EVENTO'])==1
                evidencia['objeto']=_json(ob); requeridos=('compromiso',)
            elif clase=='T19':
                requeridos=()
            else:
                if e.get('EVE_MON')!=self.moneda and not e.get('EVE_TC'): raise ValueError('Venta sin tipo de cambio acreditado')
                ventas=[]
                for q,l in zip(h['lineas_a'],ls):
                    v=_una(self.tablas.get('VENTA',[]), VTA_EVE=e['EVE_NUM'],VTA_LIN=l['LIN_NUM'],VTA_EMP=self.empresa)
                    if v['VTA_REC']!=l['LIN_REC'] or v['VTA_PER']!=e['EVE_PER']: raise ValueError('Venta no concilia línea y período')
                    _igual(v['VTA_CAN'],l['LIN_CAN']); q['importe_a']=monto(v['VTA_ING']); ventas.append(v)
                clientes={_texto(v['VTA_CLI']) for v in ventas}
                if len(clientes)!=1: raise ValueError('Venta con más de un cliente requiere separación acreditada')
                evidencia['ventas']=_json(ventas)
                h.update(cliente_a=next(iter(clientes)),comprobante_a=e.get('EVE_CPB'))
                requeridos=('compromiso','cliente','comprobante','documento','vencimiento','fecha_programada','importe_documento','diferencia_documento')
        elif clase == 'RECHAZO':
            r = _una(self.tablas.get('RECHAZO',[]), RCZ_NUM=k, RCZ_EMP=self.empresa)
            evidencia = _json(r); k = str(r['RCZ_NUM']); f = d.get('fecha_hecho')
            # DBD solo contiene período; el día exacto debe venir del parte.
            if _fecha(f)[:7] != str(r['RCZ_PER']): raise ValueError('Fecha del rechazo no concilia período A')
            h = dict(tipo=TIPOS_EVENTO[4], ot=r['RCZ_OBJ'], cantidad_mala=r['RCZ_CAN'],
                     indicacion_reprocesa=r.get('RCZ_REPROCESA'))
            requeridos = ('compromiso',)
        elif clase == 'PARADA':
            r = _una(self.tablas.get('PARADA',[]), PDA_NUM=k, PDA_EMP=self.empresa)
            evidencia = _json(r); k = str(r['PDA_NUM']); f = d.get('fecha_hecho')
            if _fecha(f)[:7] != str(r['PDA_PER']): raise ValueError('Fecha de parada no concilia período A')
            h = dict(tipo=TIPOS_EVENTO[2], centro_a=r['PDA_CEN'], parte_a=evidencia, accion='parar')
            requeridos = ('recurso','desde','hasta','inicio','fin')
        elif clase in ('PAGO','REINICIO','REVERSA_PAGO','COMPRA','MAESTRO','PUBLICACION'):
            # No hay una transacción universal de tesorería/reinicio en DBD.
            # El proveedor acredita el documento externo exacto, no una bandera del usuario.
            if c['referencia'] != k: raise ValueError('Referencia de documento externo distinta')
            externo=d.get('hecho_externo')
            if not isinstance(externo,dict) or externo.get('empresa')!=self.empresa or externo.get('moneda')!=self.moneda or externo.get('ambito')!=self.ambito or externo.get('referencia')!=k:
                raise ValueError('Documento externo no acreditado para empresa/moneda/referencia')
            evidencia=deepcopy(externo); f=externo.get('fecha_hecho'); _fecha(f)
            h = dict(tipo=_TIPOS[clase]); requeridos=_CAMPOS_HECHO[clase]
            if clase=='REINICIO': h['accion']='reiniciar'
            origen={'PAGO':('monto','sentido','referencia_documento','contraparte','cuenta'), 'REVERSA_PAGO':('monto','sentido','rectifica','referencia_documento','contraparte','cuenta'), 'REINICIO':('inicio','fin','parada'),
                'COMPRA':('material','proveedor','cantidad','saldo_pago_pendiente'), 'MAESTRO':('entidad','vigencia','valor'), 'PUBLICACION':('motivo_publicacion','huella_c39')}[clase]
            for campo in origen:
                if campo not in externo: raise ValueError('Documento externo sin dato: '+campo)
                if campo in d and d[campo]!=externo[campo]: raise ValueError('Imputación difiere del documento externo: '+campo)
                h[campo]=externo[campo]
            if clase=='PUBLICACION' and h['huella_c39']!=self.bloque['huella']: raise ValueError('Huella publicada no concilia')
        else:
            raise ValueError('Clase de fuente no soportada; no se transforma a otro hecho')
        self.comprobar_corte(plan['fecha_corte'])
        if clase in ('T14','T15','T17','T18','T19','T20') and e.get('EVE_PER_REF') and str(e['EVE_PER_REF'])<str(e['EVE_PER']) and not d.get('motivo_atraso'):
            h['bloqueo_pres']='Período de origen anterior: requiere conciliación acreditada'
        faltan = [x for x in requeridos if x not in h and (x not in d or d[x] is None)]
        if faltan: h['bloqueo_pres']='Faltan vínculos/datos acreditados: '+', '.join(faltan)
        h.update({x:deepcopy(d[x]) for x in requeridos if x in d and x not in h})
        # La autoridad de documentos externos se declara explícitamente en apertura.
        autoridad='MN01' if clase not in ('PAGO','REVERSA_PAGO','REINICIO','COMPRA','MAESTRO','PUBLICACION') else _texto(evidencia.get('autoridad'))
        return _armar_hecho(self,plan,snapshot,clase,k,c,h,evidencia,f,autoridad=autoridad)


def _serie(v, T):
    return [v]*T if isinstance(v,(int,float,Decimal)) else list(v)


def _periodo(modelo, f):
    from .calendario import entrega_periodo
    i = entrega_periodo(_fecha(f), modelo['periodos_c39'], modelo.get('calendario_horizonte'))
    if i < 0: raise ValueError('Vencimiento programado anterior al horizonte: '+f)
    return i


def validar_estado(s, m):
    """Conciliación independiente del solver: saldos PRES y PLAN, no recosteo A."""
    validar_stock_valorizado(m)
    corte = m['fuente_c39']['corte']; T = m['T']; reservados = dict.fromkeys(s['partidas'],Decimal(0))
    ot = {}; llegadas = {}; flujos = {k:[Decimal(0)]*T for k in ('cobros_externos','pagos_externos')}
    for k,p in s['partidas'].items():
        _texto(k); _texto(p['fuente']); monto(p['asignado']); monto(p['comprometido']); monto(p['ejecutado'])
    for k,c in s['compromisos'].items():
        if c['id'] != k or c['partida'] not in reservados: raise ValueError('Compromiso sin partida exacta')
        _texto(c['fuente']); tipo=c['tipo']; activo=c['estado'] in ACTIVOS
        if c['estado'] not in ACTIVOS | {'terminado','cancelado'}: raise ValueError('Estado compromiso inválido')
        saldo=monto(c['saldo_comprometido']); importe=monto(c['importe_comprometido'])
        if saldo>importe or not activo and saldo: raise ValueError('Saldo de compromiso inconsistente')
        reservados[c['partida']]+=saldo
        if c.get('recurso') is not None and c['recurso'] not in s['recursos']: raise ValueError('Recurso no acreditado')
        q=monto(c['cantidad'])
        if not q: raise ValueError('Cantidad de compromiso cero')
        if tipo=='OT':
            if monto(c.get('cantidad_vendida',0))>q: raise ValueError('Venta acumulada excede OT')
            _fecha(c['fecha_entrega']); monto(c['monto']); monto(c['multa']); _texto(c['producto'])
            if activo:
                if c['origen_a'] in ot: raise ValueError('OT comercial duplicada en apertura')
                ot[c['origen_a']]=c
        elif tipo=='COMPRA':
            _texto(c['material']); _texto(c['proveedor']); f=_fecha(c['fecha_prevista']); fp=_fecha(c['fecha_pago'])
            rec=monto(c.get('cantidad_recibida',0)); pago=monto(c['saldo_pago_pendiente'])
            if rec>q or not activo and pago: raise ValueError('Saldo físico/financiero de compra inválido')
            if activo:
                if f<corte or fp<corte: raise ValueError('Compra vencida requiere nueva fecha programada acreditada')
                i=_periodo(m,f); j=_periodo(m,fp)
                if i<T:
                    # Compras de existencias no usadas por las OT pueden existir
                    # en PRES; solo se concilia llegada en el vector del insumo
                    # cuando el V3 lo representa. La obligación monetaria sigue.
                    if c['material'] in m['materiales']:
                        llegadas.setdefault(c['material'],[Decimal(0)]*T)[i]+=q-rec
                if j<T: flujos['pagos_externos'][j]+=pago
        else: raise ValueError('Tipo compromiso no acreditado')
    for k,p in s['partidas'].items(): _igual(p['comprometido'],reservados[k])
    ordenes={o['id']:o for o in m['ordenes']}
    if set(ot)!=set(ordenes): raise ValueError('OT activas PRES no concilian con órdenes C39+PLAN')
    for k,c in ot.items():
        o=ordenes[k]
        if (c['producto'],c['fecha_entrega'])!=(o['producto'],o['fecha_compromiso']): raise ValueError('Producto/vencimiento OT no conciliado')
        for a,b in (('cantidad','cantidad'),('monto','precio_total'),('multa','multa')): _igual(c[a],o[b])
    for k,v in m['materiales'].items():
        for a,b in zip(_serie(v.get('llegadas',0),T),llegadas.get(k,[0]*T)): _igual(a,b)
    facturas=set()
    for k,d in s['documentos'].items():
        _texto(k); _texto(d['fuente']); _texto(d['origen']); _texto(d['referencia_documento']); _texto(d['contraparte'])
        ref=(d['tipo'],d['contraparte'],d['referencia_documento'])
        if ref in facturas: raise ValueError('Documento económico duplicado')
        facturas.add(ref)
        if d['origen'] not in s['compromisos'] and not d.get('origen_externo'): raise ValueError('Documento sin origen acreditado')
        if 'origenes' in d and (not isinstance(d['origenes'],list) or len(set(d['origenes']))!=len(d['origenes']) or d['origen'] not in d['origenes'] or set(d['origenes'])-s['compromisos'].keys()):
            raise ValueError('Orígenes de documento no conciliados')
        saldo=monto(d['saldo']); _igual(saldo+monto(d['liquidado']),monto(d['importe_original']))
        _fecha(d['vencimiento']); f=_fecha(d['fecha_programada'])
        if d['tipo'] not in ('COBRAR','PAGAR'): raise ValueError('Tipo documento inválido')
        if saldo:
            if f<corte: raise ValueError('Documento vencido requiere fecha programada acreditada')
            i=_periodo(m,f)
            if i<T: flujos['cobros_externos' if d['tipo']=='COBRAR' else 'pagos_externos'][i]+=saldo
    for k,v in flujos.items():
        for a,b in zip(_serie(m.get(k,0),T),v): _igual(a,b)
    caja=Decimal(0)
    if not s['tesoreria']: raise ValueError('Tesorería de apertura no declarada')
    for k,v in s['tesoreria'].items():
        _texto(k); _igual(v,v); caja+=Decimal(str(v))
    _igual(caja,m['caja_inicial'])
    if s['parametros']!=m.get('parametros_vigencia',{}): raise ValueError('Parámetros PRES no concilian PLAN')
    for k,r in s['recursos'].items():
        _texto(r['fuente'])
        if k not in m['capacidad'] or k in m.get('recursos_sin_identidad',[]): raise ValueError('Recurso físico no identificado por A')
    return True


def clave_fuente(h):
    f=h['fuente_a']; return (f['ambito'],f['empresa'],f.get('autoridad','MN01'),f['clase'],f['clave'])


def aplicar_hecho(s,h,alertas):
    """Mutaciones de cuentas existentes. Se invoca dentro de la copia transaccional."""
    from .eventos import _aceptar_pedido, _registrar_pago
    if h.get('bloqueo_pres'): raise ValueError(h['bloqueo_pres'])
    f=h['fuente_a']; clase=f['clase']; ref=h['constancia_pres']['referencia']
    if any(clave_fuente(x)==clave_fuente(h) for x in s['hechos'].values() if 'fuente_a' in x):
        raise ValueError('Fuente real ya aplicada')
    if clase=='COMPRA':
        k=_texto(h['compromiso']); p=s['partidas'][h['partida']]
        if k in s['compromisos'] or not monto(h['cantidad']): raise ValueError('Compra duplicada o sin cantidad')
        a=monto(h['importe_comprometido']); pago=monto(h['saldo_pago_pendiente'])
        if a>monto(p['asignado'])-monto(p['comprometido'])-monto(p['ejecutado']): raise ValueError('Disponible insuficiente')
        if min(_fecha(h['fecha_prevista']),_fecha(h['fecha_pago']))<h['fecha']: raise ValueError('Compra con fecha anterior a aceptación')
        p['comprometido']=monto(p['comprometido'])+a
        s['compromisos'][k]=dict(id=k,tipo='COMPRA',estado='comprometido',partida=h['partida'],material=_texto(h['material']),proveedor=_texto(h['proveedor']),cantidad=h['cantidad'],importe_comprometido=a,saldo_comprometido=a,saldo_pago_pendiente=pago,fecha_prevista=h['fecha_prevista'],fecha_pago=h['fecha_pago'],fuente=ref,fuente_a=deepcopy(f))
        return [k]
    if clase=='PEDIDO':
        if _fecha(h['fecha_entrega'])<h['fecha']: raise ValueError('Entrega anterior a aceptación')
        if not monto(h['cantidad']): raise ValueError('Pedido sin cantidad')
        af=_aceptar_pedido(s,h)
        s['compromisos'][af[0]].update(tipo='OT',producto=h['producto'],cantidad=h['cantidad'],
            saldo_comprometido=monto(h['importe_comprometido']),fuente=ref,fuente_a=deepcopy(f))
        return af
    if clase=='T14':
        if h['proveedor_a'] not in (None,'',h['proveedor']) or h['comprobante_a'] not in (None,'',h['comprobante']):
            raise ValueError('Proveedor/comprobante no concilia A')
        _texto(h['proveedor']); _texto(h['comprobante']); doc=_texto(h['documento'])
        _fecha(h['vencimiento']); _fecha(h['fecha_programada'])
        if h['vencimiento']<h['fecha'] or h['fecha_programada']<h['fecha']: raise ValueError('Fecha de documento anterior a recepción')
        if doc in s['documentos'] or any(x['tipo']=='PAGAR' and x.get('contraparte')==h['proveedor'] and x.get('referencia_documento')==h['comprobante'] for x in s['documentos'].values()):
            raise ValueError('Documento de compra duplicado')
        if any(x.get('tratamiento_pres')=='DEVENGO_NUEVO' and x.get('referencia_devengo') in (doc,h['comprobante']) for x in s['hechos'].values()):
            raise ValueError('Documento ya reconocido como devengo; requiere conciliación sin duplicar ejecución')
        ls={x['linea']:x for x in h['lineas_a']}; v=h['vinculos']
        if not isinstance(v,dict) or set(v)!=set(ls): raise ValueError('Vincular todas las líneas A por PK')
        total=Decimal(0); af=[]
        for lk,l in ls.items():
            z=v[lk]; c=s['compromisos'][z['compromiso']]; p=s['partidas'][c['partida']]
            if c['tipo']!='COMPRA' or c['estado']!='comprometido' or (c['material'],c['proveedor'])!=(l['material'],h['proveedor']):
                raise ValueError('Recepción no corresponde a compra/material/proveedor')
            q=monto(l['cantidad']); val=monto(l['importe_a']); pendiente=monto(c['cantidad'])-monto(c.get('cantidad_recibida',0)); saldo=monto(c['saldo_comprometido'])
            if not 0<q<=pendiente: raise ValueError('Recepción excede cantidad pendiente')
            liberar=saldo if q==pendiente else saldo*q/pendiente
            if liberar>monto(p['comprometido']): raise ValueError('Partida no concilia compromiso')
            p['comprometido']=monto(p['comprometido'])-liberar; p['ejecutado']=monto(p['ejecutado'])+val
            c['saldo_comprometido']=saldo-liberar; c['cantidad_recibida']=monto(c.get('cantidad_recibida',0))+q
            c['importe_recibido']=monto(c.get('importe_recibido',0))+val
            pago=monto(c['saldo_pago_pendiente']); liberar_pago=pago if q==pendiente else pago*q/pendiente
            c['saldo_pago_pendiente']=pago-liberar_pago
            if q==pendiente: c.update(estado='terminado',fecha_real=h['fecha'])
            if val!=liberar: alertas.append('Variación de precio de compra')
            if monto(p['asignado'])<p['comprometido']+p['ejecutado']: alertas.append('Partida sobreejecutada; hecho conservado')
            total+=val; af.append(c['id'])
        bruto=monto(h['importe_documento']); diferencia=Decimal(str(h['diferencia_documento']))
        _igual(bruto,total+diferencia)
        # Una factura por recepción, incluso con varias líneas/compromisos.
        s['documentos'][doc]=dict(tipo='PAGAR',saldo=bruto,importe_original=bruto,liquidado=0,
            vencimiento=h['vencimiento'],fecha_programada=h['fecha_programada'],origen=af[0],origenes=list(dict.fromkeys(af)),
            contraparte=h['proveedor'],referencia_documento=h['comprobante'],fuente=ref,fuente_a=deepcopy(f))
        return list(dict.fromkeys(af))
    if clase=='PAGO':
        d=s['documentos'][h['documento']]
        ext=f['datos'].get('datos',f['datos']) if isinstance(f['datos'],dict) else {}
        if (h['sentido'],ext.get('referencia_documento'),ext.get('contraparte'),ext.get('cuenta'))!=(d['tipo'],d['referencia_documento'],d['contraparte'],h['tesoreria']):
            raise ValueError('Pago/cobro no coincide con documento, contraparte o cuenta acreditados')
        af=_registrar_pago(s,h,h['id'],alertas); d['liquidado']=monto(d['liquidado'])+monto(h['monto'])
        _igual(d['saldo']+d['liquidado'],d['importe_original']); return af
    if clase=='REVERSA_PAGO':
        original=s['hechos'].get(h['rectifica']); d=s['documentos'][h['documento']]; ext=f['datos'].get('datos',f['datos'])
        if not original or original['fuente_a']['clase']!='PAGO' or not h.get('rectificacion'):
            raise ValueError('Contrapartida sin hecho original y autorización')
        if any(h[k]!=original[k] for k in ('documento','tesoreria','sentido')) or (ext.get('referencia_documento'),ext.get('contraparte'),ext.get('cuenta'))!=(d['referencia_documento'],d['contraparte'],h['tesoreria']):
            raise ValueError('Contrapartida de otro documento o cuenta')
        ya=sum((monto(x['monto']) for x in s['hechos'].values() if x.get('rectifica')==h['rectifica']),Decimal(0))
        q=monto(h['monto'])
        if not 0<q<=monto(original['monto'])-ya or q>monto(d['liquidado']): raise ValueError('Contrapartida excede pago original')
        d['liquidado']=monto(d['liquidado'])-q; d['saldo']=monto(d['saldo'])+q
        caja=Decimal(str(s['tesoreria'][h['tesoreria']])); s['tesoreria'][h['tesoreria']]=caja-q if d['tipo']=='COBRAR' else caja+q
        if s['tesoreria'][h['tesoreria']]<0: alertas.append('Tesorería negativa: contrapartida real')
        return [d['origen']]
    if clase=='T17':
        p=s['partidas'][h['partida']]; q=monto(h['importe_ejecutado']); referencia=_texto(h['referencia_devengo'])
        total=sum((monto(x['importe_a']) for x in h['lineas_a']),Decimal(0))
        # T17 no demuestra por sí mismo una nueva obligación ni un nuevo gasto presupuestal.
        previos=[x for x in s['hechos'].values() if x.get('referencia_devengo')==referencia and x.get('tratamiento_pres')=='DEVENGO_NUEVO']
        docs=[x for k,x in s['documentos'].items() if referencia in (k,x.get('referencia_documento'))]
        if h['tratamiento_pres']=='YA_RECONOCIDO':
            if q or not (previos or docs): raise ValueError('Costo ya reconocido requiere referencia existente y ejecución cero')
            return []
        if h['tratamiento_pres']!='DEVENGO_NUEVO' or previos or docs: raise ValueError('Devengo nuevo sin sustento único o ya registrado')
        _igual(q,total)
        # El costo sigue en A; ejecución presupuestal, no un segundo costo ni pago.
        p['ejecutado']=monto(p['ejecutado'])+q
        if monto(p['asignado'])<p['comprometido']+p['ejecutado']: alertas.append('Partida sobreejecutada')
        return []
    if clase=='T18':
        c=s['compromisos'][h['compromiso']]
        if c['tipo']!='OT' or c['origen_a']!=h['ot'] or c['estado'] not in ACTIVOS: raise ValueError('Terminación sin OT activa')
        if h['terminado'] is not True: raise ValueError('Terminación parcial requiere saldo de OT acreditado; no inferir cierre')
        if not h['lineas_a'] or any(x['material']!=c['producto'] for x in h['lineas_a']): raise ValueError('Terminación sin salida única del producto de la OT')
        _igual(sum((monto(x['cantidad']) for x in h['lineas_a']),Decimal(0)),c['cantidad'])
        p=s['partidas'][c['partida']]; saldo=monto(c['saldo_comprometido']); p['comprometido']=monto(p['comprometido'])-saldo
        c.update(estado='terminado',saldo_comprometido=0,fecha_real=h['fecha'])
        # No se ejecuta la reserva como si fuese costo real ni se crea venta.
        return [c['id']]
    if clase=='T19':
        for l in h['lineas_a']: _texto(l['material']); monto(l['cantidad'])
        # Pérdida/merma ya valorizada por proveedor: solo hecho físico; no deducir impuesto.
        return []
    if clase=='T20':
        c=s['compromisos'][h['compromiso']]; doc=_texto(h['documento'])
        if c['tipo']!='OT' or c.get('cliente')!=h['cliente'] or c['estado']!='terminado' or h.get('cliente_a') not in (None,'',h['cliente']) or h.get('comprobante_a') not in (None,'',h['comprobante']): raise ValueError('Venta no corresponde a OT terminada/cliente acreditado')
        if doc in s['documentos'] or any(x['tipo']=='COBRAR' and x.get('contraparte')==h['cliente'] and x.get('referencia_documento')==h['comprobante'] for x in s['documentos'].values()): raise ValueError('Documento de venta duplicado')
        if min(_fecha(h['vencimiento']),_fecha(h['fecha_programada']))<h['fecha']: raise ValueError('Fecha documento anterior a venta')
        if not h['lineas_a'] or any(l['material']!=c['producto'] for l in h['lineas_a']): raise ValueError('Producto de venta no conciliado')
        q=sum((monto(l['cantidad']) for l in h['lineas_a']),Decimal(0)); neto=sum((monto(l['importe_a']) for l in h['lineas_a']),Decimal(0)); bruto=monto(h['importe_documento'])
        if not 0<q<=monto(c['cantidad'])-monto(c.get('cantidad_vendida',0)): raise ValueError('Venta excede cantidad pendiente')
        _igual(bruto,neto+Decimal(str(h['diferencia_documento'])))
        c['cantidad_vendida']=monto(c.get('cantidad_vendida',0))+q
        c['importe_vendido']=monto(c.get('importe_vendido',0))+neto
        s['documentos'][doc]=dict(tipo='COBRAR',saldo=bruto,importe_original=bruto,liquidado=0,vencimiento=h['vencimiento'],fecha_programada=h['fecha_programada'],origen=c['id'],contraparte=h['cliente'],referencia_documento=_texto(h['comprobante']),fuente=ref,fuente_a=deepcopy(f))
        return [c['id']]
    if clase=='MAESTRO':
        from .parametros import cambiar
        from .politicas_vigencia import validar_valor
        if _fecha(h['vigencia'])!=h['fecha']: raise ValueError('Vigencia debe coincidir con evento efectivo')
        k=_texto(h['entidad']); validar_valor(k,h['valor'])
        s['parametros'][k]=cambiar(s['parametros'].get(k,[]),h['valor'],h['vigencia'])
        return []
    if clase=='PUBLICACION':
        _texto(h['motivo_publicacion']); return []
    if clase in ('T15','RECHAZO'):
        c=s['compromisos'][h['compromiso']]
        if c['tipo']!='OT' or c['origen_a']!=h['ot'] or c['estado'] not in ACTIVOS:
            raise ValueError('Hecho no vinculado a OT activa exacta')
        if clase=='T15':
            for l in h['lineas_a']:
                _texto(l['material']); monto(l['cantidad'])
            # A ya registra consumo/costo; no afectar partida de compra, caja ni COGS otra vez.
        else:
            q=monto(h['cantidad_mala'])
            if not 0<q<=monto(c['cantidad']): raise ValueError('Cantidad rechazada inválida')
            c['cantidad_rechazada']=monto(c.get('cantidad_rechazada',0))+q
            # Un rechazo no acredita que ya se ejecutó reproceso.
        return [c['id']]
    if clase in ('PARADA','REINICIO'):
        r=s['recursos'][h['recurso']]; a=datetime.fromisoformat(h['inicio']); b=datetime.fromisoformat(h['fin'])
        if a.tzinfo or b.tzinfo or a>=b or h['desde']!=a.date().isoformat() or h['hasta']!=(b-timedelta(microseconds=1)).date().isoformat():
            raise ValueError('Ventana exacta de parada/reinicio requerida')
        if clase=='PARADA' and 'parte_a' in h:
            if r.get('centro_a')!=h['centro_a']: raise ValueError('Centro A no vinculado al recurso')
            p=h['parte_a']; _igual((b-a).total_seconds()/60,p['PDA_MIN'])
            # El DBD puede tener hora sin fecha; exigir correspondencia explícita de ambos extremos.
            if p.get('PDA_INI') is None or p.get('PDA_FIN') is None: raise ValueError('Parte A sin extremos')
            def corresponde(v,t):
                if isinstance(v,str):
                    return v in (t.isoformat(),t.strftime('%Y%m%d%H%M'),t.strftime('%H:%M'),t.strftime('%H:%M:%S'))
                return False
            if not corresponde(p['PDA_INI'],a) or not corresponde(p['PDA_FIN'],b): raise ValueError('Extremos del parte A no concilian')
        elif clase=='REINICIO':
            previa=next((x for x in r.get('ventanas',[]) if x['evento']==h['parada'] and x['accion']=='parar'),None)
            if not previa or any(x.get('parada')==h['parada'] for x in r.get('ventanas',[])): raise ValueError('Reinicio sin parada única')
            if a<datetime.fromisoformat(previa['inicio']) or a>datetime.fromisoformat(previa['fin']): raise ValueError('Reinicio fuera de parada acreditada')
        r.setdefault('ventanas',[]).append({k:h[k] for k in ('desde','hasta','inicio','fin','accion')}|dict(evento=h['id'],parada=h.get('parada')))
        return [k for k,v in s['compromisos'].items() if v.get('recurso')==h['recurso'] and v['estado'] in ACTIVOS]
    raise ValueError('Hecho real no soportado')


def validar_capacidad_hecho(s,m,h):
    if h['fuente_a']['clase'] not in ('PARADA','REINICIO'): return
    # No derivar capacidad de planta a partir de un parte. PLAN debe traer slots
    # exactos sin disponibilidad durante la ventana; el calendario mensual no basta.
    from .calendario import referencia_temporal
    cerca=m.get('cercano',{}); slots=referencia_temporal(m)['slots']; cap=cerca.get('capacidad',{}).get(h['recurso'])
    if not slots or cap is None: raise ValueError('Parada sin disponibilidad por slot acreditada')
    dur=timedelta(hours=cerca['duracion_slot_h']); a=datetime.fromisoformat(h['inicio']); b=datetime.fromisoformat(h['fin'])
    if h['fuente_a']['clase']=='PARADA':
        for t,v in zip(slots,cap):
            t=datetime.fromisoformat(t)
            if t<b and t+dur>a and v!=0: raise ValueError('PLAN conserva capacidad en ventana de parada')
    # Reinicio no aumenta capacidad automáticamente: prevalece PLAN/C39 acreditado.


def validar_stock_valorizado(m):
    """Valida coherencia aritmética de valores publicados, no recostea.
    C39 de A redondea cantidad a 3, valor a 2, costo unitario a 6 decimales.
    La cota se deriva de esas resoluciones, no de un nuevo promedio ponderado.
    """
    for r in m.get('stock_fuente',[]):
        q,v,c=(monto(r[k]) for k in ('cantidad','valor','costo_unitario'))
        tol=Decimal('0.005001')+Decimal('0.0005')*c+Decimal('0.0000005')*q
        if abs(v-q*c)>tol: raise ValueError('Stock valorizado no concilia: '+r['recurso']+'/'+r['almacen'])
    return True


def validar_transicion(anterior,nuevo,h):
    """Conciliación por recurso y almacén; no recostea ni cambia C39."""
    from collections import defaultdict
    def stock(m):
        return {(r['recurso'],r['almacen']):monto(r['cantidad']) for r in m.get('stock_fuente',[])}
    a,b=stock(anterior),stock(nuevo); clase=h['fuente_a']['clase']; esperado=defaultdict(Decimal)
    signo={'T14':1,'T15':-1,'T18':1,'T19':-1,'T20':-1}.get(clase)
    if signo is not None:
        ls=h['lineas_a']
        if not ls or len({str(x['linea']) for x in ls})!=len(ls): raise ValueError('Líneas de movimiento ausentes o duplicadas')
        for l in ls:
            r=_texto(l['material']); q=monto(l['cantidad']); candidatos={k for k in a.keys()|b.keys() if k[0]==r}
            k=(r,l['almacen']) if l.get('almacen') else next(iter(candidatos)) if len(candidatos)==1 else None
            if not q or k not in candidatos: raise ValueError('Movimiento sin cantidad o almacén inequívoco: '+r)
            esperado[k]+=signo*q
    tol=Decimal('0.001000001') if 'libro_sha256' in h['fuente_a'] else Decimal('0.00000001')
    for k in a.keys()|b.keys()|esperado.keys():
        try: _igual(b.get(k,0)-a.get(k,0),esperado[k],tol)
        except ValueError as exc: raise ValueError('Stock físico no concilia publicación/hecho: '+str(k)) from exc
    if clase=='T15':
        def pendiente(m):
            o=next((x for x in m['ordenes'] if x['id']==h['ot']),None)
            if o is None: raise ValueError('Consumo sin OT pendiente en PLAN')
            return {k:monto(v)*monto(o['cantidad']) for k,v in o['receta'].items()}
        p0,p1=pendiente(anterior),pendiente(nuevo); consumido=defaultdict(Decimal)
        for l in h['lineas_a']:
            # Sin clasificación expresa no se presume qué parte es normal.
            q=monto(l['cantidad']); exceso=monto(l['exceso'])
            if exceso>q: raise ValueError('Exceso mayor que consumo')
            consumido[l['material']]+=q-exceso
        for k in p0.keys()|p1.keys()|consumido.keys():
            _igual(p0.get(k,0)-p1.get(k,0),consumido[k],tol)
    if clase!='MAESTRO' and anterior.get('parametros_vigencia',{})!=nuevo.get('parametros_vigencia',{}):
        raise ValueError('Cambio maestro requiere hecho de vigencia explícito')
    return True


def resumen_conciliacion(s):
    """Informe de conciliación de estado vigente y referencias; no modifica cuentas."""
    from .vistas import _json_dato
    e=s['estado']; m=s['modelo']; a=m.get('pres_apertura')
    if not a: return dict(estado='ENSAYO_NO_ACREDITADO')
    error=None
    try: validar_estado(e,m)
    except (ValueError,KeyError,TypeError,ArithmeticError) as exc: error=str(exc)
    pendientes=[dict(clave=k,errores=v['errores']) for k,v in s['hechos_pendientes'].items() if v['estado']=='pendiente']
    return _json_dato(dict(estado='CONCILIADO' if not error and not pendientes and not (s.get('publicacion_pendiente') or s.get('plan_publicacion_pendiente')) and not s.get('hechos_fuente_pendientes') and not s.get('modelo_desactualizado') else 'REVISAR',
        empresa=a['empresa'],ambito=a['ambito'],corte=m['fuente_c39']['corte'],proveedor=a['proveedor'],
        autoridades=a['autoridades'],huella_publicacion=m['fuente_c39']['huella_publicacion'],error=error,pendientes=pendientes,
        publicacion_pendiente=(s.get('publicacion_pendiente') or s.get('plan_publicacion_pendiente')),hechos_fuente_pendientes=s.get('hechos_fuente_pendientes',[]),compromisos=len(e['compromisos']),documentos=len(e['documentos']),
        tesoreria=e['tesoreria'],partidas=e['partidas'],hechos=len(e['hechos']),
        stock_valorizado=sum((monto(r['valor']) for r in m.get('stock_fuente',[])),Decimal(0)),
        por_cobrar=sum((monto(d['saldo']) for d in e['documentos'].values() if d['tipo']=='COBRAR'),Decimal(0)),
        por_pagar=sum((monto(d['saldo']) for d in e['documentos'].values() if d['tipo']=='PAGAR'),Decimal(0)),
        estado_solver=s['corridas'][-1]['estado'] if s['corridas'] else 'SIN_CORRIDA',vencidos=[k for k,d in e['documentos'].items() if d['saldo'] and d['vencimiento']<m['fuente_c39']['corte']]))
