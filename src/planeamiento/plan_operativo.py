"""N2/N10: intercambio genérico de modelo MILP por XLSX y salida certificada.
Formato técnico provisional, no contrato C39 ni DBD persistente. El archivo exige
versión A y procedencia por registro; el modo de ejecución sigue siendo DEMO.
"""
import json
from pathlib import Path
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from .validacion_datos import validar_datos
from .optimizador import optimizar
TABLAS = {'ORDENES': ('ordenes', 'lista'), 'RECURSOS': ('capacidad', 'mapa'),
    'MATERIALES': ('materiales', 'mapa'), 'FINANCIAMIENTO': ('perfiles', 'lista'),
    'INVERSIONES': ('inversiones', 'lista'), 'DESFASES': ('desfases', 'lista_sin_id')}
CAB = ('ID', 'Datos JSON', 'Fuente / condición')

def _json(x):
    """Serializa datos para su intercambio en Excel."""
    return json.dumps(x, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':'))

def _load(s):

    """Lee un valor JSON del libro de intercambio."""
    def pares(ps):
        """Convierte filas en pares de clave y valor."""
        d = {}
        for k, v in ps:
            if k in d:
                raise ValueError('clave duplicada: ' + k)
            d[k] = v
        return d
    return json.loads(s, object_pairs_hook=pares,
        parse_constant=lambda v: (_ for _ in ()).throw(ValueError('número no finito')))

def _tabla(w, n, cab, filas):
    """Escribe una tabla en una hoja."""
    s = w.create_sheet(n)
    s.append(cab)
    for fila in filas:
        s.append(fila)
    s.freeze_panes = 'B2'
    s.auto_filter.ref = s.dimensions
    for c in s[1]:
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor='17365D')
    for col in s.columns:
        s.column_dimensions[col[0].column_letter].width = min(75,
            max(18, len(str(col[0].value)) + 5,
            max((len(str(c.value)) for c in col if c.value is not None), default=0)))
        for c in col[1:]:
            if isinstance(c.value, float):
                c.number_format = '#,##0.00;[Red](#,##0.00);–'
            if c.data_type == 'f':
                c.data_type = 's'
    return s

def escribir(ruta, d, *, version_a, fuente):
    """Exporta los datos del modelo y su procedencia."""
    validar_datos(d)
    if not version_a or not fuente:
        raise ValueError('versión y fuente obligatorias')
    w = Workbook()
    w.remove(w.active)
    _tabla(w, 'CONTROL', ('Campo', 'Valor'),
        [('Esquema', 'B_MILP_DEMO_V1'), ('Version A', version_a), ('Condicion', 'DEMO; no habilita C39')])
    especiales = {v[0] for v in TABLAS.values()}
    _tabla(w, 'CONFIG', CAB, [(k, _json(v), fuente) for k, v in d.items() if k not in especiales])
    for n, (k, t) in TABLAS.items():
        val = d.get(k, {} if t == 'mapa' else [])
        filas = [(i, _json(v), fuente) for i,
            v in val.items()] if t == 'mapa' else [(v['id'] if t == 'lista' else str(j), _json(v),
            fuente) for j, v in enumerate(val)]
        _tabla(w, n, CAB, filas)
    w.save(ruta)

def leer(ruta):
    """Importa y valida el libro de planeamiento."""
    w = load_workbook(ruta, read_only=True, data_only=False)
    try:
        if set(w.sheetnames) != {'CONTROL', 'CONFIG', *TABLAS}:
            raise ValueError('hojas inesperadas/faltantes')

        def filas(nombre, cab):
            """Escribe las filas de una sección."""
            it = iter(w[nombre].iter_rows(values_only=True))
            h = next(it, None)
            if tuple(h or ()) != cab:
                raise ValueError('encabezado inválido: ' + nombre)
            for f in it:
                if all((v is None for v in f)):
                    continue
                if len(f) != len(cab) or any((not isinstance(v,
                    str) or not v.strip() or v.startswith('=') for v in f)):
                    raise ValueError('registro incompleto o fórmula: ' + nombre)
                yield f
        meta = {}
        for k, v in filas('CONTROL', ('Campo', 'Valor')):
            if k in meta:
                raise ValueError('CONTROL duplicado')
            meta[k] = v
        if meta.get('Esquema') != 'B_MILP_DEMO_V1' or not meta.get('Version A') or meta.get('Condicion') != 'DEMO; no habilita C39':
            raise ValueError('metadatos de entrada inválidos')
        d = {}
        proveniencia = {}
        especiales = {v[0] for v in TABLAS.values()}
        for k, v, f in filas('CONFIG', CAB):
            if k in d or k in especiales:
                raise ValueError('CONFIG duplicado o reservado')
            d[k] = _load(v)
            proveniencia['CONFIG:' + k] = f
        for n, (k, t) in TABLAS.items():
            d[k] = {} if t == 'mapa' else []
            vistos = set()
            for i, v, f in filas(n, CAB):
                if i in vistos:
                    raise ValueError('ID duplicado en ' + n)
                vistos.add(i)
                x = _load(v)
                proveniencia[n + ':' + i] = f
                if t == 'mapa':
                    d[k][i] = x
                else:
                    if t == 'lista' and (not isinstance(x, dict) or x.get('id') != i):
                        raise ValueError('ID no coincide: ' + n)
                    d[k].append(x)
        validar_datos(d)
        return (d, meta, proveniencia)
    finally:
        w.close()

