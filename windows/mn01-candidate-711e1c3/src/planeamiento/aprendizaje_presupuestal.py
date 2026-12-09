"""Aprendizaje MN02: evidencia temporal y decisiones locales, sin cambiar K4.

La identidad y el actor los entrega el anfitrión. Este registro no constituye
una orden de producción ni una modificación de una versión presupuestaria.
"""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import os
import tempfile
from .persistencia import bloqueo_snapshot, ConflictoEstado


def _require(cond, msg):
    if not cond:
        raise ValueError(msg)


def _text(x):
    _require(isinstance(x, str) and 0 < len(x.strip()) <= 500, "Identificador inválido")
    return x


def _mes(x):
    _require(isinstance(x, str) and len(x) == 7, "Mes inválido")
    try:
        y, m = map(int, x.split("-"))
    except (ValueError, TypeError):
        raise ValueError("Mes inválido") from None
    _require(1 <= y <= 9999 and 1 <= m <= 12 and x == f"{y:04d}-{m:02d}", "Mes inválido")
    return y * 12 + m - 1


def _hash(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                             allow_nan=False).encode("utf-8")).hexdigest()


def _number(x):
    _require(type(x) in (float, int) and isfinite(x) and x >= 0, "Cantidad inválida")
    return float(x)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _metricas(real, pred):
    err = sum(abs(y - p) for y, p in zip(real, pred))
    total = sum(real)
    _require(isfinite(err) and isfinite(total), "Métrica no finita")
    wape = err / total if total else None
    _require(wape is None or isfinite(wape), "WAPE no finito")
    return dict(n=len(real), mae=err / len(real), wape=wape)


def evaluar(f):
    """30 meses de ajuste, seis de evaluación; los cuatro métodos son fijos."""
    from . import pronostico
    permitidos = {"regimen","solo_prueba","empresa","producto","unidad","fuente","corte","hasta","real","presupuesto"}
    _require(isinstance(f, dict) and (set(f) == permitidos or set(f) == permitidos | {"ambito"}), "Campos de evidencia inválidos")
    empresa, producto, unidad = (_text(f[k]) for k in ("empresa", "producto", "unidad"))
    _require(unidad == "u", "S20 requiere pedidos en unidades")
    _require(type(f["solo_prueba"]) is bool, "Falta régimen explícito")
    sintesis = "REAL_SINTETICO" if f["solo_prueba"] else "REAL_COTEJADO"
    _require(f["regimen"] == ("SINTETICO_AUTORIZADO" if f["solo_prueba"] else "REAL_COTEJADO"),
             "Régimen de evidencia incompatible")
    fuente = _text(f["fuente"])
    corte, hasta = _mes(f["corte"]), _mes(f["hasta"])
    _require(hasta >= corte + 6, "Holdout aún no observado")
    if not f["solo_prueba"]:
        _require(hasta <= _mes(_now()[:7]), "Cierre real futuro")
    rows = f["real"]
    _require(isinstance(rows, list) and len(rows) == 36, "Se requieren 36 meses")
    _require([_mes(r["mes"]) for r in rows] == list(range(corte - 29, corte + 7)), "Meses discontinuos")
    for i, r in enumerate(rows):
        _require(set(r) == {"mes","empresa","producto","unidad","sintesis","fuente","disponible","cantidad"}, "Campos de observación inválidos")
        _require((r["empresa"], r["producto"], r["unidad"], r["sintesis"]) == (empresa, producto, unidad, sintesis),
                 "Fila de otro ámbito, unidad o síntesis")
        _text(r["fuente"])
        _require(_mes(r["mes"]) <= _mes(r["disponible"]) <= (corte if i < 30 else hasta),
                 "Dato no disponible en su ventana")
    y = [_number(r["cantidad"]) for r in rows]
    b = f["presupuesto"]
    _require(set(b) == {"id","revision","empresa","producto","unidad","estado","publicado","fuente","filas"} and
             all(set(r) == {"mes","cantidad"} for r in b["filas"]), "Campos de presupuesto inválidos")
    _require((b["empresa"], b["producto"], b["unidad"], b["estado"]) ==
             (empresa, producto, unidad, "VIGENTE"), "Presupuesto de otro ámbito o no vigente al corte")
    _text(b["id"]); _text(b["fuente"])
    _require(type(b["revision"]) is int and b["revision"] >= 0, "Revisión presupuestaria inválida")
    _require(_mes(b["publicado"]) <= corte, "Presupuesto no ex ante")
    _require([_mes(r["mes"]) for r in b["filas"]] == list(range(corte + 1, corte + 7)), "Horizonte presupuesto")
    presupuesto = [_number(r["cantidad"]) for r in b["filas"]]
    entrenamiento = y[:30]
    _require(sum(x > 0 for x in entrenamiento) >= 6, "Historia de entrenamiento insuficiente")
    fit = pronostico.calibrar(entrenamiento)
    interno = pronostico.validar_temporal(entrenamiento)
    pred = [float(x) for x in pronostico.intervalos(fit)[1]]
    _require(len(pred) == 6 and all(isfinite(x) and x >= 0 for x in pred), "Predicción inválida")
    ps = dict(candidato=pred, ultimo=[y[29]] * 6, estacional=y[18:24], presupuesto=presupuesto)
    metricas = {k: _metricas(y[30:], v) for k, v in ps.items()}
    mejora = all(m["wape"] is not None for m in metricas.values()) and all(
        metricas["candidato"]["mae"] < metricas[k]["mae"] for k in ("ultimo", "estacional", "presupuesto"))
    return dict(estado="PROPONER" if mejora else "ABSTENER", autorizable=False,
                empresa=empresa, producto=producto, unidad=unidad, solo_prueba=f["solo_prueba"],
                fuente=fuente, corte=f["corte"], hasta=f["hasta"], metodo="RIDGE_AR1_S20",
                presupuesto_id=b["id"], presupuesto_revision=b["revision"], presupuesto_sha256=_hash(b),
                entrada_sha256=_hash(f), entrenamiento_sha256=_hash(rows[:30]),
                n_train=30, n_holdout=6, diagnostico_n=len(interno["filas"]),
                lambda_ridge=float(fit["lam"]), predicciones=ps, metricas=metricas,
                limite="Mejora estricta en MAE, WAPE definido; no garantiza mejora futura")


