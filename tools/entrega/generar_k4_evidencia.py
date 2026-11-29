"""Evidencia vigente K4, solo PROMEDIO. PYTHONPATH=src python tools/entrega/generar_k4_evidencia.py"""
from pathlib import Path
from hashlib import sha256
import json
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import resultados, decidir, c39, niveles
from reyna_local.carga_conjunta import ratios_conjuntos, explotar

ROOT=Path(__file__).resolve().parents[2]
LIBRO=ROOT/'casos/libros/ensambladora.xlsx'
WIP=ROOT/'casos/libros/ensambladora_wip.xlsx'
DEST=ROOT/'docs/entrega/evidencias/K4_VALIDACION.json'

def main():
    r=resultados.construir(LIBRO,periodo='2025-03'); b=r['planeamiento']
    assert not c39.validar(b) and b==json.loads((ROOT/'tests/datos/c39/ensambladora_2025-03.json').read_text())
    q=8; h={a:round(v*4.5,4) for a,v in r['costos_relevantes']['horas_unitarias']['CMP_MOTOR_D1'].items()}
    mix=decidir.optimizar_mezcla_componente(r,'CMP_MOTOR_D1',q,9000,max_fabricar=4,fraccion_fijo_evitable=.25,horas_disponibles=h)
    prev=resultados.previos(WIP); hechos=P.leer_conceptos(WIP,R.CONSUME); meses=[]
    for per in ('2025-03','2025-04','2025-05'):
        _,_,res=R.correr(hechos,dict(PER=per,EMP='ENS'),prev)
        for o,proc in res['procesos'].items():
            f=proc['resultado']; assert f['metodo']=='PROMEDIO'
            assert abs(f['costo_a_distribuir']-f['costo_terminadas']-f['costo_final']-f['perdida_anormal'])<.01
            meses.append(dict(periodo=per,orden=o,metodo=f['metodo'],unidades=f['unidades'],**{k:round(f[k],2) for k in ('costo_a_distribuir','costo_terminadas','costo_final','perdida_anormal')}))
    ratios=ratios_conjuntos(niveles._leer(LIBRO,['PRODUCTO_PT'])['PRODUCTO_PT'],'ENS')
    recetas={}
    for x in b['recetas']: recetas.setdefault(x['producto'],[]).append(x)
    horas,avisos,coladas=explotar(recetas,ratios,{'CMP_BLOQUE_ALU':20,'CMP_CULATA_ALU':20})
    anexo=dict(version='PROPUESTA-CONJUNTOS-1',periodo_base=b['periodo_base'],huella_c39=b['huella'],sha256_libro=sha256(LIBRO.read_bytes()).hexdigest(),salidas=[dict(producto=p,recurso=c,unidades_por_colada=n) for c,(p,n) in sorted(ratios.items())],alcance='EVIDENCIA / anexo propuesto; no modifica C39-1, no habilita B ni descuenta stock')
    evidencia=dict(metodo_operativo='PROMEDIO',sha256_wip=sha256(WIP.read_bytes()).hexdigest(),wip=meses,k5=dict(supuesto='Precio tercero 9000; demanda 8, máximo fabricar 4, 25% fijo evitable, horas residuales declaradas en caso sintético',horas_disponibles=h,resultado=mix),c39=dict(fixture_identico=True,anexo_propuesto=anexo,caso=dict(demanda={'CMP_BLOQUE_ALU':20,'CMP_CULATA_ALU':20},horas=horas,coladas=coladas,avisos=avisos)))
    DEST.write_text(json.dumps(evidencia,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8');print(DEST.relative_to(ROOT));print(json.dumps(evidencia,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
