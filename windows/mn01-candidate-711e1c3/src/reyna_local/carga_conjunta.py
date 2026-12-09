"""Explosión de carga K4, PRODUCTO_PT y COMPONENTE (MCD/DBD).

Una colada entrega todos sus coproductos simultáneamente. En este cálculo
continuo legado, fabricar la demanda completa requiere el máximo de demanda/ratio,
no la suma. El modo optativo de escenario físico registra materiales, existencias
declaradas y coladas enteras. No modifica inventarios ni C39-1.
"""
from collections import defaultdict
from math import isfinite, ceil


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


def explotar(recetas, conjuntos, demanda, *, traza=None, detalle=None, inventarios=None, procesos_enteros=()):
    """Propaga demandas de padres a hijos en orden topológico.

    Una salida conjunta no se trata como una receta independiente. Las demandas
    de una misma salida se suman antes de determinar las coladas necesarias.
    Devuelve horas, faltantes y unidades de proceso; conserva el retorno legado.
    Si se entrega una lista traza, registra el balance de la fracción conjunta.
    Demanda directa de proceso se informa aparte; no se presume su destino.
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

    # Los saldos son un escenario de disponibilidad, no un movimiento de Kardex.
    stock = dict(inventarios or {})
    for codigo, q in stock.items():
        cantidad_valida(q, f'inventario {codigo}')
    if isinstance(procesos_enteros, str):
        raise ValueError('Procesos enteros debe ser una colección de códigos')
    enteros = set(procesos_enteros)
    if enteros - {p for p, _ in conjuntos.values()}:
        raise ValueError('Proceso indivisible sin catálogo de coproductos')
    if detalle is not None:
        if not isinstance(detalle, dict) or detalle:
            raise ValueError('Detalle físico debe ser un mapa vacío')
        detalle.update(materiales={}, componentes=[], actividades={},
                       alcance='ESCENARIO_FISICO_NO_MOVIMIENTO_INVENTARIO')
    for codigo,q in demanda.items():
        if q > 0:
            visitar(codigo)
            agregar(codigo,q)
    horas, coladas, materiales = defaultdict(float), {}, defaultdict(float)
    for p in reversed(orden):
        # Consolidar primero todas las solicitudes; descontar cada saldo una sola vez.
        necesidades = por_salida[p]
        netas = {}
        for codigo, eq in necesidades.items():
            ratio = conjuntos[codigo][1]
            bruta = eq * ratio
            netas[codigo] = max(0., bruta - stock.get(codigo, 0.)) / ratio
        conjunta = max(netas.values() if inventarios is not None else necesidades.values(), default=0.)
        if p in enteros:
            conjunta = ceil(conjunta)
        directa = cantidades[p]
        usada = min(directa, stock.get(p, 0.))
        fabricada = directa - usada
        q = fabricada + conjunta
        if detalle is not None:
            detalle['componentes'].append(dict(codigo=p, demanda=directa,
                inventario_usado=usada, fabricacion_directa=fabricada,
                ejecuciones_conjuntas=conjunta))
        if necesidades:
            if conjunta:
                coladas[p] = conjunta
            if traza is not None:
                salidas = []
                for codigo, (proceso, ratio) in sorted(conjuntos.items()):
                    if proceso != p:
                        continue
                    solicitada = necesidades.get(codigo, 0.0) * ratio
                    disponible = min(solicitada, stock.get(codigo, 0.))
                    producida = conjunta * ratio
                    fila = dict(recurso=codigo, ratio=ratio,
                        demanda=solicitada, produccion=producida,
                        excedente=max(0.0, producida + disponible - solicitada))
                    if inventarios is not None or p in enteros:
                        fila.update(inventario_usado=disponible, demanda_neta=solicitada-disponible)
                    salidas.append(fila)
                traza.append(dict(proceso=p,
                    estado='ESCENARIO_ENTERO' if p in enteros else 'CALCULO_CONTINUO_BRUTO',
                    unidades_proceso_conjunto=conjunta,
                    unidades_proceso_directo=fabricada, salidas=salidas))
        for fila in recetas.get(p, []):
            n = q * fila['cantidad'] * (1 + fila['merma'])
            if fila['tipo'] == 'ACTIVIDAD':
                horas[fila['insumo']] += n
            elif fila['tipo'] == 'COMPONENTE':
                agregar(fila['insumo'], n)
            elif fila['tipo'] == 'MATERIAL' and detalle is not None:
                materiales[fila['insumo']] += n
            elif detalle is not None:
                raise ValueError(f'Tipo de insumo desconocido: {fila["tipo"]}')
    if detalle is not None:
        detalle['materiales'] = dict(materiales)
        detalle['actividades'] = dict(horas)
    return dict(horas), sorted(avisos), coladas
