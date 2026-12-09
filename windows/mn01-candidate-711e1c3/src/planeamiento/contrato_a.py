"""N7: lector conservador del resultado REAL; nunca inventa C39."""
import json
import hashlib
import importlib.util
from importlib import import_module
from math import isfinite
from pathlib import Path

def _validar_c38(r):
    """Usa el validador vigente del anfitrión; copia congelada solo para C38 autónomo."""
    if importlib.util.find_spec('reyna_local') is not None:
        mod = import_module('reyna_local.contrato')
        contrato = Path(mod.__file__)
    else:
        if 'planeamiento' in r:
            raise ValueError('Contrato completo C39 requiere validador vigente de A')
        from .rutas import fuentes
        contrato = fuentes() / 'contrato_A' / 'contrato.py'
        if not contrato.is_file():
            raise ValueError('no se encuentra validador C38 publicado')
        sp = importlib.util.spec_from_file_location('contrato_a_publicado', contrato)
        mod = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(mod)
    errores = mod.validar(r)
    if errores:
        raise ValueError('contrato A inválido: ' + '; '.join(errores))
    return contrato


def _leer_c39(r, contenido, plan):
    """Revisa el bloque y, si es un resultado completo, también C38."""
    from .c39 import validar_bloque, armar_modelo
    directo = r.get('version') == 'C39-1'
    bloque = validar_bloque(r if directo else r['planeamiento'])
    envoltura = not directo and set(r) != {'planeamiento'}
    if envoltura:
        _validar_c38(r)
    modelo = armar_modelo(bloque, plan) if plan is not None else None
    if modelo is not None and 'control_economico' in plan:
        from copy import deepcopy
        modelo['control_economico'] = deepcopy(plan['control_economico'])
    supuesto = any('[SUPUESTO: fixture B]' in f for f in bloque['faltantes'])
    estado = ('[SUPUESTO: fixture B] — solo pruebas' if supuesto else
              'C39 validado; requiere PLAN y K4' if modelo is None else
              'C39 validado; modelo construido, requiere K4')
    salida = dict(planeamiento=bloque, modelo=modelo, version=bloque['huella'],
                  sha256_archivo=hashlib.sha256(contenido).hexdigest(),
                  faltantes=bloque['faltantes'], fixture=supuesto, estado=estado)
    if envoltura:
        salida.update({k: r[k] for k in ('empresa', 'moneda', 'sintesis', 'actividades', 'objetos', 'componentes') if k in r})
        salida['periodo'] = r['periodo_actual']
        if modelo is not None:
            from .elementos_cedulas import adjuntar_elementos
            adjuntar_elementos(modelo, salida)
    return salida


def leer_a(ruta, *, plan=None):
    """Lee el contrato publicado y registra las brechas de C39."""
    return leer_a_contenido(Path(ruta).read_bytes(), plan=plan)


def leer_a_contenido(contenido, *, plan=None):
    """Lee bytes de una publicación inmutable; permite reproducir sin el archivo de A."""
    if not isinstance(contenido, bytes):
        raise ValueError('C39 requiere bytes de la publicación JSON')

    def duplicados(pares):
        """Identifica claves repetidas en una colección del contrato."""
        obj = {}
        for k, v in pares:
            if k in obj:
                raise ValueError('clave duplicada de A: ' + k)
            obj[k] = v
        return obj
    r = json.loads(contenido, object_pairs_hook=duplicados,
        parse_constant=lambda v: (_ for _ in ()).throw(ValueError('número no finito: ' + v)))
    if not isinstance(r, dict):
        raise ValueError('contrato A debe ser un objeto JSON')
    if r.get('version') == 'C39-1' or 'planeamiento' in r:
        return _leer_c39(r, contenido, plan)
    return _leer_legado(r, contenido)


def _leer_legado(r, contenido):
    """Conserva el comportamiento y los avisos de C38 sin planeamiento."""
    contrato = _validar_c38(r)
    for k in ('empresa', 'periodo_actual', 'sintesis', 'moneda', 'actividades', 'objetos', 'sello', 'kardex'):
        if k not in r:
            raise ValueError(f'falta campo A: {k}')
    sello = r['sello'].get('huella_resultado')
    if not isinstance(sello, str) or len(sello) != 64 or any((c not in '0123456789abcdef' for c in sello)):
        raise ValueError('sin huella declarada válida de A')
    ids = [x.get('codigo') for x in r['actividades']]
    if any((not isinstance(x, str) or not x for x in ids)) or len(set(ids)) != len(ids):
        raise ValueError('actividad duplicada/inválida')
    if any((isinstance(x.get('tasa'), bool) or not isinstance(x.get('tasa'),
        (float, int)) or (not isfinite(x['tasa'])) or (x['tasa'] < 0) for x in r['actividades'])):
        raise ValueError('tasa publicada inválida')
    faltan = ['receta por actividad/material', 'tasas futuras por componente', 'stock inicial certificado',
        'contrato C39']
    # R1 existe como código fuente, no como ficha calculada en C38.
    ruta_r1 = contrato.with_name('fundamento.py')
    fuente_r1 = dict(disponible=ruta_r1.is_file(),
        sha256=hashlib.sha256(ruta_r1.read_bytes()).hexdigest() if ruta_r1.is_file() else None,
        publicada=r.get('fundamento') is not None)
    if not fuente_r1['publicada']:
        faltan.append('resultado R1 calculado para empresa/período [SUPUESTO: falta C39]')
    return dict(empresa=r['empresa'], periodo=r['periodo_actual'], moneda=r['moneda'], sintesis=r['sintesis'],
        version=sello, sha256_archivo=hashlib.sha256(contenido).hexdigest(), c38_validado=True,
        huella_declarada_no_autenticada=True, actividades=r['actividades'], objetos=r['objetos'],
        compras=[x for x in r['kardex'] if x['movimiento'] == 'ENTRADA' and x['comprobante'] == 'COMPRA'],
        saldos_pt=r.get('inventarios', {}).get('saldos_pt'), fundamento=r.get('fundamento'),
        fuente_r1=fuente_r1, faltantes=faltan, estado='[SUPUESTO: falta C39] — no habilita planificación')
