"""Frontera interna de integración A–B. Sin HTTP, autenticación ni lectura del motor A.
El anfitrión proporciona una publicación inmutable, PLAN y un actor autenticado.
"""
from copy import deepcopy
from datetime import date
from io import BytesIO
import json
from hashlib import sha256
from pathlib import Path
from .contrato_a import leer_a_contenido
from .coordinador import Coordinador
from .plan_operativo import exportar_version
from .vistas import vista_gerente, vista_operario


def _fecha(valor):
    """Acepta exclusivamente el día ISO completo del corte económico."""
    if not isinstance(valor, str) or date.fromisoformat(valor).isoformat() != valor:
        raise ValueError('Fecha de corte ISO requerida')
    return valor


def preparar_publicacion(contenido, plan, *, modo_prueba=False, identidad=None):
    """Modelo derivado de C39 y políticas B, con procedencia para reproducción."""
    if type(modo_prueba) is not bool:
        raise ValueError('modo_prueba debe ser booleano')
    if not isinstance(plan, dict) or 'fecha_corte' not in plan:
        raise ValueError('PLAN requiere fecha_corte explícita')
    _fecha(plan['fecha_corte'])
    if not modo_prueba and plan.get('activar_s14') is True:
        from .elegibilidad import AbstencionEconomica
        raise AbstencionEconomica(['S14 experimental no certificada para operación real'])
    comprobar_anexo(contenido)
    lectura = leer_a_contenido(contenido, plan=plan)
    if not isinstance(lectura.get('modelo'), dict):
        raise ValueError('[SUPUESTO: falta C39] — no habilita planificación')
    if lectura['modelo'].get('fixture_c39') and not modo_prueba:
        raise ValueError('Fixture C39 solo permitido en modo de prueba')
    # Identidad externa es metadato del adaptador confiable, fuera de C39/PLAN.
    if identidad is not None:
        from .enlace_pres import validar_identidad
        identidad = validar_identidad(identidad, lectura['planeamiento'])
        if 'empresa' in lectura and (lectura['empresa']['codigo'], lectura['moneda']) != (identidad['empresa'], identidad['moneda']):
            raise ValueError('Identidad externa contradice publicación')
        lectura.update(empresa={'codigo': identidad['empresa']}, moneda=identidad['moneda'], periodo=identidad['periodo'])
    empresa = lectura.get('empresa', {})
    meta = identidad
    identidad = empresa.get('codigo') if isinstance(empresa, dict) else None
    moneda = lectura.get('moneda')
    if not modo_prueba and not all(isinstance(x, str) and x.strip() for x in (identidad, moneda)):
        raise ValueError('La operación real requiere el contrato completo con empresa y moneda')
    if not modo_prueba and lectura['periodo'] != lectura['planeamiento']['periodo_base']:
        raise ValueError('Período de resultados A distinto del período base C39')
    modelo = lectura['modelo']
    if 'control_economico' in plan:
        modelo['control_economico'] = deepcopy(plan['control_economico'])
    if not modo_prueba:
        from .calendario import validar_corte_operativo
        validar_corte_operativo(modelo, plan['fecha_corte'])
    modelo['fuente_c39'] = dict(empresa=identidad, moneda=moneda,
        huella_publicacion=_huella_publicacion(lectura['sha256_archivo'], plan, meta),
        cadena_publicacion=True,
        sha256_archivo=lectura['sha256_archivo'], corte=plan['fecha_corte'],
        modo_prueba=modo_prueba)
    if meta is not None:
        modelo['fuente_c39']['identidad'] = deepcopy(meta)
    modelo['fuente_c39']['huella_fuente'] = _huella_fuente(lectura['sha256_archivo'],meta)
    # Foto física y monetaria del proveedor: no es un kardex nuevo.
    modelo['stock_fuente'] = deepcopy(lectura['planeamiento']['stock'])
    if not modo_prueba and modelo.get('perfiles'):
        from math import isfinite
        tope=plan.get('tope_credito_nuevo'); fuente=plan.get('fuente_credito_disponible')
        if type(tope) not in (int,float) or not isfinite(tope) or tope<0 or (tope>0 and (not isinstance(fuente,str) or fuente.strip() in ('','SIN_CREDITO'))):
            raise ValueError('Crédito real requiere tope acumulado y disponibilidad inmediata acreditada')
    if 'fuente_credito_disponible' in plan:
        modelo['fuente_c39']['fuente_credito_disponible'] = plan['fuente_credito_disponible']
    # Una planificación de prueba no se transforma en producción al abrirla otra vez.
    modelo['fixture_c39'] = modo_prueba or modelo['fixture_c39']
    return modelo


