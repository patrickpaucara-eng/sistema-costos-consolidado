"""Anfitrión local de B. No calcula costos ni sustituye al coordinador."""
import base64
from contextlib import ExitStack
import binascii
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import tempfile
from threading import RLock
from zipfile import BadZipFile
from io import BytesIO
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


def _xlsx(b64):
    """Decodificación acotada y comprobación de paquete antes del lector."""
    if not isinstance(b64, str):
        raise ValueError("Adjunte XLSX")
    try:
        raw = base64.b64decode(b64, validate=True)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "entrada.xlsx"
            p.write_bytes(raw)
            inspeccionar(p)
        return raw
    except (BadZipFile, binascii.Error, OSError, KeyError) as exc:
        raise ValueError("XLSX inválido") from exc


def leer_plan(b64):
    """Formato de intercambio PLAN: campo, valor JSON, fuente. Sin fórmulas."""
    if not isinstance(b64, str):
        raise ValueError('Adjunte PLAN.xlsx')
    try:
        contenido = _xlsx(b64)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'PLAN.xlsx'
            p.write_bytes(contenido)
            w = load_workbook(p, read_only=True, data_only=False, keep_links=False)
            try:
                if 'PLAN' not in w.sheetnames:
                    if w.sheetnames == ['PLAN_C39']:
                        from planeamiento.plan_proveedor import leer_plan as leer_avanzado
                        return leer_avanzado(BytesIO(contenido))
                    from planeamiento.plan_mensual_usuario import leer_mensual
                    return leer_mensual(contenido)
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


_SIN_PLAN = {'diagnostico', 'cargar', 'plantilla_plan', 'plantilla_analitica', 'pronostico', 'proyecto', 'seguimiento', 'aprendizaje_estado', 'aprendizaje_evaluar', 'aprendizaje_decidir'}
_CONTROLES = {'control_economico', 'datos_suficientes', 'finanzas_viables', 'costos_admisibles', 'negativos_actividad', 'negativos_detalle'}


def _validar_credito_disponible(plan, fuente=None):
    """Crédito real declarado al corte; no certifica saldo bancario ni solvencia."""
    if not plan.get('perfiles'):
        return
    tope = plan.get('tope_credito_nuevo')
    if isinstance(tope, bool) or not isinstance(tope, (int, float)):
        raise ValueError('Crédito real: declare el tope acumulado disponible (cero si no dispone)')
    if not math.isfinite(tope) or tope < 0:
        raise ValueError('Crédito real: tope acumulado inválido')
    if tope == 0:
        return
    if fuente is None:
        fuente = plan.get('fuente_credito_disponible')
    if not isinstance(fuente, str) or not fuente.strip() or fuente.strip().upper() == 'SIN_CREDITO':
        raise ValueError('Crédito real: indique la fuente de disponibilidad inmediata; use modo prueba si es hipotético')


def _plan_usuario(body, *, modo_prueba=False):
    plan = leer_plan(body.get('plan_xlsx'))
    if _CONTROLES & set(plan):
        raise ValueError('El control económico procede del servidor, no del PLAN importado')
    if not modo_prueba:
        _validar_credito_disponible(plan)
    return plan


def _consulta(accion, body):
    return body.get('datos', {}).get('consulta') if accion == 'consulta_excel' else accion


def _diseno(contenido):
    """Derivar exclusivamente del resultado REAL sellado por A, no del cliente."""
    a = json.loads(contenido)
    b = a.get('planeamiento') or {}
    v = a.get('costo_estocastico') or {}
    if v.get('metodo_prediccion') != 'STUDENT_INDIVIDUAL' or not isinstance(v.get('prediccion'), dict):
        raise ValueError('Falta diseño Student de A; vuelva a publicar REAL')
    riesgo = b.get('riesgo') or {}
    d = dict(version='PROPUESTA-STUDENT-1', metodo='STUDENT_INDIVIDUAL',
             c39_huella=b['huella'], c39_archivo_sha256=sha256(contenido).hexdigest(),
             calibracion=riesgo['calibracion'], periodo_precios=b['periodo_base'],
             prediccion=v['prediccion'])
    return json.dumps(d, allow_nan=False).encode()


