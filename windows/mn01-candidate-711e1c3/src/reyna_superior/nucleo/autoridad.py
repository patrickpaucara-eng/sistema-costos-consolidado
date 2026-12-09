"""Autoridad resuelta por el anfitrión (host), nunca por valores remitidos por el cliente.

El operador del servidor declara actores en un archivo de configuración del host
(token→actor, empresa, permisos TRX, origen). El cliente solo envía el token en la
cabecera ``X-Reyna-Token``. Cualquier campo de autoridad en el cuerpo (actor, usuario,
permiso, autorizado, aprobado_por, rol...) se rechaza: una sugerencia no es autorización.
En este overlay los actores de ensayo están rotulados ``origen=SINTETICO``; no acreditan
autoridad empresarial real ni N5 (PENDIENTE de productor de autoridad TRX del host C0).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .numeros import ErrorValidacion

CAMPOS_AUTORIDAD_PROHIBIDOS = {
    "actor", "usuario", "usr", "permiso", "permisos", "autorizado", "autorizacion", "aprobado",
    "aprobado_por", "rol", "perfil", "token", "decisor_id", "firma", "reloj", "ts_servidor",
}


@dataclass(frozen=True)
class Actor:
    cod: str
    nombre: str
    empresas: tuple
    permisos: frozenset
    origen: str = "SINTETICO"
    delegaciones: tuple = field(default_factory=tuple)

    def puede(self, permiso: str, emp: str | None = None) -> bool:
        if emp is not None and "*" not in self.empresas and emp not in self.empresas:
            return False
        return permiso in self.permisos or "*" in self.permisos

    def publico(self):
        return {"cod": self.cod, "nombre": self.nombre, "empresas": list(self.empresas),
                "permisos": sorted(self.permisos), "origen": self.origen}


class RegistroActores:
    def __init__(self, actores: dict[str, Actor] | None = None):
        self._por_token = dict(actores or {})

    @classmethod
    def desde_archivo(cls, ruta):
        with open(ruta, encoding="utf-8") as f:
            data = json.load(f)
        return cls.desde_dict(data)

    @classmethod
    def desde_dict(cls, data):
        actores = {}
        for tok, a in data.get("actores", {}).items():
            actores[tok] = Actor(cod=a["cod"], nombre=a.get("nombre", a["cod"]),
                                 empresas=tuple(a.get("empresas", [])),
                                 permisos=frozenset(a.get("permisos", [])),
                                 origen=a.get("origen", "SINTETICO"),
                                 delegaciones=tuple(a.get("delegaciones", [])))
        return cls(actores)

    def resolver(self, token: str | None) -> Actor | None:
        if not token:
            return None
        return self._por_token.get(token)


def rechazar_autoridad_en_cuerpo(body):
    """Busca recursivamente campos de autoridad en el payload del cliente."""
    def walk(o, ruta=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(k, str) and k.lower() in CAMPOS_AUTORIDAD_PROHIBIDOS:
                    raise ErrorValidacion("CAMPO_AUTORIDAD_NO_ADMITIDO",
                                          f"'{ruta + k}': la autoridad la resuelve el host, no el cliente",
                                          campo=ruta + k)
                walk(v, ruta + k + ".")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{ruta}[{i}].")
    walk(body)
