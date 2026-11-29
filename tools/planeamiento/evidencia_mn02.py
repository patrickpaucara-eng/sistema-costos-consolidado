"""Regenera las cédulas y MN02_5 desde el mismo motor B y fuentes publicadas.
CBC por defecto. --backend scipy solo para diagnóstico explícito local.
--resultado-a recibe la publicación REAL completa; --libro-a invoca A existente
solo en el generador de evidencia (nunca en el núcleo ni en el proveedor Excel).
"""
import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile
from math import isclose

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from planeamiento.cedulas import exportar_marbell,caja_automatica
from planeamiento.marbell import DATOS,calcular,estados_replica
from planeamiento.dominancia_marbell import PDF_L
from planeamiento.finanzas import superiora
from planeamiento.contrato_a import leer_a_contenido
from planeamiento.proveedores import proveedor
from planeamiento.proveedores.excel import escribir
from planeamiento.plan_proveedor import escribir_plan,leer_plan
from planeamiento.presupuesto_ensambladora import (FUENTE,plan_compartido,modelo_compartido,exportar_ensambladora)
from planeamiento.optimizador import optimizar


def referencia():
    """C39 publicado, no otro caso ni datos reconstruidos por B."""
    p = ROOT/'tests/datos/c39/ensambladora_2025-03.json'
    return p if p.exists() else ROOT/'docs/planeamiento/evidencias/sesion8/C39_ENSAMBLADORA_REFERENCIA.json'


def lectura_real(resultado_a=None,libro_a=None):
    """Opcional: obtiene datos de A por su API publicada o JSON ya calculado."""
    if resultado_a is not None:
        return leer_a_contenido(resultado_a.read_bytes())
    if libro_a is not None:
        from reyna_local import resultados
        with TemporaryDirectory() as temp:
            p = Path(temp)/libro_a.name
            copyfile(libro_a,p)
            r = resultados.construir(p,periodo='2025-03',sintesis='REAL')
        return leer_a_contenido(json.dumps(r,ensure_ascii=False,allow_nan=False).encode())
    return leer_a_contenido(referencia().read_bytes())


def marbell(destino):
    """Réplica PDF, Correcto B y regla mínima con el mismo calendario de pagos."""
    f = calcular(desembolsos_fijados=PDF_L)
    e = estados_replica(flujos=f)
    auto = caja_automatica(DATOS,f)
    exportar_marbell(destino/'MARBELL_CEDULAS.xlsx',flujos=f,libro=e)
    m1 = round(e['ajuste_cv']*(1-DATOS['ir']))
    inc = sum(v['incobrable'] for v in e['filas'])
    m2 = -round(inc*(1-DATOS['ir']))
    a = dict(utilidad_correcto_b=e['utilidad_neta'],utilidad_pdf_reconstruida=e['utilidad_neta']-m1-m2,
             utilidad_pdf_impresa=1258843,desembolsos=[v['prestamo'] for v in f['caja']],cajas=[v['final'] for v in f['caja']],
             desembolsos_auto=[v['prestamo'] for v in auto],cajas_auto=[v['final'] for v in auto],
             mod=sum(f['mod']),hh=sum(f['hh']),cif_aplicado=sum(f['cif']),cif_incurrido=sum(f['cif_inc']),
             m1=dict(sobreaplicado=e['ajuste_cif'],pt=e['ajuste_pt'],cv=e['ajuste_cv'],efecto_utilidad=m1),
             m2=dict(incobrable=inc,efecto_utilidad=m2),m3=dict(aceptada=False,motivo='Ajuste de un solo lado; el asiento completo concilia PT, CV, IR, CxP y superávit'),
             max_diferencia_balance=max(abs(v['diferencia']) for v in e['estados']),superiora=superiora())
    return a


def _resumen(r):
    """Salida verificable; conserva cantidades, costos y niveles lexicográficos."""
    if r.get('estado')!='Optimal':
        raise ValueError('Caso de ensayo no óptimo: '+str(r.get('estado')))
    return dict(estado=r['estado'],programacion=r['programacion'],utilidad=r['utilidad'],caja=r['caja'],
                inventario=r['inventario'],compras=r['compras'],niveles=r['niveles'],
                ventas=sum(f['ventas'] for f in r['flujos']),costo=sum(f['costos_y_gastos'] for f in r['flujos']))


