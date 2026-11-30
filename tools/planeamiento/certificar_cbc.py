"""Certificación oficial S13–S19, sin sustituir solver ni activar S14 por defecto.
Ejecuta los 25 oráculos de S18 más la revisión, mide S18 y contrasta S14/V3.
En el repositorio integrado regenera las cédulas con el resultado REAL de A.
"""
import argparse
from collections import defaultdict
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic
from math import isclose

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT/'tests/planeamiento'))
from planeamiento.optimizador import optimizar
from planeamiento.caso_red_ensambladora import ensayo_carro
from planeamiento.proveedores import proveedor
from test_s10 import escenario
from test_s13_s14 import acoplar,referencia
from test_s15_s18 import _taller_20
from evidencia_mn02 import generar,capitulo_validacion

ORIGINALES = ('test_s13_s14.py','test_s13b_cedulas.py','test_s15_s18.py')
REVISION = ('test_s18_revision.py',)


def pruebas():
    """Las 25 pruebas de la entrega inicial y las adicionales, sin skips."""
    env = {**os.environ,'PYTHONPATH':str(ROOT/'src')}
    archivos = [str(ROOT/'tests/planeamiento'/p) for p in ORIGINALES+REVISION]
    cmd = [sys.executable,'-m','pytest','-q','-rs','-s',*archivos]
    p = subprocess.run(cmd,cwd=ROOT,env=env,text=True,capture_output=True)
    print(p.stdout,end='')
    if p.stderr:
        print(p.stderr,file=sys.stderr)
    if p.returncode or ' skipped' in p.stdout or ' xfailed' in p.stdout:
        raise RuntimeError('Pruebas CBC no completadas íntegramente')
    return p.stdout


def medir(backend='pulp'):
    """20 OT / 3 niveles / 48 turnos; tiempo de reoptimización separado."""
    d = _taller_20()
    a = optimizar(d,backend=backend,tiempo=10)
    if a['estado']!='Optimal':
        raise RuntimeError('Taller inicial sin óptimo')
    d['red_cercana']['capacidad']['R2'][5]=0
    ini = monotonic()
    b = optimizar(d,backend=backend,tiempo=10)
    segundos = monotonic()-ini
    if b['estado']!='Optimal' or len(b['red']['programacion'])!=60:
        raise RuntimeError('Taller reprogramado inválido')
    antes = {v['id']:(v['recurso'],v['inicio']) for v in a['red']['programacion']}
    despues = {v['id']:(v['recurso'],v['inicio']) for v in b['red']['programacion']}
    cambios = {k for k in antes if antes[k]!=despues[k]}
    if cambios!={'P2-1','P2-2'} or segundos>10:
        raise RuntimeError(f'S18 no cumple cambios mínimos o 10 s: {segundos:.6f}s; {cambios}')
    return segundos,len(cambios)


def agregado(d):
    """Proyección V3 de los mismos lotes: balance neto y duración total.

    Se conserva precio, costo publicado, caja, pagos, apertura y capacidad.
    No representa un nuevo costo: V3 pierde solo cronología/precedencias finas.
    Esta reducción sirve a los dos oráculos de una venta y un período.
    """
    a = deepcopy(d)
    red = a.pop('red_cercana')
    a['activar_s14'] = False
    o = a['ordenes'][0]
    consumos = defaultdict(float)
    horas = defaultdict(float)
    for l in red['lotes']:
        for k,v in l['insumos'].items():
            consumos[k] += v
        for k,v in l['salidas'].items():
            consumos[k] -= v
        if len(l['recursos'])!=1:
            raise ValueError('Oráculo agregado requiere recurso único por actividad')
        horas[l['recursos'][0]] += l['duracion']
    if o.get('cercana_red'):
        consumos = defaultdict(float,{k:v*o['cantidad'] for k,v in o['receta'].items()})
    else:
        for k,v in o['receta'].items():
            consumos[k] += v*o['cantidad']
    if any(v<-1e-8 for v in consumos.values()):
        raise ValueError('Oráculo agregado no admite excedentes coproductos')
    o['receta'] = {k:v/o['cantidad'] for k,v in consumos.items() if v>1e-8}
    o['actividades'] = {r:{r:v/o['cantidad']} for r,v in horas.items()}
    o['pago_operativo'] = sum(l['pago'] for l in red['lotes'])
    o.pop('cercana_red',None)
    return a


