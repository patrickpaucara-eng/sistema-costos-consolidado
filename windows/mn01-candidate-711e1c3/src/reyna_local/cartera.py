"""Adaptador local de carteras de proyectos con flujos declarados.

No convierte oportunidades ABC en caja. Solo evalúa proyectos cuando el dueño
aporta flujos incrementales después de impuestos, fuente, horizonte y recursos.
"""

import csv
import io
import re
from math import isfinite


CABECERA = (
    'id', 'inversion', 'flujos_despues_impuestos', 'horas_recurso_critico',
    'independientes', 'excluye', 'fuente',
)
CABECERA_CON_ABC = CABECERA + ('referencias_abc',)


def _numero(texto, nombre, minimo=None):
    if isinstance(texto, bool) or texto is None:
        raise ValueError(f'{nombre}: falta un número')
    valor = str(texto).strip().replace('\u00a0', '').replace(' ', '')
    if not valor:
        raise ValueError(f'{nombre}: falta un número')
    # El CSV de Excel en español suele usar coma decimal y punto de millares;
    # también se acepta la convención anglosajona si ambos separadores aparecen.
    if ',' in valor and '.' in valor:
        if valor.rfind(',') > valor.rfind('.'):
            valor = valor.replace('.', '').replace(',', '.')
        else:
            valor = valor.replace(',', '')
    elif ',' in valor:
        valor = valor.replace(',', '.')
    try:
        salida = float(valor)
    except ValueError:
        raise ValueError(f'{nombre}: número inválido') from None
    if not isfinite(salida) or (minimo is not None and salida < minimo):
        raise ValueError(f'{nombre}: número fuera de dominio')
    return salida


def _leer_proyectos(contenido):
    if not isinstance(contenido, str) or not contenido.strip() or len(contenido.encode('utf-8')) > 500_000:
        raise ValueError('Adjunta un CSV UTF-8 de hasta 500 kB')
    lector = csv.DictReader(io.StringIO(contenido.lstrip('\ufeff')), delimiter=';')
    cabecera = tuple(lector.fieldnames or ())
    if cabecera not in (CABECERA, CABECERA_CON_ABC):
        raise ValueError('Usa la plantilla: id;inversion;flujos_despues_impuestos;horas_recurso_critico;independientes;excluye;fuente[;referencias_abc]')
    proyectos = []
    for fila in lector:
        if fila is None or all(not (v or '').strip() for v in fila.values() if isinstance(v, str)):
            continue
        if None in fila or any(fila.get(k) is None for k in cabecera):
            raise ValueError(f'Fila {lector.line_num}: columnas incompletas o adicionales')
        ident = fila['id'].strip()
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', ident):
            raise ValueError(f'Fila {lector.line_num}: identificador de proyecto inválido')
        flujos_txt = fila['flujos_despues_impuestos'].strip()
        if not flujos_txt:
            raise ValueError(f'Fila {lector.line_num}: faltan flujos después de impuestos')
        flujos = [_numero(x, f'Fila {lector.line_num}, flujo {i}', None)
                  for i, x in enumerate(flujos_txt.split('|'), 1)]
        independientes = fila['independientes'].strip().upper()
        if independientes not in ('SI', 'NO'):
            raise ValueError(f'Fila {lector.line_num}: independientes debe ser SI o NO')
        excluye = [x.strip() for x in fila['excluye'].split('|') if x.strip()]
        fuente = fila['fuente'].strip()
        if not fuente or len(fuente) > 200:
            raise ValueError(f'Fila {lector.line_num}: indica una fuente de hasta 200 caracteres')
        referencias = []
        if 'referencias_abc' in cabecera:
            referencias = [x.strip() for x in (fila.get('referencias_abc') or '').split('|') if x.strip()]
            if len(set(referencias)) != len(referencias) or any(
                    not re.fullmatch(r'P-[A-Z0-9]+-[A-Z0-9._-]+', x) for x in referencias):
                raise ValueError(f'Fila {lector.line_num}: referencias ABC inválidas')
        proyectos.append({
            'id': ident,
            'inversion': _numero(fila['inversion'], f'Fila {lector.line_num}, inversión', 0),
            'flujos_incrementales': flujos,
            'horas': _numero(fila['horas_recurso_critico'], f'Fila {lector.line_num}, horas', 0),
            'flujos_independientes': independientes == 'SI',
            'excluye': excluye,
            'fuente': fuente,
            'referencias_abc': referencias,
        })
    if not 1 <= len(proyectos) <= 16:
        raise ValueError('El CSV debe incluir entre 1 y 16 proyectos')
    return proyectos