def comprobar_anexo(contenido):
    """Rechaza la interfaz D6 como proveedor operativo; no altera C39."""
    from .elegibilidad import control_anexo, AbstencionEconomica
    if isinstance(contenido, bytes):
        d = json.loads(contenido)
        if isinstance(d, dict) and str(d.get('version', '')).startswith('D6-MN01-EXPERIMENTAL'):
            raise AbstencionEconomica(control_anexo(d)['motivos'])


def _huella_publicacion(huella_archivo, plan, identidad=None):
    """Identifica la pareja A+PLAN, incluso si A no cambió su huella C39."""
    datos = json.dumps([huella_archivo, plan] if identidad is None else [huella_archivo, plan, identidad], sort_keys=True, ensure_ascii=False,
                       separators=(',', ':'), allow_nan=False).encode('utf-8')
    return sha256(datos).hexdigest()


def _huella_fuente(huella, identidad=None):
    return huella if identidad is None else _huella_publicacion(huella,{},identidad)


def paquete_publicacion(contenido, plan, anterior, *, anterior_publicacion=None, identidad=None):
    """Evidencia JSON inmutable asociada al hecho; no modifica el esquema C39."""
    if not isinstance(contenido, bytes):
        raise ValueError('Publicación en bytes requerida')
    if not isinstance(anterior, str) or not anterior:
        raise ValueError('Huella C39 anterior requerida')
    paquete = dict(contrato_json=contenido.decode('utf-8'),
                   plan=json.loads(json.dumps(plan, allow_nan=False)), anterior=anterior)
    if anterior_publicacion is not None:
        if not isinstance(anterior_publicacion, str) or len(anterior_publicacion) != 64:
            raise ValueError('Huella anterior A+PLAN inválida')
        paquete['anterior_publicacion'] = anterior_publicacion
    if identidad is not None:
        paquete['identidad'] = deepcopy(identidad)
    return paquete


