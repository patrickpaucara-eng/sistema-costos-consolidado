"""Guía DBD y consulta inicial; no registra hechos ni modifica modelos."""
from . import libro_dbd as B
from .suficiencia import costeo_tradicional_inicial
from . import recetas_pedido as R
from . import atributos as A

RECETAS = (
    (R.HOJA_FAMILIA_PARAM, R.COLUMNAS_FAMILIA_PARAM, "Receta paramétrica: unidad, rango y coeficiente de ingeniería."),
    (R.HOJA_FAMILIA_ROL, R.COLUMNAS_FAMILIA_ROL, "Origen del dato: cliente, técnico o derivación declarada; opcional."),
    (A.HOJA_ATRIBUTO, A.COLUMNAS_ATRIBUTO, "Atributos: unidad, dominio y procedencia."),
    (A.HOJA_REGLA, A.COLUMNAS_REGLA, "Regla de ingeniería: término, coeficiente, origen y nota."),
    (A.HOJA_OBJETO_ATRIBUTO, A.COLUMNAS_OBJETO_ATRIBUTO, "Observaciones por objeto con origen."),
)
GUIA = (
    ("CONFIGURAR","EMPRESA",("EMP_COD","EMP_NOM","EMP_MON_FUN"),"código / moneda","Sin identidad no publicar otra empresa."),
    ("CONFIGURAR","RECURSO",("REC_COD","REC_TRE","REC_UNI"),"REC_UNI","Sin recurso y unidad no vincular consumo."),
    ("CONFIGURAR","CENTRO",("CEN_COD",),"código","Sin centro no separar costos por centro."),
    ("CONFIGURAR","ACTIVIDAD",("ACT_COD",),"código","Sin actividad no modelar costo por actividad."),
    ("CONFIGURAR","REGLA_REPARTO",("RRE_ORIGEN","RRE_CRIT","RRE_ETAPA"),"según CRITERIO","Sin regla no afirmar reparto ni dependencias."),
    ("ABC","OBJETO",("OBJ_NUM","OBJ_PRO","OBJ_CAN"),"unidad de producto","Sin cantidad no calcular unitario por objeto."),
    ("ABC","EVENTO",("EVE_NUM","EVE_PER"),"documento","Sin hecho del periodo no acreditar costo observado."),
    ("ABC","LINEA",("LIN_REC","LIN_EVE","LIN_CAN"),"REC_UNI","Sin consumo no acreditar trazabilidad física."),
    ("ABC","MEDIDA",("MED_CRIT","MED_NIVEL","MED_DEST","MED_CAN"),"CRI_UNI","Sin medición pertinente no afirmar base de reparto."),
    ("TRADICIONAL","LINEA",("LIN_REC","LIN_EVE"),"moneda funcional","Requiere costo agregado con fuente y criterio total positivo; presencia no prueba importe."),
    ("TRADICIONAL","MEDIDA",("MED_CRIT","MED_CAN"),"CRI_UNI","Sin criterio compatible no asignar pool por tasa única."),
    ("COTIZAR","PRODUCTO_PT",("PPT_PRO","PPT_REC","PPT_UPT"),"unidad de salida/producto","Sin salida declarada no inferir productores ni ratios."),
    ("COTIZAR","COMPONENTE",("CMP_PRO","CMP_REC","CMP_CAN_EST","CMP_MERMA"),"unidad de recurso / %","Sin receta de componente no estimar consumo ni merma."),
    ("COTIZAR","FAMILIA_PARAM",("FAM_COD","IND_COD","PAR_COD","PAR_UNIDAD"),"PAR_UNIDAD","Sin familia paramétrica usar alternativa manual o ingeniería autorizada."),
    ("COTIZAR","FAMILIA_REGLA",("FAM_COD","IND_COD","TERMINO","REG_ORIGEN"),"según atributo e inductor","Sin regla de atributos no afirmar receta aprendida."),
)

def ampliar_plantilla(wb, leeme):
    """Hojas de extensión existentes en los lectores, no esquema nuevo."""
    leeme.append(["Configuración: declara códigos, unidades, relaciones y reglas."])
    for nombre,cab,nota in RECETAS:
        if nombre not in wb.sheetnames:
            wb.create_sheet(nombre).append(cab)
        else:
            hoja=wb[nombre]
            if hoja.max_row>1:
                hoja.delete_rows(2,hoja.max_row-1)
        leeme.append([nombre,"Opcional",nota])
    for nombre in (R.HOJA_FAMILIA_PRED,"PRODUCTO_PT","COMPONENTE"):
        if nombre in wb.sheetnames and wb[nombre].max_row>1:
            wb[nombre].delete_rows(2,wb[nombre].max_row-1)
    for decision,hoja,campos,unidad,impacto in GUIA:
        leeme.append([hoja,decision,", ".join(campos)+" · "+unidad+" · "+impacto])
    leeme.append(["Fuente y periodo","REAL / presupuesto / supuesto / NA","Deja ausente en blanco; cero solo si observado. No registres presupuesto como hecho REAL."])

