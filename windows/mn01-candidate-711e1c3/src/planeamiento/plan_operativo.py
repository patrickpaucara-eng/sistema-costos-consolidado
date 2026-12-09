"""N2/N10: intercambio genérico de modelo MILP por XLSX y salida certificada.
Formato técnico provisional, no contrato C39 ni DBD persistente. El archivo exige
versión A y procedencia por registro; el modo de ejecución sigue siendo DEMO.
"""
import base64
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
_PREFIJO_FRAGMENTO_JSON = '__REYNA_JSON_FRAGMENTO__:'
_MAX_CARACTERES_FRAGMENTO = 12000  # deja margen para el límite de 32.767 unidades de Excel

def _json(x):
    """Serializa datos para su intercambio en Excel."""
    return json.dumps(x, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':'))

def _filas_config(d, fuente, especiales):
    """Serializa CONFIG sin confiar en que Excel conserve una celda JSON larga."""
    filas = []
    for clave, valor in d.items():
        if clave in especiales:
            continue
        if not isinstance(clave, str) or clave.startswith(_PREFIJO_FRAGMENTO_JSON):
            raise ValueError('clave CONFIG inválida o reservada')
        contenido = _json(valor)
        if len(contenido) <= _MAX_CARACTERES_FRAGMENTO:
            filas.append((clave, contenido, fuente))
            continue
        partes = [contenido[i:i + _MAX_CARACTERES_FRAGMENTO]
                  for i in range(0, len(contenido), _MAX_CARACTERES_FRAGMENTO)]
        clave_codificada = base64.urlsafe_b64encode(clave.encode('utf-8')).decode('ascii').rstrip('=')
        total = len(partes)
        for numero, parte in enumerate(partes, 1):
            registro = f'{_PREFIJO_FRAGMENTO_JSON}{clave_codificada}:{numero}:{total}'
            filas.append((registro, parte, fuente))
    return filas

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
    from .politicas_vigencia import preparar_modelo
    validar_datos(preparar_modelo(d))
    if not version_a or not fuente:
        raise ValueError('versión y fuente obligatorias')
    w = Workbook()
    w.remove(w.active)
    _tabla(w, 'CONTROL', ('Campo', 'Valor'),
        [('Esquema', 'B_MILP_DEMO_V1'), ('Version A', version_a), ('Condicion', 'DEMO; no habilita C39')])
    especiales = {v[0] for v in TABLAS.values()}
    if 'parametros_vigencia' in d:
        especiales.add('parametros_vigencia')
        _tabla(w, 'PARAMETROS_VIGENCIA', ('Parámetro', 'Desde', 'Hasta', 'Valor JSON', 'Evidencia JSON'),
               [(k, h['desde'], h['hasta'], _json(h['valor']), _json({x: v for x, v in h.items() if x not in ('desde', 'hasta', 'valor')}))
                for k, hs in d['parametros_vigencia'].items() for h in hs])
    _tabla(w, 'CONFIG', CAB, _filas_config(d, fuente, especiales))
    for n, (k, t) in TABLAS.items():
        val = d.get(k, {} if t == 'mapa' else [])
        filas = [(i, _json(v), fuente) for i,
            v in val.items()] if t == 'mapa' else [(v['id'] if t == 'lista' else str(j), _json(v),
            fuente) for j, v in enumerate(val)]
        _tabla(w, n, CAB, filas)
    w.save(ruta)

def _filas(w, nombre, cab):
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


def _leer_datos(w):
    """Lee tablas CONFIG y registros identificados sin omitir procedencia."""
    d = {}
    proveniencia = {}
    especiales = {v[0] for v in TABLAS.values()}
    fragmentos = {}
    for k, v, f in _filas(w, 'CONFIG', CAB):
        if k.startswith(_PREFIJO_FRAGMENTO_JSON):
            partes = k[len(_PREFIJO_FRAGMENTO_JSON):].split(':')
            if len(partes) != 3:
                raise ValueError('identificador de fragmento CONFIG inválido')
            codificada, numero, total = partes
            try:
                clave_bytes = base64.b64decode(codificada + '=' * (-len(codificada) % 4),
                                               altchars=b'-_', validate=True)
                original = clave_bytes.decode('utf-8')
                n, t = int(numero), int(total)
            except (ValueError, UnicodeDecodeError):
                raise ValueError('identificador de fragmento CONFIG inválido') from None
            canonica = base64.urlsafe_b64encode(original.encode('utf-8')).decode('ascii').rstrip('=')
            if (not original or original in especiales or canonica != codificada
                    or not 1 <= n <= t <= 10000):
                raise ValueError('identificador de fragmento CONFIG fuera de dominio')
            entrada = fragmentos.setdefault(original, {'total': t, 'fuente': f, 'partes': {}})
            if entrada['total'] != t or entrada['fuente'] != f or n in entrada['partes']:
                raise ValueError('fragmentos CONFIG inconsistentes o duplicados')
            entrada['partes'][n] = v
            continue
        if k in d or k in especiales:
            raise ValueError('CONFIG duplicado o reservado')
        d[k] = _load(v)
        proveniencia['CONFIG:' + k] = f
    for original, entrada in fragmentos.items():
        if original in d:
            raise ValueError('CONFIG combina JSON completo y fragmentado')
        if set(entrada['partes']) != set(range(1, entrada['total'] + 1)):
            raise ValueError('fragmentos CONFIG incompletos')
        d[original] = _load(''.join(entrada['partes'][i] for i in range(1, entrada['total'] + 1)))
        proveniencia['CONFIG:' + original] = entrada['fuente']
    for n, (k, t) in TABLAS.items():
        d[k] = {} if t == 'mapa' else []
        vistos = set()
        for i, v, f in _filas(w, n, CAB):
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
    return d, proveniencia


