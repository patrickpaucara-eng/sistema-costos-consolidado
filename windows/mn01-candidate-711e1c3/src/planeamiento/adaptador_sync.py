"""Adaptador de intercambio A/PRES C02.

Todo intercambio integrado exige el sobre tipado C02-1. Las sesiones antiguas
se leen desde su replay conservado, sin reinterpretarlas como intercambios nuevos.
"""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from hashlib import sha256

from .enlace_pres import AperturaPRES, FuenteA, FuenteExterna, HechoAcreditado


@dataclass(frozen=True)
class RespuestaC02:
    """Lectura tipada para un intercambio C02 validado por el receptor.

    `regimen="SINTETICO_AUTORIZADO"` se reserva a fixtures de prueba y requiere
    una referencia `ENSAYO:` explícita. No convierte datos sintéticos en hechos
    empresariales ni cambia el modo de operación de K7K.
    """

    version: str
    regimen: str
    autorizacion: str
    identidad: dict
    sha256_publicacion: str
    fuente: FuenteA | FuenteExterna
    plan: dict | None = None
    constancia: dict | None = None
    registro: dict | None = None
    referencias_pendientes: list | None = None


def _identidad_fuente(fuente):
    referencia = (fuente.identidad['referencia'] if isinstance(fuente, FuenteExterna)
                  else fuente.bloque['huella'])
    return dict(empresa=fuente.empresa, moneda=fuente.moneda, ambito=fuente.ambito,
                proveedor=fuente.proveedor, periodo=fuente.periodo, referencia=referencia)


def _validar_corte(fuente, plan):
    if not isinstance(plan, dict):
        raise ValueError('Respuesta C02 sin PLAN vigente')
    corte = plan.get('fecha_corte')
    if not isinstance(corte, str) or date.fromisoformat(corte).isoformat() != corte:
        raise ValueError('Respuesta C02 sin fecha de corte ISO')
    if fuente.periodo > corte[:7]:
        raise ValueError('Publicación C02 posterior al corte vigente')
    if isinstance(fuente, FuenteA):
        fuente.comprobar_corte(corte)
    return corte


def _validar_respuesta_c02(respuesta, accion, ref, *, puente, destino,
                           autorizaciones, autoridades):
    """Valida el sobre C02 y las políticas locales del receptor."""
    if not isinstance(respuesta, RespuestaC02):
        raise ValueError('Intercambio integrado requiere RespuestaC02-1')
    f = respuesta.fuente
    if respuesta.version != 'C02-1':
        raise ValueError('Versión de intercambio C02 no soportada')
    if not isinstance(f, (FuenteA, FuenteExterna)):
        raise ValueError('Fuente tipada C02 no autorizada')
    permitidas = autorizaciones.get(respuesta.regimen, frozenset())
    if respuesta.regimen not in ('REAL', 'SINTETICO_AUTORIZADO') or respuesta.regimen not in autorizaciones:
        raise ValueError('Régimen C02 no autorizado localmente')
    if not isinstance(respuesta.autorizacion, str) or respuesta.autorizacion not in permitidas:
        raise ValueError('Autorización C02 no permitida por la configuración local')
    if respuesta.regimen == 'SINTETICO_AUTORIZADO' and not respuesta.autorizacion.startswith('ENSAYO:'):
        raise ValueError('La evidencia sintética C02 requiere autorización ENSAYO:')
    if not isinstance(destino, dict) or set(destino) != {'empresa', 'moneda', 'ambito'}:
        raise ValueError('Destino C02 no configurado localmente')
    if puente.ambito is not None and puente.ambito != destino['ambito']:
        raise ValueError('Destino C02 no coincide con ámbito local')
    identidad = _identidad_fuente(f)
    if respuesta.identidad != identidad:
        raise ValueError('Identidad C02 no concilia con empresa, unidad y publicación')
    if any(identidad[k] != destino[k] for k in ('empresa', 'moneda', 'ambito')):
        raise ValueError('Publicación C02 dirigida a otra empresa/unidad')
    digest = sha256(f.contenido).hexdigest()
    if respuesta.sha256_publicacion != digest:
        raise ValueError('Procedencia C02 no concilia SHA-256 de la publicación')

    r = dict(fuente=f, identidad=deepcopy(identidad), contenido=f.contenido)
    for campo in ('plan', 'constancia', 'registro', 'referencias_pendientes'):
        valor = getattr(respuesta, campo)
        if valor is not None:
            r[campo] = deepcopy(valor)

    corte = _validar_corte(f, r['plan']) if accion != 'diagnostico' else None
    evidencia = dict(version=respuesta.version, regimen=respuesta.regimen,
                     autorizacion=respuesta.autorizacion, identidad=deepcopy(identidad),
                     sha256_publicacion=digest, fecha_corte=corte)

    if accion == 'vigencia':
        pendientes = r.get('referencias_pendientes')
        if not isinstance(pendientes, list):
            raise ValueError('Respuesta C02 sin referencias pendientes completas')
        for pendiente in pendientes:
            if (not isinstance(pendiente, dict)
                    or set(pendiente) != {'autoridad', 'clase', 'referencia'}
                    or autoridades.get(pendiente.get('clase')) != pendiente.get('autoridad')
                    or getattr(f, 'autoridades', {}).get(pendiente.get('clase')) != pendiente.get('autoridad')):
                raise ValueError('Referencia pendiente C02 sin autoridad vigente')
        evidencia['referencias_pendientes'] = deepcopy(pendientes)

    if accion in ('evento', 'rectificar', 'conciliar'):
        clase, referencia = ref['clase'], ref['referencia']
        autoridad = autoridades.get(clase)
        if not isinstance(autoridad, str) or not autoridad.strip():
            raise ValueError('Receptor C02 sin autoridad local para la clase de hecho')
        if getattr(f, 'autoridades', {}).get(clase) != autoridad:
            raise ValueError('Autoridad declarada por fuente no coincide con receptor C02')
        if isinstance(f, FuenteExterna):
            registro = r.get('registro')
            if not isinstance(registro, dict) or registro.get('autoridad') != autoridad:
                raise ValueError('Registro C02 sin autoridad autorizada')
        evidencia.update(clase=clase, referencia=referencia, autoridad=autoridad)

    return r, evidencia, identidad