def _riesgo_publicado_inadmisible(contenido):
    if contenido is None:
        return False
    a = json.loads(contenido)
    if not (a.get('planeamiento') or {}).get('riesgo'):
        return False
    v = (a.get('costo_estocastico') or {}).get('admisibilidad') or {}
    return (v.get('estado') != 'CONDICIONADO' or v.get('negativos_actividad') != 0
            or v.get('negativos_total') != 0 or v.get('trayectorias_negativas') != 0)


def _proveedor_analitico(a, d, body, empresa, periodo, contenido, estado):
    from planeamiento.adaptador_usuario import publicacion_pronostico, publicacion_riesgo
    if a == 'pronostico':
        raw = _xlsx(body.get('historia_xlsx'))
        return publicacion_pronostico(raw, empresa=empresa, corte=periodo,
            fuente='Excel de pedidos declarado por dueño local; SHA256 '+sha256(raw).hexdigest(), solo_prueba=True)
    if a == 'riesgo_actividad' and contenido is not None:
        from planeamiento.alternativas_operativas import corrida_vigente
        p, v, _, _ = corrida_vigente(estado, d.get('borrador', False))
        raw = _xlsx(body.get('inductores_xlsx'))
        modo = body.get('modo_costos', 'STUDENT_INDIVIDUAL')
        diseno = _diseno(contenido) if modo == 'STUDENT_INDIVIDUAL' else None
        return publicacion_riesgo(contenido, raw, periodos=p['periodos'], version=v['id'],
            revision=v['revision'], fuente='C39 de A sellado; inductores declarados, SHA256 '+sha256(raw).hexdigest(),
            modo_costos=modo, diseno=diseno)
    return None


def _evidencia_riesgo(ruta, estado, borrador, resultado=None):
    """Evidencia derivada del anfitrión, no otra entidad DBD ni una nueva política.
    Vincula revisión, fuente A+PLAN y resultado. Nunca acepta una bandera del navegador.
    """
    v = estado.get('borrador' if borrador else 'vigente') or {}
    m = estado.get('modelo') or {}
    fuente = m.get('fuente_c39') or {}
    if not v or not fuente.get('huella_publicacion'):
        return None
    llave = dict(version=v['id'], revision=v['revision'], publicacion=fuente['huella_publicacion'])
    path = ruta.with_name(ruta.stem+'_riesgo_'+sha256(json.dumps(llave,sort_keys=True).encode()).hexdigest()+'.json')
    if resultado is None:
        if not path.is_file():
            return None
        d = json.loads(path.read_bytes())
        return d if d.get('vinculo') == llave else None
    datos = resultado.get('datos') or {}
    apto = (resultado['codigo']==200 and datos.get('estado')=='CONDICIONADO'
            and datos.get('version')==v['id'] and datos.get('revision')==v['revision']
            and not datos.get('negativos_detalle') and not datos.get('motivos'))
    d = dict(vinculo=llave, apto_condicional=apto, estado=datos.get('estado','ABSTENCION'),
             motivos=datos.get('motivos') or ([resultado.get('mensaje') or 'Riesgo sin acreditación'] if not apto else []),
             negativos=len(datos.get('negativos_detalle') or []),
             resultado_sha256=sha256(json.dumps(resultado,sort_keys=True,allow_nan=False).encode()).hexdigest())
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temporal = Path(f.name)
        try:
            f.write(json.dumps(d,ensure_ascii=False,allow_nan=False).encode()); f.flush(); os.fsync(f.fileno())
        except BaseException:
            temporal.unlink(missing_ok=True); raise
    try:
        os.replace(temporal,path)
    finally:
        temporal.unlink(missing_ok=True)
    return d


def _requiere_riesgo(contenido, fuente):
    return (not fuente.get('modo_prueba') and contenido is not None
            and bool((json.loads(contenido).get('planeamiento') or {}).get('riesgo')))


