"""Preparación offline de expedientes consultivos DT18.1.
No publica REAL, no concede permisos de venta, no autentica actores.
Ejecutar en proceso separado del servidor; el operador fija ruta y SHA al arrancar.
"""
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import os

from . import cargos_pedido_local as c
from .frontera_cargos import digest, canonical
from .calculo_local import huella_resultado
from .contrato import validar as validar_resultado
from .pedido import cotizar_componentes
from .libro_dbd import empresa as empresa_libro
import puerto_lectura as P


def leer(path):
    raw = Path(path).read_bytes()
    c.exigir(len(raw) <= 64 * 1024 * 1024, "Archivo demasiado grande.")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=c._pares, parse_constant=c._no_constante)


@contextmanager
def registro_temporal(path=None, pin=None):
    anteriores = {k: os.environ.get(k) for k in (c.ENV_ARCHIVO, c.ENV_PIN)}
    try:
        for k, v in ((c.ENV_ARCHIVO, path), (c.ENV_PIN, pin)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = str(v)
        yield
    finally:
        for k, v in anteriores.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def comprobar(libro, resultado, pedido):
    c.validar_solicitud(pedido)
    c.exigir(not validar_resultado(resultado), "Resultado no cumple contrato nativo.")
    c.exigir((resultado.get("sello") or {}).get("huella_resultado") == huella_resultado(resultado),
             "Huella de resultado ausente o alterada.")
    c.exigir(resultado["empresa"]["codigo"] == empresa_libro(libro)[0], "Empresa no concilia libro.")
    if pedido.get("periodo") not in (None, "", resultado["periodo_actual"]) or pedido.get("meses"):
        from .cargos_futuro import alcance
        return alcance(libro, resultado, pedido)
    return c.alcance(libro, resultado, pedido)


def borrador(libro, resultado, pedido, responsable, ahora=None, *, derivar=False, conjuntos=None, proyectar=False, tasas_declaradas=None):
    c.exigir(isinstance(responsable, str) and responsable.strip(), "Identifique responsable funcional declarado.")
    scope = comprobar(libro, resultado, pedido)
    futuro = scope["periodo"] != resultado["periodo_actual"]
    if futuro:
        # No se infieren importes históricos, cantidades ni tasas futuras.
        quotes = [{**scope, "id": i["id_linea"], "total": None,
                   "base_sin_cargos": None, "cargos": [], "desglose_completo": False,
                   "fuente_base": ""} for i in pedido["componentes"]]
    else:
        with registro_temporal():
            q = cotizar_componentes(libro, resultado, P.leer(libro, ["MEDIDA"])["MEDIDA"], pedido)
        c.exigir(q.get("costo_standalone_bruto") is not None, "No hay costo nativo de componentes.")
        quotes = [{**scope, "id": l["id_linea"], "total": c.centimos(l["importe"]),
                   "base_sin_cargos": None, "cargos": [], "desglose_completo": False,
                   "fuente_base": ""} for l in q["lineas"]]
    now = ahora or datetime.now(timezone.utc)
    c.exigir(len(quotes) == len(pedido["componentes"]), "Desglose nativo no concilia.")
    e = {"expediente": pedido[c.CAMPO], "emisor": responsable.strip(), "revision": "1",
         "alcance": scope, "desde": now.isoformat(), "hasta": (now + timedelta(days=1)).isoformat(),
         "fuente": "", "modo": "SOLO_CARGOS_INCLUIDOS",
         "desglose": {**scope, "modo": "DESGLOSE_STANDALONE", "cotizaciones": quotes, "grupos": [], "adicionales": []},
         "ocurrencias": []}
    draft = {"expediente": e, "solicitud_sha256": digest(pedido),
             "unidades": {x["id_linea"]: "" for x in pedido["componentes"]},
             "ejecuciones": {}, "plan": None}
    if futuro:
        from .cargos_futuro import SCHEMA
        alias = (resultado.get("costos_relevantes") or {}).get("aliases", {})
        draft["fuente_futura"] = {"schema": SCHEMA, "empresa": scope["empresa"],
            "periodo": scope["periodo"], "moneda": scope["moneda"], "version_base": scope["version"],
            "revision": e["revision"], "fuente": "", "base_excluye_cargos": False,
            "componentes": [{"id_linea": i["id_linea"],
                "codigo": alias.get(i.get("componente") or i.get("variante"), i.get("componente") or i.get("variante")),
                "cantidad": i["cantidad"], "unidad": "", "insumos": []} for i in pedido["componentes"]]}
    if conjuntos is not None:
        c.exigir(futuro, "Política de coproductos solo para escenario físico futuro.")
        draft["fuente_futura"]["conjuntos"]=conjuntos
    if derivar:
        c.exigir(futuro, "La derivación física de este borrador requiere un período futuro.")
        from .cargos_futuro import derivar_borrador
        derivar_borrador(libro, resultado, pedido, draft)
    if proyectar:
        c.exigir(futuro and derivar,"La proyección requiere derivar cantidades físicas.")
        from .ingenieria_pedido import completar_tasas
        completar_tasas(libro,resultado,pedido,draft["fuente_futura"],tasas_declaradas)
    return draft


def validar_y_sellado(libro, resultado, pedido, entrada):
    scope = comprobar(libro, resultado, pedido)
    campos = {"expediente", "solicitud_sha256", "unidades", "ejecuciones", "plan"}
    if scope["periodo"] != resultado["periodo_actual"]:
        campos.add("fuente_futura")
    c.exigir(isinstance(entrada, dict) and set(entrada) == campos, "Entrada de configuración inválida.")
    e = entrada["expediente"]
    c.exigir(isinstance(e, dict) and e.get("alcance") == scope and e.get("expediente") == pedido[c.CAMPO],
             "El expediente no corresponde a la solicitud y fuente.")
    c.exigir(entrada["solicitud_sha256"] == digest(pedido), "Solicitud modificada.")
    entry = {**entrada, "pin": {"emisor": e["emisor"], "revision": e["revision"], "alcance": scope, "sha256": digest(e)}}
    raw = canonical({"schema": "REYNA_CARGOS_LOCAL_v1", "expedientes": {e["expediente"]: entry}})
    pin = sha256(raw).hexdigest()
    with TemporaryDirectory() as folder:
        p = Path(folder) / "ensayo.json"; p.write_bytes(raw)
        with registro_temporal(p, pin):
            z = cotizar_componentes(libro, resultado, P.leer(libro, ["MEDIDA"])["MEDIDA"], pedido)
    c.exigir(z.get("cargos_incluidos", {}).get("estado") == "PRELIMINAR_FUENTE_COTEJADA",
             "Expediente rechazado: " + str(z.get("cargos_incluidos", {}).get("motivo", "sin conciliación")))
    c.exigir(z.get("estado") == "PRELIMINAR" and z.get("cotizacion_firme") is False and z.get("autorizable") is False,
             "Contrato preliminar incumplido.")
    return raw, pin, z


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("accion", choices=["borrador", "validar"])
    ap.add_argument("--libro", required=True); ap.add_argument("--resultado", required=True)
    ap.add_argument("--solicitud", required=True); ap.add_argument("--salida", required=True)
    ap.add_argument("--responsable"); ap.add_argument("--entrada")
    ap.add_argument("--confirmar-configuracion-local", action="store_true")
    ap.add_argument("--derivar-recetas", action="store_true", help="Derivar cantidades C39/ATR del libro; las tasas futuras siguen pendientes.")
    ap.add_argument("--politicas-conjuntas", help="JSON local con políticas de lote, inventario y reparto de coproductos.")
    ap.add_argument("--proyectar-tasas", action="store_true", help="Usar tasas DT17.3 del mismo libro y corte.")
    ap.add_argument("--tasas-declaradas", help="JSON de tasas de ingeniería explícitas donde DT17.3 se abstiene.")
    a = ap.parse_args(argv)
    try:
        r, p = leer(a.resultado), leer(a.solicitud)
        if a.accion == "borrador":
            z = borrador(a.libro, r, p, a.responsable, derivar=a.derivar_recetas, conjuntos=leer(a.politicas_conjuntas) if a.politicas_conjuntas else None, proyectar=a.proyectar_tasas, tasas_declaradas=leer(a.tasas_declaradas) if a.tasas_declaradas else None)
            raw = json.dumps(z, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8")
            info = {"estado": "BORRADOR_NO_VALIDADO", "nota": "Completar procedencia, unidades, desgloses, ocurrencias y ejecuciones; no instalar."}
        else:
            c.exigir(a.confirmar_configuracion_local and a.entrada, "Confirme la configuración funcional local.")
            raw, pin, z = validar_y_sellado(a.libro, r, p, leer(a.entrada))
            info = {"estado": "PRELIMINAR_CONFIG_LOCAL", "ruta": str(Path(a.salida).resolve()), "sha256": pin,
                    "bruto": z["costo_standalone_bruto"], "neto": z["costo_pedido"],
                    "nota": "Fije ruta y SHA como operador del proceso; no es aprobación de venta ni REAL."}
        # No reemplazar un registro existente, incluso si falla una validación.
        with Path(a.salida).open("xb") as f:
            f.write(raw)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print("RECHAZADO: " + str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
