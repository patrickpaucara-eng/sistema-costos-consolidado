"""N3: cantidades; valoración solo con importes/tasas suministrados externamente."""

def producir(ventas, inicial, finales):
    """Calcula producción e inventario de producto terminado."""
    if len(ventas) != len(finales):
        raise ValueError('horizonte incompatible')
    out = []
    for v, f in zip(ventas, finales):
        q = v + f - inicial
        if min(v, f, inicial, q) < 0:
            raise ValueError('política de stock infactible')
        out.append(dict(inicial=inicial, produccion=q, ventas=v, final=f))
        inicial = f
    return out

def materiales(produccion, receta, inicial, finales, precios_a):
    """Calcula consumo, compras e inventario físico de materiales."""
    out = {}
    for m, coef in receta.items():
        uso = [sum((coef[p] * q for p, q in zip(produccion, row))) for row in zip(*produccion.values())]
        filas = producir(uso, inicial[m], finales[m])
        out[m] = [dict(inicial=x['inicial'], uso=x['ventas'], compra=x['produccion'], final=x['final'],
            importe=x['produccion'] * precio) for x, precio in zip(filas, precios_a[m], strict=True)]
    return out