class Registro:
    """Log local de eventos con CAS, escritura atómica y hash encadenado.

    El hash detecta corrupción; no sustituye la autoridad del anfitrión ni
    constituye una firma frente al propietario del sistema de archivos.
    """
    def __init__(self, puente, contexto):
        empresa = _text(contexto["empresa"])
        prueba = contexto["solo_prueba"]
        _require(type(prueba) is bool, "Falta régimen")
        ambito = getattr(puente, "ambito", None)
        _require(prueba or (bool(ambito) and contexto.get("ambito") == ambito), "Ámbito real autenticado requerido")
        self.identidad = dict(empresa=empresa, solo_prueba=prueba, ambito=ambito or "ENSAYO:" + empresa)
        self.ruta = Path(puente.ruta).parent / "aprendizaje" / (_hash(self.identidad) + ".json")

    def estado(self):
        if not self.ruta.exists():
            return dict(schema=1, identidad=self.identidad, revision=0, eventos=[])
        d = json.loads(self.ruta.read_text(encoding="utf-8"))
        _require(d["schema"] == 1 and d["identidad"] == self.identidad and
                 type(d["revision"]) is int and d["revision"] == len(d["eventos"]), "Registro inválido")
        previo = None
        ids = set()
        for i, e in enumerate(d["eventos"], 1):
            _require(e["revision"] == i and e["previo"] == previo and e["id"] not in ids and
                     e["sha256"] == _hash({k: v for k, v in e.items() if k != "sha256"}), "Registro alterado")
            ids.add(e["id"])
            previo = e["sha256"]
        return d

    def _guardar(self, estado, evento):
        evento = dict(evento, revision=estado["revision"] + 1,
                      previo=estado["eventos"][-1]["sha256"] if estado["eventos"] else None)
        evento["sha256"] = _hash(evento)
        estado["eventos"].append(evento)
        estado["revision"] += 1
        raw = json.dumps(estado, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.ruta.parent, delete=False) as fd:
                tmp = Path(fd.name)
                fd.write(raw)
                fd.flush()
                os.fsync(fd.fileno())
            os.replace(tmp, self.ruta)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        return dict(revision=estado["revision"], evento=evento)

    def _base(self, revision, id):
        d = self.estado()
        if type(revision) is not int or revision != d["revision"]:
            raise ConflictoEstado("Revisión de aprendizaje desactualizada")
        _require(not any(e["id"] == id for e in d["eventos"]), "ID duplicado")
        return d

    def proponer(self, f, *, id, revision, actor):
        f = deepcopy(f)
        ev = evaluar(f)
        _require((ev["empresa"], ev["solo_prueba"]) ==
                 (self.identidad["empresa"], self.identidad["solo_prueba"]), "Ámbito incompatible")
        _require(ev["solo_prueba"] or f.get("ambito") == self.identidad["ambito"], "Ámbito real incompatible")
        with bloqueo_snapshot(self.ruta):
            d = self._base(revision, _text(id))
            return self._guardar(d, dict(id=id, tipo="EVALUACION", actor=_text(actor),
                                         registrado=_now(), evaluacion=ev, entrada=f))

    def decidir(self, *, id, revision, actor, propuesta, accion, desde, motivo):
        _text(id); _text(actor); _text(propuesta); _text(motivo)
        _require(accion in ("ADOPTAR", "NO_ADOPTAR", "REVERTIR"), "Decisión desconocida")
        m = _mes(desde)
        with bloqueo_snapshot(self.ruta):
            d = self._base(revision, id)
            e = next((x for x in d["eventos"] if x["id"] == propuesta), None)
            _require(e is not None, "Referencia desconocida")
            registrado = _now()
            _require(m > _mes(registrado[:7]), "Vigencia no prospectiva")
            if accion == "REVERTIR":
                _require(e["tipo"] == "ADOPTAR", "Reversa exige adopción")
                origen = next(x for x in d["eventos"] if x["id"] == e["propuesta"])
                ev = origen["evaluacion"]
                _require(_activa(d["eventos"], ev["producto"], ev["unidad"], desde) == e,
                         "Adopción no activa")
                _require(m > _mes(e["desde"]), "Reversa anterior a adopción")
            else:
                _require(e["tipo"] == "EVALUACION", "Referencia no es evaluación")
                ev = e["evaluacion"]
                _require(not any(x.get("propuesta") == propuesta and x["tipo"] in ("ADOPTAR", "NO_ADOPTAR")
                                 for x in d["eventos"]), "Evaluación ya decidida")
                if accion == "ADOPTAR":
                    _require(ev["estado"] == "PROPONER", "Evaluación no elegible")
                    _require(_activa(d["eventos"], ev["producto"], ev["unidad"], desde) is None,
                             "Existe adopción activa")
            _require(m > _mes(ev["hasta"]), "Vigencia anterior a evidencia")
            decisiones = [x for x in d["eventos"] if x["tipo"] in ("ADOPTAR", "NO_ADOPTAR", "REVERTIR")
                          and (x["producto"], x["unidad"]) == (ev["producto"], ev["unidad"])]
            _require(not decisiones or m > max(_mes(x["desde"]) for x in decisiones),
                     "Vigencia no creciente")
            return self._guardar(d, dict(id=id, tipo=accion, actor=actor, registrado=registrado,
                                         desde=desde, motivo=motivo, propuesta=propuesta,
                                         producto=ev["producto"], unidad=ev["unidad"],
                                         evidencia_sha256=ev["entrada_sha256"],
                                         presupuesto_id=ev["presupuesto_id"],
                                         presupuesto_revision=ev["presupuesto_revision"],
                                         presupuesto_sha256=ev["presupuesto_sha256"],
                                         metodo=ev["metodo"]))


