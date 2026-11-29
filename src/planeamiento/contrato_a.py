"""N7: lector conservador del resultado REAL; nunca inventa C39."""
import json
import hashlib
import importlib.util
from math import isfinite
from pathlib import Path

def leer_a(ruta):
    """Lee el contrato publicado y registra las brechas de C39."""
    contenido = Path(ruta).read_bytes()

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
    # Validador publicado de A: se importa exclusivamente el archivo incluido en el ZIP.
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
