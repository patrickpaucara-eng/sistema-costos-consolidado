"""Contrato de RESULTADOS (motor/analítica → pantallas, dashboard, exportadores, informes).
El motor (Claude) produce un dict con esta forma; las pantallas y documentos (Codex) SOLO leen esto.
Así ambos trabajan en paralelo sin cruzarse. Cambiar el contrato requiere actualizar este archivo, el ejemplo y avisar."""
SINTESIS = {"REAL", "CONTABLE", "ESTIMADO"}
TIPOS_SERIE = {"HISTORICO", "ACTUAL", "PROYECTADO_DET", "PROYECTADO_EST"}
CATEGORIAS_NIIF18 = {"OPERACION", "INVERSION", "FINANCIACION", "IMPUESTOS", "OPERACIONES_DISCONTINUADAS"}
CAMPOS = {
    "empresa": dict, "periodo_actual": str, "sintesis": str, "moneda": str, "kpi": dict,
    "objetos": list, "actividades": list, "serie": list, "estado_resultados": list,
    "relevancia": list, "hallazgos": list, "propuestas": list, "escenarios": list,
}
KPI = ("ventas", "costo_total", "margen_operativo", "rentabilidad", "costo_unitario_prom")
OBJ = ("codigo", "producto", "cantidad", "md", "mod", "cif", "admin", "gasto_venta", "financiero",
       "costo_total", "costo_unitario", "ingreso", "margen")
# Opcionales del objeto: perdida, ocio, ineficiencia (K8), tipo = COMPONENTE y transferido (K1: costo que pasó a existencias).
# Opcionales del resultado: componentes (K1), estandar (K8); en trazas, heredada/componente/orden_componente (K2).


def _admisibilidad_valida(a):
    if not isinstance(a, dict):
        return False
    ks = ('simulaciones', 'negativos_actividad', 'trayectorias_negativas', 'negativos_total')
    if any(type(a.get(k)) is not int or a[k] < 0 for k in ks):
        return False
    n, neg, tray, tot = (a[k] for k in ks)
    if n < 2 or not 0 <= tray <= min(n, neg) or tot > n or bool(neg) != bool(tray):
        return False
    if neg or tot:
        return a.get('estado') == 'ABSTENCION' and bool(a.get('motivo'))
    return a.get('estado') == 'CONDICIONADO' and a.get('motivo') is None