def _activa(eventos, producto, unidad, corte):
    activo = None
    for e in eventos:
        if e["tipo"] not in ("ADOPTAR", "REVERTIR") or (e["producto"], e["unidad"]) != (producto, unidad):
            continue
        if _mes(e["desde"]) <= _mes(corte):
            activo = e if e["tipo"] == "ADOPTAR" else None
    return activo


def consultar_pronostico(puente, publicacion, resultado):
    """Consulta real del consumidor S20; el ridge existente no se recalibra con holdout."""
    if puente is None or getattr(puente, "ruta", None) is None:
        return resultado
    # Fuentes existentes sin ámbito real siguen siendo informativas.
    if not publicacion["solo_prueba"]:
        if not getattr(puente, "ambito", None):
            return resultado
        # El ámbito no proviene de una celda o del navegador sino del PuenteB.
        publicacion = dict(publicacion, ambito=puente.ambito)
    r = Registro(puente, publicacion)
    if not r.ruta.exists():
        return resultado
    d = r.estado()
    for p in resultado["productos"]:
        e = _activa(d["eventos"], p["producto"], "u", publicacion["corte"])
        if e:
            p["politica_aprendizaje"] = dict(id=e["id"], desde=e["desde"], metodo=e["metodo"],
                presupuesto_id=e["presupuesto_id"], presupuesto_revision=e["presupuesto_revision"],
                evidencia_sha256=e["evidencia_sha256"], solo_prueba=publicacion["solo_prueba"],
                seleccion_operativa=dict(p10=p["p10"], p50=p["p50"], p90=p["p90"]),
                autorizable=False)
    return resultado


