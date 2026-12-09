"""Oráculo del binario existente; ensayo aislado, no inicia HTTP ni autoriza operación real."""
from io import BytesIO
from pathlib import Path
from math import isclose


def verificar_b(root, directorio):
    import pulp
    from scipy.stats import t
    from openpyxl import load_workbook
    from planeamiento.puente import PuenteB
    from planeamiento.api_servidor import atender
    if not pulp.PULP_CBC_CMD(msg=False).available():
        raise RuntimeError('CBC no disponible dentro del EXE')
    assert 2 < t.ppf(.975, 28) < 3
    directorio.mkdir(parents=True, exist_ok=True)
    p = PuenteB(directorio/'estado.json')
    fixture = root/'tests/datos/c39/fixture_B.json'
    plan = dict(periodos=['2026-03','2026-04'], M=1, caja_inicial=100, caja_min=0,
                almacenes=['ALM_ENS'], fecha_corte='2026-03-01', activar_s14=False,
                ordenes={k:dict(precio_total=100,pago_operativo=20,multa=0,cobranza=[(0,1)],
                    consumo_pendiente={'CMP_MOTOR_D1':1}) for k in ('OT-A','OT-B')})
    def call(accion, datos=None, pub=None):
        r=atender(p,accion,datos or {},actor='QA',permisos=['leer','planificar','gerencia','decidir','operar'],
                  recursos=['R1'],proveedor=lambda *_:pub)
        if r['codigo']!=200: raise RuntimeError(f'{accion}: {r}')
        return r['datos']
    if not p.ruta.exists():
        call('cargar',pub=dict(contenido=fixture.read_bytes(),plan=plan,modo_prueba=True))
        assert call('inicial')['estado']=='Optimal'
        b=p._abrir().estado()['borrador'];call('aprobar',{'id':b['id'],'revision':b['revision']})
    s=p._abrir().estado(); assert s['vigente'] and s['modelo'].get('activar_s14',False) is False
    corrida=next(c for c in s['corridas'] if c['id']==s['vigente']['corrida'])
    assert isclose(corrida['resultado']['utilidad'],140,abs_tol=1e-6)
    assert not call('operario',{'recurso':'R1','turno':0})['instrucciones']
    wb=load_workbook(BytesIO(call('excel')['contenido']),read_only=True); assert wb.sheetnames;wb.close()
    print('QA B: CBC, Student, PRES, K4, exportación y persistencia OK (fixture)',flush=True)
