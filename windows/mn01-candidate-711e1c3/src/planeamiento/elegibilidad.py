"""Frontera de decisión económica B. No cambia costos, C39, ni M34.
Un control explícito proviene del proveedor de confianza, nunca de la petición UI.
Los planes deterministas previos sin control mantienen su validación V3.
"""
from math import isfinite


class AbstencionEconomica(ValueError):
    def __init__(self, motivos):
        self.motivos = list(dict.fromkeys(motivos))
        super().__init__('Abstención económica: ' + '; '.join(self.motivos))


def negativos_muestras(actividades):
    """Conserva todos los índices y valores inadmisibles; no recorta ni descarta."""
    import numpy as np
    salida = []
    for actividad, a in sorted(actividades.items()):
        a = np.asarray(a, dtype=float)
        for i in np.argwhere((a < 0) | ~np.isfinite(a)):
            v = float(a[tuple(i)])
            salida.append(dict(actividad=actividad, indice=i.tolist(), importe=v if isfinite(v) else None,
                               tipo='NEGATIVO' if isfinite(v) else 'NO_FINITO'))
    return salida


def control_anexo(anexo):
    """D6 es experimental, aunque la marginal no tenga negativos. No es C39."""
    motivos = ['Anexo D6 experimental; no habilita recomendación operativa']
    for k, x in anexo.get('control_positividad', {}).items():
        if x.get('apto_por_positividad') is not True or x.get('negativas', 0):
            motivos.append(f'{k}: {x.get("negativas", "?")} costos negativos publicados')
    if anexo.get('capacidad_limite_duro') is not True:
        motivos.append('Capacidad dura no acreditada')
    if any(x.get('tarifa_marginal_certificada') is not True for x in anexo.get('alcance_actividad', [])):
        motivos.append('Tarifa marginal no acreditada')
    if any(x.get('recomendacion') == 'SIN_INDUCTOR_SUSTENTADO' for x in anexo.get('alcance_actividad', [])):
        motivos.append('Inductores sin sustento')
    return dict(estado='ABSTENCION', motivos=motivos)


def inadmisibles(datos):
    conteos = datos.get('negativos_actividad', {})
    return (bool(datos.get('negativos_detalle')) or not isinstance(conteos, dict)
            or any(type(v) is not int or v != 0 for v in conteos.values()))


def motivos_control(control):
    """Fail closed si existe un control explícito incompleto o no elegible."""
    if not isinstance(control, dict):
        return ['Control económico inválido']
    razones = control.get('motivos')
    if not isinstance(razones, list) or any(not isinstance(x, str) or not x.strip() for x in razones):
        return ['Control económico sin motivos válidos']
    motivos = list(razones)
    for k in ('datos_suficientes', 'finanzas_viables', 'costos_admisibles'):
        if control.get(k) is not True:
            motivos.append(k + ' no acreditado')
    if control.get('estado') != 'APTO':
        motivos.append('Control económico no apto')
    if inadmisibles(control):
        motivos.append('Costos simulados inadmisibles')
    return motivos


def motivos_modelo(modelo):
    motivos = motivos_control(modelo['control_economico']) if 'control_economico' in modelo else []
    if inadmisibles(modelo):
        motivos.append('Costos simulados inadmisibles')
    for k in ('datos_suficientes', 'finanzas_viables', 'costos_admisibles'):
        if k in modelo and modelo[k] is not True:
            motivos.append(k + ' no acreditado')
    return motivos


def motivos_resultado(modelo, resultado):
    """Control independiente del status del solver: caja y resultado declarado."""
    motivos = motivos_modelo(modelo)
    if 'control_economico' in resultado:
        motivos.extend(motivos_control(resultado['control_economico']))
    if resultado.get('estado') != 'Optimal':
        motivos.append('Corrida no óptima o no factible: ' + str(resultado.get('estado')))
    motivos.extend(motivos_modelo({k: v for k, v in resultado.items() if k != 'control_economico'}))
    razones = resultado.get('motivos_abstencion', [])
    if isinstance(razones, list):
        motivos.extend(str(x) for x in razones)
    caja, minimo = resultado.get('caja'), modelo.get('caja_min')
    if caja is not None and minimo is not None:
        minimos = [minimo] * len(caja) if isinstance(minimo, (int, float)) else minimo
        if not caja or len(caja) != len(minimos) or any(not isfinite(c) or c < m - 1e-7 for c,m in zip(caja,minimos)):
            motivos.append('Caja proyectada inferior al mínimo o inválida')
    return list(dict.fromkeys(motivos))


def exigir(motivos):
    if motivos:
        raise AbstencionEconomica(motivos)


def motivos_snapshot(s):
    """Comprueba el borrador y estado actual, no solo la bandera de la UI."""
    modelo = s.get('modelo') or {}
    motivos = motivos_modelo(modelo)
    b = s.get('borrador') or {}
    c = next((c for c in s.get('corridas', []) if c['id'] == b.get('corrida')), None)
    if c:
        motivos.extend(motivos_resultado(c.get('modelo_resuelto') or modelo, c.get('resultado') or {}))
        if c.get('estado') != 'Optimal':
            motivos.append('Corrida no certificable')
    elif modelo.get('fuente_c39') and b:
        motivos.append('Borrador sin corrida verificable')
    if not b and s.get('corridas'):
        ultima = s['corridas'][-1]
        if ultima.get('estado') == 'Abstencion':
            motivos.extend(ultima.get('resultado', {}).get('motivos_abstencion', ['Abstención económica']))
        elif ultima.get('estado') == 'Infeasible':
            motivos.append('Corrida infactible')
        elif ultima.get('estado') == 'Optimal':
            motivos.extend(motivos_resultado(ultima.get('modelo_resuelto') or modelo, ultima.get('resultado') or {'estado':'Optimal'}))
    motivos.extend(motivos_estado_pres(s))
    if s.get('hechos_fuente_pendientes'):
        motivos.append('Hay referencias de fuente pendientes de conciliación')
    if s.get('publicacion_pendiente') or s.get('plan_publicacion_pendiente'):
        motivos.append('Publicación fuente modificada; requiere conciliación y nueva aprobación')
    if s.get('modelo_desactualizado'):
        motivos.append('Modelo desactualizado')
    return list(dict.fromkeys(motivos))


def motivos_estado_pres(s):
    """Límites de representación y sobrejecución del estado acreditado."""
    m=s.get('modelo') or {}; e=s.get('estado',{}); motivos=[]
    if not m.get('pres_apertura'): return motivos
    from .sintesis import monto
    if any(c.get('tipo')=='OT' and c.get('cliente') and c.get('estado')=='terminado' and monto(c.get('cantidad_vendida',0))<monto(c['cantidad']) for c in e.get('compromisos',{}).values()):
        motivos.append('OT terminada con venta pendiente: V3 no representa esa entrega sin documento acreditado')
    if any(monto(p['ejecutado'])+monto(p['comprometido'])>monto(p['asignado']) for p in e.get('partidas',{}).values()):
        motivos.append('Partida sobreejecutada: requiere presupuesto autorizado')
    return motivos
