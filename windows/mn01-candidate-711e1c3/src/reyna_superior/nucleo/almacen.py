"""Almacén versionado del overlay (SQLite, solo biblioteca estándar).

Principios: nunca se borra ni sobrescribe una versión; editar, anular y revertir crean
una versión nueva con bitácora y huella (antes/después). Los registros REAL no se anulan
ni revierten desde el overlay; una rectificación exige motivo y conserva la versión previa.
Las tablas lógicas usan nomenclatura DBD (prefijos de tres letras); el almacén es una
extensión aislada y declarada como tal: no sustituye el libro DBD del candidato C0.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from typing import Callable

from .fechas import ahora_utc
from .huella import huella


def _json(datos) -> str:
    return json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
from .numeros import ErrorValidacion

CLASES_DATO = {"REAL", "SUPUESTO", "SINTETICO", "ESCENARIO", "PLAN", "CONFIGURACION"}

ESQUEMA_BASE = [
    """CREATE TABLE IF NOT EXISTS SUP_REGISTRO(
        tabla TEXT NOT NULL, emp TEXT NOT NULL, cod TEXT NOT NULL, ver INTEGER NOT NULL,
        estado TEXT NOT NULL, clase_dato TEXT NOT NULL, datos TEXT NOT NULL, huella TEXT NOT NULL,
        usr TEXT NOT NULL, ts TEXT NOT NULL, motivo TEXT,
        PRIMARY KEY(tabla, emp, cod, ver))""",
    """CREATE TABLE IF NOT EXISTS SUP_BITACORA(
        num INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, usr TEXT NOT NULL,
        accion TEXT NOT NULL, tabla TEXT, emp TEXT, cod TEXT, ver INTEGER,
        huella_ant TEXT, huella_nue TEXT, motivo TEXT)""",
    """CREATE TABLE IF NOT EXISTS SUP_SELLO(
        huella TEXT PRIMARY KEY, tipo TEXT NOT NULL, emp TEXT NOT NULL, ts TEXT NOT NULL,
        usr TEXT NOT NULL, contenido TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS IX_SUP_REG ON SUP_REGISTRO(tabla, emp, cod)",
    "CREATE INDEX IF NOT EXISTS IX_SUP_SELLO ON SUP_SELLO(tipo, emp)",
]