def leer_ensayo_excel(raw, *, empresa, periodo):
    """Importación declarada por el dueño local: nunca acredita REAL ni autoridad."""
    from io import BytesIO
    from openpyxl import load_workbook
    _require(isinstance(raw, bytes), "Se requiere XLSX validado por anfitrión")
    w = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        _require(w.sheetnames == ["CONTROL", "OBSERVACIONES", "PRESUPUESTO"], "Hojas de ensayo inválidas")
        def leer(nombre, cab, n):
            h = w[nombre]
            _require(h.max_row == n+1 and h.max_column == len(cab), "Dimensiones de tabla inválidas")
            filas = list(h.iter_rows(min_row=1, max_row=n+1, min_col=1, max_col=len(cab)))
            _require(len(filas) == n+1 and all(len(r) == len(cab) for r in filas), "Tamaño de tabla inválido")
            _require(tuple(c.value for c in filas[0]) == cab, "Cabecera inválida")
            _require(not any(c.data_type == "f" for r in filas for c in r), "No se admiten fórmulas")
            return [dict(zip(cab, (c.value for c in r))) for r in filas[1:]]
        control = leer("CONTROL", ("producto","unidad","corte","hasta","presupuesto_id",
                                   "revision","publicado","estado","fuente"), 1)[0]
        _require(control["hasta"] == periodo, "Corte del anfitrión no coincide")
        producto, unidad = control["producto"], control["unidad"]
        fuente = _text(control["fuente"]) + "; XLSX declarado SHA256 " + sha256(raw).hexdigest()
        obs = leer("OBSERVACIONES", ("mes","disponible","cantidad","fuente"), 36)
        filas = leer("PRESUPUESTO", ("mes","cantidad"), 6)
        return dict(regimen="SINTETICO_AUTORIZADO", solo_prueba=True, empresa=empresa,
                    producto=producto, unidad=unidad, fuente=fuente,
                    corte=control["corte"], hasta=control["hasta"],
                    real=[dict(r, empresa=empresa, producto=producto, unidad=unidad, sintesis="REAL_SINTETICO") for r in obs],
                    presupuesto=dict(id=control["presupuesto_id"], revision=control["revision"],
                        empresa=empresa, producto=producto, unidad=unidad, estado=control["estado"],
                        publicado=control["publicado"], fuente=fuente, filas=filas))
    finally:
        w.close()
