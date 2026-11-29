"""Guía de aceptación: extrae las cifras de las evidencias; no recalcula el motor."""
from pathlib import Path
import json, re
ROOT=Path(__file__).resolve().parents[2]; D=ROOT/'docs/entrega'; E=D/'evidencias'
def txt(n): return (E/n).read_text(encoding='utf8')
def row(n,prefix): return next(l for l in txt(n).splitlines() if l.startswith(prefix))
def fmt(x): return f'{x:,.2f}'
def section(title,abrir,teclear,cifra,fuente,nota=''):
    return f'\n<!-- pagebreak -->\n\n## {title}\n\n**Abrir:** {abrir}\n\n**Teclear / ejecutar:** {teclear}\n\n**Debe salir / dónde mirar:** {cifra}\n\n**Evidencia:** {fuente}. {nota}\n\nResultado: ☐ OK · ☐ FALLA · ☐ No aplicable. Anotar captura, hora, empresa, período y resultado observado.\n'
def main():
    s='# Guía de prueba del dueño — MN 01\n\nBase 610db1b + K6. Abrir el EXE cuando Codex lo entregue; para prueba local usar el servidor único. Trabajar con copias, nunca editar el libro original. En la barra elegir empresa, período y síntesis REAL; en Costos → Inicio pulsar Calcular salvo indicación distinta. Las cifras de casos sintéticos son SUPUESTO; no representan costos de una empresa real. Los bloques separados por `<!-- pagebreak -->` son páginas lógicas para el exportador.\n'
    steps={
    '01':('Configuración → Cargar empresa','Elegir 00_control_sin_defecto.xlsx y crear espacio; no reemplazar original'),
    '02':('Operación → Registrar movimiento','En la fixture de Ola 1 registrar las dos compras y el consumo de su caso T14/T15; consultar Existencia'),
    '03':('Configuración → Espacios de trabajo','Cerrar y volver a abrir el EXE; elegir el mismo espacio; consultar saldo y movimientos'),
    '04':('Operación → Registrar movimiento','Reintentar la misma captura sin cambiar identidad; no crear un nuevo evento para la prueba'),
    '05':('Operación → Registrar movimiento','Elegir T15 y completar los campos del formulario guiado de la fixture'),
    '06':('Operación → Cierre y aprobación','Elegir período de la fixture 2026-04; verificar cadena de cierre antes de confirmar'),
    '07':('Configuración → Cargar empresa','Intentar libro de la fixture con dos empresas activas; no forzar importación'),
    '08':('Costos → Calidad y cuadre','Consultar controles; contrastar cuentas contra fuente MCD/DBD; no firmar conciliación D9 integral'),
    '09':('Operación → Cierre y aprobación','Consultar huella y versión publicada; no confundir recibo y publicación'),
    '10':('Aprendizaje → Lo que aprendió','Revisar propuestas; comprobar que no se aplican sin autorización'),
    '11':('Operación → Registrar movimiento','Usar los casos T17/T19/T20 del registro de evidencia D9; consultar saldo por cada evento'),
    '12':('Operación → Registrar movimiento','Usar fixture OS-01 y su cierre T23.3/T23.5; comprobar saldo y no repetir la producción'),
    '13':('Configuración → Espacios de trabajo','Consultar auditoría de recibos y huella de la versión después de la captura'),
    '14':('Configuración → Consultar tablas','Abrir LOG_TRX y BITACORA de la copia tras reiniciar; cotejar recibo y rechazo'),
    '15':('Operación → Cierre y aprobación','Usar caso sintético T25.4/T23.5 según D9_PUERTO_VNR.md; no sustituir proveedor externo'),
    '16':('Costos → Reportes','Frenosa julio 2010, calcular REAL y CONTABLE y descargar Excel de resultados'),
    '17':('Futuro → Decidir','Caso A/B de C32-3; exportar Solver y verificar restricciones antes de resolver'),
    '18':('Futuro → Decidir','Caso de recurso escaso C32-4; elegir capacidad e ingresar demanda del caso'),
    '19':('Futuro → Decidir','Procesar más o vender: ingresar precio actual, precio final y costo incremental del caso C32-5'),
    '20':('Operación → Registrar movimiento','Elegir T13 en la fixture Frenosa y crear las órdenes consecutivas del caso C32-1b'),
    '21':('Futuro → Familias / Decidir','Leer avisos de extrapolación y de restricción única sin confirmar un pedido'),
    '22':('Pedido → Cotizar pedido','Caso Tolva C34-1, introducir peso del ejemplo'),
    '23':('Pedido → Cotizar pedido','Caso de cajas C34-2; comparar los tamaños de lote de evidencia'),
    '24':('Pedido → Cotizar pedido','Caso de soldadura C34-3; solo prueba focal si la tarifa por tramos no está configurada'),
    '25':('Pedido → Cotizar pedido','Caso C34-4 de capacidad y curva S; verificar días y aviso; cálculo aislado'),
    '26':('Pedido → Cotizar pedido','Caso Frenosa modificado C34-5; completar los pasos y aceptar solo en copia'),
    '27':('Pedido → Cotizar pedido','Usar las cuatro fixtures C34-6 de la evidencia, no un pedido comercial'),
    '28':('Pedido → Cotizar pedido / Ruta de la orden','Usar SERVITEC para revisar los pasos y abrir Ver matrices en una orden'),
    '29':('Futuro → Decidir','SERVITEC abril 2025; elegir recurso, comprobar demanda y asignar capacidad; repetir con fixture sin CAP'),
    'K1':('Pedido → Órdenes / Ruta de la orden','ensambladora, marzo 2025; abrir CARRO_D1 y árbol de componentes, seleccionar el motor')}
    seen={}
    for l in (D/'REGISTRO_CAPACIDADES.md').read_text().splitlines():
        if not l.startswith('| CAP-'): continue
        _,cap,name,state,evidence,_=l.split('|',5); cap=cap.strip(); k=cap[4:]; seen[cap]=seen.get(cap,0)+1
        a,t=steps.get(k,('Consultar la evidencia','Reproducir el caso documentado en una copia'))
        if cap=='CAP-K1': evidence=row('K_INTEGRACION.md','| CMP_MOTOR_D1 |')+'; '+next(x for x in txt('K_INTEGRACION.md').splitlines() if 'consumo publicado CMP_MOTOR_D1' in x)+'; traza por elemento conciliada según K2.'
        s+=section(cap+(' (matrices)' if seen[cap]>1 else '')+' · '+name.strip(),a,t,evidence.strip(),'REGISTRO_CAPACIDADES.md y su enlace original',state.strip()+'. Si solo se probó por código, no declarar prueba de pantalla.')
    k4=json.loads(txt('K4_VALIDACION.json')); k5=json.loads(txt('K5_VALIDACION.json')); w=k4['wip'][0]; mix=k4['k5']['resultado']
    extra=[
    ('K1/K2 · Niveles y traza','Pedido → Órdenes / Ruta de la orden','ensambladora, marzo 2025; abrir CARRO_D1 y MOTOR_D1',row('K_INTEGRACION.md','| CMP_MOTOR_D1 |')+'; '+next(x for x in txt('K_INTEGRACION.md').splitlines() if 'consumo publicado CMP_MOTOR_D1' in x),'K_INTEGRACION.md / K2_INTEGRACION.md'),
    ('Procesos y WIP','Costos → Inventarios y pérdidas','ensambladora_wip, marzo 2025, elegir FUNDICION y consultar proceso',f"Terminadas S/ {fmt(w['costo_terminadas'])}; WIP S/ {fmt(w['costo_final'])}; pérdida S/ {fmt(w['perdida_anormal'])}; total S/ {fmt(w['costo_a_distribuir'])}. Ajuste de presentación según K5.",'K4_VALIDACION.json / K5_VALIDACION.json'),
    ('K3/K9 · Variantes e inductores','Pedido → Órdenes; árbol, variantes y propuestas de inductores','ensambladora, marzo 2025; contrastar D2/E1 con D1',row('K_INTEGRACION.md','| ARMAR_MOT_H | MOTOR_D2')+' (historia del ensayo original; el corte por período puede reducir respaldo, consultar K3).','K_INTEGRACION.md / K3_ROBUSTEZ.md'),
    ('K5 · Fabricar o comprar','Futuro → Decidir → Fabricar y comprar un componente','ensambladora marzo 2025; CMP_MOTOR_D1; '+k4['k5']['supuesto']+'; horas '+json.dumps(k4['k5']['horas_disponibles']),f"Fabricar {mix['fabricar']}, comprar {mix['comprar']}, costo relevante S/ {fmt(mix['costo_relevante'])}.",'K4_VALIDACION.json'),
    ('C44 · Capacidad','Pedido → Cotizar pedido','Seleccionar escenario; para ensayo multi-restricción reproducir caso manual K3 (no hay formulario de carga A/B de la fixture)',row('K3_ROBUSTEZ.md','| 10 | 10 |'),'K3_ROBUSTEZ.md'),
    ('K4 · Cotizar componentes','Pedido → Cotizar pedido','ensambladora marzo 2025, pedir MOTOTAXI_D1 de la evidencia K3',next(x for x in txt('K3_ROBUSTEZ.md').splitlines() if 'mototaxis: cotización' in x),'K3_ROBUSTEZ.md'),
    ('R1 · Fundamento','Pedido → Ruta de la orden','segundo, agosto 2025; ver fundamento de tasas',next(x for x in txt('R1_FUNDAMENTO.md').splitlines() if x.startswith('**SERVITEC')),'R1_FUNDAMENTO.md'),
    ('R4 · ABC vs tradicional','Futuro → Comparar síntesis; revisar comparación ABC/tradicional','segundo, agosto 2025; elegir unidades como base tradicional',row('R4_ABC_VS_TRADICIONAL.md','| Unidades | REB')+'; '+row('R4_ABC_VS_TRADICIONAL.md','| Unidades | MPR'),'R4_ABC_VS_TRADICIONAL.md'),
    ('ATR · Atributos','Pedido → Cotizar pedido','segundo, agosto 2025, REB; introducir atributos según ejemplo ATR_ATRIBUTOS.md',row('ATR_ATRIBUTOS.md','| **Total** |'),'ATR_ATRIBUTOS.md'),
    ('Cotizador sin familias','Pedido → Cotizar pedido','segundo, agosto 2025; añadir actividades/materiales y cantidades del caso 1',next(x for x in (D/'GUIA_PRUEBA_COTIZADOR.md').read_text().splitlines() if x.startswith('| 1 |')),'GUIA_PRUEBA_COTIZADOR.md'),
    ('K5 · Carga segura','Configuración → Cargar empresa','Probar archivos defectuosos de tests/datos/libros_hostiles; consultar mensaje','Rechazar duplicados, archivos corruptos y macros sin reemplazar la versión vigente.','tests/test_k5_resistencia.py'),
    ('C39 · Publicación','Costos → Inicio; resultado REAL de ensambladora marzo 2025','Calcular y consultar diagnóstico de Planeamiento una vez integrada K6B',next(x for x in txt('K3_ROBUSTEZ.md').splitlines() if x.startswith('C39-1 idéntico')),'K3_ROBUSTEZ.md')]
    for x in extra:s+=section(*x,nota='SUPUESTO salvo el rechazo técnico; fuente histórica, confirmar en la versión integrada.')
    r=json.loads((ROOT/'docs/planeamiento/evidencias/sesion8/ENSAMBLADORA_RESULTADO.json').read_text());
    s+=section('Planeamiento · C45-2','Barra global: ensambladora, REAL, marzo 2025. Costos → Inicio → Calcular; luego pestaña Planeamiento, rol Gerente.',
        '1. Pulsar Diagnóstico C39 / recursos. No adjuntar un C39 externo: A publica el REAL y el servidor lo lee. 2. Adjuntar `docs/entrega/evidencias/PLAN_ENSAMBLADORA_C39_ENSAYO.xlsx` y marcar Solo ensayo (SUPUESTO); pulsar Cargar C39 y PLAN. 3. Cambiar a Operario, consultar el primer recurso, turno 1: no hay instrucción aprobada. 4. Volver a Gerente, Resolver inicial, consultar propuesta, verificar id/revisión e indicadores y pulsar Aprobar. 5. Cambiar a Operario, Diagnóstico C39 / recursos, primer recurso, turno 1, Consultar instrucción. 6. Volver a Gerente y pulsar Exportar Excel aprobado; abrir el XLSX descargado.',
        f"Diagnóstico sin error; C39 publicado con 11 filas de capacidad y dos faltantes declarados (receta independiente de coproductos y fecha de compromiso). Antes de resolver: propuesta vacía. Antes de aprobar: «Sin instrucción aprobada». Estado de referencia S8: {r['estado']}; utilidad S/ {fmt(r['utilidad'])}, caja final S/ {fmt(r['caja'][-1])} (evidencia histórica scipy, no prueba CBC del anfitrión). La certifica Claude con CBC: estado Optimal, utilidad/caja, propuesta id y revisión, aprobación y versión vigente. Después de aprobar, la prueba debe mostrar «Datos de prueba: no ejecutar instrucciones», cero instrucciones ejecutables; la certifica Claude con CBC. Exportación: Excel válido del plan aprobado (no borrador); la certifica Claude con CBC.",
        'docs/planeamiento/evidencias/sesion8/ENSAMBLADORA_RESULTADO.json; tests/test_c45_plan_api.py; tools/entrega/probar_c45_plan_http.py',
        'No ejecutar como instrucción productiva. Con CBC: correr el script HTTP y guardar su acta; la prueba Chromium HTTP corresponde a integración.')
    (D/'GUIA_PRUEBA_DUENO_MN01.md').write_text(s,encoding='utf8')
if __name__=='__main__': main()
