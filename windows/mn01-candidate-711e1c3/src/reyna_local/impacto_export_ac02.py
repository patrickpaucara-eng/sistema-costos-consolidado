"""Conecta AC02 al exportador nativo, sin escribir ni reseñar el contrato sellado."""
from html import escape
from .impacto_ac02 import evaluar, exigir

TIPOS_AC02 = ("informe", "presentacion", "proyeccion")
AVISO = ("AC02: escenario sintético condicionado; margen proyectado de la síntesis, "
         "no utilidad neta, caja o autorización. No sumar impactos anuales.")

def calcular(r, plan):
    from .contrato import validar
    from .exportar import _propuestas_profesionales
    try:
        errores = validar(r)
        exigir(not errores, "Contrato nativo inválido")
        propuestas, _ = _propuestas_profesionales(r)
        return evaluar(r, plan, [p["codigo"] for p in propuestas])
    except (KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise ValueError("Datos AC02 incompletos o inválidos: "+str(exc)) from None

def secciones(x):
    filas = []
    totales = []
    for esc, s in x["escenarios"].items():
        filas.extend(dict(escenario=esc, fuente=s["fuente"], **f) for f in s["filas"])
        totales.append(dict(escenario=esc, fuente=s["fuente"], **s["totales"]))
    ident = [dict(campo=k, valor=v) for k,v in x["identidad"].items()]
    ident.extend([dict(campo="huella_plan", valor=x["huella_plan"]),
                  dict(campo="fuente", valor=x["fuente"]),
                  dict(campo="estado", valor=x["estado"]),
                  dict(campo="base_metrica", valor=x["base_metrica"]),
                  dict(campo="caja / impuesto / VAN", valor="No estimable"),
                  dict(campo="aviso", valor=AVISO)])
    return [("AC02 Control",ident),("AC02 Totales",totales),("AC02 Mensual",filas),
            ("AC02 Plan",x["plan"]),("AC02 Detalle",x["detalle"])]

def _excel(ruta, x):
    from openpyxl import load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    from .exportar import _celda
    libro = load_workbook(ruta)
    try:
        for titulo, filas in secciones(x):
            hoja=libro.create_sheet(titulo)
            cols=list(filas[0]) if filas else []
            hoja.append(cols or ["Sin selección"])
            for celda in hoja[1]:
                celda.font=Font(bold=True,color="FFFFFF")
                celda.fill=PatternFill("solid",fgColor="173A4D")
            for f in filas:
                hoja.append([_celda(f.get(k)) for k in cols])
            hoja.freeze_panes="B2"
            if cols: hoja.auto_filter.ref=hoja.dimensions
            for i in range(2,hoja.max_row+1): hoja.row_dimensions[i].height=42 if titulo in ("AC02 Control","AC02 Plan") else 30
            for i,k in enumerate(cols,1):
                hoja.column_dimensions[get_column_letter(i)].width=36 if k in ("accion","fuente","valor","meta","indicador") else 21
                for c in list(hoja.columns)[i-1][1:]:
                    if type(c.value) in (int,float): c.number_format='#,##0.00;[Red](#,##0.00);–'
                    else: c.alignment=Alignment(wrap_text=True,vertical="top")
        libro.save(ruta)
    finally:
        libro.close()

def _fmt(v):
    return f"{v:,.2f}" if type(v) in (int,float) else str(v)

CAMPOS = ("periodo","margen_base","ahorro_bruto","implementacion","recurrente",
          "delta_margen","margen_alternativa")
TITULOS = ("Periodo","Margen base","Ahorro bruto","Implementación","Recurrente",
           "Variación","Margen alternativo")

def _word(ruta, x):
    from docx import Document
    doc=Document(ruta)
    from docx.enum.section import WD_SECTION, WD_ORIENT
    from docx.shared import Cm, Pt
    sec=doc.add_section(WD_SECTION.NEW_PAGE)
    if sec.page_width < sec.page_height:
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
    sec.orientation=WD_ORIENT.LANDSCAPE
    sec.left_margin=sec.right_margin=Cm(1.6)
    sec.top_margin=sec.bottom_margin=Cm(1.6)
    doc.add_heading("AC02 | Impacto económico a seis meses",1)
    doc.add_paragraph(AVISO)
    doc.add_paragraph("Fuente: "+x["fuente"]+" | Huella plan: "+x["huella_plan"])
    for i,(esc,s) in enumerate(x["escenarios"].items()):
        if i: doc.add_page_break()
        doc.add_heading(esc,2)
        doc.add_paragraph("Supuestos: "+s["fuente"])
        tabla=doc.add_table(rows=1,cols=len(CAMPOS));tabla.style="Table Grid"
        for c,t in zip(tabla.rows[0].cells,TITULOS): c.text=t
        for f in s["filas"]+[dict(periodo="Total",**s["totales"])]:
            for c,k in zip(tabla.add_row().cells,CAMPOS): c.text=_fmt(f[k])
    doc.add_page_break()
    doc.add_heading("Plan de implementación y medición",2)
    for p in x["plan"]:
        doc.add_paragraph(f'{p["id"]} · {p["responsable"]} · {p["inicio"]} → {p["medicion"]}')
        doc.add_paragraph(f'{p["accion"]} | KPI: {p["indicador"]} | Meta: {p["meta"]} | Fuente: {p["fuente"]}')
    doc.save(ruta)

def _html(ruta, x):
    def tabla(filas, campos, titulos):
        return "<table><thead><tr>"+"".join("<th>"+escape(t)+"</th>" for t in titulos)+"</tr></thead><tbody>"+"".join(
            "<tr>"+"".join("<td>"+escape(_fmt(f[k]))+"</td>" for k in campos)+"</tr>" for f in filas)+"</tbody></table>"
    partes=[]
    for esc,s in x["escenarios"].items():
        partes.append("<section><h1>AC02 | "+escape(esc)+"</h1><p>"+escape(AVISO)+"</p><p>"+escape(s["fuente"])+"</p>"+
            tabla(s["filas"]+[dict(periodo="Total",**s["totales"])],CAMPOS,TITULOS)+"</section>")
    campos=("id","responsable","accion","inicio","medicion","indicador","meta")
    partes.append("<section><h1>AC02 | Plan de implementación</h1><p>"+escape(x["fuente"])+"</p>"+
                  tabla(x["plan"],campos,campos)+"<p>Huella: "+escape(x["huella_plan"])+"</p></section>")
    original=ruta.read_text(encoding="utf-8")
    exigir(original.count("</body>")==1,"Presentación nativa inesperada")
    ruta.write_text(original.replace("</body>","".join(partes)+"</body>"),encoding="utf-8")

def exportar_con_plan(r, tipo, carpeta, plan, proyeccion_granular=None):
    """Reutiliza informes AC01. Genera una nueva copia; no toca salidas previas."""
    from .exportar import exportar
    exigir(tipo in TIPOS_AC02,"AC02 admite informe, presentación o proyección")
    x=calcular(r,plan)
    ruta=exportar(r,tipo,carpeta,proyeccion_granular=proyeccion_granular)
    try:
        {"informe":_word,"presentacion":_html,"proyeccion":_excel}[tipo](ruta,x)
    except Exception:
        ruta.unlink(missing_ok=True)
        raise
    return ruta


def main():
    import argparse, json
    from pathlib import Path
    from tempfile import TemporaryDirectory
    parser=argparse.ArgumentParser(description="REYNA AC02: ensayo incremental sobre resultado MN01")
    parser.add_argument("resultado",type=Path)
    parser.add_argument("plan",type=Path)
    parser.add_argument("destino",type=Path,help="Directorio nuevo; no sobrescribe")
    args=parser.parse_args()
    r=json.loads(args.resultado.read_text(encoding="utf-8"))
    p=json.loads(args.plan.read_text(encoding="utf-8"))
    x=calcular(r,p)
    destino=args.destino.resolve()
    exigir(not destino.exists(),"El destino ya existe")
    destino.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destino.parent) as tmp:
        d=Path(tmp)/"salida";d.mkdir()
        for t in TIPOS_AC02: exportar_con_plan(r,t,d,p)
        (d/"AC02_impacto.json").write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        exigir(not destino.exists(),"El destino ya existe")
        d.rename(destino)
    print(destino)

if __name__ == "__main__":
    main()
