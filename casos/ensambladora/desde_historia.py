"""Convertir hechos neutrales v3/v4 a DBD; nunca abre verdad.json.
V4: recursos dedicados a actividad; solo recursos compartidos pasan por centro.
"""
import argparse
import calendar
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from openpyxl import load_workbook
import generar as G

ROOT=Path(__file__).resolve().parents[2]


def leer_historia(f):
    with ZipFile(f) as z:
        wb=load_workbook(BytesIO(z.read('historia.xlsx')),read_only=True,data_only=True)
    try:
        out={}
        for s in wb:
            it=iter(s.values); h=next(it); out[s.title]=[dict(zip(h,r)) for r in it if r[0] is not None]
        return out
    finally: wb.close()


def convertir(historia, salida, plantilla=ROOT/'casos/plantilla_dbd.xlsx'):
    t=leer_historia(historia); w=load_workbook(plantilla)
    directa=all('actividad' in x for x in t['PLANILLA'])
    if directa and not all('actividad' in x for x in t['RECURSOS_INDIRECTOS']): raise ValueError('Historia: granularidad directa incompleta')
    recursos_tarifa={}
    tablas='EMPRESA PERIODO OBJETO RECURSO EVENTO LINEA KARDEX REGLA_REPARTO CRITERIO MEDIDA CENTRO ACTIVIDAD VENTA CLIENTE COMPONENTE INV_PROCESO ASIGNACION EXISTENCIA KARDEX_SALDO PRODUCTO_PT TARIFA PARADA CAUSA_INEF'.split()
    for s in tablas:
        if w[s].max_row>1: w[s].delete_rows(2,w[s].max_row-1)
    cab={s:[c.value for c in w[s][1]] for s in tablas}
    def put(s,**d):
        w[s].append([d.get(c,G.EMP if c.endswith('_EMP') else None) for c in cab[s]])
    def rec(c,tre,uni,comp=None,comport=None): put('RECURSO',REC_COD=c,REC_DES=c,REC_TRE=tre,REC_UNI=uni,REC_COMP=comp,REC_ACTIVO='S',REC_COMPORT=comport)
    cri=set()
    def criterio(c,uni='h'):
        if c not in cri: put('CRITERIO',CRI_COD=c,CRI_DES=c,CRI_UNI=uni,CRI_ACTIVO='S'); cri.add(c)
    def regla(et,org,c):
        criterio(c); put('REGLA_REPARTO',RRE_ETAPA=et,RRE_ORIGEN=org,RRE_CRIT=c,RRE_DESDE=19000101,RRE_FUENTE='K7: criterio documentado, no verdad latente')
    def med(p,c,n,d,q):
        criterio(c); put('MEDIDA',MED_PER=p,MED_CRIT=c,MED_NIVEL=n,MED_DEST=d,MED_CAN=q)
    def ot(p,o): return G.ot_de(o,p)
    put('EMPRESA',EMP_COD=G.EMP,EMP_NOM='ENSAMBLADORA 36M SUPUESTO',EMP_MON_FUN='PEN')
    for c,(_,u,*_) in G.MATERIALES.items(): rec(c,'MAT_DIR',u,comport='V'); regla('P1',c,'CONSUMO')
    for c in G.COMPONENTES:
        r='CMP_'+c; rec(r,'PRODUCTO','u','S'); regla('P1',r,'CONSUMO'); put('PRODUCTO_PT',PPT_REC=r,PPT_PRO=c,PPT_UPT=1)
    for r,q,*_ in G.CONJUNTOS:
        rec(r,'PRODUCTO','u','S'); regla('P1',r,'CONSUMO'); put('PRODUCTO_PT',PPT_REC=r,PPT_PRO=G.PROCESO,PPT_UPT=q)
    for p,rs in G.ESTRUCTURA.items():
        for r,q,m in rs: put('COMPONENTE',CMP_PRO=p,CMP_REC=r,CMP_CAN_EST=q,CMP_MERMA=m)
    for tre in ('MAT_DIR','PRODUCTO'): put('ASIGNACION',ASI_TIPO='TRE',ASI_OBJ=tre,ASI_PROP='INV',ASI_ALG='ALG-PROM',ASI_DESDE=19000101)
    for c,_ in G.CENTROS:
        put('CENTRO',CEN_COD=c,CEN_TIPO='PRO',CEN_FUN='PRD',CEN_ORD=2,CEN_ACTIVO='S')
        regla('P4D',c,'USO_'+c)
        if not directa:
            for suf,comport in [('FIJA','F'),('EXTRA','V'),('EVENTUAL','V')]:
                r='MOD_'+c+'_'+suf; rec(r,'PERS_DIR','S/',comport=comport); regla('P2',r,'MOD_'+c)
    put('CENTRO',CEN_COD='ALM_ENS',CEN_TIPO='ALM',CEN_FUN='ALM',CEN_ORD=0,CEN_ACTIVO='S')
    centros={a:c for a,_,c,*_ in G.ACTIVIDADES}
    for a,des,*_ in G.ACTIVIDADES:
        put('ACTIVIDAD',ACT_COD=a,ACT_DES=des,ACT_UNI='h',ACT_NIVEL='O')
        for suf,(_,_,u) in G.SUFIJO.items(): criterio(a+'_'+suf,u)
        regla('P4C',a,a+'_H')
        if directa:
            for suf,comport in [('FIJA','F'),('EXTRA','V'),('EVENTUAL','V')]:
                r='MOD_'+a+'_'+suf; rec(r,'PERS_DIR','S/',comport=comport); regla('P2',r,'DIRECTO_'+a); recursos_tarifa[r]='MOD_'+a+'_FIJA'
            for r0 in sorted({x['recurso'] for x in t['RECURSOS_INDIRECTOS'] if x.get('actividad')==a}):
                for suf,comport in ([('BASE','F'),('VAR','V')] if r0=='ENERGIA' else [('', 'V' if r0=='CONSUMIBLES' else None)]):
                    r=r0+'_'+a+('_'+suf if suf else ''); rec(r,'INDIRECTO','S/',comport=comport); regla('P4A',r,'DIRECTO_'+a)
                    if r0=='ENERGIA' and suf=='VAR': recursos_tarifa[r]=r
    for r in sorted({x['recurso'] for x in t['RECURSOS_INDIRECTOS'] if not directa or not x.get('actividad')}):
        rec(r,'INDIRECTO','S/',comport='V' if r=='CONSUMIBLES' else None)
        if any(x['recurso']==r and not x['centro'] for x in t['RECURSOS_INDIRECTOS']): regla('P4A',r,'DIST_'+r)
    for cli in sorted({x[4] for x in G.PRODUCTOS.values()}): put('CLIENTE',CLI_COD=cli,CLI_NOM=cli,CLI_CANAL='DIRECTO')
    for c in sorted({x['causa'] for x in t['PARADAS']}): put('CAUSA_INEF',CIN_COD=c,CIN_DES=c,CIN_TIPO='INEF',CIN_DESTINO='PERDIDA')
    idx=defaultdict(list)
    for s,rs in t.items():
        for x in rs: idx[s,x['mes']].append(x)
    eid=0
    def evento(p,d,trx,o=None,c=None):
        nonlocal eid
        eid+=1; fec=int(p.replace('-','')+f'{d:02d}'); put('EVENTO',EVE_NUM=eid,EVE_TRX=trx,EVE_FEC=fec,EVE_PER=p,EVE_OBJ=o,EVE_CEN=c,EVE_MON='PEN',EVE_TC=1); return eid,fec
    def linea(e,i,r,q,m=None,cu=None): put('LINEA',LIN_EVE=e,LIN_NUM=i,LIN_REC=r,LIN_CAN=q,LIN_MTO=m,LIN_CU_DOC=cu,LIN_EXC=0)
    def kdx(e,i,p,f,trx,r,q,v=None): put('KARDEX',KDX_EVE=e,KDX_LIN=i,KDX_ALM='ALM_ENS',KDX_PER=p,KDX_FEC=f,KDX_TRX=trx,KDX_REC=r,KDX_CAN=q,KDX_VAL=v)
    copro={r for r,*_ in G.CONJUNTOS}; meses=sorted({x['mes'] for x in t['PRODUCCION']})
    parada=0
    for p in meses:
        y,m=map(int,p.split('-')); fin=calendar.monthrange(y,m)[1]; put('PERIODO',PER_COD=p,PER_INI=int(p.replace('-','')+'01'),PER_FIN=int(p.replace('-','')+str(fin)),PER_EST='A')
        produccion={x['objeto']:x for x in idx['PRODUCCION',p] if x['objeto'] not in copro}
        consumos=defaultdict(list)
        for x in idx['CONSUMO_MATERIAL',p]: consumos[x['objeto']].append(x)
        for x in idx['COMPRAS',p]:
            e,f=evento(p,3,'T14'); q=x['cantidad']; cu=x['precio_unitario']; val=round(q*cu,2)
            linea(e,1,x['material'],q,val,cu); kdx(e,1,p,f,'T14',x['material'],q,val)
        orden=[G.PROCESO,'RECUBRIMIENTO']+[x for x in G.COMPONENTES if x!='RECUBRIMIENTO']+list(G.PRODUCTOS)
        for o in orden:
            if o not in produccion: continue
            x=produccion[o]; ini=x['unidades_iniciadas']; ter=x['unidades_terminadas']; wip=x['unidades_en_proceso_cierre']; dia=8 if o in (G.PROCESO,'RECUBRIMIENTO') else 24 if o in G.PRODUCTOS else 15; termina=12 if dia==8 else 20 if dia==15 else fin
            tipo='PROCESO' if o in (G.PROCESO,'CARROCERIA_C') else G.tipo_ot(o)
            put('OBJETO',OBJ_NUM=ot(p,o),OBJ_PRO=o,OBJ_CAN=ini if tipo=='PROCESO' else ter,OBJ_EST='T',OBJ_TIPO=tipo,OBJ_FEC_TER=int(p.replace('-','')+f'{termina:02d}'))
            if wip:
                for el in ('MD','PD','CIF'): put('INV_PROCESO',IPR_PER=p,IPR_OBJ=ot(p,o),IPR_ELE=el,IPR_CAN=wip,IPR_AVA=1 if el=='MD' else x['avance'],IPR_VAL=0)
            if consumos[o]:
                e,f=evento(p,dia,'T15',ot(p,o))
                for i,c in enumerate(consumos[o],1):
                    r=c['material_o_componente']; q=c['cantidad_real']; linea(e,i,r,q); kdx(e,i,p,f,'T15',r,-q)
            if o not in G.PRODUCTOS and ter:
                sal=[(r,ter*q) for r,q,*_ in G.CONJUNTOS] if o==G.PROCESO else [('CMP_'+o,ter)]
                e,f=evento(p,termina,'T18',ot(p,o))
                for i,(r,q) in enumerate(sal,1): linea(e,i,r,q,0,0); kdx(e,i,p,f,'T18',r,q,0)
        for r,_,v,g in G.CONJUNTOS: put('TARIFA',TAR_REC=r,TAR_TIPO='VNR',TAR_PER=p,TAR_VAL=v,TAR_GAS=g,TAR_INDICE='SUPUESTO K6; historia no contiene VNR')
        for i,x in enumerate(idx['DEMANDA',p],1):
            o=x['producto']; q=x['unidades_vendidas']; put('VENTA',VTA_EVE=100000+len(meses)*meses.index(p),VTA_LIN=i,VTA_PER=p,VTA_CLI=G.PRODUCTOS[o][4],VTA_REC=o,VTA_CAN=q,VTA_ING=round(q*x['precio_unitario'],2),VTA_CANAL='DIRECTO')
        hp=defaultdict(float); h=defaultdict(float)
        for x in idx['ACTIVIDAD',p]:
            a=x['actividad']; o=x['objeto']; hp[a]+=x['HP']; h[a]+=x['H']
            for s in G.SUFIJO: med(p,a+'_'+s,'OBJ',ot(p,o),x[s])
            if x['horas_estandar']>0: med(p,a+'_H','EST_E',ot(p,o),x['horas_estandar'])
        for a in sorted(hp):
            if directa: med(p,'DIRECTO_'+a,'ACT',a,1); med(p,'USO_'+centros[a],'ACT',a,h[a])
            else: med(p,'MOD_'+centros[a],'ACT',a,hp[a]); med(p,'USO_'+centros[a],'ACT',a,hp[a])
        ch=defaultdict(float)
        for a,v in hp.items(): ch[centros[a]]+=v
        for x in idx['PLANILLA',p]:
            c=x['centro']; a=x.get('actividad'); e,_=evento(p,28,'T17'); var=x['monto_variable']; fijo=round(x['monto']-var,2)
            if directa and centros.get(a)!=c: raise ValueError('Nómina: actividad/centro no concilia')
            extra=var if not x['horas_eventuales'] else min(var,round(x['horas_extra']*x['tarifa_hora'],2)); eventual=round(var-extra,2)
            if abs(eventual-round(x['horas_eventuales']*x['tarifa_hora'],2))>.011: raise ValueError('Planilla variable no concilia')
            for i,(s,v,q) in enumerate([('FIJA',fijo,round(x['horas_pagadas']-x['horas_extra']-x['horas_eventuales'],2)),('EXTRA',extra,x['horas_extra']),('EVENTUAL',eventual,x['horas_eventuales'])],1):
                if v: linea(e,i,'MOD_'+(a if directa else c)+'_'+s,q,v,x['tarifa_hora'])
        # V4 declara un cargo fijo de energía de 5500, repartido por igual.
        # La tarifa variable se deriva de los importes observados y las horas máquina,
        # no de verdad.json ni de una fecha de aumento codificada.
        en=[x for x in idx['RECURSOS_INDIRECTOS',p] if x['recurso']=='ENERGIA' and x.get('actividad')]
        if en:
            # Mismo orden de filas del libro, desempate estable en el céntimo.
            bases={x['actividad']:(550000//len(en)+(i<550000%len(en)))/100 for i,x in enumerate(en)}
            hh=sum(h[x['actividad']] for x in en)
            tarifa=round((sum(x['monto'] for x in en)-5500)/hh,2)
            if tarifa<=0 or abs(sum(x['monto'] for x in en)-5500-tarifa*hh)>.02: raise ValueError('Energía: tarifa no reconstruible')
        for x in idx['RECURSOS_INDIRECTOS',p]:
            r=x['recurso']; c=x['centro']; v=x['monto']; a=x.get('actividad')
            if directa and a:
                if centros.get(a)!=c: raise ValueError('Indirecto: actividad/centro no concilia')
                if not v: continue
                e,_=evento(p,28,'T17')
                if r=='ENERGIA':
                    b=bases[a]; var=round(v-b,2)
                    if abs(var-tarifa*h[a])>.02: raise ValueError('Energía: importe variable no concilia')
                    linea(e,1,r+'_'+a+'_BASE',1,b,b); linea(e,2,r+'_'+a+'_VAR',h[a],var,tarifa)
                else: linea(e,1,r+'_'+a,1,v,v)
                continue
            e,_=evento(p,28,'T17',c=c); linea(e,1,r,1,v,v)
            if not c:
                for cen,q in sorted(ch.items()): med(p,'DIST_'+r,'CEN',cen,q)
        for x in idx['PARADAS',p]:
            parada+=1; put('PARADA',PDA_NUM=parada,PDA_PER=p,PDA_CEN=centros[x['actividad']],PDA_PRS=x['actividad'],PDA_OBJ=ot(p,x['objeto']),PDA_MIN=x['minutos'],PDA_CIN=x['causa'])
    # La ventana solicitada se declara como dato de la instancia, nunca como condición del motor.
    import json
    parametros=[('RIESGO_DESDE',meses[0]),('RIESGO_HASTA',meses[-7])]
    if directa: parametros.append(('RIESGO_RECURSOS_TARIFA',json.dumps(recursos_tarifa,sort_keys=True)))
    for cod,val in parametros:
        ws=w['PARAMETRO']; cols=[c.value for c in ws[1]]; d=dict(PAR_COD=cod,PAR_VAL=val,PAR_DES='K7 M34 ventana calibración SUPUESTO',PAR_DESDE=19000101,PAR_DUENO='COSTOS',PAR_PROT='S',PAR_EMP=G.EMP); ws.append([d.get(c) for c in cols])
    for f in w['USUARIO'].iter_rows(min_row=2):
        if f[0].value: f[3].value=G.EMP
    w.save(salida); w.close(); return salida

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('historia',type=Path); p.add_argument('--salida',type=Path,default=ROOT/'casos/libros/ensambladora_36m.xlsx'); a=p.parse_args(); print(convertir(a.historia,a.salida))