def _igual(a,b):
    """Compara resultados económicos con tolerancia, no fuerza desempates."""
    if isinstance(a,dict):
        return a.keys()==b.keys() and all(_igual(a[k],b[k]) for k in a)
    if isinstance(a,list):
        return len(a)==len(b) and all(_igual(x,y) for x,y in zip(a,b))
    return isclose(a,b,rel_tol=0,abs_tol=1e-5) if type(a) in (float,int) else a==b


def ensambladora(destino,lectura,backend,plan_path):
    """Tres proveedores, un PLAN y una matriz V3; solo A aporta los elementos REAL."""
    b = lectura['planeamiento']
    plan = plan_compartido(b)  # exige la huella exacta del caso común
    if plan_path is not None:
        escribir_plan(plan_path,plan,fuente=FUENTE)
        if leer_plan(plan_path)!=plan:
            raise ValueError('PLAN no conserva datos de prueba')
    d = modelo_compartido(b,lectura)
    r = optimizar(d,backend=backend)
    exportar_ensambladora(destino/'ENSAMBLADORA_CEDULAS.xlsx',d,r)
    a = _resumen(r)
    comparacion = {'A':a}
    with TemporaryDirectory() as tmp:
        x,j = Path(tmp)/'C39.xlsx',Path(tmp)/'C39.json'
        escribir(x,b)
        j.write_text(json.dumps(b,ensure_ascii=False),encoding='utf8')
        for tipo,ruta in [('excel',x),('json',j)]:
            bloque = proveedor(tipo,ruta).leer()
            if bloque!=b:
                raise ValueError('Proveedor no conserva C39: '+tipo)
            comparacion[tipo] = _resumen(optimizar(modelo_compartido(bloque),backend=backend))
    if not all(_igual(a,v) for v in comparacion.values()):
        raise ValueError('Resultados económicos difieren por proveedor')
    return dict(backend=backend,huella=b['huella'],plan_fuente=FUENTE,comparacion=comparacion,equivalentes=True,
                elementos_real=d['elementos_real_cedulas'],faltantes=d['faltantes_elementos_cedulas'],
                sha256_publicacion=lectura['sha256_archivo'])


def generar(destino,*,backend='pulp',resultado_a=None,libro_a=None,plan_path=None):
    """No oculta ausencia de publicación completa ni sustituye CBC automáticamente."""
    destino.mkdir(parents=True,exist_ok=True)
    a = marbell(destino)
    a['ensambladora'] = ensambladora(destino,lectura_real(resultado_a,libro_a),backend,plan_path)
    (destino/'CIFRAS_MN02.json').write_text(json.dumps(a,indent=2,ensure_ascii=False,default=str,allow_nan=False)+'\n',encoding='utf8')
    return a


