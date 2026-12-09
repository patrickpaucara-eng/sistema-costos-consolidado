"""DT12.1: propuesta aislada de conciliacion de cargos incluidos, en centimos.
No autentica fuentes; el llamador autorizado debe verificar su procedencia.
"""


def _txt(v):
    if not isinstance(v, str) or not v.strip():
        raise ValueError("identidad/procedencia ausente")
    return v


def _cent(v):
    if type(v) is not int or v < 0:
        raise ValueError("importe en centimos enteros no negativos")
    return v


def conciliar(d):
    """Contrato opt-in: descomposicion completa de cada standalone, sin extras."""
    if d.get("adicionales", []) != []:
        raise ValueError("no combinar cargos incluidos con adicionales")
    scope = tuple(_txt(d.get(k)) for k in ("empresa", "periodo", "moneda", "version", "ot"))
    if d.get("modo") != "DESGLOSE_STANDALONE":
        raise ValueError("modo de desglose requerido")
    cotizaciones = d.get("cotizaciones")
    grupos = d.get("grupos")
    if not isinstance(cotizaciones, list) or not cotizaciones or not isinstance(grupos, list):
        raise ValueError("desglose/grupos requeridos")
    ids, fuentes, refs, por_grupo = set(), set(), {}, {}
    bruto = base = 0
    def fuente(v):
        v = _txt(v)
        if v in fuentes:
            raise ValueError("linea fuente duplicada")
        fuentes.add(v)
    for c in cotizaciones:
        cid = _txt(c.get("id"))
        if cid in ids or c.get("desglose_completo") is not True:
            raise ValueError("standalone duplicado o incompleto")
        ids.add(cid)
        if tuple(c.get(k) for k in ("empresa", "periodo", "moneda", "version", "ot")) != scope:
            raise ValueError("ambito incompatible")
        fuente(c.get("fuente_base"))
        b, t = _cent(c.get("base_sin_cargos")), _cent(c.get("total"))
        cargos = c.get("cargos")
        if not isinstance(cargos, list):
            raise ValueError("cargos ausentes")
        subtotal, locales = b, set()
        for l in cargos:
            lid, g = _txt(l.get("id")), _txt(l.get("grupo"))
            if lid in refs or g in locales:
                raise ValueError("cargo duplicado en standalone")
            locales.add(g)
            fuente(l.get("fuente"))
            tipo, operacion, clase = (_txt(l.get(k)) for k in ("tipo", "operacion", "clase"))
            if tipo not in ("PREPARACION", "TRANSPORTE"):
                raise ValueError("tipo no soportado")
            monto = _cent(l.get("importe"))
            firma = (tipo, operacion, clase, monto)
            refs[lid] = (g, firma)
            por_grupo.setdefault(g, set()).add(lid)
            subtotal += monto
        if subtotal != t:
            raise ValueError("standalone no concilia")
        bruto += t
        base += b
    vistos, filas, unicos = set(), [], 0
    for g in grupos:
        gid = _txt(g.get("id"))
        if gid in vistos or gid not in por_grupo:
            raise ValueError("grupo duplicado o sin cargos")
        vistos.add(gid)
        _txt(g.get("fuente_compatibilidad"))
        if g.get("autorizado") is not True:
            raise ValueError("grupo sin autorizacion declarada")
        miembros = g.get("miembros")
        if not isinstance(miembros, list) or any(not isinstance(x, str) for x in miembros):
            raise ValueError("miembros invalidos")
        if len(miembros) != len(set(miembros)) or set(miembros) != por_grupo[gid]:
            raise ValueError("particion de cargos no concilia")
        firma = (_txt(g.get("tipo")), _txt(g.get("operacion")), _txt(g.get("clase")), _cent(g.get("importe")))
        if any(refs[x] != (gid, firma) for x in miembros):
            raise ValueError("cargo incompatible o importe discrepante")
        importe = firma[-1]
        unicos += importe
        filas.append({"grupo": gid, "miembros": sorted(miembros), "importe": importe,
                      "eliminado": importe * (len(miembros) - 1)})
    if vistos != set(por_grupo):
        raise ValueError("falta grupo de ejecucion")
    neto = base + unicos
    if bruto - neto != sum(x["eliminado"] for x in filas):
        raise ValueError("conservacion monetaria")
    return {"bruto": bruto, "base": base, "cargos_unicos": unicos,
            "eliminado": bruto - neto, "neto": neto, "grupos": filas,
            "estado": "PRELIMINAR_DECLARADO", "autorizable": False}

