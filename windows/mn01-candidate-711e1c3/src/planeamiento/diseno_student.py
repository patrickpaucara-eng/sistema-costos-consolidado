"""Segunda enmienda M34, propuesta K7D. Diseño externo; C39-1/R-1 intacto."""
from dataclasses import dataclass
from hashlib import sha256
from json import dumps, loads
from math import isfinite
from pathlib import Path
from .riesgo_c39 import validar_riesgo

NORMAL = 'NORMAL_S20'
STUDENT = 'STUDENT_INDIVIDUAL'


def _digest(r):
    return sha256(dumps(r, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _validar_prediccion(r, pred):
    regs = {a['actividad']: a for a in r['actividades'] if a['metodo'] == 'REGRESION'}
    if not isinstance(pred, dict) or set(pred) != set(regs):
        raise ValueError('Diseño Student incompleto o actividad desconocida')
    for k, x in pred.items():
        if not isinstance(x, dict) or set(x) != {'n', 'media_x', 'sxx'}:
            raise ValueError(f'{k}: diseño Student inválido')
        if type(x['n']) is not int or x['n'] != regs[k]['n'] or x['n'] < 6:
            raise ValueError(f'{k}: n Student incompatible')
        if any(type(x[f]) not in (int, float) or not isfinite(x[f]) for f in ('media_x','sxx')) or x['sxx'] <= 0:
            raise ValueError(f'{k}: media_x/Sxx inválido')


@dataclass(frozen=True)
class DisenoStudent:
    riesgo_sha256: str
    c39_huella: str
    c39_archivo_sha256: str
    diseno_sha256: str
    periodo_precios: str
    prediccion: dict


def cargar_diseno_student(c39_path, diseno_path):
    """Vincula bytes, huella, corte y diseño. No acepta R-1 aislado en modo Student."""
    raw = Path(c39_path).read_bytes(); raw_d = Path(diseno_path).read_bytes()
    return cargar_diseno_contenido(raw, raw_d)


def cargar_diseno_contenido(raw, raw_d):
    """Mismo vínculo de K7D en memoria; el anfitrión nunca entrega rutas del cliente."""
    from .c39 import validar_bloque
    if not isinstance(raw, bytes) or not isinstance(raw_d, bytes):
        raise ValueError('C39 y diseño requieren bytes publicados')
    objeto = loads(raw)
    if isinstance(objeto, dict) and objeto.get('version') != 'C39-1':
        from .contrato_a import leer_a_contenido
        b = validar_bloque(leer_a_contenido(raw)['planeamiento'])
    else:
        b = validar_bloque(objeto)
    d = loads(raw_d)
    if not isinstance(d, dict) or 'riesgo' not in b:
        raise ValueError('Se requiere C39 con R-1 y diseño Student')
    r = validar_riesgo(b['riesgo'])
    if d.get('version') != 'PROPUESTA-STUDENT-1' or d.get('metodo') != STUDENT:
        raise ValueError('Versión o método Student inválido')
    if d.get('c39_huella') != b['huella'] or d.get('c39_archivo_sha256') != sha256(raw).hexdigest():
        raise ValueError('Diseño Student incompatible con huella/archivo C39')
    corte = r['calibracion']['hasta']
    if d.get('calibracion') != r['calibracion'] or d.get('periodo_precios') != corte or b['periodo_base'] != corte:
        raise ValueError('Calibración o fecha de precios Student incompatible')
    pred = d.get('prediccion'); _validar_prediccion(r, pred)
    return DisenoStudent(_digest(r), b['huella'], sha256(raw).hexdigest(), sha256(raw_d).hexdigest(), corte, pred)


def validar_modo(r, modo, diseno):
    """Falla cerrado; la ruta normal histórica solo se usa por elección explícita/default legado."""
    if modo == NORMAL and diseno is None:
        return
    if modo != STUDENT or not isinstance(diseno, DisenoStudent):
        raise ValueError('Modo Student requiere diseño vinculado; no se sustituye por Normal')
    if diseno.riesgo_sha256 != _digest(r) or diseno.periodo_precios != r['calibracion']['hasta']:
        raise ValueError('Diseño Student incompatible con R-1')
    _validar_prediccion(r, diseno.prediccion)


def validar_historia(r, diseno, filas):
    """Contrasta X observado, n, media y Sxx; no reestima los parámetros de A."""
    import numpy as np
    validar_modo(r, STUDENT, diseno)
    ref = {}
    desde, hasta = (r['calibracion'][k] for k in ('desde','hasta'))
    for a in r['actividades']:
        if a['metodo'] != 'REGRESION': continue
        k, ind = a['actividad'], a['inductor']; por_mes = {}
        for f in filas:
            if f['actividad'] == k and desde <= f['mes'] <= hasta:
                por_mes.setdefault(f['mes'], []).append(f[ind])
        vals = {m: (max(v) if ind == 'P' else sum(v)) for m,v in por_mes.items()}
        x = np.array(list(vals.values()), dtype=float); d = diseno.prediccion[k]
        if len(x) != d['n'] or not np.isfinite(x).all() or (x<0).any() or hasta not in vals:
            raise ValueError(f'{k}: historia de calibración incompatible')
        if not np.allclose([x.mean(), ((x-x.mean())**2).sum()], [d['media_x'], d['sxx']], rtol=1e-9, atol=1e-8):
            raise ValueError(f'{k}: media/Sxx no concuerdan con historia')
        ref[k] = float(vals[hasta])
    return ref


def error_student(z, x, a, d):
    """Cópula gaussiana -> t marginal; escala de predicción individual (no IC media)."""
    import numpy as np
    from scipy.special import ndtr, stdtrit
    u = np.clip(ndtr(z), np.nextafter(0.,1.), np.nextafter(1.,0.))
    escala = a['se_residual'] * np.sqrt(1 + 1/d['n'] + (x-d['media_x'])**2/d['sxx'])
    return escala * stdtrit(d['n']-2, u)