def adaptar_publicacion(modelo, estado, hecho):
    """Reconstruye desde publicación adjunta al hecho, nunca desde archivo mutable.

    El adaptador real de A determina los datos actualizados; B no deduce costos,
    consumos pendientes ni impacto económico de un texto de evento.
    """
    if not modelo or 'fuente_c39' not in modelo:
        raise ValueError('No hay apertura C39 reproducible')
    datos = hecho.get('publicacion_c39')
    if not isinstance(datos, dict):
        raise ValueError('Hecho conservado: falta publicación A y PLAN actualizados')
    if datos.get('anterior') != modelo['c39_huella']:
        raise ValueError('Publicación desfasada respecto a la última huella C39')
    fuente = modelo['fuente_c39']
    anterior = datos.get('anterior_publicacion')
    esperada = fuente.get('huella_publicacion')
    # Compatibilidad de replay S7/S8: snapshots previos no tenían esta huella.
    # En operación nueva la preimagen A+PLAN es obligatoria aunque C39 no cambie.
    if (anterior is not None and anterior != esperada) or (
            fuente.get('cadena_publicacion') and not fuente['modo_prueba'] and anterior != esperada):
        raise ValueError('Publicación A+PLAN desfasada o sin preimagen completa')
    nuevo = preparar_publicacion(datos['contrato_json'].encode('utf-8'), datos['plan'],
                                modo_prueba=fuente['modo_prueba'], identidad=datos.get('identidad'))
    if 'control_economico' in modelo and 'control_economico' not in nuevo:
        from .elegibilidad import AbstencionEconomica
        raise AbstencionEconomica(['Nueva publicación sin control económico requerido'])
    actual = nuevo['fuente_c39']
    actual['cadena_publicacion'] = bool(fuente.get('cadena_publicacion') or anterior is not None)
    if (actual['empresa'], actual['moneda']) != (fuente['empresa'], fuente['moneda']):
        raise ValueError('Cambio de empresa o moneda en la misma sesión')
    if _fecha(hecho.get('fecha_corte_publicacion',hecho['fecha'])) != actual['corte'] or actual['corte'] < fuente['corte']:
        raise ValueError('Corte de publicación no coincide con el hecho o retrocede')
    if not fuente['modo_prueba']:
        from .enlace_pres import validar_estado, validar_capacidad_hecho, validar_transicion
        if 'pres_apertura' not in modelo or 'fuente_a' not in hecho:
            raise ValueError('Falta apertura o hecho acreditado PRES')
        nuevo['pres_apertura'] = deepcopy(modelo['pres_apertura'])
        f = hecho['fuente_a']
        a = nuevo['pres_apertura']
        if (f['empresa'], f['moneda'], f['ambito']) != (a['empresa'], a['moneda'], a['ambito']) or f['archivo_sha256'] != actual['sha256_archivo']:
            raise ValueError('Fuente del hecho no coincide con publicación')
        if bool(actual.get('identidad'))!=bool(fuente.get('identidad')) or actual.get('identidad',{}).get('proveedor','MN01') != fuente.get('identidad',{}).get('proveedor','MN01') or actual.get('identidad',{}).get('ambito',a['ambito'])!=a['ambito']:
            raise ValueError('Cambio de proveedor en sesión sin apertura nueva')
        validar_estado(estado, nuevo)
        validar_transicion(modelo,nuevo,hecho)
        # La revisión del techo no puede borrar ejecución ya acreditada de un mes abierto.
        def horas_acreditadas(m):
            return {(r['actividad'], r['recurso'], r['periodo']): r['ejecutadas_h']
                    for r in m.get('traza_restricciones_capacidad', [])}
        actuales = horas_acreditadas(nuevo)
        for k, horas in horas_acreditadas(modelo).items():
            if k[2] in nuevo['periodos_c39'] and horas > actuales.get(k, 0) + 1e-8:
                raise ValueError('La publicación reduce horas ejecutadas acreditadas: ' + '/'.join(k))
        validar_capacidad_hecho(estado, nuevo, hecho)
    return nuevo