def guia_libro(libro, huella):
    """Presencia y procedencia física, no calidad ni autenticación del hecho."""
    nombres={"PERIODO","EVENTO","LINEA","MEDIDA","CRITERIO","REGLA_REPARTO",*(x[1] for x in GUIA)}
    t=B._tablas(libro, sorted(nombres), incluir_fila=True)
    def filas(n): return t.get(n,([],[]))[1]
    periodos=sorted({str(x["PER_COD"]) for x in filas("PERIODO") if x.get("PER_COD")})
    eventos={x.get("EVE_NUM"):str(x.get("EVE_PER")) for x in filas("EVENTO")}
    salida=[]
    for periodo in periodos:
        for decision,hoja,campos,unidad,impacto in GUIA:
            rr=filas(hoja)
            if hoja=="EVENTO": rr=[x for x in rr if str(x.get("EVE_PER"))==periodo]
            elif hoja=="LINEA": rr=[x for x in rr if eventos.get(x.get("LIN_EVE"))==periodo]
            elif hoja=="MEDIDA": rr=[x for x in rr if str(x.get("MED_PER"))==periodo]
            completos=[x for x in rr if all(x.get(k) not in (None,"") for k in campos)]
            ceros=sum(type(x.get(k)) in (int,float) and x[k]==0 for x in completos for k in campos)
            estado=("PRESENCIA_NO_AUDITADA" if completos and len(completos)==len(rr) else "PARCIAL" if completos else "NO_DISPONIBLE_EN_LIBRO")
            alcance="periodo" if hoja in ("EVENTO","LINEA","MEDIDA") else "catálogo global, no vigencia acreditada"
            salida.append(dict(periodo=periodo,decision=decision,dato=hoja+"."+(", ".join(campos)),
                unidad=unidad,estado=estado,filas=len(rr),filas_completas=len(completos),ceros_declarados=ceros,
                procedencia=f"Libro SHA-256 {huella}; {hoja}; {alcance}; {len(completos)}/{len(rr)} filas; {ceros} ceros declarados, no auditados.",
                impacto=impacto))
    from .modelo_t7 import requisitos_modelo
    salida.extend(requisitos_modelo(t, huella))
    return dict(periodos=periodos,requisitos=salida,publica=False,aviso="No imputa NA, supuesto ni cero.")

def consultar_tradicional(libro, caso):
    if not isinstance(caso,dict):
        raise ValueError("Declara el caso.")
    t=B._tablas(libro,["EMPRESA","PERIODO"])
    empresas=t.get("EMPRESA",([],[]))[1]
    if len(empresas)!=1:
        raise ValueError("Empresa ambigua.")
    emp=empresas[0]
    if str(emp.get("EMP_MON_FUN"))!="PEN":
        raise ValueError("La consulta tradicional existente usa S/; no convertir moneda sin fuente.")
    if caso.get("periodo") not in {str(x.get("PER_COD")) for x in t.get("PERIODO",([],[]))[1]}:
        raise ValueError("El periodo no pertenece a la empresa elegida.")
    resultado=costeo_tradicional_inicial(caso)
    return {**resultado,"empresa":str(emp["EMP_COD"]),"fuente_libro_sha256":B.huella(libro),
            "publicado":False,"autoriza_adopcion":False,"procedencia":"DATOS_DECLARADOS_NO_AUDITADOS; consulta, no hechos REAL."}

def _validar_ciclos_componentes(wb):
    """Anticipa el ciclo declarativo de K1 sin valorar ni exigir hechos."""
    from collections import defaultdict

    def filas(nombre):
        if nombre not in wb.sheetnames:
            return
        ws = wb[nombre]
        if hasattr(ws, "reset_dimensions"):
            ws.reset_dimensions()
        it = ws.iter_rows(values_only=True)
        cab = next(it, ())
        for f in it:
            if f and f[0] not in (None, ""):
                yield dict(zip(cab, f))

    rc = {str(r["REC_COD"]) for r in filas("RECURSO")
          if str(r.get("REC_COMP") or "").strip().upper() in ("S", "SI", "SÍ")}
    if not rc:
        return
    hace = defaultdict(set)
    for r in filas("PRODUCTO_PT"):
        if str(r.get("PPT_REC")) in rc:
            hace[str(r["PPT_REC"])].add(str(r["PPT_PRO"]))
    aristas = defaultdict(set)
    for r in filas("COMPONENTE"):
        if str(r.get("CMP_REC")) in rc:
            aristas[str(r["CMP_PRO"])].update(hace.get(str(r["CMP_REC"]), ()))

    # DFS iterativa: evita el límite de recursión en estructuras largas.
    terminados = set()
    for raiz in sorted(aristas):
        if raiz in terminados:
            continue
        ruta = [raiz]
        activos = {raiz: 0}
        pila = [iter(sorted(aristas[raiz]))]
        while pila:
            hijo = next(pila[-1], None)
            if hijo is None:
                nodo = ruta.pop()
                activos.pop(nodo)
                terminados.add(nodo)
                pila.pop()
            elif hijo in activos:
                ciclo = ruta[activos[hijo]:] + [hijo]
                raise ValueError("K1: la estructura de componentes tiene un ciclo: " + " → ".join(ciclo))
            elif hijo not in terminados:
                activos[hijo] = len(ruta)
                ruta.append(hijo)
                pila.append(iter(sorted(aristas.get(hijo, ()))))


def validar_recetas(libro):
    """Validación de declaraciones opcionales mediante lectores nativos; no inventa parámetros."""
    from openpyxl import load_workbook
    wb=load_workbook(libro, read_only=True, data_only=True)
    try:
        familias=R.leer_familias_de_libro(wb)
        A.leer_modelos(wb)
        _validar_ciclos_componentes(wb)
        for familia, modelo in familias.items():
            clientes={k for k,v in modelo["parametros"].items() if v.get("quien_sabe","cliente")=="cliente"}
            for codigo, derivacion in modelo.get("derivaciones",{}).items():
                if derivacion is None: continue
                if set(derivacion["coeficientes"])!=clientes:
                    raise ValueError(f"{familia}/{codigo}: derivación no coincide con parámetros de cliente")
                R._numero(derivacion.get("base"),f"Base derivada {codigo}")
                for k,v in derivacion["coeficientes"].items():
                    R._numero(v,f"Coeficiente derivado {codigo}/{k}")
    finally:
        wb.close()
