"""Semillas sintéticas: misma transformación que los ensayos SEM; nunca modifica el origen."""
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from io import BytesIO
from hashlib import sha256
from openpyxl import load_workbook, Workbook
from analitica.valor_economico import numero
from .raiz import RAIZ
from . import libro_dbd
BASE = RAIZ / 'casos/libros/ensambladora.xlsx'
MES = '2025-03'
IDS = tuple(f'SEM-{i:02}' for i in range(8))
HISTORIA = 'HIST-36'

def filas(w,hoja):
    s=w[hoja]; h=[c.value for c in s[1]]
    for r in s.iter_rows(min_row=2): yield dict(zip(h,r))
def v(r,k): return r[k].value

def validar(p):
    campos={'id','semilla','nombre','precio_insumo','horas','capacidad','pedido_extra','caja_inicial','caja_min','cobranza_inmediata','proyectos','presupuesto','horas_proyectos'}
    if not campos <= set(p) or set(p)-campos-{'descuento_cobranza'}: raise ValueError('campos de escenario incompletos o desconocidos')
    descuento=numero(p.get('descuento_cobranza',0),'descuento_cobranza',0)
    if descuento>=1: raise ValueError('El descuento debe ser menor que uno')
    if not isinstance(p['id'],str) or not p['id'].startswith('SEM-') or not p['id'][4:].isalnum(): raise ValueError('id SEM- alfanumérico')
    if type(p['semilla']) is not int: raise ValueError('semilla entera')
    for k in ('precio_insumo','horas','capacidad','caja_inicial','caja_min','cobranza_inmediata','presupuesto','horas_proyectos'): numero(p[k],k,0)
    if not 0<p['precio_insumo']<=5 or not .1<=p['horas']<=5 or not 0<=p['capacidad']<=3 or p['cobranza_inmediata']>1 or type(p['pedido_extra']) is not int or not 0<=p['pedido_extra']<=20: raise ValueError('factor fuera de dominio del ensayo')
    if not isinstance(p['proyectos'],list): raise ValueError('proyectos debe ser lista')

def editar(p,salida,base=BASE):
    validar(p)
    shutil.copyfile(base,salida); w=load_workbook(salida)
    ev={v(r,'EVE_NUM'):(v(r,'EVE_PER'),v(r,'EVE_TRX')) for r in filas(w,'EVENTO')}
    valores={}; cambios=[]
    for r in filas(w,'LINEA'):
        eid=v(r,'LIN_EVE'); per,trx=ev.get(eid,(None,None)); rec=v(r,'LIN_REC')
        if per!=MES: continue
        factor=p['precio_insumo'] if trx=='T14' and rec=='KIT_MEC' else p['horas'] if trx=='T17' and rec in ('MOD','ENE_VAR') else 1
        if factor!=1:
            anterior=v(r,'LIN_MTO'); nuevo=round(anterior*factor,2); r['LIN_MTO'].value=nuevo; r['LIN_CU_DOC'].value=round(v(r,'LIN_CU_DOC')*factor,6)
            valores[(eid,v(r,'LIN_NUM'))]=nuevo; cambios.append([trx,rec,anterior,nuevo])
    for r in filas(w,'KARDEX'):
        k=(v(r,'KDX_EVE'),v(r,'KDX_LIN'))
        if k in valores: r['KDX_VAL'].value=valores[k]
    for r in filas(w,'MEDIDA'):
        if v(r,'MED_PER')!=MES: continue
        nivel,crit,dest=v(r,'MED_NIVEL'),v(r,'MED_CRIT'),v(r,'MED_DEST')
        factor=1
        if nivel=='OBJ' and (crit.endswith('_H') or crit.endswith('_HP')): factor=p['horas']
        elif nivel=='ACT' and (crit=='HORAS_MOD' or crit.startswith('USO_')): factor=p['horas']
        elif nivel=='CAP' and dest=='MECANIZAR': factor=p['capacidad']
        if factor!=1:
            anterior=v(r,'MED_CAN'); nuevo=round(anterior*factor,4); r['MED_CAN'].value=nuevo; cambios.append([nivel,crit,anterior,nuevo])
    w.save(salida);w.close()
    errores=libro_dbd.validar(salida)
    if errores: raise ValueError(str(errores))
    return cambios

