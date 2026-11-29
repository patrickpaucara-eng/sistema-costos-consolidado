"""S17: anfitrión de demostración local. Sin servidor ni motor de costos.
Cada sesión conserva sus hechos y versiones; no se emiten instrucciones reales.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from planeamiento.proveedores import proveedor
from planeamiento.plan_proveedor import leer_plan
from planeamiento.puente import PuenteB, paquete_publicacion
from planeamiento.plan_operativo import _load


def argumentos(argv=None):
    """Un snapshot explícito por sesión, actor obligatorio para K4."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--estado',type=Path,default=Path('estado_planeamiento.json'))
    q = p.add_subparsers(dest='comando',required=True)
    c = q.add_parser('cargar')
    c.add_argument('--proveedor',choices=['a','excel','json'],required=True)
    c.add_argument('ruta',type=Path)
    c.add_argument('--plan',type=Path,required=True)
    q.add_parser('resolver')
    e = q.add_parser('evento')
    e.add_argument('hecho',type=Path)
    a = q.add_parser('aprobar')
    a.add_argument('id')
    a.add_argument('--actor',required=True)
    x = q.add_parser('exportar')
    x.add_argument('salida',type=Path)
    return p.parse_args(argv)


def cargar(b,a):
    """Consume el puerto común, no consulta el motor A."""
    bloque = proveedor(a.proveedor,a.ruta).leer()
    plan = leer_plan(a.plan)
    estado = plan.get('estado_pres')
    if estado is None:
        estado = dict(recursos={r['recurso'] or r['actividad']:{} for r in bloque['capacidad']})
    # El proveedor A/JSON puede contener objetos REAL además del bloque C39.
    # No se descarta esa evidencia de síntesis; Excel conserva exactamente C39-1.
    contenido = (a.ruta.read_bytes() if a.proveedor in ('a','json') else
                 json.dumps(bloque,ensure_ascii=False,sort_keys=True,allow_nan=False).encode())
    return b.cargar(contenido,plan,estado=estado,modo_prueba=True)


def evento(b,a):
    """El hecho trae actualización explícita de PLAN/C39; no deduce impacto."""
    d = _load(a.hecho.read_text(encoding='utf8'))
    if not isinstance(d,dict):
        raise ValueError('HECHO requiere objeto JSON')
    if 'hecho' in d:
        return b.evento(d['hecho'],publicacion=d.get('publicacion'))
    return b.evento(d)


def ejecutar(a):
    """Usa el mismo PuenteB que invocará el servidor único."""
    b = PuenteB(a.estado)
    if a.comando=='cargar':
        return cargar(b,a)
    if a.comando=='resolver':
        s = b._abrir().estado()
        return b.inicial() if not s['corridas'] else b.reintentar()
    if a.comando=='evento':
        return evento(b,a)
    if a.comando=='aprobar':
        s = b._abrir().estado()
        return b.decidir('aprobar',a.id,s['revision'],actor=a.actor)
    if a.comando=='exportar':
        datos = b.excel()
        with a.salida.open('xb') as f:
            f.write(datos)
        return dict(archivo=str(a.salida),condicion='ENSAYO; no instrucción real')
    raise ValueError('Comando no soportado')


def main(argv=None):
    """Errores controlados, sin exportar un borrador como vigente."""
    try:
        r = ejecutar(argumentos(argv))
        print(json.dumps(r,ensure_ascii=False,default=str,allow_nan=False))
        return 1 if isinstance(r,dict) and r.get('estado') in ('bloqueada','Infeasible','Límite') else 0
    except (ValueError,OSError,KeyError,RuntimeError) as exc:
        print('No se completó: '+str(exc),file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
