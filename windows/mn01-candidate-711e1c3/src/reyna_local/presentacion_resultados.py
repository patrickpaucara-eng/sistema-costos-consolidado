"""Vista del estado publicado; no altera la liquidación ni inventa impuestos."""
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite

CATEGORIAS = ('OPERACION', 'INVERSION', 'FINANCIACION', 'IMPUESTOS', 'OPERACIONES_DISCONTINUADAS')


def revisar(r):
    """Importes con signo, subtotales y control con los KPI publicados.

    Ausencia de categoría significa no publicada, no saldo contable cero.
    La revisión no es un dictamen de aplicación íntegra de NIIF 18.
    """
    grupos = {k: [] for k in CATEGORIAS}
    for f in r['estado_resultados']:
        x = f['importe']
        if type(x) not in (int, float) or not isfinite(x) or f['categoria'] not in grupos:
            raise ValueError('Partida de resultados inválida')
        grupos[f['categoria']].append(Decimal(str(x)))
    def total(categorias):
        xs = [x for k in categorias for x in grupos[k]]
        return float(sum(xs).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)) if xs else None
    op = total(('OPERACION',)); antes_fin = total(CATEGORIAS[:2]); antes_ir = total(CATEGORIAS[:3])
    neto_continuadas = total(CATEGORIAS[:4]) if grupos['IMPUESTOS'] else None
    discontinuadas = total(('OPERACIONES_DISCONTINUADAS',))
    neto = (neto_continuadas + (discontinuadas or 0.0)) if neto_continuadas is not None else None
    def control(nombre, calculado, referencia):
        dif = round(calculado - referencia, 2) if calculado is not None and referencia is not None else None
        return dict(concepto=nombre, calculado=calculado, referencia=referencia, diferencia=dif,
                    estado='NO DISPONIBLE' if dif is None else 'CONCILIA' if abs(dif)<=.01 else 'REVISAR')
    return dict(categorias=[dict(categoria=k, importe=total((k,)), partidas=len(grupos[k])) for k in CATEGORIAS],
        subtotales=[dict(concepto='Resultado operativo publicado',importe=op),
                    dict(concepto='Resultado antes de financiación e impuestos (partidas publicadas)',importe=antes_fin),
                    dict(concepto='Operaciones continuadas antes de impuestos (partidas publicadas)',importe=antes_ir),
                    dict(concepto='Operaciones continuadas después de impuestos (si se publicó impuesto)',importe=neto_continuadas),
                    dict(concepto='Operaciones discontinuadas (partida publicada)',importe=discontinuadas),
                    dict(concepto=('Resultado neto (si se publicó impuesto)' if discontinuadas is not None else 'Subtotal publicado (discontinuadas no publicadas; no es neto integral)'),importe=neto)],
        controles=[control('Resultado operativo',op,r['kpi'].get('margen_operativo')),
                   control('Resultado antes de impuestos',antes_ir,r['kpi'].get('resultado_antes_impuestos'))],
        nota='Solo partidas publicadas. Operaciones discontinuadas se mantienen separadas de operaciones continuadas; su ausencia no se presume como cero. Sin impuesto publicado no se afirma utilidad neta. No equivale a estados financieros completos ni acredita la revelación de gastos por naturaleza.')