def atender_local(carpeta, accion, body):
    """Anfitrión de un único dueño local. No es autenticación multiusuario.
    C39 procede exclusivamente de A, y cada empresa/período conserva su snapshot.
    """
    if accion=='p05_diagnostico':
        if not isinstance(body,dict) or set(body)!={'empresa','periodo','rol','datos'} or body['datos']!={}:
            raise ValueError('Solicitud diagnóstica P05 inválida')
        if body['rol']!='gerente': return dict(codigo=403,mensaje='Solo gerente',datos=None)
        from .comparacion_predictiva import informe
        from planeamiento.diagnostico_p05 import vincular
        with _LOCK, calculo_local._lock:
            empresa, periodo = body['empresa'],body['periodo']
            if not isinstance(empresa,str) or not re.fullmatch(r'[a-z0-9_]{1,60}',empresa) or not isinstance(periodo,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',periodo):
                raise ValueError('Empresa o período inválido')
            report=informe(carpeta,empresa,periodo)
            carpeta=Path(carpeta); libro=calculo_local.ruta_libro(carpeta,empresa)
            ruta=carpeta/'planeamiento'/f'{empresa}_{periodo}.json'; ambito=None
            if empresa.startswith('esp_'):
                from .fuente_plan_local import ambito_libro
                a0=ambito_libro(empresa,libro); candidato=carpeta/'planeamiento'/f'{a0}_PRES.xlsx'
                if candidato.is_file(): ruta=candidato; ambito=a0
            modelo=PuenteB(ruta,ambito=ambito)._abrir().estado().get('modelo') if ruta.is_file() else None
            return dict(codigo=200,mensaje=None,datos=vincular(report,modelo))
    if accion in ('fuentes_plantilla','fuentes_validar'):
        return _atender_fuentes(carpeta,accion,body)
    if accion not in api_servidor.PERMISOS:
        return dict(codigo=404, mensaje='Acción no disponible', datos=None)
    campos = {'empresa','periodo','rol','datos','plan_xlsx','modo_prueba','historia_xlsx','inductores_xlsx','modo_costos','real_xlsx'}
    if not isinstance(body, dict) or set(body)-campos or not isinstance(body.get('datos', {}), dict):
        raise ValueError('Campos del anfitrión inválidos')
    empresa, periodo, rol = (body.get(k) for k in ('empresa','periodo','rol'))
    if (not isinstance(empresa,str) or not re.fullmatch(r'[a-z0-9_]{1,60}',empresa)
            or not isinstance(periodo,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',periodo)
            or not isinstance(rol,str) or rol not in ROLES):
        raise ValueError('Empresa, período o rol inválido')
    permisos = ROLES[rol]
    if api_servidor.PERMISOS[accion] not in permisos:
        return dict(codigo=403,mensaje='No autorizado para esta operación',datos=None)
    consulta = _consulta(accion, body)
    if not isinstance(consulta, str):
        raise ValueError('Consulta inválida')
    if 'modo_prueba' in body and (accion!='cargar' or type(body['modo_prueba']) is not bool):
        raise ValueError('modo_prueba solo se declara al cargar')
    if 'plan_xlsx' in body and accion not in ('cargar','evento','rectificar','conciliar'):
        raise ValueError('PLAN no corresponde a esta acción')
    if 'real_xlsx' in body and consulta not in ('forecast_trimestral','comparacion_real'):
        raise ValueError('Excel real ajeno a la consulta')
    if ('historia_xlsx' in body and consulta not in ('pronostico','aprendizaje_evaluar') or
            {'inductores_xlsx','modo_costos'} & set(body) and consulta != 'riesgo_actividad'):
        raise ValueError('Archivos analíticos ajenos a la consulta')
    if 'modo_costos' in body and body['modo_costos'] != 'STUDENT_INDIVIDUAL':
        raise ValueError('El anfitrión utiliza M34 Student; otros perfiles son experimentales')
    with _LOCK, calculo_local._lock, ExitStack() as locks:
        carpeta = Path(carpeta)
        if empresa not in calculo_local.libros(carpeta):
            raise ValueError('Empresa no disponible en el anfitrión')
        libro = calculo_local.libros(carpeta)[empresa]
        # Una empresa de semilla nunca puede convertirse en fuente de instrucciones reales.
        from .semillas import ficha_espacio
        semilla = ficha_espacio(libro) if empresa.startswith('esp_') else None
        if semilla and accion == 'cargar' and not body.get('modo_prueba', False):
            raise ValueError('Empresa sintética: active Solo ensayo; no admite ejecución real')
        ruta_ensayo = carpeta / 'planeamiento' / f'{empresa}_{periodo}.json'
        real = empresa.startswith('esp_') and not semilla and not body.get('modo_prueba',False)
        # Un snapshot real por espacio. Ensayo conserva el formato histórico.
        ambito = None
        if real:
            from .fuente_plan_local import ambito_libro
            ambito = ambito_libro(empresa,libro)
            ruta_real = carpeta / 'planeamiento' / f'{ambito}_PRES.xlsx'
            if not ruta_real.exists() and ruta_ensayo.exists() and accion!='cargar':
                real = False
        if real:
            from .store import writer_lock
            locks.enter_context(writer_lock(libro.parent))
        ruta = ruta_real if real else ruta_ensayo
        ruta.parent.mkdir(parents=True,exist_ok=True)
        puente = PuenteB(ruta,ambito=ambito if real else None)
        estado = puente._abrir().estado() if ruta.is_file() else {}
        modelo = estado.get('modelo') or {}
        fuente = modelo.get('fuente_c39',{})
        recursos = sorted((modelo.get('cercano') or {}).get('capacidad',{}))
        if semilla and fuente.get('modo_prueba') and not recursos:
            # Solo consulta del ensayo agregado: PuenteB retiene toda instrucción.
            recursos = sorted(modelo.get('capacidad',{}))
        muta = accion in ('evento','rectificar','conciliar','tesoreria_importar')
        if muta and not real and not fuente.get('modo_prueba'):
            return dict(codigo=409,mensaje='Falta espacio y enlace de hecho acreditado por A',datos=None)
        independiente = consulta in ('plantilla_analitica','pronostico','proyecto','seguimiento', 'aprendizaje_estado','aprendizaje_evaluar','aprendizaje_decidir')
        contenido = None
        if not independiente:
            try:
                contenido = _resultado(carpeta, empresa, periodo)
            except ValueError:
                if not muta or 'plan_xlsx' in body:
                    raise
        if consulta not in _SIN_PLAN and not estado:
            return dict(codigo=409,mensaje='Primero cargue C39 y PLAN',datos=None)
        if estado and not real and not muta and consulta not in _SIN_PLAN:
            if contenido is None or sha256(contenido).hexdigest()!=fuente.get('sha256_archivo'):
                return dict(codigo=409,mensaje='A cambió: concilie con C39 y PLAN actualizados antes de ejecutar',datos=None)
        if real and estado and consulta not in _SIN_PLAN and accion not in ('estado_sync','vigencia','plan_aprobado','evento','rectificar','conciliar','reintentar','aprobar','ajustar','operario','inicial','gerente','excel'):
            if contenido is None or sha256(contenido).hexdigest()!=fuente.get('sha256_archivo'):
                return dict(codigo=409,mensaje='A cambió: concilie antes de consultar',datos=None)
        if accion in ('inicial','reintentar','aprobar','ajustar') and not fuente.get('modo_prueba') and _riesgo_publicado_inadmisible(contenido):
            return dict(codigo=409,mensaje='Abstención: publicación de riesgo A inadmisible o no acreditada',datos={'estado':'ABSTENCION','autorizable':False})
        if accion in ('inicial','reintentar','aprobar','ajustar','operario') and not fuente.get('modo_prueba'):
            _validar_credito_disponible(modelo, fuente.get('fuente_credito_disponible'))
        requiere = _requiere_riesgo(contenido, fuente)
        puente.ajuste_para_revision = requiere
        if requiere and accion in ('aprobar','operario','plan_aprobado'):
            evidencia = _evidencia_riesgo(ruta, estado, accion=='aprobar')
            if _riesgo_publicado_inadmisible(contenido) or not evidencia or evidencia.get('apto_condicional') is not True:
                return dict(codigo=409,mensaje='Abstención: revise el riesgo de la versión exacta antes de autorizar o ejecutar',datos={'estado':'ABSTENCION','autorizable':False})
        plan_importado = _plan_usuario(body, modo_prueba=body.get('modo_prueba',False)) if accion=='cargar' and contenido is not None else None
        if accion=='cargar' and not real and not body.get('modo_prueba',False):
            raise ValueError('Operación real requiere espacio empresarial y apertura PRES acreditada')
        def proveedor(a,d):
            if a in ('aprendizaje_estado','aprendizaje_decidir'):
                return dict(empresa=empresa, solo_prueba=True)
            if a == 'aprendizaje_evaluar':
                from planeamiento.aprendizaje_presupuestal import leer_ensayo_excel
                return leer_ensayo_excel(_xlsx(body.get('historia_xlsx')), empresa=empresa, periodo=periodo)
            if a in ('forecast_trimestral','comparacion_real'):
                from planeamiento.forecast_trimestral import leer_real_excel
                from .real_presupuesto import cotejar
                return cotejar(carpeta, empresa, leer_real_excel(_xlsx(body.get('real_xlsx'))))
            if a in ('pronostico','riesgo_actividad'):
                return _proveedor_analitico(a,d,body,empresa,periodo,contenido,estado)
            if contenido is None:
                return None
            if a in ('diagnostico','plantilla_plan'):
                return {'contenido':contenido, 'fuente_credito':a=='plantilla_plan'}
            if a=='cargar':
                return dict(contenido=contenido,plan=plan_importado,modo_prueba=body.get('modo_prueba',False))
            if 'plan_xlsx' in body:
                return paquete_publicacion(contenido,_plan_usuario(body, modo_prueba=fuente.get('modo_prueba',False)),modelo['c39_huella'],anterior_publicacion=fuente.get('huella_publicacion'))
            return None
        if real and (accion=='cargar' or muta or accion in ('vigencia','plan_aprobado','inicial','reintentar','aprobar','ajustar','operario','gerente','excel','estado_sync')):
            from .fuente_plan_local import montar
            if muta and 'plan_xlsx' in body:
                raise ValueError('Hecho real: PLAN procede de la fuente PRES autorizada')
            proveedor = montar(puente,carpeta,ambito,libro,contenido,otros=proveedor,plan_importado=plan_importado)
        d = body.get('datos',{})
        kwargs = dict(actor='LOCAL_'+rol.upper(), permisos=permisos, recursos=recursos, proveedor=proveedor)
        if real and estado and accion in ('gerente','excel','estado_sync'):
            control = api_servidor.atender(puente,'vigencia',{},**kwargs)
            if control['codigo']!=200:
                return control
        # La exportación de riesgo debe atravesar la misma comprobación que su consulta.
        if accion=='consulta_excel' and consulta=='riesgo_actividad' and set(d)<={'consulta','borrador'}:
            r0 = api_servidor.atender(puente,consulta,{k:v for k,v in d.items() if k!='consulta'},**kwargs)
            if type(d.get('borrador',False)) is bool:
                _evidencia_riesgo(ruta,estado,d.get('borrador',False),r0)
            if r0['codigo']!=200:
                return r0
        r = api_servidor.atender(puente,accion,d,**kwargs)
        if accion=='riesgo_actividad' and type(d.get('borrador',False)) is bool:
            _evidencia_riesgo(ruta,estado,d.get('borrador',False),r)
        if accion in ('gerente','diagnostico') and r['codigo']==200:
            r['recursos']=recursos
        return r


def _atender_fuentes(carpeta, accion, body):
    from .fuente_plan_local import ambito_libro
    from .fuentes_usuario import plantilla, validar
    from .store import writer_lock
    if not isinstance(body,dict) or set(body)-{'empresa','periodo','rol','datos','plan_xlsx'} or body.get('datos',{})!={}:
        raise ValueError('Campos de fuentes inválidos')
    if body.get('rol')!='gerente': return dict(codigo=403,mensaje='Solo responsable local',datos=None)
    empresa,periodo=body.get('empresa'),body.get('periodo')
    if not isinstance(empresa,str) or not re.fullmatch(r'esp_[a-z0-9]{12}',empresa) or not isinstance(periodo,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',periodo):
        raise ValueError('Seleccione un espacio empresarial y período válido')
    if accion=='fuentes_validar' and 'plan_xlsx' in body: raise ValueError('Validación solo de fuente local')
    with _LOCK, calculo_local._lock:
        carpeta=Path(carpeta); libro=calculo_local.libros(carpeta).get(empresa)
        if libro is None: raise ValueError('Empresa no disponible')
        ambito=ambito_libro(empresa,libro)
        with writer_lock(libro.parent):
            contenido=_resultado(carpeta,empresa,periodo)
            if contenido is None: raise ValueError('Calcule REAL primero')
            if accion=='fuentes_validar': datos=validar(carpeta,ambito,libro,contenido)
            else:
                plan=_plan_usuario(body,modo_prueba=False) if 'plan_xlsx' in body else None
                datos=dict(contenido=plantilla(carpeta,ambito,contenido,plan),nombre=ambito+'.xlsx',tipo='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            return dict(codigo=200,mensaje=None,datos=datos)
