"""AC03/R3: transport logical native A06 revisions, never import executable SQLite.
Integrity, not authenticity. This adapter is intentionally limited to AC03's single
workspace key "empresa". Every revision is re-evaluated with the native engine.
"""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import hashlib, json, re, sqlite3

KEY = "empresa"
SCHEMA = "REYNA_AC03_A06_V1"
MAX_ROWS = 10000
MAX_BYTES = 64 * 1024 * 1024
TABLE = [("ambito","TEXT",1),("corte","TEXT",2),("revision","INTEGER",3),
         ("documento","TEXT",0),("digest","TEXT",0),("fecha","TEXT",0)]

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def strict_json(raw):
    def pairs(items):
        d = {}
        for k,v in items:
            need(k not in d, "JSON duplicado")
            d[k]=v
        return d
    def constant(x):
        raise ValueError("JSON no finito")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)

def canon(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False,
                      separators=(",",":")).encode("utf-8")

def digest(x):
    return hashlib.sha256(canon(x)).hexdigest()

def book_scope(a):
    b=Path(a["base"]).resolve()
    f=a["ficha"]
    book=Path(a["libro"])
    need(book.resolve()==b/"libros"/"empresa.xlsx" and not book.is_symlink()
         and not book.parent.is_symlink() and book.is_file(), "Libro AC03 inválido")
    sha=hashlib.sha256(book.read_bytes()).hexdigest()
    need(sha==f["sha256"],"Libro cambió")
    need(isinstance(f["codigo"],str) and f["codigo"],"Empresa ausente")
    return b, f["codigo"], sha

def _native():
    from reyna_local import a06_finanzas as A
    from reyna_local.calculo_local import verificar_sello
    from reyna_local.contrato import validar
    return A, verificar_sello, validar

def _publication(a,r,cut):
    A, verificar, validar = _native()
    root,company,book=book_scope(a)
    need(isinstance(r,dict) and r.get("sintesis")=="ESTIMADO" and
         r.get("periodo_actual")==cut and r.get("empresa",{}).get("codigo")==company
         and r.get("sello",{}).get("huella_libro")==book and cut in a["ficha"]["periodos"],
         "Publicación A06 de otro ámbito")
    need(not validar(r) and verificar(root,r).get("estado")=="VIGENTE",
         "Publicación A06 inválida o no vigente")
    ident=A.identidad(r,KEY)
    need(ident["empresa_id"]==KEY and ident["empresa"]==company and
         ident["corte"]==cut and ident["libro"]==book,"Identidad A06 divergente")
    return ident

def _verify(a,h):
    A,_,_=_native()
    _,company,book=book_scope(a)
    need(isinstance(h,dict) and set(h)=={"schema","empresa","libro","filas","publicaciones"}
         and h["schema"]==SCHEMA and h["empresa"]==company and h["libro"]==book,
         "Historial A06 incompatible")
    need(isinstance(h["filas"],list) and 0<len(h["filas"])<=MAX_ROWS and
         isinstance(h["publicaciones"],dict) and len(canon(h))<=MAX_BYTES,
         "Tamaño o estructura A06 inválido")
    revisions={}
    for row in h["filas"]:
        need(isinstance(row,dict) and set(row)=={"ambito","corte","revision","documento","digest","fecha"},
             "Fila A06 inválida")
        cut=row["corte"]; rev=row["revision"]; doc=row["documento"]
        need(row["ambito"]==KEY and isinstance(cut,str) and
             re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",cut) and cut in a["ficha"]["periodos"]
             and type(rev) is int and rev>0 and rev<=MAX_ROWS, "Ámbito/revisión A06 inválido")
        need(isinstance(doc,dict) and isinstance(row["digest"],str) and digest(doc)==row["digest"],
             "Documento A06 alterado")
        need(isinstance(row["fecha"],str) and len(row["fecha"])<=64,"Fecha inválida")
        try:
            dt=datetime.fromisoformat(row["fecha"])
            need(dt.tzinfo is not None and dt.utcoffset() is not None,"Fecha sin zona")
        except (ValueError,OverflowError) as exc:
            raise ValueError("Fecha A06 inválida") from exc
        revisions.setdefault(cut,[]).append(rev)
    need(set(revisions)==set(h["publicaciones"]), "Publicaciones A06 incompletas o sobrantes")
    for cut,revs in revisions.items():
        need(sorted(revs)==list(range(1,len(revs)+1)),"Revisiones A06 duplicadas o discontinuas")
    identities={cut:_publication(a,r,cut) for cut,r in h["publicaciones"].items()}
    for row in h["filas"]:
        cut=row["corte"];doc=row["documento"];ident=identities[cut]
        # Older incompatible projection cannot be revalidated by native consultar.
        # Fail closed instead of dropping history or silently revaluing it.
        need(doc.get("identidad")==ident,"Revisión A06 con base histórica no disponible")
        out=A.evaluar(h["publicaciones"][cut],KEY,doc)
        need(out.get("identidad")==ident and out.get("documento_sha256")==row["digest"]
             and out.get("autorizable") is False,"Evaluación A06 incompatible")
    return h