def validar(r):
    e = []
    for k, t in CAMPOS.items():
        if not isinstance(r.get(k), t): e.append(f"falta o tipo incorrecto: {k}")
    if e: return e
    if r["sintesis"] not in SINTESIS: e.append("sintesis inválida")
    e += [f"kpi.{k}" for k in KPI if k not in r["kpi"]]
    for o in r["objetos"]:
        e += [f"objeto {o.get('codigo')}: falta {k}" for k in OBJ if k not in o]
        if all(k in o for k in OBJ):
            suma = sum(o[k] for k in ("md", "mod", "cif", "admin", "gasto_venta", "financiero")) + o.get("perdida", 0) + o.get("ocio", 0) \
                + o.get("ineficiencia", 0)                    # K8 (M31): opcional; real − estándar × tasa
            if abs(suma - o["costo_total"]) > 0.01: e.append(f"objeto {o['codigo']}: elementos ≠ costo_total")
    for s in r["serie"]:
        if s.get("tipo") not in TIPOS_SERIE: e.append(f"serie {s.get('periodo')}: tipo inválido")
        if s.get("tipo") == "PROYECTADO_EST" and not all(k in s for k in ("p05", "p50", "p95")): e.append(f"serie {s.get('periodo')}: estocástico sin P05/P50/P95")
    for x in r["estado_resultados"]:
        if x.get("categoria") not in CATEGORIAS_NIIF18: e.append(f"estado_resultados: categoría inválida {x.get('categoria')}")
    if 'reciproco' in r:                                 # C38-11 (E46): opcional; por grupo recíproco P4B / P4E
        g_ = r['reciproco']
        if not isinstance(g_, list): e.append('reciproco: debe ser una lista')
        else:
            for g in g_:
                if not isinstance(g, dict) or any(not isinstance(g.get(k), list) for k in ('centros', 'fracciones', 'envios', 'ecuaciones')) \
                        or g.get('etapa') not in ('P4B', 'P4E'):
                    e.append('reciproco: estructura incompleta'); continue
                num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
                if any(not num(c.get('propio')) or not num(c.get('reciproco')) for c in g['centros']): e.append('reciproco: costo propio o recíproco no numérico')
                elif any(not num(x.get('monto')) for x in g['envios']) or any(not num(x.get('fraccion')) for x in g['fracciones']):
                    e.append('reciproco: envío o fracción no numérico')
                else:
                    finales = sum(x['monto'] for x in g['envios'] if not x.get('par'))
                    if abs(finales - sum(c['propio'] for c in g['centros'])) > 0.05 * max(1, len(g['envios'])):
                        e.append(f"reciproco {g['etapa']}: lo enviado a destinos finales ≠ Σ costo propio")
    if 'fundamento' in r:                                # R1: opcional
        fu = r['fundamento']
        if not isinstance(fu, dict) or not isinstance(fu.get('actividades'), list) or not isinstance(fu.get('materiales'), list):
            e.append('fundamento: estructura incompleta')
    if 'costeo_variable' in r:
        cv = r['costeo_variable']
        if not isinstance(cv, dict) or any(k not in cv for k in ('productos', 'fijos_periodo', 'punto_equilibrio_ventas', 'regresiones', 'no_controlables')):
            e.append('costeo_variable: estructura incompleta')
    if 'estrategico' in r:
        data = r['estrategico']
        if not isinstance(data, dict) or not isinstance(data.get('coq'), dict) or not isinstance(data.get('gobierno_dato'), dict): e.append('estrategico: estructura incompleta')
    if 'componentes' in r:                               # K1: opcional; órdenes de componente, consumos y existencias
        c_ = r['componentes']
        if not isinstance(c_, dict) or any(not isinstance(c_.get(k), list) for k in ('ordenes', 'consumos', 'existencias', 'avisos')):
            e.append('componentes: estructura incompleta')
        else:
            for x in c_['ordenes']:
                if any(k not in x for k in ('orden', 'recurso', 'cantidad', 'costo', 'costo_unitario', 'md', 'mod', 'cif', 'nivel')):
                    e.append(f"componentes: orden {x.get('orden')} incompleta")
                elif abs(x['md'] + x['mod'] + x['cif'] - x['costo']) > 0.05: e.append(f"componentes: orden {x['orden']}: MD + MOD + CIF ≠ costo")
    if 'estandar' in r:                                  # K8: opcional; estándar, ineficiencia e identidad por actividad
        s_ = r['estandar']
        if not isinstance(s_, dict) or not isinstance(s_.get('ordenes'), list) or not isinstance(s_.get('identidad'), list):
            e.append('estandar: estructura incompleta')
        elif any(x.get('nivel') not in ('EST', 'EST_E') for x in s_['ordenes']): e.append('estandar: nivel distinto de EST o EST_E')
    if r["sintesis"] == "CONTABLE":
        if any(o["financiero"] for o in r["objetos"]): e.append("CONTABLE: gasto financiero en el costo del objeto (NIC 2 lo prohíbe)")
        if any(o.get("perdida") or o.get("ocio") or o.get("ineficiencia") for o in r["objetos"]):
            e.append("CONTABLE: pérdida, ocio o ineficiencia en el costo del objeto (NIC 2 §13, §16 a)")
    # K5: vista monetaria de los procesos, opcional para resultados históricos.
    from decimal import Decimal, InvalidOperation
    for proceso in r.get("procesos", []):
        importes = proceso.get("importes_presentacion")
        if importes is None: continue
        try:
            total, terminadas, final, perdida, ajuste = (Decimal(str(importes[k])) for k in
                ("costo_a_distribuir", "costo_terminadas", "costo_final", "perdida_anormal", "ajuste_redondeo"))
            if not all(v.is_finite() and v == v.quantize(Decimal(".01")) for v in (total, terminadas, final, perdida, ajuste)) or abs(ajuste) > Decimal(".02") or total != terminadas + final + perdida + ajuste:
                e.append("procesos: importes de presentación no conservan el centavo")
        except (KeyError, TypeError, ValueError, InvalidOperation):
            e.append("procesos: importes de presentación inválidos")
    if "planeamiento" in r:
        from .c39 import validar as validar_c39
        e.extend(validar_c39(r["planeamiento"], r.get("modelo")))
    if 'costo_estocastico' in r:
        from math import isfinite
        v=r['costo_estocastico']; b=(r.get('planeamiento') or {}).get('riesgo')
        def cuantiles(x):
            return isinstance(x,dict) and all(type(x.get(k)) in (float,int) and isfinite(x[k]) for k in ('p10','p50','p90','p95')) and x['p10']<=x['p50']<=x['p90']<=x['p95']
        if not isinstance(b,dict) or not isinstance(b.get('actividades'),list) or r['sintesis']!='REAL' or not isinstance(v,dict) or not cuantiles(v.get('total')) or v.get('calibracion')!=b.get('calibracion') or not isinstance(v.get('actividades'),list) or not isinstance(v.get('sensibilidad'),list):
            e.append('costo_estocastico: vista sin riesgo R-1 válido')
        elif not all(cuantiles(x) for x in v['actividades']+v['sensibilidad']) or [x.get('rho') for x in v['sensibilidad']]!=[0,b.get('rho_comun'),.6] or [(x.get('actividad'),x.get('metodo')) for x in v['actividades']]!=[(x.get('actividad'),x.get('metodo')) for x in b.get('actividades',[]) if isinstance(x,dict)]:
            e.append('costo_estocastico: cuantiles, sensibilidad o actividades inconsistentes')
        # Las publicaciones históricas siguen legibles, pero no autorizan una recomendación.
        if isinstance(v, dict) and 'admisibilidad' in v:
            ss = v.get('sensibilidad')
            if not _admisibilidad_valida(v['admisibilidad']) or not isinstance(ss, list) or not all(
                    isinstance(x, dict) and _admisibilidad_valida(x.get('admisibilidad')) for x in ss):
                e.append('costo_estocastico: admisibilidad inválida')
        if isinstance(v, dict) and ('prediccion' in v or 'metodo_prediccion' in v):
            from . import riesgo
            try:
                if v.get('metodo_prediccion') != 'STUDENT_INDIVIDUAL' or riesgo.validar(b):
                    raise ValueError('método o riesgo inválido')
                riesgo.validar_prediccion(b, v.get('prediccion'))
            except (ValueError, TypeError, KeyError) as exc:
                e.append(f'costo_estocastico: diseño predictivo inválido: {exc}')
    return e
