"""N0/N9/N10: orquestación de hechos, corridas y confirmación K4.
Persistencia de demostración: snapshot transaccional de las entidades/vistas existentes,
no MCD físico aprobado. No usa internet, no notifica operarios.
El adaptador del contrato/impacto debe ser explícito: no se inventa una receta ni un costo.
"""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from threading import RLock
from tempfile import NamedTemporaryFile
import hashlib, json, os
from .eventos import EstadoPlan
from .persistencia import bloqueo_snapshot, ConflictoEstado
from .optimizador import optimizar
from .confirmacion import diferencias, politica_confirmacion, aprobacion_automatica, fecha_decision

def _encode(x):
    """Serializa valores decimales sin perder su representación."""
    if isinstance(x, Decimal):
        return {'$decimal_pres': str(x)}
    raise TypeError(type(x).__name__)

def _decode(x):
    """Reconstruye los valores decimales serializados."""
    if set(x) == {'$decimal_pres'}:
        return Decimal(x['$decimal_pres'])
    return x

def _bytes(x):
    """Genera una representación estable del snapshot."""
    return json.dumps(x, default=_encode, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
        allow_nan=False).encode()

def _huella(x):
    """Calcula la huella del contenido normalizado."""
    return hashlib.sha256(_bytes(x)).hexdigest()