def evaluar(datos, codigos_abc=None):
    """Valida el escenario y llama al módulo VAN/cartera ya existente."""
    esperadas = {'presupuesto', 'horas_disponibles', 'tasa_por_periodo_pct',
                 'periodicidad', 'moneda', 'proyectos_csv'}
    if not isinstance(datos, dict) or set(datos) != esperadas:
        raise ValueError('La cartera requiere presupuesto, horas, tasa, periodicidad, moneda y CSV')
    presupuesto = _numero(datos['presupuesto'], 'Presupuesto', 0)
    horas_disponibles = _numero(datos['horas_disponibles'], 'Horas disponibles', 0)
    tasa_pct = _numero(datos['tasa_por_periodo_pct'], 'Tasa por período', 0)
    if tasa_pct > 1000:
        raise ValueError('Tasa por período fuera de dominio; ingrésala como porcentaje')
    periodicidad = datos['periodicidad']
    if periodicidad not in ('MES', 'ANIO'):
        raise ValueError('Periodicidad: elige MES o ANIO')
    moneda = datos['moneda']
    if not isinstance(moneda, str) or not re.fullmatch(r'[A-Z]{3}', moneda):
        raise ValueError('Indica el código de moneda de tres letras')
    proyectos = _leer_proyectos(datos['proyectos_csv'])
    referencias = {codigo for proyecto in proyectos for codigo in proyecto['referencias_abc']}
    if referencias:
        disponibles = set(codigos_abc or ())
        if not disponibles:
            raise ValueError('Para validar referencias ABC, consulta primero un resultado REAL de empresa y período.')
        desconocidas = sorted(referencias - disponibles)
        if desconocidas:
            raise ValueError('Propuesta(s) ABC no publicada(s) en el resultado REAL seleccionado: ' + ', '.join(desconocidas))
    horizonte = len(proyectos[0]['flujos_incrementales'])
    tasa = tasa_pct / 100
    for proyecto in proyectos:
        proyecto['tasa'] = tasa
        proyecto['periodicidad'] = periodicidad
        proyecto['moneda'] = moneda
        if len(proyecto['flujos_incrementales']) != horizonte:
            raise ValueError('Todos los proyectos deben compartir el mismo horizonte')
    from analitica.valor_economico import cartera, evaluar_proyecto
    from planeamiento.finanzas import van
    salida = cartera(proyectos, presupuesto, horas_disponibles)
    # Reutilizar el evaluador que ya usa cartera; no inferir flujos de ABC ni
    # cambiar la selección. TIR es una tasa por período, recuperación en períodos.
    indicadores = {}
    for proyecto in proyectos:
        ev = evaluar_proyecto(proyecto)
        tir = ev['tir']
        estado_tir = 'NO_ESTIMABLE_METODO_NATIVO' if tir is None else 'ESTIMADA'
        if tir is not None:
            # La TIR publicada debe satisfacer VAN=0. El solver nativo tiene
            # un límite inferior de búsqueda; no publicar una falsa raíz.
            try:
                residuo = van([-proyecto['inversion'], *proyecto['flujos_incrementales']], tir)
                valida = abs(residuo) <= 1e-8 * max(proyecto['inversion'], 1e-12)
            except (ValueError, OverflowError, ZeroDivisionError):
                valida = False
            if not valida:
                tir, estado_tir = None, 'NO_ESTIMABLE_RESIDUO_VAN'
        indicadores[proyecto['id']] = {
            'van': ev['van'],
            'tir_por_periodo': tir,
            'estado_tir': estado_tir,
            'recuperacion_descontada_periodos': ev['recuperacion_descontada'],
        }
    return {
        **salida,
        'indicadores_individuales': indicadores,
        'base_descuento': 'TASA_POR_PERIODO_DECLARADA_NO_CPPC_VERIFICADO',
        'nota_indicadores': ('TIR en fracción por período; recuperación descontada en períodos '
                             '(primer cruce de saldo acumulado). Null indica no disponible según '
                             'el método nativo; no equivale a cero. No sumar TIR ni recuperaciones.'),
        'estado': 'ESCENARIO_CONDICIONADO',
        'moneda': moneda,
        'periodicidad': periodicidad,
        'tasa_por_periodo': tasa,
        'horizonte_periodos': horizonte,
        'fuentes_declaradas': {p['id']: p['fuente'] for p in proyectos},
        'propuestas_abc_referenciadas': {p['id']: p['referencias_abc'] for p in proyectos if p['referencias_abc']},
        'nota': ('VAN de flujos incrementales después de impuestos declarados. '
                 'La cartera usa una tasa, moneda, periodicidad y horizonte comunes; '
                 'las exclusiones y horas representan restricciones declaradas. '
                 'Las referencias ABC solo vinculan trazabilidad: no se suman impactos anuales '
                 'ni se convierten automáticamente en flujos de caja. '
                 'No convierte ahorro ABC anualizado en caja, no certifica las fuentes '
                 'y no autoriza ejecutar proyectos.'),
    }
