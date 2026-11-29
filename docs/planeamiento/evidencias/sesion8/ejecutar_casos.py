"""Reproduce contraejemplo, caso C39 y estrés. Predeterminado: CBC oficial."""
from pathlib import Path
from time import perf_counter
import argparse
import json
from planeamiento.c39 import armar_modelo
from planeamiento.caso_ensambladora import plan_cercano_ensayo
from planeamiento.optimizador import optimizar
from planeamiento.programacion import programar
from planeamiento.plan_operativo import escribir, leer


def taller(n, nr, backend):
    rs = [f'R{i+1}' for i in range(nr)]
    cap = {r: [1]*48 for r in rs}
    ts = [dict(id=f'OT-{i}', duracion=2, recursos=rs,
               comunicado=[rs[i%nr], 2*(i//nr)], en_curso=i==0) for i in range(n)]
    cap['R2'][4:] = [0]*44
    cota = sum(t['comunicado'][0]=='R2' and t['comunicado'][1]+2>4 for t in ts)
    t0 = perf_counter()
    r = programar(ts, cap, backend=backend, tiempo=30)
    tiempo = perf_counter()-t0
    if r['estado']=='Optimal':
        ocupados = set()
        por_id = {t['id']:t for t in ts}
        assert len(r['programacion']) == n
        cambios = 0
        for p in r['programacion']:
            t = por_id[p['id']]
            pos = [p['recurso'],p['inicio']]
            assert pos[0] in rs and 0 <= pos[1] <= 46
            cambios += pos != t['comunicado']
            if t['en_curso']: assert pos == t['comunicado']
            for i in range(pos[1],pos[1]+2):
                assert cap[pos[0]][i] and (pos[0],i) not in ocupados
                ocupados.add((pos[0],i))
        assert cambios == r['cambios'] == cota
    return dict(ot=n, recursos=nr, slots=48, estado=r['estado'], segundos=tiempo,
                cambios=r.get('cambios'), cota_independiente=cota)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--backend',choices=['pulp','scipy'],default='pulp')
    ap.add_argument('--salida',type=Path,required=True)
    args=ap.parse_args()
    e=Path(__file__).resolve().parent
    args.salida.mkdir(parents=True,exist_ok=True)
    b=json.loads((e/'C39_ENSAMBLADORA_REFERENCIA.json').read_text())
    p=plan_cercano_ensayo(b)
    d=armar_modelo(b,p)
    (args.salida/'PLAN_ENSAMBLADORA.json').write_text(json.dumps(p,indent=2,ensure_ascii=False))
    x=args.salida/'PLAN_MODELO_DERIVADO_DEMO.xlsx'
    escribir(x,d,version_a=b['huella'],fuente='C39 publicado + SUPUESTOS de ensayo B; NO operativo')
    dd,_,_=leer(x)
    r=optimizar(dd,backend=args.backend,tiempo=30)
    (args.salida/'ENSAMBLADORA_RESULTADO.json').write_text(json.dumps(r,indent=2,ensure_ascii=False))
    datos=[taller(n,nr,args.backend) for n,nr in [(20,3),(50,5),(100,10)]]
    (args.salida/'RENDIMIENTO.json').write_text(json.dumps(dict(backend=args.backend,casos=datos),indent=2))
    print(datos)

if __name__=='__main__': main()