def ejecutar(entrada, salida, *, backend='pulp', tiempo=30):
    """Ejecuta el modelo importado y exporta su resultado."""
    import hashlib
    d, meta, fuentes = leer(entrada)
    r = optimizar(d, backend=backend, tiempo=tiempo)
    w = Workbook()
    w.remove(w.active)
    if r['estado'] == 'Optimal' and 'contabilidad_proyectada' in d:
        from .estado_optimo import proyectar_optimo
        r['estados_financieros'] = proyectar_optimo(r, **d['contabilidad_proyectada'])
    _tabla(w, 'CORRIDA', ('Campo', 'Valor'),
        [(k, v) for k,
        v in [('Estado', r['estado']), ('Backend', backend), ('Versión A', meta['Version A']),
        ('SHA256 entrada', hashlib.sha256(Path(entrada).read_bytes()).hexdigest()),
        ('Condición', 'DEMO; requiere K4 y C39')]])
    _tabla(w, 'FUENTES', ('Registro', 'Origen'), list(fuentes.items()))
    if r['estado'] == 'Optimal':
        _tabla(w, 'PROGRAMACION', ('OT', 'Período'), list(r['programacion'].items()))
        _tabla(w, 'ACTIVIDADES', ('OT', 'Actividad', 'Recurso', 'Período'), r['asignacion'])
        _tabla(w, 'TURNOS', ('Tarea', 'Recurso', 'Slot'),
            [(x['id'], x['recurso'], x['inicio']) for x in r['programacion_fina']])
        _tabla(w, 'CAJA', ('Período', 'Caja final'), list(enumerate(r['caja'])))
        claves = list(r['flujos'][0])
        _tabla(w, 'FLUJOS', tuple(claves), [[f[k] for k in claves] for f in r['flujos']])
        if 'fechas_periodos' in d:
            from .proyeccion import vistas
            ls = vistas(r, d['fechas_periodos'], version='CORRIDA-EXCEL', centro=d['centro_pres'],
                recurso=d['recurso_pres'])
            from .especificacion import LINEA_TICKET
            cab = tuple(LINEA_TICKET) + ('sentido',)
            _tabla(w, 'PRES', cab, [[x.get(k) for k in cab] for x in ls])
        _tabla(w, 'COMPRAS', ('Material:período', 'Cantidad'), list(r['compras'].items()))
        _tabla(w, 'INVENTARIO', ('Material:período', 'Cantidad'), list(r['inventario'].items()))
        _tabla(w, 'DEUDA', ('Período:perfil', 'Desembolso'), list(r['prestamos'].items()))
        _tabla(w, 'SALDOS', ('Concepto', 'Importe'),
            [(k, v) for k, v in r.items() if k.endswith('_terminal') or k == 'utilidad'])
        _estados_excel(w, r)
    w.save(salida)
    return r

def exportar_version(snapshot, salida, *, borrador=False):
    """Exporta resultado almacenado sin una segunda optimización. No publica un
    borrador como vigente. Admite un BytesIO para entrega HTTP local."""
    from .coordinador import _huella
    v = snapshot['borrador' if borrador else 'vigente']
    if v is None:
        raise ValueError('no existe versión solicitada')
    c = next((x for x in snapshot['corridas'] if x['id'] == v['corrida']), None)
    if not c or c['estado'] != 'Optimal' or _huella(c['resultado']) != v['huella_resultado']:
        raise ValueError('resultado de versión no certificable')
    if 'modelo_resuelto' in c and _huella(c['modelo_resuelto']) != c['huella_modelo']:
        raise ValueError('modelo de versión no certificable')
    r = c['resultado']
    w = Workbook()
    w.remove(w.active)
    _tabla(w, 'VERSION', ('Campo', 'Valor'),
        [(k, v.get(k)) for k in ('id', 'estado', 'revision', 'anterior', 'version_a', 'corrida',
        'huella_resultado', 'aprobador')] + [('Condición', '[SUPUESTO: falta C39]; no habilita operación')])
    _tabla(w, 'PROGRAMACION', ('OT', 'Período'), list(r['programacion'].items()))
    _tabla(w, 'TURNOS', ('Tarea', 'Recurso', 'Slot'),
        [(x['id'], x['recurso'], x['inicio']) for x in r['programacion_fina']])
    claves = list(r['flujos'][0])
    _tabla(w, 'FLUJOS', tuple(claves), [[f[k] for k in claves] for f in r['flujos']])
    if v.get('lineas_pres') is not None:
        from .especificacion import LINEA_TICKET
        cab = tuple(LINEA_TICKET) + ('sentido',)
        _tabla(w, 'PRES', cab, [[x.get(k) for k in cab] for x in v['lineas_pres']])
    _estados_excel(w, r)
    w.save(salida)

def _estados_excel(w, r):
    """Agrega los estados financieros certificados al libro."""
    e = r.get('estados_financieros')
    if e is None:
        _tabla(w, 'ESTADOS_CONDICION', ('Campo', 'Valor'),
            [('Estado',
            '[SUPUESTO: falta C39] sin partidas contables de detalle; no se certifica balance genérico')])
        return
    claves = ('periodo', 'ingresos', 'gastos', 'neto', 'caja', 'activo', 'pasivo', 'patrimonio', 'diferencia')
    _tabla(w, 'ESTADOS', claves, [[f[k] for k in claves] for f in e])
    _tabla(w, 'RUBROS', ('Período', 'Cuenta', 'Saldo débito-crédito'),
        [(f['periodo'], k, v) for f in e for k, v in f['saldos'].items()])
