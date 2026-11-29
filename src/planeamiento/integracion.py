"""N10: corrida reproducible del modo réplica; no es interfaz operativa definitiva."""
from .plan_xlsx import leer
from .marbell import calcular, estados_replica
from .finanzas import superiora
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

def exportar_plan(entrada, salida, *, desembolsos_fijados=None):
    """Calcula y exporta la réplica de Marbell como libro Excel."""
    d, catalogo = leer(entrada)
    r = calcular(d, desembolsos_fijados)
    e = estados_replica(d, desembolsos_fijados)
    w = Workbook()
    w.remove(w.active)

    tabla = _formateador_tabla(w)
    tabla('LEEME', ['Campo', 'Valor'],
        [['Modo', 'Correcto B (caso de prueba)' if desembolsos_fijados is not None else 'Correcto B (financiamiento automático)'],
        ['Financiamiento',
        'Desembolsos PDF fijados' if desembolsos_fijados is not None else 'Mínimo factible automático'],
        ['Costos', 'Emulación A de prueba; falta C39'], ['CIF', 'Corrección M1 con calendario de pago PDF'],
        ['ER y balance', 'Mensuales derivados, oráculo solo anual']])
    tabla('PRODUCCION', ['Producto', 'Mes', 'Inicial', 'Producción', 'Ventas', 'Final'],
        [(p, i, *f.values()) for p, fs in r['produccion'].items() for i, f in enumerate(fs, 1)])
    tabla('MATERIALES', ['Material', 'Mes', 'Inicial', 'Uso', 'Compra', 'Final', 'Importe'],
        [(m, i, *f.values()) for m, fs in r['materiales'].items() for i, f in enumerate(fs, 1)])
    tabla('CAJA', ['Mes', *r['caja'][0].keys()], [(i, *f.values()) for i, f in enumerate(r['caja'], 1)])
    tabla('RESULTADOS', ['Mes', 'Resultado', 'Impuesto', 'Neto'],
        [(i, f['resultado'], f['impuesto'], f['neto']) for i, f in enumerate(e['estados'], 1)])
    tabla('BALANCE', ['Mes', *e['estados'][0]['saldos'].keys(), 'Activo', 'Pasivo y patrimonio', 'Diferencia'],
        [(i, *f['saldos'].values(), f['activo'], f['pasivo_patrimonio'], f['diferencia']) for i,
        f in enumerate(e['estados'], 1)])
    w.save(salida)
    return (r, e)


def _formateador_tabla(w):
    """Prepara el generador de tablas de un libro."""
    def tabla(n, headers, rows):
        """Agrega y da formato a una hoja de resultados."""
        s = w.create_sheet(n)
        s.append(headers)
        for row in rows:
            s.append(list(row))
        s.freeze_panes = 'B2'
        s.auto_filter.ref = s.dimensions
        for c in s[1]:
            c.font = Font(bold=True, color='FFFFFF')
            c.fill = PatternFill('solid', fgColor='17365D')
        for col in s.columns:
            s.column_dimensions[col[0].column_letter].width = min(35, max(15, len(str(col[0].value)) + 3))
            for cell in col[1:]:
                if isinstance(cell.value, float):
                    cell.number_format = '#,##0.00;[Red](#,##0.00);–'
    return tabla
