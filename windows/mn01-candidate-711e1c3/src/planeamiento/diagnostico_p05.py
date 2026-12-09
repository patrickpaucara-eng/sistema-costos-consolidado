"""Vista B de incertidumbre A, no cambia PLAN/PRES, ni autoriza ejecución."""
from copy import deepcopy


def vincular(informe, modelo):
    """Solo marca períodos comparables cuando el snapshot de A coincide.
    Nunca agrega cuantiles marginales, no calcula utilidad ni caja.
    """
    r=deepcopy(informe)
    f=(modelo or {}).get('fuente_c39') or {}
    h=(modelo or {}).get('c39_huella')
    coincide=(f.get('sha256_archivo')==r['sha256_real'] and h==r['huella_c39'])
    ps=(modelo or {}).get('periodos_c39') or []
    r['vinculo_plan']='C39_COINCIDENTE' if coincide else 'SIN_PLAN_COINCIDENTE'
    for x in r['filas']: x['en_horizonte_plan']=bool(coincide and x['periodo'] in ps)
    r['nota']+=' Vista MN02: coincidencia de C39 no certifica vigencia de PLAN; no se propaga a caja.'
    return r