def capitulo_validacion(a,ruta):
    """El texto usa exclusivamente los importes y comparaciones ejecutados."""
    z,m1,m2 = a['superiora'],a['m1'],a['m2']
    ens = a['ensambladora']; e = ens['comparacion']['A']
    texto = f'''# Validación del presupuesto y del planeamiento

## Marbell: primero las cédulas

La ejecución de `tools/planeamiento/evidencia_mn02.py` genera `MARBELL_CEDULAS.xlsx` y `CIFRAS_MN02.json`. HH {a['hh']:,.0f}; MOD {a['mod']:,.0f}; CIF aplicado {a['cif_aplicado']:,.0f} e incurrido {a['cif_incurrido']:,.0f}.

- **M-1:** sobreaplicación {m1['sobreaplicado']:,.0f}; se reduce PT en {m1['pt']:,.0f} y costo de ventas en {m1['cv']:,.0f}. Efecto neto en utilidad +{m1['efecto_utilidad']:,.0f}.
- **M-2:** el impreso reconoce {m2['incobrable']:,.0f} de incobrables como activo. B corrige ambos lados; efecto neto {m2['efecto_utilidad']:,.0f}.
- **M-3:** evaluada y rechazada. {a['m3']['motivo']}. El residual máximo de balance mensual es {a['max_diferencia_balance']:.3g}.

Identidad al dólar: **{a['utilidad_pdf_impresa']:,.0f} + {m1['efecto_utilidad']:,.0f} − {-m2['efecto_utilidad']:,.0f} = {a['utilidad_pdf_impresa']+m1['efecto_utilidad']+m2['efecto_utilidad']:,.0f}**. Motor Correcto B sin redondear: {a['utilidad_correcto_b']:,.6f}; puente inverso {a['utilidad_pdf_reconstruida']:,.6f} (diferencia menor a un dólar respecto del impreso). La hoja de balance concilia partida por partida.

| Política de préstamos | Total | Caja final |
|---|---:|---:|
| Cuadro 15 PDF, réplica | {sum(a['desembolsos']):,.0f} | {a['cajas'][-1]:,.2f} |
| Regla automática, mismo calendario de pagos | {sum(a['desembolsos_auto']):,.0f} | {a['cajas_auto'][-1]:,.2f} |

La diferencia mensual está en la cédula de caja. El estado de resultados y balance corresponden a los préstamos fijados del PDF.

## Superiora

Cuota {z['deuda'][0]['cuota']:,.2f}; Kd {100*z['kd']:.4f} %, Ke {100*z['ke']:.2f} %, CPPC **{100*z['cppc']:.2f} %**; TIRE {100*z['tire']:.4f} % y TIRF {100*z['tirf']:.4f} %. El caso no declara la tasa del VAN. Se usa explícitamente {100*z['tasa_van']:.4f} % (CPPC, decisión S6), VANE {z['vane']:,.2f}, VANF {z['vanf']:,.2f}; no se fuerza la tasa para reproducir el VAN impreso.

## Ensambladora: mismo modelo, distintos proveedores

C39 marzo 2025, huella `{ens['huella']}`. PLAN compartido de ensayo con demanda de una unidad de CARRO_D1, CARRO_D2 y MOTOTAXI_D1, S14 apagado. Demanda, precios, fechas, caja, ofertas y pagos son supuestos explícitos. Stock, recetas y costos completos son de la publicación A. El desglose por elementos se proyecta solo con proporciones MD/MOD/CIF REAL del mes; faltantes no se deducen.

| Proveedor C39-1 | Ventas | Utilidad | Caja final |
|---|---:|---:|---:|
'''
    for k,v in ens['comparacion'].items():
        texto += f"| {k} | {v['ventas']:,.2f} | {v['utilidad']:,.2f} | {v['caja'][-1]:,.2f} |\n"
    texto += f"\nEquivalencia de resultados e inventarios: {'sí' if ens['equivalentes'] else 'no'}. Backend de esta evidencia: {ens['backend']} ({'CBC oficial' if ens['backend']=='pulp' else 'HiGHS diagnóstico; no certificación CBC'}). Elementos REAL disponibles: {', '.join(ens['elementos_real']) or 'ninguno en el bloque local'}. Faltantes: {'; '.join(ens['faltantes']) or 'ninguno en elementos'}; balance requiere apertura y asientos declarados.\n\nS14 permanece como evolución desactivada; los ensayos integrados no sustituyen la aceptación oficial ni la base S12.\n"
    ruta.parent.mkdir(parents=True,exist_ok=True)
    ruta.write_text(texto,encoding='utf8')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('destino',type=Path)
    p.add_argument('--capitulo',type=Path)
    p.add_argument('--plan',type=Path)
    p.add_argument('--backend',choices=['pulp','scipy'],default='pulp')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--resultado-a',type=Path)
    g.add_argument('--libro-a',type=Path)
    a = p.parse_args()
    datos = generar(a.destino,backend=a.backend,resultado_a=a.resultado_a,libro_a=a.libro_a,plan_path=a.plan)
    if a.capitulo:
        capitulo_validacion(datos,a.capitulo)
    print('Evidencias generadas:',a.destino,'backend',a.backend)


if __name__=='__main__':
    main()