class AdaptadorSincronizacion:
    def __init__(self, puente, lectura, *, otros=None, identidad_destino=None,
                 autorizaciones_c02=None, autoridades_c02=None):
        self.puente, self.lectura, self.otros = puente, lectura, otros
        self.identidad_destino = deepcopy(identidad_destino)
        self.autorizaciones_c02 = {
            k: frozenset(v) for k, v in (autorizaciones_c02 or {}).items()
        }
        self.autoridades_c02 = deepcopy(autoridades_c02 or {})

    def __call__(self, accion, datos):
        if accion not in ('diagnostico', 'cargar', 'vigencia', 'evento', 'rectificar', 'conciliar'):
            return self.otros(accion, datos) if self.otros else None
        # La solicitud contiene solamente referencia/clase; no datos primarios.
        ref = datos.get('hecho_corregido') if accion == 'conciliar' else datos.get('hecho')
        if accion in ('evento', 'rectificar', 'conciliar') and (
                not isinstance(ref, dict) or set(ref) != {'referencia', 'clase'}):
            raise ValueError('Se requiere referencia exacta de fuente autorizada')
        r, intercambio, identidad_c02 = _validar_respuesta_c02(
            self.lectura(accion, ref), accion, ref, puente=self.puente,
            destino=self.identidad_destino, autorizaciones=self.autorizaciones_c02,
            autoridades=self.autoridades_c02)
        if not isinstance(r, dict) or not isinstance(r.get('fuente'), (FuenteA, FuenteExterna)):
            raise ValueError('Fuente autorizada indisponible')
        f = r['fuente']
        meta = identidad_c02 if intercambio else getattr(f, 'identidad', None)
        if self.puente.ambito is not None and self.puente.ambito != f.ambito:
            raise ValueError('Fuente de otro ámbito')
        if accion in ('diagnostico', 'vigencia', 'cargar'):
            out = dict(contenido=f.contenido, identidad=meta)
            if intercambio:
                out['intercambio_c02'] = deepcopy(intercambio)
            if accion == 'vigencia':
                if not isinstance(r.get('referencias_pendientes'), list):
                    raise ValueError('Falta control de vigencia de hechos de todas las fuentes')
                out['referencias_pendientes'] = r['referencias_pendientes']
                if 'plan' in r:
                    out['plan'] = r['plan']
            if accion == 'cargar':
                apertura = f.apertura(r['plan'], r['constancia'])
                if intercambio:
                    ev = deepcopy(apertura.evidencia)
                    ev['intercambio_c02'] = deepcopy(intercambio)
                    apertura = AperturaPRES(apertura.estado, ev)
                out.update(plan=r['plan'], estado=apertura, modo_prueba=False)
            return out
        kw = dict(clase=ref['clase'], clave=ref['referencia'], constancia=r['constancia'])
        if isinstance(f, FuenteExterna):
            kw['registro'] = r['registro']
        hecho = f.hecho(r['plan'], self.puente._abrir().estado(), **kw)
        if intercambio:
            h = deepcopy(hecho.hecho)
            if h['fuente_a']['autoridad'] != intercambio['autoridad']:
                raise ValueError('Hecho C02 no concilia autoridad declarada')
            h['constancia_pres']['intercambio_c02'] = deepcopy(intercambio)
            hecho = HechoAcreditado(h, hecho.publicacion)
        return hecho
