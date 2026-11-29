"""N10: API interna de biblioteca MN02; adaptador explícito, sin afirmar C39.
No se permite reemplazar el modelo después de inicializar la sesión.
"""
from pathlib import Path
from .coordinador import Coordinador
from .eventos import TIPOS_EVENTO

def adaptar_demo(modelo, estado, hecho):
    """Escenario de prueba, no contrato A: los cobros/pagos ya ejecutados se
    reflejan en la apertura del horizonte. Solo soporta ese evento en este modo.
    No supone fechas de corte ni elimina cobros futuros automáticamente.
    """
    if hecho['tipo'] != TIPOS_EVENTO[3]:
        raise ValueError('[SUPUESTO: falta C39] impacto no definido para este hecho')
    if modelo.get('modo_impacto') != 'DEMO_CAJA_APERTURA':
        raise ValueError('impacto de caja requiere escenario explícito')
    modelo['caja_inicial'] = float(sum(estado['tesoreria'].values()))
    return modelo

class SesionPlaneamiento:

    def __init__(self, ruta, *, adaptador=None, backend='pulp'):
        """Abre una sesión de biblioteca, si ya existe."""
        self.ruta = Path(ruta)
        self.backend = backend
        self.adaptador = adaptador
        self.c = Coordinador(self.ruta, adaptador=adaptador, backend=backend) if self.ruta.exists() else None

    def cargar(self, d):
        """Valida e inicializa el modelo de planeamiento."""
        if self.c is not None:
            raise ValueError('sesión inicializada; no se reemplaza historia')
        from .validacion_datos import validar_datos
        validar_datos(d['datos'])
        if not isinstance(d.get('version_a'), str) or not d['version_a'].strip():
            raise ValueError('versión A requerida')
        self.c = Coordinador(self.ruta, estado=d.get('estado'), modelo=d['datos'], version_a=d['version_a'],
            adaptador=self.adaptador, backend=self.backend, crear_exclusivo=True)
        return dict(cargado=True, modo='snapshot local; [SUPUESTO: falta C39]')

    def cargar_xlsx(self, ruta, *, estado=None):
        """Inicializa una sesión desde el libro de intercambio."""
        from .plan_operativo import leer
        datos, meta, fuentes = leer(ruta)
        r = self.cargar(dict(datos=datos, version_a=meta['Version A'], estado=estado))
        # Procedencia queda en el modelo de corrida, no se cambia el C39.
        with self.c._lock:
            s = self.c.estado()
            s['modelo']['fuentes_entrada'] = fuentes
            s['modelo_apertura']['fuentes_entrada'] = fuentes
            self.c._commit(s)
        return r

    def procesar(self, ruta, d):
        """Despacha una operación de la sesión de planeamiento."""
        if ruta == 'cargar':
            return self.cargar(d)
        if self.c is None:
            raise ValueError('inicialice sesión')
        if ruta == 'estado':
            return self.c.estado()
        if ruta == 'inicial':
            return self.c.planificar_inicial()
        if ruta == 'evento':
            return self.c.registrar(d)
        if ruta == 'reintentar':
            return self.c.reintentar()
        if ruta == 'aprobar':
            return self.c.aprobar(d['id'], d['revision'], d['gerente'])
        if ruta == 'rechazar':
            return self.c.rechazar(d['id'], d['revision'], d['gerente'], d['motivo'])
        if ruta == 'ajustar':
            return self.c.ajustar(d['id'], d['revision'], d['gerente'], d['fijaciones'])
        if ruta == 'conciliar':
            return self.c.conciliar_rechazo(d['clave'], motivo=d['motivo'], gerente=d['gerente'],
                hecho_corregido=d.get('hecho_corregido'))
        if ruta == 'rectificar':
            return self.c.rectificar(d['original'], d['hecho'], motivo=d['motivo'], gerente=d['gerente'])
        if ruta == 'replay':
            return {'reproducible': self.c.verificar_replay()}
        raise LookupError('operación no encontrada')