def plan(b,p):
    propuestas=[]; ordenes={}; tipos=[('D1',11000,1000,('CMP_BLOQUE_ALU','CMP_CULATA_ALU','KIT_MEC')),('D2',11000,1000,('CMP_BLOQUE_ALU','CMP_CULATA_ALU','KIT_MEC')),('E1',9000,900,('BATERIA','KIT_ELEC'))]
    tipos += [('D1',11000,1000,tipos[0][3])]*p['pedido_extra']
    for i,(tipo,precio,pago,insumos) in enumerate(tipos):
        ot=f'ENSAYO-{tipo}-{i+1}'; propuestas.append(dict(ot=ot,producto='CMP_MOTOR_'+tipo,cantidad=1,fecha_plan=dict(fecha=MES+'-31',fuente='SUPUESTO laboratorio',vigente_desde=MES+'-01')))
        f=p['cobranza_inmediata']; ordenes[ot]=dict(precio_total=round(precio*(1-p.get("descuento_cobranza",0)),2),pago_operativo=pago,multa=0,cobranza_dias=[[0,f],[30,1-f]] if f<1 else [[0,1]],consumo_pendiente=dict.fromkeys(insumos,1))
    return dict(periodos=[MES],M=1,caja_inicial=p['caja_inicial'],caja_min=p['caja_min'],fecha_corte=MES+'-01',almacenes=['ALM_ENS'],ordenes=ordenes,propuestas_ensayo=propuestas,ir=0,igv=0,activar_s14=False,inductores_horas={r['actividad']:r['inductor'] for r in b['tasas']})


def parametros(id):
    if id not in IDS:
        raise ValueError('Semilla no disponible')
    p = json.loads((RAIZ/'casos/ensambladora/semillas'/f'{id}.json').read_text(encoding='utf-8'))
    validar(p)
    if p['id'] != id:
        raise ValueError('Identidad de semilla incoherente')
    return p


def catalogo():
    filas = [dict(id=HISTORIA, nombre='Ensambladora: 36 meses de historia', periodo='2025-12',
                  parametros=None, alcance='Historia sintética 2023–2025; sin PLAN precargado')]
    for id in IDS:
        p = parametros(id)
        filas.append(dict(id=id, nombre=p['nombre'], periodo=MES, parametros=p,
                          alcance='Ensayo sobre empresa sintética 2025; PLAN mensual de prueba'))
    return filas


def activar(store, body):
    if not isinstance(body, dict) or set(body) != {'id'}:
        raise ValueError('Seleccione una semilla del catálogo')
    id = body['id']
    if id != HISTORIA and id not in IDS:
        raise ValueError('Semilla no disponible')
    base = RAIZ/'casos/libros/ensambladora_36m_v4.xlsx' if id == HISTORIA else BASE
    h = sha256(base.read_bytes()).hexdigest()
    p = None if id == HISTORIA else parametros(id)
    periodo = '2025-12' if p is None else MES
    with TemporaryDirectory(prefix='semilla-',dir=store.root) as tmp:
        entrada = Path(tmp)/'entrada.xlsx'
        if p is None:
            shutil.copyfile(base, entrada); cambios = []
        else:
            cambios = editar(p, entrada, base)
        if sha256(base.read_bytes()).hexdigest() != h:
            raise ValueError('El origen cambió durante la copia')
        espacio = store.create(dict(name=f'ENSAYO {id} · '+(p['nombre'] if p else '36 meses'), workbook_path=str(entrada)))
        ruta = store.path(espacio['id']).parent
        try:
            ficha = dict(id=id, periodo=periodo, parametros=p, origen=base.name, sha256_origen=h,
                         cambios=cambios, supuesto=True)
            (ruta/'semilla.json').write_text(json.dumps(ficha,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        except BaseException:
            shutil.rmtree(ruta); raise
    return dict(espacio=espacio, empresa='esp_'+espacio['id'][:12], periodo=periodo, semilla=ficha)


def ficha_espacio(libro):
    ruta = Path(libro).parent/'semilla.json'
    if not ruta.is_file():
        return None
    f = json.loads(ruta.read_text(encoding='utf-8'))
    if f.get('supuesto') is not True or f.get('id') not in (*IDS,HISTORIA):
        raise ValueError('Ficha de ensayo inválida')
    return f


def plan_excel(carpeta, empresa, periodo):
    from .calculo_local import ruta_libro
    from .plan_local import _resultado
    libro = ruta_libro(carpeta, empresa)
    f = ficha_espacio(libro) if empresa.startswith('esp_') else None
    if not f or f['parametros'] is None or periodo != f['periodo']:
        raise ValueError('No existe PLAN precargado para esta empresa y período')
    r = _resultado(Path(carpeta), empresa, periodo)
    if r is None:
        raise ValueError('Primero calcule REAL para la semilla')
    p = f['parametros']; validar(p)
    pl = plan(json.loads(r)['planeamiento'],p)
    w=Workbook(); s=w.active; s.title='PLAN'; s.append(['Campo','Valor JSON','Fuente'])
    for k,v in pl.items():
        s.append([k,json.dumps(v,ensure_ascii=False,allow_nan=False),'SUPUESTO '+f['id']])
    b=BytesIO(); w.save(b); w.close(); return b.getvalue()