class PuenteB:
    """API interna propuesta para el servidor único. Un fichero por empresa/sesión."""

    def __init__(self, ruta, *, ambito=None, ajuste_para_revision=False):
        self.ajuste_para_revision = ajuste_para_revision
        self.ruta = Path(ruta)
        self.ambito = ambito

    def _abrir(self):
        if not self.ruta.is_file():
            raise ValueError('Primero cargue una publicación C39 y PLAN')
        c = Coordinador(self.ruta, adaptador=adaptar_publicacion, backend='pulp')
        apertura = c.estado()['modelo_apertura'] or {}
        if 'fuente_c39' not in apertura:
            raise ValueError('Esta sesión no pertenece al puente C39')
        if not apertura['fuente_c39']['modo_prueba'] and 'pres_apertura' not in apertura:
            raise ValueError('Sesión anterior sin apertura PRES acreditada; conservar y conciliar apertura antes de operar')
        if not apertura['fuente_c39']['modo_prueba'] and (self.ambito is None or apertura['pres_apertura']['ambito'] != self.ambito):
            raise ValueError('Sesión pertenece a otro ámbito')
        return c

    def cargar(self, contenido, plan, *, estado=None, modo_prueba=False, identidad=None):
        """Inicializa una sesión; nunca reemplaza una historia existente."""
        modelo = preparar_publicacion(contenido, plan, modo_prueba=modo_prueba, identidad=identidad)
        if not modo_prueba:
            from .enlace_pres import AperturaPRES, validar_estado
            from .coordinador import _huella
            if not isinstance(estado, AperturaPRES):
                raise ValueError('Apertura PRES acreditada por proveedor requerida')
            if self.ambito is None:
                raise ValueError('Ámbito empresarial autenticado requerido')
            ev = deepcopy(estado.evidencia)
            if ev['publicacion'] != modelo['fuente_c39']['huella_publicacion'] or ev['estado_sha256'] != _huella(estado.estado):
                raise ValueError('Apertura PRES no corresponde a publicación/estado')
            if (ev['empresa'],ev['moneda'],ev['corte']) != (modelo['fuente_c39']['empresa'],modelo['fuente_c39']['moneda'],modelo['fuente_c39']['corte']) or (self.ambito is not None and ev['ambito'] != self.ambito):
                raise ValueError('Apertura de otro ámbito, empresa, moneda o corte')
            if identidad is not None and (ev['ambito'],ev['proveedor']) != (identidad['ambito'],identidad['proveedor']):
                raise ValueError('Apertura no coincide con proveedor externo')
            validar_estado(estado.estado, modelo)
            modelo['pres_apertura'] = ev
            estado = deepcopy(estado.estado)
        c = Coordinador(self.ruta, estado=estado, modelo=modelo,
                        version_a=modelo['c39_huella'], adaptador=adaptar_publicacion,
                        backend='pulp', crear_exclusivo=True)
        return dict(version_a=modelo['c39_huella'], modo_prueba=modo_prueba,
                    revision=c.estado()['revision'],
                    huella_publicacion=modelo['fuente_c39']['huella_publicacion'])

    def inicial(self, *, tiempo=10):
        return _resumen_corrida(self._abrir().planificar_inicial(tiempo=tiempo))

    def evento(self, hecho, *, publicacion=None, tiempo=10):
        """Registra el hecho incluso si el nuevo modelo no se puede certificar."""
        c = self._abrir()
        s = c.estado()
        if not s['modelo_apertura']['fuente_c39']['modo_prueba']:
            h = self._hecho_real(s, hecho, publicacion)
            from .enlace_pres import clave_fuente
            for previo in s['registro_hechos'].values():
                if 'fuente_a' in previo and clave_fuente(previo) == clave_fuente(h):
                    if previo['fuente_a']['datos_sha256'] != h['fuente_a']['datos_sha256']:
                        raise ValueError('Fuente A ya aplicada con contenido diferente; requiere contrapartida acreditada')
                    # Un cambio de imputación no es un reintento.
                    if previo['constancia_pres'] != h['constancia_pres']:
                        raise ValueError('Fuente A ya aplicada; imputación distinta requiere contrapartida')
                    # Reintento idempotente aunque A+PLAN haya avanzado. No reejecutar.
                    return dict(aceptado=True,repetido=True,afectados=[],recalcular=None)
            # La fuente existe pero una imputación incompatible queda en pendientes,
            # no en el saldo aplicado ni en una publicación imposible de reparar.
            for p in s['hechos_pendientes'].values():
                previo=p['hecho']
                if p['estado']=='pendiente' and 'fuente_a' in previo and clave_fuente(previo)==clave_fuente(h):
                    return dict(aceptado=False,repetido=True,errores=['Fuente pendiente: usar conciliación acreditada'],afectados=[],recalcular=None)
            if h['fecha'] < s['modelo']['fuente_c39']['corte']:
                h['bloqueo_pres']='Hecho atrasado: requiere conciliación explícita'
            h=self._prevalidar_real(s,h)
            r = c.registrar(h, tiempo=tiempo)
            if 'corrida' in r: r['corrida'] = _resumen_corrida(r['corrida'])
            return r
        h = deepcopy(hecho)
        if 'fuente_a' in h:
            raise ValueError('Hechos acreditados no se importan a ensayo')
        if 'publicacion_c39' in h:
            raise ValueError('Entregar publicación por el parámetro explícito')
        if publicacion is not None:
            h['publicacion_c39'] = deepcopy(publicacion)
        r = self._abrir().registrar(h, tiempo=tiempo)
        if 'corrida' in r:
            r['corrida'] = _resumen_corrida(r['corrida'])
        return r

    def _prevalidar_real(self,s,h):
        from .eventos import EstadoPlan
        e=EstadoPlan(); e._s=deepcopy(s['estado'])
        r=e.registrar(h)
        if r['aceptado']:
            try:
                if s.get('modelo_desactualizado'):
                    raise ValueError('Modelo anterior desactualizado; reintente antes de aplicar otro hecho')
                adaptar_publicacion(deepcopy(s['modelo']),e.estado(),h)
            except (KeyError,ValueError,TypeError,ArithmeticError) as exc:
                h['bloqueo_pres']='Conciliación A–B: '+str(exc)
        return h

    def _hecho_real(self, s, hecho, publicacion):
        from .enlace_pres import HechoAcreditado, clave_fuente
        from .coordinador import _huella
        if not isinstance(hecho, HechoAcreditado) or publicacion is not None:
            raise ValueError('Hecho real requiere referencia acreditada por el proveedor, no texto libre')
        h = deepcopy(hecho.hecho); f=h['fuente_a']; a=s['modelo_apertura'].get('pres_apertura')
        if not a or (f['empresa'],f['moneda'],f['ambito']) != (a['empresa'],a['moneda'],a['ambito']):
            raise ValueError('Falta apertura acreditada o ámbito distinto')
        if f['datos_sha256'] != _huella(f['datos']) or h['fecha']!=f['fecha'] or h['fecha']<=a['corte']:
            raise ValueError('Fuente alterada o anterior a apertura')
        from .enlace_pres import identidad_hecho
        if f.get('autoridad','MN01') != a.get('autoridades',{}).get(f['clase'],a.get('proveedor','MN01')):
            raise ValueError('Fuente no autorizada para esta clase de dato')
        if h['id'] != identidad_hecho(f):
            raise ValueError('Identidad de fuente no canónica')
        pub=deepcopy(hecho.publicacion)
        if pub is None or sha256(pub['contrato_json'].encode()).hexdigest()!=f['archivo_sha256']:
            raise ValueError('Publicación del hecho no acreditada')
        h['publicacion_c39']=pub
        return h

    def decidir(self, accion, id_version, revision, *, actor, motivo=None, fijaciones=None):
        """Actor autenticado por el anfitrión; nunca procede de un campo del navegador."""
        if accion not in ('aprobar', 'rechazar', 'ajustar'):
            raise ValueError('Decisión no soportada')
        c = self._abrir()
        if accion == 'aprobar':
            v = c.aprobar(id_version, revision, actor)
        elif accion == 'rechazar':
            v = c.rechazar(id_version, revision, actor, motivo)
        else:
            v = c.ajustar(id_version, revision, actor, fijaciones, confirmar=not self.ajuste_para_revision)
        return {k: v.get(k) for k in ('id', 'revision', 'estado', 'aprobador', 'aprobado_en')}

    def rectificar(self, original, hecho, *, publicacion, actor, motivo, tiempo=10):
        """Rectificación auditable, con publicación corregida y actor del anfitrión."""
        c = self._abrir()
        if not c.estado()['modelo_apertura']['fuente_c39']['modo_prueba']:
            from .enlace_pres import HechoAcreditado
            if not isinstance(hecho,HechoAcreditado) or publicacion is not None or not isinstance(motivo,str) or not motivo.strip() or not isinstance(actor,str) or not actor.strip():
                raise ValueError('Rectificar hecho real requiere contrapartida acreditada; no reescribir historia')
            h=deepcopy(hecho.hecho)
            if h['fuente_a']['clase']!='REVERSA_PAGO' or h.get('rectifica')!=original:
                raise ValueError('Solo contrapartida de tesorería acreditada; otras rectificaciones requieren contrato específico')
            # Validar actor y motivo, conservar original; la reversa es otro hecho.
            h['rectificacion']=dict(original=original,actor=actor,motivo=motivo)
            return self.evento(HechoAcreditado(h,hecho.publicacion),tiempo=tiempo)
        h = deepcopy(hecho)
        h['publicacion_c39'] = deepcopy(publicacion)
        r = c.rectificar(original, h, motivo=motivo, gerente=actor, tiempo=tiempo)
        return _resumen_corrida(r)

    def conciliar(self, clave, *, actor, motivo, hecho_corregido=None, publicacion=None, tiempo=10):
        """No descarta silenciosamente hechos rechazados; registra motivo y autorización."""
        c = self._abrir(); s = c.estado()
        if not s['modelo_apertura']['fuente_c39']['modo_prueba']:
            from .enlace_pres import clave_fuente
            from .coordinador import _huella
            previo=s['hechos_pendientes'].get(clave)
            if not previo or previo['estado']!='pendiente': raise ValueError('Rechazo no pendiente')
            h=self._hecho_real(s,hecho_corregido,publicacion)
            original=previo['hecho']
            if clave_fuente(h)!=clave_fuente(original) or h['fuente_a']['datos_sha256']!=original['fuente_a']['datos_sha256']:
                raise ValueError('Conciliación debe preservar el mismo hecho de A')
            if any('fuente_a' in x and clave_fuente(x)==clave_fuente(h) for x in s['registro_hechos'].values()):
                raise ValueError('Fuente ya aplicada')
            if h['fecha']<s['modelo']['fuente_c39']['corte'] and not h['constancia_pres']['datos'].get('motivo_atraso'):
                raise ValueError('Conciliación atrasada requiere motivo acreditado')
            h['id'] += ':C:'+_huella(h['constancia_pres'])
            h=self._prevalidar_real(s,h)
            return _resumen_corrida(c.conciliar_rechazo(clave,motivo=motivo,gerente=actor,hecho_corregido=h,tiempo=tiempo))
        h = deepcopy(hecho_corregido)
        if h is not None and publicacion is not None:
            h['publicacion_c39'] = deepcopy(publicacion)
        r = self._abrir().conciliar_rechazo(clave, motivo=motivo, gerente=actor,
                                            hecho_corregido=h, tiempo=tiempo)
        return _resumen_corrida(r)

    def comprobar_vigencia(self, contenido, *, identidad=None, referencias_pendientes=None, plan=None):
        """El anfitrión consulta su fuente autorizada antes de decidir/ejecutar.
        Persiste el aviso, conserva la versión aprobada y no recalcula."""
        c=self._abrir(); s=c.estado(); f=s['modelo']['fuente_c39']
        if f['modo_prueba']: return dict(vigente=True,solo_prueba=True)
        from .contrato_a import leer_a_contenido
        from .enlace_pres import validar_identidad
        lectura=leer_a_contenido(contenido)
        if identidad is not None:
            i=validar_identidad(identidad,lectura['planeamiento'])
            if (i['empresa'],i['moneda'],i['ambito'],i['proveedor']) != (f['empresa'],f['moneda'],s['modelo_apertura']['pres_apertura']['ambito'],s['modelo_apertura']['pres_apertura']['proveedor']):
                raise ValueError('Publicación de otro ámbito o proveedor')
        elif f.get('identidad') or (lectura.get('empresa',{}).get('codigo'),lectura.get('moneda'))!=(f['empresa'],f['moneda']):
            raise ValueError('Publicación de otra empresa o moneda')
        h=_huella_fuente(sha256(contenido).hexdigest(),identidad)
        if plan is not None:
            if not isinstance(plan, dict):
                raise ValueError('PLAN de vigencia inválido')
            hp = _huella_publicacion(sha256(contenido).hexdigest(), plan, identidad)
            if hp != f['huella_publicacion']:
                c.marcar_publicacion(hp, es_plan=True)
        if h!=f.get('huella_fuente',f['sha256_archivo']):
            c.marcar_publicacion(h)
        if referencias_pendientes is not None:
            if not isinstance(referencias_pendientes,list): raise ValueError('Referencias de vigencia inválidas')
            c.marcar_hechos_fuente(referencias_pendientes)
        # No limpiar un aviso por volver a presentar una publicación antigua.
        actual=c.estado()
        return dict(vigente=not bool(actual.get('publicacion_pendiente') or actual.get('plan_publicacion_pendiente') or actual.get('hechos_fuente_pendientes')),huella_actual=h,
                    hechos_pendientes=actual.get('hechos_fuente_pendientes',[]),control_hechos=referencias_pendientes is not None,control_plan=plan is not None)

    def estado_sync(self):
        from .enlace_pres import resumen_conciliacion
        return resumen_conciliacion(self._abrir().estado())

    def plan_aprobado(self):
        """Salida externa: solo vigente, nunca ensayo, borrador ni obsoleto."""
        from .coordinador import _huella
        from .elegibilidad import motivos_snapshot, exigir
        from .vistas import _json_dato
        s=self._abrir().estado(); v=s.get('vigente'); m=s['modelo']
        if m.get('fixture_c39') or not v or s.get('borrador') or v['revision']!=s['revision'] or any(p['estado']=='pendiente' for p in s['hechos_pendientes'].values()):
            raise ValueError('No existe plan vigente exportable para ejecución externa')
        exigir(motivos_snapshot(s))
        c=next(x for x in s['corridas'] if x['id']==v['corrida'])
        if c['estado']!='Optimal' or _huella(c['resultado'])!=v['huella_resultado'] or _huella(c['modelo_resuelto'])!=c['huella_modelo']:
            raise ValueError('Plan sin huellas conciliadas')
        a=m['pres_apertura']; datos=_json_dato(dict(empresa=a['empresa'],moneda=a['moneda'],ambito=a['ambito'],
            proveedor=a['proveedor'],version={k:deepcopy(v[k]) for k in ('id','revision','estado','aprobador','aprobado_en','modo_aprobacion','version_a','programacion','programacion_fina','asignacion','ordenes_meta','tareas','flujos','lineas_pres','referencia_temporal','huella_resultado') if k in v},huella_publicacion=m['fuente_c39']['huella_publicacion'],
            huella_modelo=c['huella_modelo'],ejecutable_por_turno=_reserva_certificada(s),
            condicion='PROGRAMACION_POR_TURNO' if _reserva_certificada(s) else 'PROGRAMACION_AGREGADA_NO_AUTORIZA_TURNO'))
        return datos|{'sha256':_huella(datos)}

    def gerente(self):
        return vista_gerente(self._abrir().estado())

    def operario(self, recurso, turno):
        """Fixture visible para ensayo, pero nunca devuelve instrucciones ejecutables."""
        estado = self._abrir().estado()
        vista = vista_operario(estado, recurso, turno)
        if vista.get('solo_prueba'):
            vista['instrucciones'] = []
            vista['texto'] = 'Datos de prueba: no ejecutar instrucciones'
        elif vista['instrucciones'] and recurso in (estado.get('modelo') or {}).get('recursos_sin_identidad', []):
            vista['instrucciones'] = []
            vista['texto'] = 'Falta identificar recurso físico; consulta al gerente'
        elif vista['instrucciones'] and not _reserva_certificada(estado):
            vista['instrucciones'] = []
            vista['texto'] = 'Disponibilidad por turno sin certificar; consulta al gerente'
        return vista

    def excel(self, *, borrador=False):
        """Entrega XLSX en memoria; no acepta rutas del cliente ni ejecuta el solver."""
        out = BytesIO()
        exportar_version(self._abrir().estado(), out, borrador=borrador)
        return out.getvalue()

    def reintentar(self, *, tiempo=10):
        return _resumen_corrida(self._abrir().reintentar(tiempo=tiempo))