def _fecha_excel(v, *, opcional=False):
    """Acepta fecha ISO o celda fecha de Excel, sin convertir horas a vigencias."""
    from datetime import date, datetime, time
    if v is None and opcional:
        return None
    if isinstance(v, datetime):
        if v.time() != time():
            raise ValueError('vigencia no admite hora')
        v = v.date()
    if isinstance(v, date):
        return v.isoformat()
    if not isinstance(v, str) or date.fromisoformat(v).isoformat() != v:
        raise ValueError('vigencia requiere fecha ISO')
    return v


def _leer_vigencias(w, d):
    """Añade los historiales con sus evidencias, sin sustituir CONFIG existente."""
    if 'PARAMETROS_VIGENCIA' not in w.sheetnames:
        return
    if 'parametros_vigencia' in d:
        raise ValueError('historiales duplicados en CONFIG')
    it = iter(w['PARAMETROS_VIGENCIA'].iter_rows(values_only=True))
    cab = tuple(next(it, ()))
    basica = ('Parámetro', 'Desde', 'Hasta', 'Valor JSON')
    if cab not in (basica, (*basica, 'Evidencia JSON')):
        raise ValueError('cabecera de vigencias inválida')
    hs = {}
    for fila in it:
        if all(x is None for x in fila):
            continue
        k, desde, hasta, valor, *evidencia = fila
        if not all(isinstance(x, str) and x for x in (k, valor)):
            raise ValueError('fila de vigencia incompleta')
        extra = _load(evidencia[0]) if evidencia and evidencia[0] else {}
        if not isinstance(extra, dict) or set(extra) & {'desde', 'hasta', 'valor'}:
            raise ValueError('evidencia de vigencia inválida')
        hs.setdefault(k, []).append(dict(desde=_fecha_excel(desde),
                                        hasta=_fecha_excel(hasta, opcional=True), valor=_load(valor), **extra))
    d['parametros_vigencia'] = hs


def leer(ruta):
    """Importa y valida el libro de planeamiento."""
    w = load_workbook(ruta, read_only=True, data_only=False)
    try:
        if set(w.sheetnames) - {'PARAMETROS_VIGENCIA'} != {'CONTROL', 'CONFIG', *TABLAS}:
            raise ValueError('hojas inesperadas/faltantes')

        meta = {}
        for k, v in _filas(w, 'CONTROL', ('Campo', 'Valor')):
            if k in meta:
                raise ValueError('CONTROL duplicado')
            meta[k] = v
        if meta.get('Esquema') != 'B_MILP_DEMO_V1' or not meta.get('Version A') or meta.get('Condicion') != 'DEMO; no habilita C39':
            raise ValueError('metadatos de entrada inválidos')
        d, proveniencia = _leer_datos(w)
        _leer_vigencias(w, d)
        from .politicas_vigencia import preparar_modelo
        validar_datos(preparar_modelo(d))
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
    if 'evaluacion_proyecto' in d:
        from .finanzas import evaluar_van_plan
        r['evaluacion_proyecto'] = evaluar_van_plan(d)
        _tabla(w, 'VAN', ('Indicador', 'Valor'), list(r['evaluacion_proyecto'].items()))
    if r['estado'] == 'Optimal':
        _exportar_optimo(w, d, r)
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
        'huella_resultado', 'aprobador')] + [('Condición', _condicion_exportacion(snapshot, v, c))])
    _cedulas_excel(w, c.get('modelo_resuelto'), r)
    _tabla(w, 'PROGRAMACION', ('OT', 'Período'), list(r['programacion'].items()))
    _tabla(w, 'ACTIVIDADES', ('OT', 'Actividad', 'Recurso', 'Período'), r['asignacion'])
    _tabla(w, 'TURNOS', ('Tarea', 'Recurso', 'Slot'),
        [(x['id'], x['recurso'], x['inicio']) for x in r['programacion_fina']])
    claves = list(r['flujos'][0])
    _tabla(w, 'FLUJOS', tuple(claves), [[f[k] for k in claves] for f in r['flujos']])
    if v.get('lineas_pres') is not None:
        from .especificacion import LINEA_TICKET
        cab = tuple(LINEA_TICKET) + ('sentido',)
        _tabla(w, 'PRES', cab, [[x.get(k) for k in cab] for x in v['lineas_pres']])
    _exportar_saldos(w, r)
    _estados_excel(w, r)
    w.save(salida)


