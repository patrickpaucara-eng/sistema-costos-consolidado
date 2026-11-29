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
from .optimizador import optimizar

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

    def __init__(self, ruta, *, estado=None, modelo=None, version_a=None, adaptador=None, backend='pulp'):
        """Abre o inicializa el coordinador persistente."""
        self.ruta = Path(ruta)
        self._lock = RLock()
        self.adaptador = adaptador
        self.backend = backend
        if self.ruta.exists():
            data = json.loads(self.ruta.read_text(encoding='utf8'), object_hook=_decode)
            s = data['contenido']
            if _huella(s) != data['sha256']:
                raise ValueError('snapshot alterado o corrupto')
            self._s = s
        else:
            apertura = EstadoPlan(**estado or {}).estado()
            self._s = dict(revision=0, apertura=deepcopy(apertura), estado=apertura, orden_hechos=[],
                registro_hechos={}, rectificaciones=[], modelo_apertura=deepcopy(modelo),
                modelo_desactualizado=False, modelo=deepcopy(modelo), version_a=version_a, corridas=[],
                borrador=None, vigente=None, versiones=[], hechos_pendientes={})
            self._guardar(self._s)

    def _guardar(self, s):
        """Escribe el estado de forma atómica."""
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        raw = _bytes(dict(contenido=s, sha256=_huella(s)))
        tmp = None
        try:
            with NamedTemporaryFile(dir=self.ruta.parent, delete=False) as f:
                tmp = f.name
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
        self._guardar(s)
        self._s = s

    def estado(self):
        """Devuelve una copia aislada del estado."""
        with self._lock:
            return deepcopy(self._s)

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
            s['corridas'].append(c)
            self._commit(s)
            return r | {'corrida': self._resolver_pendiente(hecho, tiempo)}

    def _resolver_pendiente(self, hecho, tiempo):
        """Resuelve la corrida pendiente y propone una versión verificable."""
        s = self.estado()
        c = s['corridas'][-1]
        try:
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
            c['huella_modelo'] = _huella(modelo)
            c['modelo_resuelto'] = deepcopy(modelo)
            s['modelo'] = modelo
            s['modelo_desactualizado'] = False
            sol = optimizar(modelo, backend=self.backend, tiempo=tiempo)
            if sol['estado'] == 'Optimal' and 'contabilidad_proyectada' in modelo:
                from .estado_optimo import proyectar_optimo
                sol['estados_financieros'] = proyectar_optimo(sol, **modelo['contabilidad_proyectada'])
            c['resultado'] = sol
            c['estado'] = sol['estado']
            if sol['estado'] == 'Optimal' and (not any((x.get('estado',
                'pendiente') == 'pendiente' for x in s['hechos_pendientes'].values()))):
                version = f"V-{s['revision']}"
                lineas = None
                if 'fechas_periodos' in modelo:
                    from .proyeccion import vistas
                    lineas = vistas(sol, modelo['fechas_periodos'], version=version,
                        centro=modelo['centro_pres'], recurso=modelo['recurso_pres'])
                s['borrador'] = dict(id=version, revision=s['revision'],
                    anterior=s['vigente']['id'] if s['vigente'] else None, version_a=s['version_a'],
                    estado='borrador', corrida=c['id'], huella_resultado=_huella(sol),
                    programacion=sol['programacion'], programacion_fina=sol['programacion_fina'],
                    flujos=sol['flujos'], lineas_pres=lineas)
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
                'Infeasible', 'Sin certificado', 'Solución inválida', 'Error', 'Unbounded'):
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
            if hecho_corregido is not None:
                if not isinstance(hecho_corregido,
                    dict) or hecho_corregido.get('id') == p['hecho']['id'] or hecho_corregido.get('id') in s.get('registro_hechos', s['estado']['hechos']):
                    raise ValueError('corrección requiere identificador nuevo')
                e = EstadoPlan()
                e._s = deepcopy(s['estado'])
                r = e.registrar(hecho_corregido)
                if not r['aceptado']:
                    raise ValueError('corrección inválida: ' + str(r['errores']))
                s['estado'] = e.estado()
                s.setdefault('orden_hechos', []).append(hecho_corregido['id'])
                s.setdefault('registro_hechos', {})[hecho_corregido['id']] = deepcopy(hecho_corregido)
            else:
                # Sin cambio de hechos; reproducir el último hecho válido. No inventar evento.
                if not s.get('orden_hechos') or not s['corridas'] or s['corridas'][-1]['estado'] != 'Optimal':
                    raise ValueError('sin modelo previo certificado que reoptimizar')
                hecho_corregido = s['estado']['hechos'][s['orden_hechos'][-1]]
            p.update(estado='conciliado', motivo=motivo, aprobador=gerente,
                evento_resolucion=hecho_corregido['id'])
            s['revision'] += 1
            s['borrador'] = None
            c = dict(id=f"CORRIDA-{s['revision']}", revision=s['revision'], evento=hecho_corregido['id'],
                estado='pendiente', version_a=s['version_a'], huella_estado=_huella(s['estado']),
                modelo_base=deepcopy(s['modelo']), conciliacion=clave, reusar_modelo=descartar,
                reconstruir_modelo=s.get('modelo_desactualizado', False))
            s['corridas'].append(c)
            self._commit(s)
            return self._resolver_pendiente(hecho_corregido, tiempo)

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

    def aprobar(self, id_borrador, revision, gerente):
        """Confirma el borrador vigente para la revisión indicada."""
        with self._lock:
            s = self.estado()
            b = s['borrador']
            if any((x.get('estado', 'pendiente') == 'pendiente' for x in s['hechos_pendientes'].values())):
                raise ValueError('hechos por conciliar antes de aprobar')
            if not isinstance(gerente,
                str) or not gerente.strip() or b is None or (b['id'] != id_borrador) or (revision != s['revision']) or (b['revision'] != revision):
                raise ValueError('borrador obsoleto o aprobación K4 inválida')
            b['estado'] = 'vigente'
            b['aprobador'] = gerente
            if s['vigente']:
                anterior = deepcopy(s['vigente'])
                anterior['estado'] = 'sustituida'
                s.setdefault('versiones', []).append(anterior)
            s['vigente'] = b
            s['borrador'] = None
            self._commit(s)
            return deepcopy(b)