def extraer_historial(a):
    root,company,book=book_scope(a)
    path=root/"a06_escenarios.sqlite"
    need(not path.is_symlink(),"SQLite A06 no admitido")
    if not path.exists(): return None
    need(path.is_file() and path.stat().st_size<=MAX_BYTES,"Registro A06 inválido")
    # Read-only connection; native DB is never copied and WAL is read consistently.
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=10)) as con:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        need(con.execute("PRAGMA quick_check").fetchall()==[("ok",)],"SQLite A06 corrupto")
        table=con.execute("PRAGMA table_info(versiones)").fetchall()
        need([(r[1],r[2],r[5]) for r in table]==TABLE,"Esquema A06 incompatible")
        rows=con.execute("SELECT ambito,corte,revision,documento,digest,fecha FROM versiones "
                         "ORDER BY corte,revision LIMIT ?",(MAX_ROWS+1,)).fetchall()
        need(len(rows)<=MAX_ROWS,"Demasiadas revisiones A06")
    if not rows: return None
    files={}
    result=[]
    for key,cut,rev,doc,h,fecha in rows:
        need(key==KEY and isinstance(cut,str) and re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",cut),
             "Registro contiene ámbito ajeno")
        result.append(dict(ambito=key,corte=cut,revision=rev,documento=strict_json(doc),digest=h,fecha=fecha))
        if cut not in files:
            q=root/"resultados"/f"{KEY}_{cut}_ESTIMADO.json"
            need(q.is_file() and not q.is_symlink() and not q.parent.is_symlink()
                 and q.stat().st_size<=MAX_BYTES,"Proyección A06 archivada ausente")
            files[cut]=strict_json(q.read_bytes())
    return _verify(a,dict(schema=SCHEMA,empresa=company,libro=book,filas=result,publicaciones=files))

def restaurar_historial(a, resultado, h):
    """Only call in a NEW staged AC03 root, before _activar.
    Failed validation/writes never alter the live root; caller removes staged root.
    """
    if h is None: return
    A,_,_=_native()
    root,_,_=book_scope(a)
    target=root/"a06_escenarios.sqlite"
    need(not target.exists() and not target.is_symlink(),"No sobrescribir historial A06")
    _verify(a,h)  # no writes before complete validation
    pubs=root/"resultados"
    need(pubs.is_dir() and not pubs.is_symlink(),"Directorio de publicaciones inválido")
    if resultado.get("sintesis")=="ESTIMADO" and resultado.get("periodo_actual") in h["publicaciones"]:
        cut=resultado["periodo_actual"]
        need(_publication(a,resultado,cut)==_publication(a,h["publicaciones"][cut],cut),
             "Resultado ESTIMADO de sesión distinto del historial")
    for cut,r in h["publicaciones"].items():
        q=pubs/f"{KEY}_{cut}_ESTIMADO.json"
        if q.exists():
            need(not q.is_symlink() and resultado.get("sintesis")=="ESTIMADO"
                 and resultado.get("periodo_actual")==cut
                 and strict_json(q.read_bytes())==resultado,"Publicación previa inesperada")
        q.write_bytes(canon(r))
    # Native schema + native document format. One transaction for all rows.
    with closing(A._db(root)) as con:
        with con:
            con.execute("BEGIN IMMEDIATE")
            con.executemany("INSERT INTO versiones VALUES (?,?,?,?,?,?)",
                [(r["ambito"],r["corte"],r["revision"],A.canon(r["documento"]).decode(),
                  r["digest"],r["fecha"]) for r in h["filas"]])
            need(con.execute("PRAGMA quick_check").fetchall()==[("ok",)],"SQLite restaurado inválido")
    need(extraer_historial(a)==h,"Verificación posterior de historial divergente")