def _condicion_exportacion(snapshot, version, corrida):
    """Describe procedencia y vigencia sin convertir la proyección en orden."""
    modelo = corrida.get('modelo_resuelto', {})
    condicion = '[SUPUESTO: falta C39]'
    if modelo.get('fixture_c39'):
        condicion = '[SUPUESTO: fixture B]'
    elif modelo.get('c39_huella'):
        condicion = 'C39 validado localmente'
    if version['revision'] != snapshot.get('revision'):
        condicion += '; versión anterior al último hecho/decisión'
    if snapshot.get('modelo_desactualizado') or snapshot.get('publicacion_pendiente') or snapshot.get('plan_publicacion_pendiente') or snapshot.get('hechos_fuente_pendientes') or any(
            x.get('estado', 'pendiente') == 'pendiente'
            for x in snapshot.get('hechos_pendientes', {}).values()):
        condicion += '; hechos pendientes de conciliación; proyección no actualizada'
    from .elegibilidad import motivos_snapshot
    if motivos_snapshot(snapshot):
        condicion += '; abstención económica o corrida no factible; no autoriza aprobación'
    return condicion + '; proyección; no es instrucción de ejecución'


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


def _exportar_optimo(w, d, r):
    """Emite las hojas operativas y financieras de una corrida óptima."""
    _cedulas_excel(w, d, r)
    _tabla(w, 'PROGRAMACION', ('OT', 'Período'), list(r['programacion'].items()))
    _tabla(w, 'ACTIVIDADES', ('OT', 'Actividad', 'Recurso', 'Período'), r['asignacion'])
    _tabla(w, 'TURNOS', ('Tarea', 'Recurso', 'Slot'),
        [(x['id'], x['recurso'], x['inicio']) for x in r['programacion_fina']])
    _tabla(w, 'CAJA', ('Período', 'Caja final'), list(enumerate(r['caja'])))
    claves = list(r['flujos'][0])
    _tabla(w, 'FLUJOS', tuple(claves), [[f[k] for k in claves] for f in r['flujos']])
    from .proyeccion import vistas_modelo
    ls = vistas_modelo(r, d, version='CORRIDA-EXCEL')
    if ls is not None:
        from .especificacion import LINEA_TICKET
        cab = tuple(LINEA_TICKET) + ('sentido',)
        _tabla(w, 'PRES', cab, [[x.get(k) for k in cab] for x in ls])
    _exportar_saldos(w, r)
    _estados_excel(w, r)


def _exportar_saldos(w, r):
    """Misma síntesis de saldos para una corrida o una versión persistida."""
    _tabla(w, 'COMPRAS', ('Material:período', 'Cantidad'), list(r['compras'].items()))
    _tabla(w, 'INVENTARIO', ('Material:período', 'Cantidad'), list(r['inventario'].items()))
    _tabla(w, 'DEUDA', ('Período:perfil', 'Desembolso'), list(r['prestamos'].items()))
    _tabla(w, 'SALDOS', ('Concepto', 'Importe'),
        [(k, v) for k, v in r.items() if k.endswith('_terminal') or k == 'utilidad'])



def _cedulas_excel(w,d,r):
    """Primera salida de B; el detalle inexistente queda explícito."""
    if not d or not {'T','caja_inicial'} <= d.keys():
        _tabla(w, 'CED_CONDICION', ('Estado',), [('Versión histórica sin modelo completo; no se reconstruyen cédulas',)])
        return
    from .cedulas import agregar_cedulas, cedulas_optimo
    periodos = d.get('periodos_c39', d.get('fechas_periodos', list(range(d['T']))))
    agregar_cedulas(w, cedulas_optimo(d,r), [f'{t+1}: {p}' for t,p in enumerate(periodos)])
