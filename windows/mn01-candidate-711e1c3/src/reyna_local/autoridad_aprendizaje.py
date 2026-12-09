"""Autoridad A05-2 sobre el catálogo DBD existente; solo servidor local.
No genera usuarios, contraseñas, permisos ni hechos empresariales.
"""
import base64
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from re import fullmatch

from .calculo_local import ruta_libro
from .store import content_bytes, load_data
from .motor_espejo import Motor, clave_cifrada

PERMISOS = {"CAPTURAR": "A05-CAP", "CALIBRAR": "A05-CAL", "SEGUIMIENTO": "A05-SEG",
            "APROBAR": "A05-APR", "RECHAZAR": "A05-REC", "REVERSAR": "A05-REV",
            "PB_CAPTURAR":"PB051-CAP", "PB_EVALUAR":"PB051-EVA",
            "PB_DECIDIR":"PB051-DEC", "PB_LEER":"PB051-LEE"}

def _credenciales(handler):
    # Solo la solicitud local explícita; no cookies, actor/rol del JSON, ni sesión global.
    valores = handler.headers.get_all("Authorization", [])
    if len(valores) != 1 or not valores[0].startswith("Basic ") or len(valores[0]) > 4096:
        raise PermissionError("Credenciales de aprendizaje requeridas")
    try:
        dato = base64.b64decode(valores[0][6:], validate=True).decode("utf-8")
        usuario, clave = dato.split(":", 1)
        if not usuario or not clave or len(usuario) > 100 or len(clave) > 512:
            raise ValueError()
    except (ValueError, UnicodeError):
        raise PermissionError("Credenciales inválidas") from None
    return usuario.upper(), clave

def resolver(handler, nombre, permiso):
    from .aprendizaje_v2 import Autoridad
    if permiso not in PERMISOS or not isinstance(nombre, str) or not fullmatch(r"[a-z0-9_]{1,60}", nombre):
        raise PermissionError("Acción o ámbito inválido")
    if handler.client_address[0] != "127.0.0.1":
        raise PermissionError("Autoridad local únicamente")
    usuario, clave = _credenciales(handler)
    try:
        root = Path(handler.server.store.root).resolve()
        ruta = ruta_libro(root, nombre)
        libro = ruta.resolve(strict=True)
        # Una demostración incluida en el producto no concede autoridad.
        if ruta.is_symlink() or ruta.parent.is_symlink() or not libro.is_relative_to(root):
            raise ValueError()
        raw = content_bytes(libro)
        T, _ = load_data(raw, {"USUARIO", "USUARIO_PERFIL", "PERFIL_TRX", "EMPRESA", "TRX"})
        for t, campos in {"USUARIO": ("USU_COD","USU_CLAVE","USU_PERFIL","USU_EMP"),
                          "EMPRESA": ("EMP_COD",), "TRX": ("TRX_COD",)}.items():
            if any(T[t]["h"].count(c) != 1 for c in campos):
                raise ValueError()
        if T["USUARIO"]["h"][:4]!=["USU_COD","USU_CLAVE","USU_PERFIL","USU_EMP"] or T["USUARIO_PERFIL"]["h"][:2]!=["UPE_USR","UPE_PERFIL"] or T["PERFIL_TRX"]["h"][:2]!=["PTX_PERFIL","PTX_TRX"]:
            raise ValueError()
        m = Motor.__new__(Motor)
        m.T = T
        users = [r for r in T["USUARIO"]["r"] if str(r[m.col("USUARIO","USU_COD")]).upper() == usuario]
        empresas = [str(r[m.col("EMPRESA","EMP_COD")]) for r in T["EMPRESA"]["r"]]
        if len(users) != 1 or len(empresas) != 1:
            raise ValueError()
        u = users[0]
        if u[m.col("USUARIO","USU_COD")] != usuario or u[m.col("USUARIO","USU_EMP")] != empresas[0]:
            raise ValueError()
        hash_ = u[m.col("USUARIO","USU_CLAVE")]
        if not isinstance(hash_, str) or not compare_digest(hash_, clave_cifrada(usuario, clave)):
            raise ValueError()
        codigos = [r[m.col("TRX","TRX_COD")] for r in T["TRX"]["r"]]
        grant = frozenset(k for k,v in PERMISOS.items() if codigos.count(v) == 1 and m.autorizado(usuario,v))
        if permiso not in grant:
            raise ValueError()
        return Autoridad(usuario,nombre,empresas[0],grant,"DBD:"+sha256(raw).hexdigest()+":"+PERMISOS[permiso])
    except Exception:
        # Fallo cerrado; ni contraseña ni contenido del libro en logs/respuestas.
        raise PermissionError("Autoridad DBD no acreditada para empresa y operación") from None
