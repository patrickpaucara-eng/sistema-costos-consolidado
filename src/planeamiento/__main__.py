"""Servidor local demostrativo, no producción; sin acceso a red externo."""
import json
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
from decimal import Decimal
from .servicio import Servicio,adaptar_demo
from .marbell import calcular,estados_replica
from .optimizador import optimizar

class Aplicacion:
    def __init__(self,ruta='planeamiento_snapshot.json',*,backend='pulp',adaptador=None):
        self.servicio=Servicio(ruta,backend=backend,adaptador=adaptador)
    def procesar(self,ruta,d):
        accion=ruta.removeprefix('/api/plan/')
        if accion in ('cargar','inicial','estado','evento','reintentar','aprobar','conciliar','rectificar','replay'):return self.servicio.procesar(accion,d)
        if ruta=='/api/plan/calcular':
            if d.get('modo')=='marbell':
                f=[38000,228000,80000,0,109000,0,0,0,0,0,0,0] if d.get('replica') else None
                return dict(plan=calcular(desembolsos_fijados=f),estados=estados_replica(desembolsos_fijados=f))
            datos=d.get('datos')
            if not datos:raise ValueError('cargue datos del modelo')
            return optimizar(datos,backend=d.get('backend','pulp'))
        if ruta=='/api/plan/desviacion':
            p,e,u=d['programado'],d['ejecutado'],d.get('umbral',.10)
            if min(p,e,u)<0:raise ValueError('magnitud o umbral inválidos')
            v=abs(e-p)/p if p else None
            return dict(desviacion=v,disparo=(e!=0 if p==0 else v>u+1e-12),nota='[SUPUESTO] si base cero y real distinto de cero, dispara')
        raise LookupError('ruta no encontrada')

class Handler(BaseHTTPRequestHandler):
    def _json(self,v,status=200):
        b=json.dumps(v,ensure_ascii=False,default=lambda x:float(x) if isinstance(x,Decimal) else str(x)).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path in ('/api/plan/exportar','/api/plan/exportar-borrador'):
            from io import BytesIO
            from .plan_operativo import exportar_version
            try:
                buf=BytesIO();exportar_version(self.server.app.servicio.procesar('estado',{}),buf,borrador=self.path.endswith('-borrador'));b=buf.getvalue()
            except ValueError as e:self._json({'error':str(e)},400);return
            self.send_response(200);self.send_header('Content-Type','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');self.send_header('Content-Disposition','attachment; filename="plan_version.xlsx"');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
        if self.path not in ('/','/pantallas_B.html'):self._json({'error':'ruta no encontrada'},404);return
        b=Path(__file__).with_name('pantallas_B.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=2_000_000:raise ValueError('cuerpo vacío o demasiado grande')
            def pares(ps):
                r={}
                for k,v in ps:
                    if k in r:raise ValueError('clave JSON duplicada')
                    r[k]=v
                return r
            d=json.loads(self.rfile.read(n),object_pairs_hook=pares,parse_constant=lambda v:(_ for _ in ()).throw(ValueError('JSON no finito')));
            if not isinstance(d,dict):raise ValueError('se requiere objeto JSON')
            self._json(self.server.app.procesar(self.path,d))
        except LookupError as e:self._json({'error':str(e)},404)
        except ModuleNotFoundError as e:self._json({'error':'Dependencia no disponible: '+str(e)},503)
        except (ValueError,TypeError,KeyError,ArithmeticError) as e:self._json({'error':str(e)},400)

def servidor(puerto=8765,*,ruta='planeamiento_snapshot.json',backend='pulp',adaptador=None):
    s=HTTPServer(('127.0.0.1',puerto),Handler);s.app=Aplicacion(ruta,backend=backend,adaptador=adaptador);return s

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--puerto',type=int,default=8765);p.add_argument('--snapshot',default='planeamiento_snapshot.json');p.add_argument('--backend',choices=['pulp','scipy','cbc_casadi'],default='pulp');p.add_argument('--demo-caja',action='store_true');a=p.parse_args();s=servidor(a.puerto,ruta=a.snapshot,backend=a.backend,adaptador=adaptar_demo if a.demo_caja else None);print(f'Planeamiento B · prototipo local http://127.0.0.1:{a.puerto}');s.serve_forever()
