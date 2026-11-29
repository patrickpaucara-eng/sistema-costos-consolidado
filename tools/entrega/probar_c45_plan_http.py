"""Ensayo HTTP de C45-2 sobre el servidor único y CBC oficial.
Desde raíz: PYTHONPATH=src python tools/entrega/probar_c45_plan_http.py
Opcional --salida ruta.xlsx para conservar Excel aprobado de ensayo.
No usa Chromium ni modifica libros/estado del dueño. Un fallo real sale distinto de cero.
"""
import argparse
import base64
from io import BytesIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from openpyxl import load_workbook
from reyna_local.__main__ import ReynaServer

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / 'docs/entrega/evidencias/PLAN_ENSAMBLADORA_C39_ENSAYO.xlsx'


def motivo_sin_cbc():
    try:
        import pulp
    except ImportError:
        return 'PuLP no instalado; resolución, aprobación y exportación omitidas (se requiere CBC oficial)'
    if not pulp.PULP_CBC_CMD().available():
        return 'PuLP instalado, CBC oficial no disponible; resolución, aprobación y exportación omitidas'
    return None


def probar(salida=None):
    with TemporaryDirectory(prefix='c45_plan_') as tmp:
        servidor = ReynaServer(Path(tmp), 0)
        hilo = Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        url = f'http://127.0.0.1:{servidor.server_port}'
        cliente = build_opener(ProxyHandler({}))  # HTTP local, sin proxy del entorno

        def post(ruta, body):
            req = Request(url + ruta, data=json.dumps(body).encode('utf-8'),
                          headers={'Content-Type': 'application/json'})
            try:
                with cliente.open(req, timeout=180) as resp:
                    return resp.read() if ruta.endswith('/excel') else json.load(resp)
            except HTTPError as exc:
                raise RuntimeError(f'{ruta}: HTTP {exc.code}: {exc.read().decode("utf-8", errors="replace")}') from exc

        def plan(accion, datos=None, rol='gerente', **extra):
            return post('/api/plan/' + accion, dict(empresa='ensambladora', periodo='2025-03',
                         rol=rol, datos=datos or {}, **extra))

        try:
            post('/api/calcular?empresa=ensambladora&periodo=2025-03&sintesis=REAL', {})
            diagnostico = plan('diagnostico')['datos']
            carga = plan('cargar', plan_xlsx=base64.b64encode(PLAN.read_bytes()).decode('ascii'), modo_prueba=True)['datos']
            assert carga['modo_prueba'] is True
            inicial = plan('gerente')
            assert inicial['datos']['propuesta'] is None
            recurso = inicial['recursos'][0]
            consulta = {'recurso': recurso, 'turno': 0}
            previo = plan('operario', consulta, rol='operario')['datos']
            assert previo['texto'] == 'Sin instrucción aprobada' and not previo['instrucciones']
            acta = dict(carga='OK', diagnostico=diagnostico, recursos=len(inicial['recursos']),
                        recurso_consultado=recurso, turno=1, operario_antes=previo['texto'])
            motivo = motivo_sin_cbc()
            if motivo:
                return dict(acta, estado='OMITIDO_SOLVER', motivo=motivo)
            corrida = plan('inicial')['datos']
            assert corrida['estado'] == 'Optimal', corrida
            gerente = plan('gerente')['datos']
            propuesta = gerente['propuesta']
            assert propuesta and gerente['solo_prueba'] is True
            # No se exige un orden particular de tareas empatadas ni se usa scipy.
            indicadores = gerente['indicadores']
            for k in ('utilidad_proyectada', 'caja_final'):
                assert math.isfinite(float(indicadores[k])), indicadores
            assert plan('operario', consulta, rol='operario')['datos']['texto'] == 'Sin instrucción aprobada'
            aprobada = plan('aprobar', {'id': propuesta['id'], 'revision': propuesta['revision']})['datos']
            vigente = plan('gerente')['datos']
            assert vigente['propuesta'] is None and vigente['version_vigente'] == aprobada['id'] == propuesta['id']
            operario = plan('operario', consulta, rol='operario')['datos']
            assert operario['version'] == aprobada['id'] and not operario['instrucciones']
            assert operario['texto'] == 'Datos de prueba: no ejecutar instrucciones'
            xlsx = plan('excel')
            w = load_workbook(BytesIO(xlsx), read_only=True, data_only=True)
            try:
                assert {'VERSION', 'PROGRAMACION', 'ACTIVIDADES', 'TURNOS', 'FLUJOS'} <= set(w.sheetnames)
                version = dict(w['VERSION'].values)
                assert version['id'] == aprobada['id'] and version['estado'] == 'vigente' and version['aprobador']
                assert 'SUPUESTO' in version['Condición'] and 'no es instrucción' in version['Condición']
                hojas = w.sheetnames
            finally:
                w.close()
            if salida is not None:
                # No sobrescribir un Excel existente, incluido el PLAN fuente.
                with Path(salida).open('xb') as f:
                    f.write(xlsx)
            return dict(acta, estado='OK', solver='PuLP/CBC', corrida=corrida, indicadores=indicadores,
                        aprobacion=aprobada, operario_despues=operario, excel_hojas=hojas,
                        excel_bytes=len(xlsx), excel_guardado=str(salida) if salida else None)
        finally:
            servidor.shutdown()
            hilo.join()
            servidor.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--salida', type=Path, help='Guardar XLSX de ensayo en una ruta nueva')
    args = parser.parse_args()
    print(json.dumps(probar(args.salida), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
