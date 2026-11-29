"""Informe reproducible K3: cifras de los libros sintéticos y oráculos del motor.
Ejecutar desde repo con PYTHONPATH=src. No escribe el XLSX ni C39-1.
"""
import json
from hashlib import sha256
from pathlib import Path
from collections import defaultdict

import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import abc_vs_tradicional as ABC, capacidad, decidir, niveles, resultados
from reyna_local.carga_conjunta import ratios_conjuntos, explotar
from reyna_local.pedido import cotizar_componentes

ROOT = Path(__file__).resolve().parents[2]
LIBRO = ROOT/'casos/libros/ensambladora.xlsx'
WIP = LIBRO.with_name('ensambladora_wip.xlsx')
PER = '2025-03'


def tabla(cab, filas):
    return ['| '+' | '.join(cab)+' |','| '+' | '.join(['---']*len(cab))+' |']+['| '+' | '.join(str(x) for x in f)+' |' for f in filas]+['']


def dinero(x): return f'{x:.2f}'


def generar():
    r=resultados.construir(LIBRO,periodo=PER)
    b=r['planeamiento']
    assert b==json.loads((ROOT/'tests/datos/c39/ensambladora_2025-03.json').read_text())
    out=['# K3 · evidencia cuantitativa reproducible','',
         'Casos de ensambladora y SERVITEC: **SUPUESTOS sintéticos**, no evidencia empresarial observada. Oria: oráculos conservados en las pruebas.','',
         f'Libro base SHA-256: `{sha256(LIBRO.read_bytes()).hexdigest()}`.',
         f'Libro WIP SHA-256: `{sha256(WIP.read_bytes()).hexdigest()}`. Período de cotización: {PER}.','',
         '## Costos normales ABC publicados en C39-1','']
    out+=tabla(['Producto','Variable/u S/','Fijo específico/u S/','Completo/u S/'],[(x['producto'],dinero(x['variable']),dinero(x['fijo_especifico']),dinero(x['completo'])) for x in b['costos_unitarios']])
    out+=['## WIP: PEPS frente a promedio','']
    h=P.leer_conceptos(WIP,R.CONSUME); filas=[]
    for metodo in ('PROMEDIO','PEPS'):
        prev=resultados.previos(WIP,metodo_proceso=metodo)
        for per in ('2025-03','2025-04','2025-05'):
            _,_,res=R.correr(h,dict(PER=per,EMP='ENS'),prev)
            p=next(iter(res['procesos'].values()))['resultado']; u=p['unidades']
            filas.append((metodo,per,u['inicial'],u['iniciadas'],u['terminadas'],u['final'],dinero(p['costo_a_distribuir']),dinero(p['costo_terminadas']),dinero(p['costo_final']),dinero(p['perdida_anormal'])))
    out+=tabla(['Método','Mes','UI','Iniciadas','UT','UF','A distribuir S/','PT S/','WIP S/','Pérdida anormal S/'],filas)
    out+=['## ABC vs tradicional','', 'SERVITEC agosto 2025, tasa única por unidades; la base por horas PD da igualdad (oráculo existente).','']
    a=ABC.comparar(ROOT/'casos/libros/segundo.xlsx','2025-08','SRV',base='UNIDADES',historia=True)
    out+=tabla(['Producto','CIF ABC S/','CIF tradicional S/','CU ABC S/','CU tradicional S/'],[(x['producto'],dinero(x['cif_abc']),dinero(x['cif_tradicional']),dinero(x['cif_unitario_abc']),dinero(x['cif_unitario_tradicional'])) for x in a['productos']])
    out += [f'Conservación: {a["conservacion"]["conserva"]}. WAPE ABC {a["precision"]["abc"]["wape_pct"]:.4f} %; tradicional {a["precision"]["tradicional"]["wape_pct"]:.4f} %. Referencia: ABC del período posterior; no es costo externo observado.','', '## Variantes e inductores (corte marzo, no diciembre)','']
    out+=tabla(['Familia','Actividad','A','B','p Welch','p TOST Holm','Decisión'],[(g['familia'],act,p['a'],p['b'],str(p['welch_p']),str(p['p_tost_ajustado']),p['veredicto']) for g in r['variantes'] for act,pares in g['por_actividad'].items() for p in pares])
    out+=tabla(['Actividad','n','R² ajustado actual','Propuesta','Decisión'],[(x['actividad'],(x['actual'] or {}).get('n'),(x['actual'] or {}).get('r2_ajustado'),(x['propuesto'] or {}).get('criterio'),x['decision']) for x in r['inductores_propuestos']])
    out+=['## K5 y C44','', 'Precio tercero S/ 9,000 y cantidad 8: parámetros de escenario, no precios observados.','']
    k5=decidir.producir_o_tercerizar(r,8,9000,componente='MOTOR_D1')
    out+=[f'Fabricar: S/ {dinero(k5["costo_producir"])}; comprar: S/ {dinero(k5["costo_comprar"])}; decisión: {k5["decision"]}.','']
    escenario={'planeamiento':{'periodo_base':PER,'capacidad':[dict(actividad=x,recurso=None,periodo=PER,libre_h=0) for x in 'AB'],'ordenes_abiertas':[dict(ot='X',pendiente_h={'A':10}),dict(ot='Y',pendiente_h={'B':10}),dict(ot='Z',pendiente_h={'A':10,'B':10})]},'costos_relevantes':{'costo_ot':{o:dict(ingreso=m,variable=0) for o,m in [('X',60),('Y',60),('Z',100)]}}}
    out+=tabla(['Carga A','Carga B','Sacrificio S/','Piso S/','Mínimo S/'],[(a,b_,v['margen_sacrificado'],v['piso'],v['precio_minimo']) for a,b_ in ((10,10),(5,8),(10,5)) for v in (capacidad.escenario(escenario,{'A':a,'B':b_},100,200),)])
    out+=['## Cotización y carga conjunta','']
    ot=next(x for x in r['objetos'] if x['producto']=='MOTOTAXI_D1'); q=ot['cantidad']; rec=[x for x in b['recetas'] if x['producto']==ot['producto']]
    pedido=dict(producto=ot['producto'],componentes=[[x['insumo'],x['cantidad']*q] for x in rec if x['tipo']=='COMPONENTE'],actividades={x['insumo']:x['cantidad']*q for x in rec if x['tipo']=='ACTIVIDAD'},materiales={x['insumo']:x['cantidad']*q for x in rec if x['tipo']=='MATERIAL'},recurrente=True)
    cot=cotizar_componentes(LIBRO,r,niveles._leer(LIBRO,['MEDIDA'])['MEDIDA'],pedido)
    real=ot['md']+ot['mod']+ot['cif']; diferencia=cot['costo_abc']-real
    out += [f'{q:g} mototaxis: cotización S/ {dinero(cot["costo_abc"])}; producción normal S/ {dinero(real)}; diferencia S/ {dinero(diferencia)} ({100*diferencia/real:.4f} %). Comparación contemporánea, no predicción fuera de muestra.','']
    ratios=ratios_conjuntos(niveles._leer(LIBRO,['PRODUCTO_PT'])['PRODUCTO_PT'],'ENS'); recetas=defaultdict(list)
    for x in b['recetas']: recetas[x['producto']].append(x)
    out+=tabla(['Coproducto','Proceso','Unidades por colada'],[(k,p,t) for k,(p,t) in sorted(ratios.items())])
    demanda={k:t*2 for k,(_,t) in ratios.items()}; horas,avisos,coladas=explotar(recetas,ratios,demanda)
    out += [f'Demanda de ejemplo (SUPUESTO): {demanda}. Coladas: {coladas}; carga de FUNDIR: {horas.get("FUNDIR")} h; avisos: {avisos}. Sin descuento de existencias ni indivisibilidad de colada.','',
            f'C39-1 idéntico a fixture: `{b["huella"]}`. Faltantes conservados: {b["faltantes"]}.', '',
            '## Límites', '', 'C44: fracciones continuas y margen de las OT desplazables; no garantiza una secuencia entera. Si excede el presupuesto de enumeración, no publica precio mínimo. K5: la evitabilidad real debe confirmarla gerencia. ATR por componentes excluye OT sin fecha de cierre y posteriores al corte; no hay historia ATR real en ensambladora ni backtest comercial. El árbol muestra orígenes de la valorización promedio del período, no trazabilidad física de lotes. C39-1 no incorpora los ratios: el consumidor requiere coordinación para usar PRODUCTO_PT.','']
    (ROOT/'docs/entrega/evidencias/K3_ROBUSTEZ.md').write_text('\n'.join(out),encoding='utf-8')
    return r,ratios


if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument('--resultado-json',type=Path); ap.add_argument('--ratios-json',type=Path); args=ap.parse_args()
    r,ratios=generar()
    if args.resultado_json: args.resultado_json.write_text(json.dumps(r,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    if args.ratios_json: args.ratios_json.write_text(json.dumps({'nota':'EVIDENCIA, no extensión C39-1','periodo_base':PER,'huella_c39':r['planeamiento']['huella'],'salidas':[dict(producto=p,recurso=k,unidades_por_colada=t) for k,(p,t) in sorted(ratios.items())]},ensure_ascii=False,indent=2),encoding='utf-8')
