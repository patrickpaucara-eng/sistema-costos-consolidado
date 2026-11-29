"""Demo de mantenimiento por datos; PYTHONPATH=src python tools/entrega/prueba_mantenedor.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from shutil import copyfile
from time import perf_counter
import json
from openpyxl import load_workbook
from reyna_local import resultados, atributos as A, aprendizaje as L, proyeccion as P
from reyna_local.libro_dbd import validar
from reyna_local.cotizador import cotizar
import puerto_lectura as lector
ROOT=Path(__file__).resolve().parents[2]
def hashes():
    return {str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for d in ('src','tools','tests') for p in (ROOT/d).rglob('*') if p.is_file() and p.suffix in ('.py','.js','.html','.css','.sql')}
def total(r): return round(sum(float(o['costo_total']) for o in r['objetos']),2)
def main():
    t=perf_counter(); before=hashes(); results={}
    with TemporaryDirectory() as tmp:
        p=Path(tmp); books=p/'libros';books.mkdir()
        for n in ('frenosa','segundo','ensambladora_wip'): copyfile(ROOT/'casos/libros'/f'{n}.xlsx',books/f'{n}.xlsx')
        f,s=books/'frenosa.xlsx',books/'segundo.xlsx'
        e=books/'ensambladora_wip.xlsx'
        assert not validar(f) and not validar(s) and not validar(e)
        fr=resultados.construir(f,periodo='2010-07',sintesis='REAL'); sr=resultados.construir(s,periodo='2025-07',sintesis='REAL')
        assert abs(total(fr)-732369.65)<.01
        for r in (fr,sr):
            cs=[x for x in r['control'] if x['control'].startswith('Conservación del reparto')]
            assert cs and all(x['ok'] for x in cs)
        by={x['producto']:x['costo_total'] for x in sr['objetos']}; assert abs(by['REB']-22975)<.01 and abs(by['MPR']-5165)<.01
        er=resultados.construir(e,periodo='2025-03',sintesis='REAL')
        comp=er['componentes']; procesos=er['procesos']
        assert comp['ordenes'] and comp['consumos'] and max(comp['niveles'].values())>=2
        assert procesos and any(x['costo_final']>0 for x in procesos)
        controles={x['control']:x for x in er['control'] if x['control'].startswith('Conservación del reparto')}
        assert controles and all(x['ok'] for x in controles.values())
        for x in procesos:
            assert abs(x['costo_a_distribuir']-x['costo_terminadas']-x['costo_final']-x['perdida_anormal'])<.011
        results['a_giro']={'Frenosa_REAL_total':total(fr),'SERVITEC_REAL_total':total(sr),'SERVITEC_por_producto':by,
            'ensambladora':{'libro':'ensambladora_wip.xlsx','periodo':'2025-03','origen':'SUPUESTO',
            'REAL_total_objetos':total(er),'niveles_max':max(comp['niveles'].values()),'ordenes_componentes':len(comp['ordenes']),
            'consumos_componentes':len(comp['consumos']),'costo_transferido':comp['transferido'],
            'procesos':[dict(orden=x['orden'],**{k:round(x[k],2) for k in ('costo_a_distribuir','costo_terminadas','costo_final','perdida_anormal')}) for x in procesos],
            'conservacion_reparto':list(controles.values())}}
        def proy(corte): return P.proyectar_granular(s,'SRV',meses=1,hasta=corte,carpeta_aprendizaje=p)['meses'][0]
        b0,b1=proy('2025-06'),proy('2025-07')
        c=L.calibrar_mediana([10,10.2,9.9,10.1,15,10],20,'2025-06','consumo',{'empresa':'SRV','producto':'REB','recurso':'MAT_COBRE'})
        assert c['estado']=='PENDIENTE'
        path=p/'aprendizaje'/'SRV.json';L.registrar(path,[c],hoy='2025-06-30');d=L.decidir(path,c['id'],'APROBAR',hoy='2025-07-15',actor='DEMO')
        assert d['vigente_desde']=='2025-08'
        a0,a1=proy('2025-06'),proy('2025-07')
        assert a0['total']==b0['total'] and a1['total']['costo_total']!=b1['total']['costo_total']
        sr2=resultados.construir(s,periodo='2025-07',sintesis='REAL');assert sr2['objetos']==sr['objetos']
        results['b_vigencia']={'vigente_desde':d['vigente_desde'],'estandar_supuesto':d['valor_aprendido'],'julio_proyeccion_antes':b0['total']['costo_total'],'julio_proyeccion_despues':a0['total']['costo_total'],'agosto_proyeccion_antes':b1['total']['costo_total'],'agosto_proyeccion_despues':a1['total']['costo_total'],'julio_REAL_invariante':True}
        def estimate():
            w=load_workbook(s,read_only=True,data_only=True)
            try: m=A.leer_modelos(w)['REB']
            finally:w.close()
            at,_=A.resolver_atributos(m,{'DIAGNOSTICO':2} if 'DIAGNOSTICO' in m['parametros'] else {},[{'kw':15,'polos':4,'trifasico':1}]);return A.estimar(m,[],at)
        b=estimate(); w=load_workbook(s);w[A.HOJA_ATRIBUTO].append(['REB','DIAGNOSTICO','Diagnósticos extra','u',0,10,None,'SUPUESTO']);w[A.HOJA_REGLA].append(['REB','PRU','DIAGNOSTICO',3,'INGENIERIA','SUPUESTO: tres horas por diagnóstico']);w.save(s);w.close();a=estimate()
        assert abs(a['cantidades']['PRU']-b['cantidades']['PRU']-6)<1e-9
        def quote(est):
            act={k:v for k,v in est['cantidades'].items() if k!='MAT_COBRE'};mat={'MAT_COBRE':est['cantidades']['MAT_COBRE']}
            return cotizar(sr,lector.leer(s,['MEDIDA'])['MEDIDA'],act,mat,3000,.2)['costo_pedido']
        qb,qa=quote(b),quote(a);assert qa>qb
        results['c_atributo']={'familia':'REB','atributo':'DIAGNOSTICO','cantidad':2,'PRU_antes_h':b['cantidades']['PRU'],'PRU_despues_h':a['cantidades']['PRU'],'cotizacion_antes':qb,'cotizacion_despues':qa,'origen':'SUPUESTO · ingeniería sin historia'}
    after=hashes(); assert before==after,'Cambió código durante la demo'
    results['lineas_codigo_editadas']=0;results['archivos_codigo_comparados']=len(before);results['segundos']=round(perf_counter()-t,2);assert results['segundos']<=600
    print(json.dumps(results,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
