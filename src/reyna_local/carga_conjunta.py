"""Explosión de carga K4, PRODUCTO_PT y COMPONENTE (MCD/DBD).

Una colada entrega todos sus coproductos simultáneamente. En este cálculo
continuo, fabricar la demanda completa requiere el máximo de demanda/ratio,
no la suma. No descuenta inventario ni decide lotes enteros. C39-1 no cambia.
"""
from collections import defaultdict
from math import isfinite


def ratios_conjuntos(filas, empresa=None):
    salidas = defaultdict(dict)
    for f in filas:
        if empresa is not None and f.get('PPT_EMP') not in (None, '', empresa):
            continue
        producto, recurso = f['PPT_PRO'], f['PPT_REC']
        if recurso in salidas[producto]:
            raise ValueError(f'PRODUCTO_PT: salida repetida {producto}/{recurso}')
        salidas[producto][recurso] = f.get('PPT_UPT')
    mapa = {}
    productores = defaultdict(set)
    for producto, rs in salidas.items():
        for recurso in rs:
            productores[recurso].add(producto)
    for producto, rs in salidas.items():
        if len(rs) < 2:
            continue
        for recurso, ratio in rs.items():
            if len(productores[recurso]) != 1:
                raise ValueError(f'PRODUCTO_PT: productores ambiguos de {recurso}')
            if isinstance(ratio, bool) or not isinstance(ratio, (int,float)) or not isfinite(ratio) or ratio <= 0:
                raise ValueError(f'PRODUCTO_PT: PPT_UPT positivo requerido en {producto}/{recurso}')
            mapa[recurso] = (producto, float(ratio))
    return mapa


def explotar(recetas, conjuntos, demanda):
    """Propaga demandas de padres a hijos en orden topológico.

    Una salida conjunta no se trata como una receta independiente. Las demandas
    de una misma salida se suman antes de determinar las coladas necesarias.
    Devuelve horas, faltantes y unidades de proceso; no modifica el contrato.
    """
    def cantidad_valida(v, nombre):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) or v < 0:
            raise ValueError(f'{nombre}: cantidad finita no negativa requerida')
        return v
    for codigo, (p, ratio) in conjuntos.items():
        if not cantidad_valida(ratio, f'ratio {codigo}'):
            raise ValueError(f'ratio {codigo}: debe ser positivo')
    for codigo, q in demanda.items(): cantidad_valida(q, f'demanda {codigo}')
    def producto(codigo):
        return conjuntos[codigo][0] if codigo in conjuntos else codigo

    orden, activos, vistos = [], set(), set()
    avisos = set()
    def visitar(codigo):
        p = producto(codigo)
        if p in activos:
            raise ValueError(f'Ciclo de receta conjunta: {p}')
        if p in vistos:
            return
        if not recetas.get(p):
            avisos.add(f'{codigo}: falta receta de fabricación interna')
        activos.add(p)
        for fila in recetas.get(p, []):
            cantidad_valida(fila['cantidad'], f'receta {p}/{fila["insumo"]}')
            cantidad_valida(fila['merma'], f'merma {p}/{fila["insumo"]}')
            if fila['tipo'] == 'COMPONENTE':
                visitar(fila['insumo'])
        activos.remove(p)
        vistos.add(p)
        orden.append(p)

    cantidades, por_salida = defaultdict(float), defaultdict(lambda: defaultdict(float))
    def agregar(codigo, q):
        if codigo in conjuntos:
            p, ratio = conjuntos[codigo]
            por_salida[p][codigo] += q / ratio
        else:
            cantidades[codigo] += q

    for codigo,q in demanda.items():
        if q > 0:
            visitar(codigo)
            agregar(codigo,q)
    horas, coladas = defaultdict(float), {}
    for p in reversed(orden):
        conjunta = max(por_salida[p].values(), default=0.)
        q = cantidades[p] + conjunta
        if conjunta:
            coladas[p] = conjunta
        for fila in recetas.get(p, []):
            n = q * fila['cantidad'] * (1 + fila['merma'])
            if fila['tipo'] == 'ACTIVIDAD':
                horas[fila['insumo']] += n
            elif fila['tipo'] == 'COMPONENTE':
                agregar(fila['insumo'], n)
    return dict(horas), sorted(avisos), coladas
