"""Autoridad del host C0 para la extensión Superior.

La sesión local solo opera con empresas sintéticas identificadas. Para una empresa
DBD, el usuario debe autenticarse con las credenciales y permisos ya declarados en
el propio libro. Ningún token sintético del kit se carga en el servidor del producto.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import getpass
from types import SimpleNamespace

from reyna_superior.nucleo.autoridad import Actor


EMPRESAS_DEMO = ("SYN-METAL", "SYN-SERV", "SYN-CIRC")
PERMISOS_DEMO = frozenset({
    "LEER", "CALCULAR", "EXPORTAR", "AMB_EDITAR", "PERFIL_CALCULAR", "ING_EDITAR",
    "COTIZAR", "DECIDIR_PEDIDO", "CONOC_REGISTRAR", "DECIDIR", "MEDICION_CERRAR",
    "POL_PROPONER", "MODELO_EDITAR", "PRONOSTICAR", "SIMULAR", "PROPONER",
})

# Traducción conservadora de las acciones nuevas a los permisos A05 vigentes.
# Una decisión que pueda aprobar o rechazar exige ambos permisos del libro DBD.
MAPEO_PERMISOS = {
    "LEER": frozenset({"SEGUIMIENTO"}),
    "EXPORTAR": frozenset({"SEGUIMIENTO"}),
    "CALCULAR": frozenset({"CALIBRAR"}),
    "PERFIL_CALCULAR": frozenset({"CALIBRAR"}),
    "AMB_EDITAR": frozenset({"CAPTURAR"}),
    "ING_EDITAR": frozenset({"CAPTURAR"}),
    "ING_VALIDAR": frozenset({"APROBAR"}),
    "COTIZAR": frozenset({"CAPTURAR", "CALIBRAR"}),
    "DECIDIR_PEDIDO": frozenset({"APROBAR", "RECHAZAR"}),
    "CONOC_REGISTRAR": frozenset({"CAPTURAR"}),
    "DECIDIR": frozenset({"APROBAR", "RECHAZAR"}),
    "MEDICION_CERRAR": frozenset({"APROBAR"}),
    "POL_PROPONER": frozenset({"CAPTURAR"}),
    "POL_APROBAR": frozenset({"APROBAR"}),
    "MODELO_EDITAR": frozenset({"CAPTURAR"}),
    "PRONOSTICAR": frozenset({"CALIBRAR"}),
    "SIMULAR": frozenset({"CALIBRAR"}),
    "PROPONER": frozenset({"CAPTURAR"}),
    "APROBAR_PROPUESTA": frozenset({"APROBAR"}),
}

_PERMISOS_NATIVOS = ("CAPTURAR", "CALIBRAR", "SEGUIMIENTO", "APROBAR", "RECHAZAR", "REVERSAR")


class _Headers:
    def __init__(self, authorization: str):
        self.authorization = authorization

    def get_all(self, nombre, defecto=None):
        if nombre.lower() == "authorization":
            return [self.authorization]
        return defecto or []


class HostActorResolver:
    """Resuelve usuario local o usuario DBD sin confiar en autoridad del payload."""

    def __init__(self, server):
        self.server = server
        identidad = getpass.getuser().encode("utf-8", "replace")
        digest = hashlib.sha256(identidad).hexdigest()[:12].upper()
        self._demo = Actor(
            cod=f"LOCAL-{digest}", nombre="Usuario local · datos de demostración",
            empresas=EMPRESAS_DEMO, permisos=PERMISOS_DEMO, origen="HOST_LOCAL_DEMO",
        )

    @staticmethod
    def _authorization(token):
        if not isinstance(token, str) or not token or len(token) > 2048:
            return None
        if token.startswith("Basic "):
            try:
                base64.b64decode(token[6:], validate=True)
            except (ValueError, binascii.Error):
                return None
            return token
        if ":" not in token:
            return None
        usuario, clave = token.split(":", 1)
        if not usuario or not clave or len(usuario) > 100 or len(clave) > 512:
            return None
        raw = f"{usuario}:{clave}".encode("utf-8")
        return "Basic " + base64.b64encode(raw).decode("ascii")

    def _libros(self):
        from .calculo_local import libros
        from .libro_dbd import empresa
        encontrados = {}
        for clave, ruta in libros(self.server.store.root).items():
            try:
                codigo, _ = empresa(ruta)
            except Exception:
                continue
            if codigo:
                encontrados.setdefault(codigo, []).append(clave)
        # Una empresa con varios libros no tiene una fuente de autoridad única
        # para este contrato, que aún solo recibe EMP_COD. Se rechaza ese ámbito.
        return {codigo: claves[0] for codigo, claves in encontrados.items() if len(claves) == 1}

    def _actor_dbd(self, token, codigo_empresa=None):
        authorization = self._authorization(token)
        if authorization is None:
            return None
        libros = self._libros()
        candidatos = [(codigo_empresa, libros.get(codigo_empresa))] if codigo_empresa else sorted(libros.items())
        candidatos = [(cod, clave) for cod, clave in candidatos if clave]
        from .autoridad_aprendizaje import resolver

        permisos_por_empresa = {}
        usuario = None
        for cod, clave in candidatos:
            proxy = SimpleNamespace(
                headers=_Headers(authorization), client_address=("127.0.0.1", 0),
                server=SimpleNamespace(store=self.server.store),
            )
            autoridad = None
            for permiso in _PERMISOS_NATIVOS:
                try:
                    autoridad = resolver(proxy, clave, permiso)
                    break
                except PermissionError:
                    continue
            if autoridad is None:
                continue
            usuario = autoridad.usuario
            nativos = set(autoridad.permisos)
            permisos_por_empresa[cod] = frozenset(
                permiso for permiso, requeridos in MAPEO_PERMISOS.items() if requeridos <= nativos
            )

        if not permisos_por_empresa:
            return None
        empresas = tuple(sorted(permisos_por_empresa))
        if codigo_empresa:
            permisos = permisos_por_empresa.get(codigo_empresa, frozenset())
            if not permisos:
                return None
            empresas = (codigo_empresa,)
        else:
            # Sin empresa seleccionada solo se publica la lista; los permisos se
            # vuelven a resolver para la empresa concreta en cada solicitud.
            permisos = frozenset()
        return Actor(cod=usuario, nombre=usuario, empresas=empresas, permisos=permisos, origen="DBD")

    def resolver(self, token):
        if not token:
            return self._demo
        return self._actor_dbd(token)

    def resolver_contextual(self, token, emp=None, **_contexto):
        if not token:
            return self._demo if emp in (None, *EMPRESAS_DEMO) else None
        if not emp:
            return self._actor_dbd(token)
        return self._actor_dbd(token, emp)