class Coordinador:
    """Un escritor por fichero. Conserva hechos aunque la corrida falle; aprobación CAS.
    Requiere un adaptador confiable del estado real al modelo (C39/impacto explícito).
    No autoriza optimizar si no se aportó ese adaptador.
    """

    def __init__(self, ruta, *, estado=None, modelo=None, version_a=None, adaptador=None, backend='pulp', crear_exclusivo=False):
        """Abre o inicializa el coordinador persistente."""
        self.ruta = Path(ruta)
        self._lock = RLock()
        self.adaptador = adaptador
        self.backend = backend
        with bloqueo_snapshot(self.ruta):
            if self.ruta.exists():
                if crear_exclusivo:
                    raise ConflictoEstado('La sesión ya existe; no se reemplaza la historia')
                self._s = self._leer()
            else:
                apertura = EstadoPlan(**estado or {}).estado()
                self._s = dict(revision=0, apertura=deepcopy(apertura), estado=apertura,
                    orden_hechos=[], registro_hechos={}, rectificaciones=[],
                    modelo_apertura=deepcopy(modelo), modelo_desactualizado=False,
                    modelo=deepcopy(modelo), version_a=version_a, corridas=[],
                    borrador=None, vigente=None, versiones=[], hechos_pendientes={})
                self._guardar(self._s)

    def _leer(self):
        """Verifica el snapshot persistido antes de usarlo como preimagen."""
        if self.ruta.suffix.lower()=='.xlsx':
            from .persistencia import leer_snapshot_excel
            raw=leer_snapshot_excel(self.ruta)
        else:
            raw=self.ruta.read_bytes()
        data = json.loads(raw, object_hook=_decode)
        s = data['contenido']
        if _huella(s) != data['sha256']:
            raise ValueError('snapshot alterado o corrupto')
        return s

    def _guardar(self, s):
        """Escribe el estado de forma atómica."""
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        raw = _bytes(dict(contenido=s, sha256=_huella(s)))
        tmp = None
        try:
            with NamedTemporaryFile(dir=self.ruta.parent, delete=False) as f:
                tmp = f.name
                if self.ruta.suffix.lower()=='.xlsx':
                    from .persistencia import snapshot_excel
                    f.write(snapshot_excel(raw))
                else:
                    f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.ruta)
            tmp = None
            # Asegurar el rename en Linux; Windows no soporta fsync de directorio.
            if os.name != 'nt':
                fd = os.open(self.ruta.parent, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        finally:
            if tmp is not None:
                os.unlink(tmp)

    def _commit(self, s):
        """Persiste y publica el nuevo estado local."""
        with bloqueo_snapshot(self.ruta):
            if _huella(self._leer()) != _huella(self._s):
                raise ConflictoEstado('Estado actualizado por otra sesión; recargue antes de decidir')
            self._guardar(s)
            self._s = s

    def estado(self):
        """Devuelve una copia aislada del estado."""
        with self._lock:
            return deepcopy(self._s)

    def marcar_publicacion(self, huella, *, es_plan=False):
        """Invalida borradores, nunca la historia aprobada. CAS persistente."""
        with self._lock:
            s=self.estado()
            clave = 'plan_publicacion_pendiente' if es_plan else 'publicacion_pendiente'
            if s.get(clave)==huella: return
            s[clave]=huella
            if s.get('borrador'):
                s['versiones'].append(deepcopy(s['borrador'])|{'estado':'obsoleta_por_fuente'})
            s['borrador']=None
            self._commit(s)

    def marcar_hechos_fuente(self, referencias):
        """Conservar avisos no resueltos aunque una lectura posterior los omita."""
        from .enlace_pres import clave_fuente
        with self._lock:
            s=self.estado(); a=s['modelo_apertura']['pres_apertura']
            aplicados={clave_fuente(x)[2:] for x in s['registro_hechos'].values() if 'fuente_a' in x}
            claves={tuple(x) for x in s.get('hechos_fuente_pendientes',[])}
            for r in referencias:
                if not isinstance(r,dict) or set(r)!={'autoridad','clase','referencia'} or not all(isinstance(x,str) and x.strip() for x in r.values()) or a['autoridades'].get(r['clase'])!=r['autoridad']:
                    raise ValueError('Referencia de vigencia de fuente inválida o no autorizada')
                claves.add((r['autoridad'],r['clase'],r['referencia']))
            nuevas=[list(x) for x in sorted(claves-aplicados)]
            if nuevas==s.get('hechos_fuente_pendientes',[]): return
            s['hechos_fuente_pendientes']=nuevas
            if nuevas and s.get('borrador'):
                s['versiones'].append(deepcopy(s['borrador'])|{'estado':'obsoleta_por_fuente'})
                s['borrador']=None
            self._commit(s)

    def planificar_inicial(self, *, tiempo=10):
        """Primera corrida desde modelo explícito; no crea hecho ni autoriza K4."""
        with self._lock:
            s = self.estado()
            if s['corridas'] or s['revision'] or (not isinstance(s['modelo'], dict)):
                raise ValueError('ya existe corrida o falta modelo inicial')
            c = dict(id='CORRIDA-0', revision=0, evento=None, estado='pendiente', version_a=s['version_a'],
                huella_estado=_huella(s['estado']), modelo_base=deepcopy(s['modelo']), reusar_modelo=True)
            s['corridas'].append(c)
            self._commit(s)
            return self._resolver_pendiente(None, tiempo)

    def registrar(self, hecho, *, tiempo=10):
        """Registra un hecho y solicita la corrida asociada."""
        with self._lock:
            s = self.estado()
            e = EstadoPlan()
            e._s = deepcopy(s['estado'])
            ident = hecho.get('id') if isinstance(hecho, dict) else None
            previo = s.get('registro_hechos', {}).get(ident) if isinstance(ident, str) else None
            if previo is not None and ident not in s['estado']['hechos']:
                r = dict(aceptado=True, repetido=True, afectados=[],
                    recalcular=None) if previo == hecho else dict(aceptado=False,
                    errores=['id de hecho rectificado ya utilizado'], afectados=[], recalcular=None)
            else:
                r = e.registrar(hecho)
            if r.get('repetido'):
                return r
            if not r['aceptado']:
                # Hecho inválido no cambia cuentas, pero queda en evidencia para conciliación.
                ident = hecho.get('id') if isinstance(hecho, dict) else None
                if isinstance(ident, str) and ident:
                    key = ident + ':' + _huella(hecho)
                    if key not in s['hechos_pendientes']:
                        s['hechos_pendientes'][key] = dict(hecho=deepcopy(hecho), errores=r['errores'],
                            estado='pendiente')
                        s['borrador'] = None
                        self._commit(s)
                return r
            s['revision'] += 1
            s['estado'] = e.estado()
            s['borrador'] = None
            s.setdefault('orden_hechos', []).append(hecho['id'])
            s.setdefault('registro_hechos', {})[hecho['id']] = deepcopy(hecho)
            # Primero persistir el hecho. Un timeout o error del optimizador no lo revierte.
            c = dict(id=f"CORRIDA-{s['revision']}", revision=s['revision'], evento=hecho['id'],
                estado='pendiente', version_a=s['version_a'], huella_estado=_huella(s['estado']),
                modelo_base=deepcopy(s['modelo']), reconstruir_modelo=s.get('modelo_desactualizado', False))
            s['modelo_desactualizado'] = True
            s['corridas'].append(c)
            self._commit(s)
            return r | {'corrida': self._resolver_pendiente(hecho, tiempo)}

    def _modelo_corrida(self, s, c, hecho):
        """Reconstruye o adapta el modelo desde hechos y conserva lo comunicado."""
        if not s['version_a'] or (not c.get('reusar_modelo') and (not self.adaptador)):
            raise ValueError('falta adaptador explícito de hechos/C39 o versión A')
        if c.get('reconstruir_modelo'):
            e = EstadoPlan()
            e._s = deepcopy(s['apertura'])
            modelo = deepcopy(s['modelo_apertura'])
            for ident in s['orden_hechos']:
                h = s['estado']['hechos'][ident]
                r = e.registrar(h)
                if not r['aceptado']:
                    raise ValueError('replay de modelo no reproducible')
                modelo = self.adaptador(deepcopy(modelo), e.estado(), deepcopy(h))
                if not isinstance(modelo, dict):
                    raise ValueError('adaptador sin modelo válido en replay')
        else:
            modelo = deepcopy(c['modelo_base']) if c.get('reusar_modelo') else self.adaptador(deepcopy(c['modelo_base']), deepcopy(s['estado']), deepcopy(hecho))
        if not isinstance(modelo, dict):
            raise ValueError('adaptador sin modelo válido')
        if hecho and 'parametros_vigencia' in modelo:
            modelo['fecha_corte'] = hecho.get('fecha_corte_publicacion',hecho['fecha'])
        from .confirmacion import aplicar_comunicado
        from .politicas_vigencia import preparar_modelo
        modelo = aplicar_comunicado(preparar_modelo(modelo), s['vigente'])
        if 'red_cercana' in modelo and s['vigente']:
            from .reprogramacion_red import aplicar_red_vigente
            previa = next((x['modelo_resuelto'] for x in s['corridas'] if x['id']==s['vigente']['corrida']),None)
            modelo = aplicar_red_vigente(modelo, previa, s['vigente'])
        return modelo

    def _resolver_pendiente(self, hecho, tiempo):
        """Resuelve la corrida pendiente y propone una versión verificable."""
        s = self.estado()
        c = s['corridas'][-1]
        try:
            modelo = self._modelo_corrida(s, c, hecho)
            c['huella_modelo'] = _huella(modelo)
            c['modelo_resuelto'] = deepcopy(modelo)
            s['modelo'] = modelo
            if modelo.get('c39_huella'):
                s['version_a'] = modelo['c39_huella']
                c['version_a'] = s['version_a']
            s['modelo_desactualizado'] = False
            aviso=s.get('publicacion_pendiente')
            if aviso and aviso==modelo.get('fuente_c39',{}).get('huella_fuente',modelo.get('fuente_c39',{}).get('sha256_archivo')) and hecho and 'fuente_a' in hecho:
                s.pop('publicacion_pendiente',None)
            if (hecho and 'fuente_a' in hecho and s.get('plan_publicacion_pendiente')
                    and s['plan_publicacion_pendiente'] == modelo.get('fuente_c39',{}).get('huella_publicacion')):
                s.pop('plan_publicacion_pendiente',None)
            if hecho and 'fuente_a' in hecho and s.get('hechos_fuente_pendientes'):
                from .enlace_pres import clave_fuente
                s['hechos_fuente_pendientes']=[x for x in s['hechos_fuente_pendientes'] if tuple(x)!=clave_fuente(hecho)[2:]]
            evidencia = {}
            sol = optimizar(modelo, backend=self.backend, tiempo=tiempo, evidencia=evidencia)
            from .elegibilidad import motivos_resultado, motivos_estado_pres
            if sol['estado'] == 'Optimal':
                motivos = motivos_resultado(modelo, sol)+motivos_estado_pres(s)
                if motivos:
                    sol = dict(estado='Abstencion', motivos_abstencion=motivos, resultado_diagnostico=sol)
            if sol['estado'] == 'Optimal' and 'contabilidad_proyectada' in modelo:
                from .estado_optimo import proyectar_optimo
                sol['estados_financieros'] = proyectar_optimo(sol, **modelo['contabilidad_proyectada'])
            c['resultado'] = sol
            if evidencia and sol['estado']=='Optimal':
                c['vector_solver'] = evidencia
                c['huella_vector_solver'] = _huella(evidencia)
            c['estado'] = sol['estado']
            if sol['estado'] == 'Abstencion':
                c['motivo'] = '; '.join(sol.get('motivos_abstencion', ['Abstención económica']))
            pendientes = any(x.get('estado', 'pendiente') == 'pendiente'
                             for x in s['hechos_pendientes'].values())
            if sol['estado'] == 'Optimal' and pendientes:
                c['motivo'] = 'Solución no activable: existen hechos por conciliar'
            if sol['estado'] == 'Optimal' and not pendientes and not s.get('publicacion_pendiente') and not s.get('plan_publicacion_pendiente') and not s.get('hechos_fuente_pendientes'):
                s['borrador'] = self._propuesta(s, c, modelo, sol, hecho)
                politica = s['borrador']['politica_confirmacion']
                if aprobacion_automatica(politica, s['borrador'], s['vigente']):
                    self._activar(s, politica['autorizado_por'], modo='AUTO')
        except Exception as exc:
            if 'modelo_resuelto' not in c:
                s['modelo_desactualizado'] = True
            s['borrador'] = None
            c['estado'] = 'bloqueada'
            c['motivo'] = f'{type(exc).__name__}: {exc}'
        self._commit(s)
        return deepcopy(c)

    def reintentar(self, *, tiempo=10):
        """Repite la corrida sin volver a registrar el hecho."""
        with self._lock:
            s = self.estado()
            if not s['corridas'] or s['corridas'][-1]['estado'] not in ('pendiente', 'bloqueada', 'Límite',
                'Infeasible', 'Sin certificado', 'Solución inválida', 'Error', 'Unbounded',
                'Factible no óptima', 'Not Solved', 'Undefined'):
                raise ValueError('no hay corrida pendiente para reintentar')
            c = s['corridas'][-1]
            hecho = s['estado']['hechos'].get(c['evento'])
            # Reintento conserva revisión y evento, pero registra intento previo como evidencia.
            anterior = deepcopy(c)
            c['intentos'] = anterior.get('intentos',
                []) + [{k: v for k, v in anterior.items() if k != 'intentos'}]
            c['estado'] = 'pendiente'
            c.pop('motivo', None)
            c.pop('resultado', None)
            c.pop('modelo_resuelto', None)
            c.pop('huella_modelo', None)
            c.pop('vector_solver', None)
            c.pop('huella_vector_solver', None)
            self._commit(s)
            return self._resolver_pendiente(hecho, tiempo)

    def conciliar_rechazo(self, clave, *, motivo, gerente, hecho_corregido=None, tiempo=10):
        """Resuelve un rechazo, nunca borra el hecho original. Si se corrige, requiere
        ID externo nuevo; si se descarta, requiere motivo/gerente y nueva corrida.
        No altera un hecho ya contabilizado (requiere contrapartida de A).
        """
        with self._lock:
            s = self.estado()
            p = s['hechos_pendientes'].get(clave)
            if not p or p['estado'] != 'pendiente' or (not isinstance(motivo,
                str)) or (not motivo.strip()) or (not isinstance(gerente, str)) or (not gerente.strip()):
                raise ValueError('conciliación inválida')
            descartar = hecho_corregido is None
            if not descartar:
                self._aplicar_correccion_rechazo(s, p, hecho_corregido)
            else:
                # Sin cambio de hechos; reproducir el último hecho válido. No inventar evento.
                if not s['corridas'] or s['corridas'][-1]['estado'] != 'Optimal':
                    raise ValueError('sin modelo previo certificado que reoptimizar')
                hecho_corregido = s['estado']['hechos'][s['orden_hechos'][-1]] if s['orden_hechos'] else None
            evento_resolucion = hecho_corregido['id'] if hecho_corregido else None
            p.update(estado='conciliado', motivo=motivo, aprobador=gerente,
                evento_resolucion=evento_resolucion)
            s['revision'] += 1
            s['borrador'] = None
            c = dict(id=f"CORRIDA-{s['revision']}", revision=s['revision'], evento=evento_resolucion,
                estado='pendiente', version_a=s['version_a'], huella_estado=_huella(s['estado']),
                modelo_base=deepcopy(s['modelo']), conciliacion=clave, reusar_modelo=descartar,
                reconstruir_modelo=s.get('modelo_desactualizado', False))
            if not descartar:
                s['modelo_desactualizado'] = True
            s['corridas'].append(c)
            self._commit(s)
            return self._resolver_pendiente(hecho_corregido, tiempo)

    def _aplicar_correccion_rechazo(self, s, pendiente, hecho):
        """Conserva el rechazo y registra su corrección con identidad nueva."""
        if not isinstance(hecho, dict) or hecho.get('id') == pendiente['hecho']['id'] or hecho.get('id') in s.get('registro_hechos', s['estado']['hechos']):
            raise ValueError('corrección requiere identificador nuevo')
        e = EstadoPlan()
        e._s = deepcopy(s['estado'])
        r = e.registrar(hecho)
        if not r['aceptado']:
            raise ValueError('corrección inválida: ' + str(r['errores']))
        s['estado'] = e.estado()
        s.setdefault('orden_hechos', []).append(hecho['id'])
        s.setdefault('registro_hechos', {})[hecho['id']] = deepcopy(hecho)

    def rectificar(self, original, hecho, *, motivo, gerente, tiempo=10):
        """Corrección explícita de un dato de B, no asiento de reversión de A.
        Reproduce el historial efectivo en su posición original; si rompe un hecho
        posterior no modifica estado alguno. Conserva originales y versiones previas.
        """
        with self._lock:
            s = self.estado()
            if 'apertura' not in s or 'modelo_apertura' not in s:
                raise ValueError('snapshot sin apertura certificada')
            if original not in s['orden_hechos'] or not isinstance(hecho,
                dict) or (not isinstance(gerente, str)) or (not gerente.strip()) or (not isinstance(motivo,
                str)) or (not motivo.strip()):
                raise ValueError('rectificación inválida')
            ident = hecho.get('id')
            anterior = s['estado']['hechos'][original]
            if not isinstance(ident,
                str) or not ident or ident in s['registro_hechos'] or (hecho.get('tipo') != anterior['tipo']):
                raise ValueError('rectificación requiere ID nuevo y mismo tipo de hecho')
            orden = [ident if k == original else k for k in s['orden_hechos']]
            e = EstadoPlan()
            e._s = deepcopy(s['apertura'])
            for k in orden:
                h = hecho if k == ident else s['estado']['hechos'][k]
                r = e.registrar(h)
                if not r['aceptado'] or r.get('repetido'):
                    raise ValueError('rectificación rompe replay de ' + k + ': ' + str(r.get('errores')))
            s['revision'] += 1
            s['borrador'] = None
            s['orden_hechos'] = orden
            s['estado'] = e.estado()
            s['registro_hechos'][ident] = deepcopy(hecho)
            s['modelo_desactualizado'] = True
            s['rectificaciones'].append(dict(original=original, correccion=ident, motivo=motivo,
                gerente=gerente, revision=s['revision'], huella_original=_huella(anterior)))
            c = dict(id=f"CORRIDA-{s['revision']}", revision=s['revision'], evento=ident, estado='pendiente',
                version_a=s['version_a'], huella_estado=_huella(s['estado']),
                modelo_base=deepcopy(s['modelo']), reconstruir_modelo=True)
            s['corridas'].append(c)
            self._commit(s)
            return self._resolver_pendiente(hecho, tiempo)

    def verificar_replay(self):
        """Reproduce hechos aceptados en orden de recepción desde apertura inmutable."""
        with self._lock:
            s = self.estado()
            if 'apertura' not in s:
                raise ValueError('snapshot histórico sin apertura; no se puede certificar replay')
            e = EstadoPlan()
            e._s = deepcopy(s['apertura'])
            for k in s['orden_hechos']:
                r = e.registrar(s['estado']['hechos'][k])
                if not r['aceptado'] or r.get('repetido'):
                    raise ValueError('replay inconsistente: ' + k)
            if _huella(e.estado()) != _huella(s['estado']):
                raise ValueError('estado no reproduce los hechos')
            return True

    def _propuesta(self, s, c, modelo, sol, hecho):
        """Arma una vista del resultado certificado, sin emitir instrucciones."""
        version = f"V-{s['revision']}"
        from .proyeccion import vistas_modelo
        lineas = vistas_modelo(sol, modelo, version=version)
        b = dict(id=version, revision=s['revision'],
                 anterior=s['vigente']['id'] if s['vigente'] else None,
                 version_a=s['version_a'], estado='borrador', corrida=c['id'],
                 huella_resultado=_huella(sol), programacion=sol['programacion'],
                 programacion_fina=sol['programacion_fina'], asignacion=sol['asignacion'],
                 tareas=deepcopy(modelo.get('cercano', {}).get('tareas', [])),
                 ordenes_meta=[{k: deepcopy(o[k]) for k in ('id', 'producto', 'cantidad', 'entrega') if k in o} for o in modelo.get('ordenes', [])],
                 flujos=sol['flujos'], lineas_pres=lineas,
                 motivo={k: deepcopy(v) for k, v in hecho.items() if k != 'publicacion_c39'} if hecho else 'plan inicial',
                 politica_confirmacion=politica_confirmacion(modelo, hecho))
        from .calendario import referencia_temporal
        b['referencia_temporal'] = referencia_temporal(modelo)
        previa = (s['vigente'] or {}).get('referencia_temporal', {})
        b['requiere_revision_temporal'] = bool(s['vigente'] and any(
            previa.get(k) != v for k, v in b['referencia_temporal'].items()))
        from .confirmacion import revision_economica
        b['operacion_c39_real'] = bool(modelo.get('fuente_c39') and not modelo.get('fixture_c39'))
        previa_corrida = next((x for x in s['corridas'] if x['id'] == (s['vigente'] or {}).get('corrida')), None)
        b['requiere_revision_economica'] = b['operacion_c39_real'] and (bool(hecho and 'fuente_a' in hecho) or revision_economica(modelo, sol, previa_corrida))
        if 'red_cercana' in modelo:
            from .reprogramacion_red import tareas_red, cambio_economico_red
            b['red_integrada'] = True
            b['tareas'] = tareas_red(modelo)
            b['requiere_revision_economica'] = revision_economica(modelo, sol, previa_corrida) or cambio_economico_red(modelo, sol, previa_corrida)
        b['cambios'] = diferencias(s['vigente'], b)
        return b

    def _borrador_valido(self, s, id_borrador, revision, gerente):
        """Control CAS y hechos pendientes para cualquier decisión K4."""
        b = s['borrador']
        if any(x.get('estado', 'pendiente') == 'pendiente' for x in s['hechos_pendientes'].values()):
            raise ValueError('hechos por conciliar antes de aprobar')
        if (not isinstance(gerente, str) or not gerente.strip() or b is None
                or b['estado'] != 'borrador' or b['id'] != id_borrador or revision != s['revision'] or b['revision'] != revision):
            raise ValueError('borrador obsoleto o aprobación K4 inválida')
        return b

    def _activar(self, s, gerente, *, modo='MANUAL'):
        """Activa el único borrador certificado en una transacción del snapshot."""
        from .elegibilidad import exigir, motivos_snapshot
        exigir(motivos_snapshot(s))
        b = s['borrador']
        c = next((x for x in s['corridas'] if x['id'] == b.get('corrida')), None)
        if c and (c.get('huella_modelo') != _huella(c.get('modelo_resuelto'))
                  or b.get('huella_resultado') != _huella(c.get('resultado'))):
            raise ValueError('Borrador sin huellas conciliadas')
        b.update(estado='vigente', aprobador=gerente, aprobado_en=fecha_decision(),
                 modo_aprobacion=modo)
        if s['vigente']:
            anterior = deepcopy(s['vigente'])
            anterior['estado'] = 'sustituida'
            s.setdefault('versiones', []).append(anterior)
        s['vigente'] = b
        s['borrador'] = None
        return b

    def aprobar(self, id_borrador, revision, gerente):
        """Confirma el borrador vigente para la revisión indicada."""
        with self._lock:
            s = self.estado()
            self._borrador_valido(s, id_borrador, revision, gerente)
            b = self._activar(s, gerente)
            self._commit(s)
            return deepcopy(b)

    def rechazar(self, id_borrador, revision, gerente, motivo):
        """Archiva el rechazo y conserva lo vigente sin emitir otra instrucción."""
        with self._lock:
            s = self.estado()
            b = self._borrador_valido(s, id_borrador, revision, gerente)
            if not isinstance(motivo, str) or not motivo.strip():
                raise ValueError('motivo de rechazo requerido')
            b.update(estado='rechazada', rechazador=gerente, rechazado_en=fecha_decision(), motivo_rechazo=motivo)
            s.setdefault('versiones', []).append(b)
            s['borrador'] = None
            self._commit(s)
            return deepcopy(b)

    def ajustar(self, id_borrador, revision, gerente, fijaciones, *, tiempo=10, confirmar=True):
        """Reoptimiza las asignaciones solicitadas y activa solo si son factibles.
        Nunca fija caja, impuestos, costos ni otros valores contables.
        """
        with self._lock:
            s = self.estado()
            b = self._borrador_valido(s, id_borrador, revision, gerente)
            if not isinstance(fijaciones, dict) or not fijaciones:
                raise ValueError('se requieren asignaciones explícitas')
            if any(not isinstance(k, str) or not k.startswith(('z:', 'x:', 'fino:'))
                   or type(v) is not int or v not in (0, 1) for k, v in fijaciones.items()):
                raise ValueError('ajuste limitado a asignaciones binarias')
            from .elegibilidad import exigir, motivos_snapshot, motivos_resultado
            exigir(motivos_snapshot(s))
            modelo = s['modelo']
            evidencia = {}
            sol = optimizar(modelo, backend=self.backend, tiempo=tiempo, fijaciones=fijaciones, evidencia=evidencia)
            if sol['estado'] != 'Optimal':
                raise ValueError('ajuste no certificado: ' + sol['estado'])
            exigir(motivos_resultado(modelo, sol))
            if 'contabilidad_proyectada' in modelo:
                from .estado_optimo import proyectar_optimo
                sol['estados_financieros'] = proyectar_optimo(sol, **modelo['contabilidad_proyectada'])
            evento = next(x['evento'] for x in s['corridas'] if x['id'] == b['corrida'])
            hecho = s['estado']['hechos'].get(evento)
            b.update(estado='ajustada', ajustador=gerente, ajustado_en=fecha_decision())
            s.setdefault('versiones', []).append(b)
            s['revision'] += 1
            c = dict(id=f"CORRIDA-{s['revision']}", revision=s['revision'], evento=evento,
                     version_a=s['version_a'], estado='Optimal', huella_estado=_huella(s['estado']),
                     modelo_resuelto=deepcopy(modelo), huella_modelo=_huella(modelo),
                     resultado=sol, ajuste=deepcopy(fijaciones), anterior=b['corrida'])
            if evidencia:
                c['vector_solver'] = evidencia
                c['huella_vector_solver'] = _huella(evidencia)
            s['corridas'].append(c)
            s['borrador'] = self._propuesta(s, c, modelo, sol, hecho)
            nuevo = self._activar(s, gerente, modo='AJUSTE') if confirmar else s['borrador']
            self._commit(s)
            return deepcopy(nuevo)
