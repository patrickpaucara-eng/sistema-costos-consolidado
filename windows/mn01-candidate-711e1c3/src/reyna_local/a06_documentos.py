"""Exporta exclusivamente registros validados por el servidor."""
from io import BytesIO
from html import escape

def tablas(registro):
    r=registro["resultado"]; i=r["identidad"]; d=r["decision"]
    out=[("Identidad",[
      ["Campo","Valor"],["Naturaleza",r["naturaleza"]],["Empresa",i["empresa"]],
      ["Ámbito",i["empresa_id"]],["Corte",i["corte"]],["Moneda",i["moneda"]],
      ["Revisión",registro["revision"]],["Fuente declarada",r["fuente_declarada"]],
      ["Documento SHA256",r["documento_sha256"]],["Base SHA256",i["base"]],
      ["Estado",d["estado"]],["Motivo",d["motivo"]],
      ["Selección",", ".join(d["seleccion"] or [])],["Autorizable",False],["Alcance",r["nota"]]
    ])]
    out.append(("Comparación",[["Alternativa","Propuesta","Escenario","Delta margen","Delta resultado neto modelado","Delta caja","Delta flujo libre","CAPEX","Horas","Motivos"]]+
        [[a,v["propuesta"],n,s["delta_margen"],s["delta_neto"],s["delta_caja"],s["delta_flujo_libre"],s["capex"],s["horas"],"; ".join(s["motivos"])]
        for a,v in r["alternativas"].items() for n,s in v["escenarios"].items()]))
    out.append(("Decisión",[["Escenario","Selección","VAN parcial sin financiación","Inversión","Horas"]]+[
       [n,", ".join(v["proyectos"]),v["van"],v["inversion"],v["horas"]] for n,v in d["resultados"].items()]))
    def filas(data):
        keys=list(data[0]) if data else []
        return [keys]+[[x[k] for k in keys] for x in data] if keys else [["Sin datos"]]
    out.append(("Base",filas(r["base"])))
    out.append(("Riesgo nativo",filas(r["riesgo_nativo"])))
    if r["finanzas_publicadas"]:
        out.append(("Finanzas publicadas",filas(r["finanzas_publicadas"]["filas"])))
    for idx,(a,v) in enumerate(r["alternativas"].items(),1):
        for n,s in v["escenarios"].items():out.append((f"{idx:02d}-{n}",[["Alternativa",a],["Fuente",v["fuente"]]]+filas(s["filas"])))
    return out

def exportar_integral(registro,formato):
    ts=tablas(registro);b=BytesIO()
    if formato=="html":
        def tab(rows):
            return "<table>"+"".join("<tr>"+"".join("<td>"+escape("" if v is None else str(v))+"</td>" for v in f)+"</tr>" for f in rows)+"</table>"
        h="<!doctype html><html lang=es><meta charset=utf-8><title>REYNA A06</title><style>body{font:15px system-ui;color:#193941;padding:2rem}table{border-collapse:collapse}td{padding:.4rem;border:1px solid #aaa}section{overflow:auto;margin-bottom:2rem}</style><h1>REYNA A06 · Escenario no REAL</h1>"
        for n,rows in ts:h+="<section><h2>"+escape(n)+"</h2>"+tab(rows)+"</section>"
        return (h+"</html>").encode(),"text/html; charset=utf-8","a06-integral.html"
    if formato=="docx":
        from docx import Document
        doc=Document();doc.add_heading("REYNA A06 · Escenario no REAL",0)
        # Informe gerencial: resumen completo; el detalle matricial queda en XLSX/HTML.
        for n,rows in ts[:3]:
            doc.add_heading(n,level=1)
            t=doc.add_table(rows=0,cols=max(map(len,rows)));t.style="Table Grid"
            for f in rows:
                c=t.add_row().cells
                for j,v in enumerate(f):c[j].text="" if v is None else str(v)
        doc.add_paragraph("Detalle mensual, saldos y bandas: exportación Excel/HTML de la misma revisión.")
        doc.save(b);return b.getvalue(),"application/vnd.openxmlformats-officedocument.wordprocessingml.document","a06-integral.docx"
    from openpyxl import Workbook
    from openpyxl.styles import Font
    w=Workbook();w.remove(w.active)
    for n,rows in ts:
        h=w.create_sheet(n)
        for f in rows:
            h.append(f)
            for c in h[h.max_row]:
                if isinstance(c.value,str):c.data_type="s"
        h.freeze_panes="B2"
        for c in h[1]:c.font=Font(bold=True)
    w.save(b);return b.getvalue(),"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","a06-integral.xlsx"