def caso_caja_s20(*, firme=False, diferible=True):
    """Alternativa lejana declarada; no fabricar capacidad ni ampliar plazos a escondidas."""
    red = escenario()
    red['cobros'] = [0]*6
    d = acoplar(red,2 if diferible else 1)
    o=d['ordenes'][0]
    o['comprometida']=firme
    if not diferible:
        return d
    o.update(ventana=[0,1],multa=3 if firme else 0,entrega=0 if firme else 1)
    for r,h in [('R1',2),('R2',1),('R3',1)]:
        d['capacidad'][r][1]=h
    from planeamiento.alternativa_red import habilitar_alternativa
    return habilitar_alternativa(d)


def casos():
    """S20: distinguir plazo duro, opción lejana y compromiso con multa."""
    b = proveedor('a',referencia()).leer()
    red,_ = ensayo_carro(b)
    d = acoplar(red,1)
    d['ordenes'][0].update(precio_total=25000,costo_venta_a=21416.97375)
    return [('CARRO_D1 sin límite vinculante',d),('Caja limitante, sin crédito',caso_caja_s20()),
            ('Caja limitante, compromiso firme',caso_caja_s20(firme=True))]


def _cerca(a,b):
    return abs(a-b)<=1e-5+1e-7*max(1,abs(a),abs(b))


def comparar(backend='pulp'):
    """No cambia el objetivo V3: el retraso del firme antecede a la utilidad."""
    filas = []
    for nombre,on in casos():
        off = optimizar(agregado(on),backend=backend,tiempo=30)
        activo = optimizar(on,backend=backend,tiempo=30)
        filas.extend([(nombre,'apagado V3',off),(nombre,'activado S14',activo)])
        if off['estado']!='Optimal' or activo['estado']!='Optimal':
            raise RuntimeError('Sin óptimo en '+nombre)
        if nombre.startswith('CARRO'):
            if not _cerca(off['utilidad'],activo['utilidad']) or not _cerca(off['caja'][-1],activo['caja'][-1]):
                raise RuntimeError('CARRO: diferencia económica no explicada')
        elif not _cerca(activo['utilidad'],45 if 'firme' in nombre else 48) or activo['programacion']!={'V-CARRO':1}:
            raise RuntimeError('S14: alternativa lejana no reconocida')
    return filas


def tabla(filas,segundos,cambios):
    """Formato compacto de la certificación, incluyendo los valores medidos."""
    print('\nCaso | Modo | Estado | Utilidad | Caja final | OT seleccionadas')
    print('--- | --- | --- | ---: | ---: | ---:')
    for nombre,modo,r in filas:
        u = f"{r['utilidad']:.6f}" if r.get('estado')=='Optimal' else '—'
        c = f"{r['caja'][-1]:.6f}" if r.get('estado')=='Optimal' else '—'
        print(f"{nombre} | {modo} | {r['estado']} | {u} | {c} | {len(r.get('programacion',{}))}")
    print(f'\nS18: 20 OT, 3 niveles, 48 turnos | {segundos:.6f} s | {cambios} cambios | umbral <= 10 s: CUMPLE')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--destino',type=Path,default=ROOT/'docs/planeamiento/evidencias/sesion18')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--resultado-a',type=Path)
    g.add_argument('--libro-a',type=Path)
    a = p.parse_args()
    try:
        import pulp
        if not pulp.PULP_CBC_CMD(msg=False).available():
            raise RuntimeError('CBC no disponible en PuLP')
        pruebas()
        segundos,cambios = medir()
        tabla(comparar(),segundos,cambios)
        libro = a.libro_a
        if a.resultado_a is None and libro is None:
            libro = ROOT/'casos/libros/ensambladora.xlsx'
            if not libro.exists():
                libro = None
        datos = generar(a.destino,resultado_a=a.resultado_a,libro_a=libro,
                        plan_path=ROOT/'docs/planeamiento/PLAN_ENSAMBLADORA_PRUEBA.xlsx')
        capitulo_validacion(datos,ROOT/'docs/entrega/contenido/MN02_5_validacion.md')
        if datos['ensambladora']['faltantes']:
            print('CBC aprobado, pero cédulas con desglose faltante:',datos['ensambladora']['faltantes'])
            return 2
        print('CERTIFICACIÓN S18: VERDE en alcance; ejecutar tools/verificar.py para la compuerta global. S14 sigue apagada.')
        return 0
    except (ImportError,RuntimeError,ValueError,OSError) as e:
        print('CERTIFICACIÓN S18: NO COMPLETADA:',e,file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
