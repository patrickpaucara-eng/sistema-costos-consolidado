"""Anfitrión local de B. No calcula costos ni sustituye al coordinador."""
import base64
import binascii
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import tempfile
from threading import RLock
from zipfile import BadZipFile
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from . import calculo_local
from .xlsx_seguro import inspeccionar
from planeamiento import api_servidor
from planeamiento.puente import PuenteB, paquete_publicacion

_LOCK = RLock()
ROLES = {'gerente': set(api_servidor.PERMISOS.values()), 'operario': {'leer', 'operar', 'registrar'}}


def _pares(pares):
    d = {}
    for k, v in pares:
        if k in d:
            raise ValueError('Clave PLAN duplicada')
        d[k] = v
    return d


def _float(v):
    n = float(v)
    if not math.isfinite(n):
        raise ValueError('PLAN contiene número no finito')
    return n


def leer_plan(b64):
    """Formato de intercambio PLAN: campo, valor JSON, fuente. Sin fórmulas."""
    if not isinstance(b64, str):
        raise ValueError('Adjunte PLAN.xlsx')
    try:
        contenido = base64.b64decode(b64, validate=True)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'PLAN.xlsx'
            p.write_bytes(contenido)
            inspeccionar(p)
            w = load_workbook(p, read_only=True, data_only=False, keep_links=False)
            try:
                if 'PLAN' not in w.sheetnames:
                    raise ValueError('Se requiere hoja PLAN de entrada, no modelo DEMO derivado')
                filas = w['PLAN'].iter_rows()
                if tuple(c.value for c in next(filas, ())) != ('Campo', 'Valor JSON', 'Fuente'):
                    raise ValueError('Cabecera PLAN: Campo, Valor JSON, Fuente')
                out = {}
                for fila in filas:
                    if all(c.value is None for c in fila):
                        continue
                    if len(fila) != 3 or any(c.data_type == 'f' for c in fila):
                        raise ValueError('PLAN admite tres columnas sin fórmulas')
                    k, v, fuente = (c.value for c in fila)
                    if not all(isinstance(x, str) and x.strip() for x in (k,v,fuente)) or k in out:
                        raise ValueError('Campo duplicado o valor/fuente PLAN ausente')
                    out[k] = json.loads(v, object_pairs_hook=_pares, parse_float=_float, parse_constant=_float)
                if not out:
                    raise ValueError('PLAN vacío')
                return out
            finally:
                w.close()
    except (BadZipFile, InvalidFileException, binascii.Error, OSError, KeyError) as e:
        raise ValueError('PLAN.xlsx inválido') from e


def _resultado(carpeta, empresa, periodo):
    p = carpeta / 'resultados' / f'{empresa}_{periodo}_REAL.json'
    if not p.is_file():
        return None
    b = p.read_bytes()
    r = json.loads(b)
    from .libro_dbd import huella
    libro = calculo_local.libros(carpeta).get(empresa)
    sello = r.get('sello') or {}
    if (not libro or r.get('periodo_actual') != periodo or r.get('sintesis') != 'REAL'
            or sello.get('huella_libro') != huella(libro)
            or sello.get('huella_resultado') != calculo_local.huella_resultado(r)):
        raise ValueError('Publicación A desactualizada o alterada: vuelva a calcular REAL')
    return b


def atender_local(carpeta, accion, body):
    """Rol de un único usuario local; no es autenticación multiusuario.
    Cada empresa/período conserva su propio snapshot. No se acepta C39 ni actor del cliente.
    """
    if accion not in api_servidor.PERMISOS:
        return dict(codigo=404, mensaje='Acción no disponible', datos=None)
    if not isinstance(body, dict) or set(body)-{'empresa','periodo','rol','datos','plan_xlsx','modo_prueba'}:
        raise ValueError('Campos del anfitrión inválidos')
    empresa, periodo, rol = (body.get(k) for k in ('empresa','periodo','rol'))
    if (not isinstance(empresa,str) or not re.fullmatch(r'[a-z0-9_]{1,60}',empresa)
            or not isinstance(periodo,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',periodo)
            or not isinstance(rol,str) or rol not in ROLES):
        raise ValueError('Empresa, período o rol inválido')
    permisos = ROLES[rol]
    if api_servidor.PERMISOS[accion] not in permisos:
        return dict(codigo=403,mensaje='No autorizado para esta operación',datos=None)
    if 'modo_prueba' in body and (accion!='cargar' or type(body['modo_prueba']) is not bool):
        raise ValueError('modo_prueba solo se declara al cargar')
    if 'plan_xlsx' in body and accion not in ('cargar','evento','rectificar','conciliar'):
        raise ValueError('PLAN no corresponde a esta acción')
    with _LOCK, calculo_local._lock:
        carpeta = Path(carpeta)
        ruta = carpeta / 'planeamiento' / f'{empresa}_{periodo}.json'
        ruta.parent.mkdir(parents=True,exist_ok=True)
        puente = PuenteB(ruta)
        estado = puente._abrir().estado() if ruta.is_file() else {}
        modelo = estado.get('modelo') or {}
        fuente = modelo.get('fuente_c39',{})
        recursos = sorted((modelo.get('cercano') or {}).get('capacidad',{}))
        # Hechos sin publicación siguen su ruta auditable, incluso si A está desfasado.
        muta = accion in ('evento','rectificar','conciliar')
        try:
            contenido = _resultado(carpeta, empresa, periodo)
        except ValueError:
            if not muta or 'plan_xlsx' in body:
                raise
            contenido = None
        if accion not in ('cargar','diagnostico') and not estado:
            return dict(codigo=409,mensaje='Primero cargue C39 y PLAN',datos=None)
        if estado and not muta and accion not in ('cargar','diagnostico'):
            if contenido is None or sha256(contenido).hexdigest()!=fuente.get('sha256_archivo'):
                return dict(codigo=409,mensaje='A cambió: concilie con C39 y PLAN actualizados antes de ejecutar',datos=None)
        def proveedor(a,d):
            if contenido is None:
                return None
            if a=='diagnostico': return {'contenido':contenido}
            if a=='cargar':
                return dict(contenido=contenido,plan=leer_plan(body.get('plan_xlsx')),modo_prueba=body.get('modo_prueba',False))
            if 'plan_xlsx' in body:
                return paquete_publicacion(contenido,leer_plan(body['plan_xlsx']),modelo['c39_huella'],anterior_publicacion=fuente.get('huella_publicacion'))
            return None
        r = api_servidor.atender(puente,accion,body.get('datos',{}),actor='LOCAL_'+rol.upper(),permisos=permisos,recursos=recursos,proveedor=proveedor)
        if accion=='gerente' and r['codigo']==200:
            r['recursos']=recursos
        if accion=='diagnostico' and r['codigo']==200:
            r['recursos']=recursos
        return r