class Almacen:
    def __init__(self, ruta: str, reloj: Callable[[], str] | None = None):
        self.ruta = ruta
        self.reloj = reloj or ahora_utc
        self._lock = threading.RLock()
        self.con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        if ruta != ":memory:":
            self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA synchronous=FULL")
        for s in ESQUEMA_BASE:
            self.con.execute(s)

    def cerrar(self):
        with self._lock:
            self.con.close()

    def ejecutar_esquema(self, sentencias):
        with self._lock:
            for s in sentencias:
                self.con.execute(s)

    # ------------------------------------------------------------------ registros
    def _ultima(self, tabla, emp, cod):
        return self.con.execute(
            "SELECT * FROM SUP_REGISTRO WHERE tabla=? AND emp=? AND cod=? ORDER BY ver DESC LIMIT 1",
            (tabla, emp, cod)).fetchone()

    @staticmethod
    def _fila(r):
        if r is None:
            return None
        return {"tabla": r["tabla"], "emp": r["emp"], "cod": r["cod"], "ver": r["ver"],
                "estado": r["estado"], "clase_dato": r["clase_dato"], "datos": json.loads(r["datos"]),
                "huella": r["huella"], "usr": r["usr"], "ts": r["ts"], "motivo": r["motivo"]}

    def _insertar(self, tabla, emp, cod, ver, estado, clase, datos, usr, motivo, accion, ant):
        h = huella({"tabla": tabla, "emp": emp, "cod": cod, "datos": datos, "estado": estado, "clase": clase})
        ts = self.reloj()
        self.con.execute(
            "INSERT INTO SUP_REGISTRO(tabla,emp,cod,ver,estado,clase_dato,datos,huella,usr,ts,motivo) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (tabla, emp, cod, ver, estado, clase, _json(datos), h, usr, ts, motivo))
        self.con.execute(
            "INSERT INTO SUP_BITACORA(ts,usr,accion,tabla,emp,cod,ver,huella_ant,huella_nue,motivo) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (ts, usr, accion, tabla, emp, cod, ver, ant["huella"] if ant else None, h, motivo))
        return self._fila(self.con.execute(
            "SELECT * FROM SUP_REGISTRO WHERE tabla=? AND emp=? AND cod=? AND ver=?", (tabla, emp, cod, ver)).fetchone())

    def guardar(self, tabla, emp, cod, datos: dict, usr: str, motivo: str | None = None,
                clase_dato: str = "SUPUESTO", esperado_ver: int | None = None, rectificacion: bool = False):
        if clase_dato not in CLASES_DATO:
            raise ErrorValidacion("CLASE_DATO_INVALIDA", f"clase_dato {clase_dato}")
        with self._lock:
            self.con.execute("BEGIN IMMEDIATE")
            try:
                ant = self._ultima(tabla, emp, cod)
                ver_act = ant["ver"] if ant else 0
                if esperado_ver is not None and esperado_ver != ver_act:
                    raise ErrorValidacion("CONFLICTO_VERSION", f"versión vigente {ver_act}, se esperaba {esperado_ver}",
                                          vigente=ver_act)
                if ant is not None and ant["clase_dato"] == "REAL":
                    if not rectificacion or not motivo:
                        raise ErrorValidacion("REAL_PROTEGIDO", "registro REAL: solo rectificación con motivo, conservando la versión previa")
                if ant is not None and json.loads(ant["datos"]) == json.loads(_json(datos)) and ant["estado"] == "ACTIVO" \
                        and ant["clase_dato"] == clase_dato:
                    self.con.execute("COMMIT")
                    return self._fila(ant) | {"sin_cambio": True}
                fila = self._insertar(tabla, emp, cod, ver_act + 1, "ACTIVO", clase_dato, datos, usr, motivo,
                                      "RECTIFICAR" if rectificacion else ("CREAR" if not ant else "EDITAR"), ant)
                self.con.execute("COMMIT")
                return fila
            except BaseException:
                self.con.execute("ROLLBACK")
                raise

    def anular(self, tabla, emp, cod, usr, motivo):
        if not motivo:
            raise ErrorValidacion("MOTIVO_REQUERIDO", "anular exige motivo")
        with self._lock:
            self.con.execute("BEGIN IMMEDIATE")
            try:
                ant = self._ultima(tabla, emp, cod)
                if ant is None:
                    raise ErrorValidacion("NO_EXISTE", f"{tabla}/{emp}/{cod} no existe")
                if ant["clase_dato"] == "REAL":
                    raise ErrorValidacion("REAL_PROTEGIDO", "no se anula un registro REAL")
                if ant["estado"] == "ANULADO":
                    raise ErrorValidacion("YA_ANULADO", "registro ya anulado")
                fila = self._insertar(tabla, emp, cod, ant["ver"] + 1, "ANULADO", ant["clase_dato"],
                                      json.loads(ant["datos"]), usr, motivo, "ANULAR", ant)
                self.con.execute("COMMIT")
                return fila
            except BaseException:
                self.con.execute("ROLLBACK")
                raise

    def revertir(self, tabla, emp, cod, a_ver: int, usr, motivo):
        if not motivo:
            raise ErrorValidacion("MOTIVO_REQUERIDO", "revertir exige motivo")
        with self._lock:
            self.con.execute("BEGIN IMMEDIATE")
            try:
                ant = self._ultima(tabla, emp, cod)
                if ant is None:
                    raise ErrorValidacion("NO_EXISTE", f"{tabla}/{emp}/{cod} no existe")
                if ant["clase_dato"] == "REAL":
                    raise ErrorValidacion("REAL_PROTEGIDO", "no se revierte un registro REAL")
                obj = self.con.execute("SELECT * FROM SUP_REGISTRO WHERE tabla=? AND emp=? AND cod=? AND ver=?",
                                       (tabla, emp, cod, a_ver)).fetchone()
                if obj is None or obj["estado"] != "ACTIVO":
                    raise ErrorValidacion("VERSION_NO_REVERTIBLE", f"versión {a_ver} inexistente o anulada")
                fila = self._insertar(tabla, emp, cod, ant["ver"] + 1, "ACTIVO", obj["clase_dato"],
                                      json.loads(obj["datos"]), usr, f"{motivo} (revierte a v{a_ver})", "REVERTIR", ant)
                self.con.execute("COMMIT")
                return fila
            except BaseException:
                self.con.execute("ROLLBACK")
                raise

    def vigente(self, tabla, emp, cod, ts_hasta: str | None = None):
        with self._lock:
            if ts_hasta:
                r = self.con.execute(
                    "SELECT * FROM SUP_REGISTRO WHERE tabla=? AND emp=? AND cod=? AND ts<=? ORDER BY ver DESC LIMIT 1",
                    (tabla, emp, cod, ts_hasta)).fetchone()
            else:
                r = self._ultima(tabla, emp, cod)
        if r is None or r["estado"] != "ACTIVO":
            return None
        return self._fila(r)

    def listar(self, tabla, emp, incluir_anulados=False, ts_hasta: str | None = None):
        with self._lock:
            q = ("SELECT r.* FROM SUP_REGISTRO r JOIN (SELECT cod, MAX(ver) mv FROM SUP_REGISTRO "
                 "WHERE tabla=? AND emp=? {f} GROUP BY cod) u ON r.cod=u.cod AND r.ver=u.mv "
                 "WHERE r.tabla=? AND r.emp=? ORDER BY r.cod")
            if ts_hasta:
                rows = self.con.execute(q.format(f="AND ts<=?"), (tabla, emp, ts_hasta, tabla, emp)).fetchall()
            else:
                rows = self.con.execute(q.format(f=""), (tabla, emp, tabla, emp)).fetchall()
        out = [self._fila(r) for r in rows]
        return out if incluir_anulados else [x for x in out if x["estado"] == "ACTIVO"]

    def historial(self, tabla, emp, cod):
        with self._lock:
            rows = self.con.execute("SELECT * FROM SUP_REGISTRO WHERE tabla=? AND emp=? AND cod=? ORDER BY ver",
                                    (tabla, emp, cod)).fetchall()
        return [self._fila(r) for r in rows]

    def bitacora(self, emp=None, tabla=None, limite=500):
        cond, args = [], []
        if emp:
            cond.append("emp=?"); args.append(emp)
        if tabla:
            cond.append("tabla=?"); args.append(tabla)
        w = ("WHERE " + " AND ".join(cond)) if cond else ""
        with self._lock:
            rows = self.con.execute(f"SELECT * FROM SUP_BITACORA {w} ORDER BY num DESC LIMIT ?", (*args, limite)).fetchall()
        return [dict(r) for r in rows]

    def empresas(self):
        with self._lock:
            return [r[0] for r in self.con.execute("SELECT DISTINCT emp FROM SUP_REGISTRO ORDER BY emp")]

    # ------------------------------------------------------------------ sellos
    def sellar(self, tipo: str, emp: str, contenido, usr: str) -> str:
        h = huella({"tipo": tipo, "emp": emp, "contenido": contenido})
        with self._lock:
            if self.con.execute("SELECT 1 FROM SUP_SELLO WHERE huella=?", (h,)).fetchone() is None:
                self.con.execute("INSERT INTO SUP_SELLO(huella,tipo,emp,ts,usr,contenido) VALUES(?,?,?,?,?,?)",
                                 (h, tipo, emp, self.reloj(), usr, _json(contenido)))
                self.con.execute(
                    "INSERT INTO SUP_BITACORA(ts,usr,accion,tabla,emp,cod,ver,huella_ant,huella_nue,motivo) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (self.reloj(), usr, "SELLAR", "SUP_SELLO", emp, tipo, None, None, h, None))
        return h

    def leer_sello(self, h: str):
        with self._lock:
            r = self.con.execute("SELECT * FROM SUP_SELLO WHERE huella=?", (h,)).fetchone()
        if r is None:
            return None
        return {"huella": r["huella"], "tipo": r["tipo"], "emp": r["emp"], "ts": r["ts"], "usr": r["usr"],
                "contenido": json.loads(r["contenido"])}

    def sellos(self, tipo=None, emp=None, limite=200):
        cond, args = [], []
        if tipo:
            cond.append("tipo=?"); args.append(tipo)
        if emp:
            cond.append("emp=?"); args.append(emp)
        w = ("WHERE " + " AND ".join(cond)) if cond else ""
        with self._lock:
            rows = self.con.execute(f"SELECT huella,tipo,emp,ts,usr FROM SUP_SELLO {w} ORDER BY ts DESC LIMIT ?",
                                    (*args, limite)).fetchall()
        return [dict(r) for r in rows]