def _resumen_corrida(c):
    """No retorna matrices, publicaciones completas ni trazas del optimizador al UI."""
    salida = {k: c.get(k) for k in ('id', 'revision', 'estado', 'version_a')}
    if c.get('estado') == 'Abstencion':
        salida['motivos_abstencion'] = c.get('resultado', {}).get('motivos_abstencion', [])
    if c.get('estado') == 'Infeasible':
        salida['diagnostico'] = c.get('resultado', {}).get('diagnostico')
    if c.get('estado') != 'Optimal':
        salida['aviso'] = 'Programación no certificada. Revisar datos y disponibilidad de resolución.'
    return salida


def _reserva_certificada(estado):
    """La ruta de operación real exige calendario y reserva intraperíodo aprobados."""
    vigente = estado.get('vigente') or {}
    corrida = next((c for c in estado['corridas'] if c['id'] == vigente.get('corrida')), {})
    return bool(corrida.get('estado') == 'Optimal'
                and vigente.get('revision') == estado.get('revision')
                and not estado.get('borrador')
                and vigente.get('version_a') == estado.get('version_a')
                and vigente.get('referencia_temporal', {}).get('slots')
                and corrida.get('modelo_resuelto', {}).get('cercano', {}).get('duracion_slot_h')
                and corrida.get('resultado', {}).get('reserva_intraperiodo'))
