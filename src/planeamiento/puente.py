"""Frontera interna de integración A–B. Sin HTTP, autenticación ni lectura del motor A.
El anfitrión proporciona una publicación inmutable, PLAN y un actor autenticado.
"""
from copy import deepcopy
from datetime import date
from io import BytesIO
import json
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


def preparar_publicacion(contenido, plan, *, modo_prueba=False):
    """Modelo derivado de C39 y políticas B, con procedencia para reproducción."""
    if type(modo_prueba) is not bool:
        raise ValueError('modo_prueba debe ser booleano')
    if not isinstance(plan, dict) or 'fecha_corte' not in plan:
        raise ValueError('PLAN requiere fecha_corte explícita')
    _fecha(plan['fecha_corte'])
    lectura = leer_a_contenido(contenido, plan=plan)
    if not isinstance(lectura.get('modelo'), dict):
        raise ValueError('[SUPUESTO: falta C39] — no habilita planificación')
    if lectura['fixture'] and not modo_prueba:
        raise ValueError('Fixture C39 solo permitido en modo de prueba')
    empresa = lectura.get('empresa', {})
    identidad = empresa.get('codigo') if isinstance(empresa, dict) else None
    moneda = lectura.get('moneda')
    if not modo_prueba and not all(isinstance(x, str) and x.strip() for x in (identidad, moneda)):
        raise ValueError('La operación real requiere el contrato completo con empresa y moneda')
    if not modo_prueba and lectura['periodo'] != lectura['planeamiento']['periodo_base']:
        raise ValueError('Período de resultados A distinto del período base C39')
    modelo = lectura['modelo']
    modelo['fuente_c39'] = dict(empresa=identidad, moneda=moneda,
        sha256_archivo=lectura['sha256_archivo'], corte=plan['fecha_corte'],
        modo_prueba=modo_prueba)
    # Una planificación de prueba no se transforma en producción al abrirla otra vez.
    modelo['fixture_c39'] = modo_prueba or lectura['fixture']
    return modelo


def paquete_publicacion(contenido, plan, anterior):
    """Evidencia JSON inmutable asociada al hecho; no modifica el esquema C39."""
    if not isinstance(contenido, bytes):
        raise ValueError('Publicación en bytes requerida')
    if not isinstance(anterior, str) or not anterior:
        raise ValueError('Huella C39 anterior requerida')
    return dict(contrato_json=contenido.decode('utf-8'),
                plan=json.loads(json.dumps(plan, allow_nan=False)), anterior=anterior)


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
    nuevo = preparar_publicacion(datos['contrato_json'].encode('utf-8'), datos['plan'],
                                modo_prueba=fuente['modo_prueba'])
    actual = nuevo['fuente_c39']
    if (actual['empresa'], actual['moneda']) != (fuente['empresa'], fuente['moneda']):
        raise ValueError('Cambio de empresa o moneda en la misma sesión')
    if _fecha(hecho['fecha']) != actual['corte'] or actual['corte'] < fuente['corte']:
        raise ValueError('Corte de publicación no coincide con el hecho o retrocede')
    return nuevo


class PuenteB:
    """API interna propuesta para el servidor único. Un fichero por empresa/sesión."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)

    def _abrir(self):
        if not self.ruta.is_file():
            raise ValueError('Primero cargue una publicación C39 y PLAN')
        c = Coordinador(self.ruta, adaptador=adaptar_publicacion, backend='pulp')
        if 'fuente_c39' not in (c.estado()['modelo_apertura'] or {}):
            raise ValueError('Esta sesión no pertenece al puente C39')
        return c

    def cargar(self, contenido, plan, *, estado=None, modo_prueba=False):
        """Inicializa una sesión; nunca reemplaza una historia existente."""
        modelo = preparar_publicacion(contenido, plan, modo_prueba=modo_prueba)
        c = Coordinador(self.ruta, estado=estado, modelo=modelo,
                        version_a=modelo['c39_huella'], adaptador=adaptar_publicacion,
                        backend='pulp', crear_exclusivo=True)
        return dict(version_a=modelo['c39_huella'], modo_prueba=modo_prueba,
                    revision=c.estado()['revision'])

    def inicial(self, *, tiempo=10):
        return _resumen_corrida(self._abrir().planificar_inicial(tiempo=tiempo))

    def evento(self, hecho, *, publicacion=None, tiempo=10):
        """Registra el hecho incluso si el nuevo modelo no se puede certificar."""
        h = deepcopy(hecho)
        if 'publicacion_c39' in h:
            raise ValueError('Entregar publicación por el parámetro explícito')
        if publicacion is not None:
            h['publicacion_c39'] = deepcopy(publicacion)
        r = self._abrir().registrar(h, tiempo=tiempo)
        if 'corrida' in r:
            r['corrida'] = _resumen_corrida(r['corrida'])
        return r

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
            v = c.ajustar(id_version, revision, actor, fijaciones)
        return {k: v.get(k) for k in ('id', 'revision', 'estado', 'aprobador', 'aprobado_en')}

    def rectificar(self, original, hecho, *, publicacion, actor, motivo, tiempo=10):
        """Rectificación auditable, con publicación corregida y actor del anfitrión."""
        h = deepcopy(hecho)
        h['publicacion_c39'] = deepcopy(publicacion)
        r = self._abrir().rectificar(original, h, motivo=motivo, gerente=actor, tiempo=tiempo)
        return _resumen_corrida(r)

    def conciliar(self, clave, *, actor, motivo, hecho_corregido=None, publicacion=None, tiempo=10):
        """No descarta silenciosamente hechos rechazados; registra motivo y autorización."""
        h = deepcopy(hecho_corregido)
        if h is not None and publicacion is not None:
            h['publicacion_c39'] = deepcopy(publicacion)
        r = self._abrir().conciliar_rechazo(clave, motivo=motivo, gerente=actor,
                                            hecho_corregido=h, tiempo=tiempo)
        return _resumen_corrida(r)

    def gerente(self):
        return vista_gerente(self._abrir().estado())

    def operario(self, recurso, turno):
        """Fixture visible para ensayo, pero nunca devuelve instrucciones ejecutables."""
        estado = self._abrir().estado()
        vista = vista_operario(estado, recurso, turno)
        if vista.get('solo_prueba'):
            vista['instrucciones'] = []
            vista['texto'] = 'Datos de prueba: no ejecutar instrucciones'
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
