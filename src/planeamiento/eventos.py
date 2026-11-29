"""N0: catálogo de recepción V3. El motor de reproducción anterior queda en legado.
No simula que registra hechos ni que reoptimiza: esa integración sigue pendiente.
"""
from .spec import EVENTOS
TIPOS_EVENTO=tuple(e[0] for e in EVENTOS)
TICKET_DE_EVENTO={e[0]:e[2] for e in EVENTOS}
PEDIDO=TIPOS_EVENTO[0]
DATO_MAESTRO=TIPOS_EVENTO[-1]


def compromiso_desde_pedido(hecho):
    """Proyección sin persistir de pedido aceptado en A a COMPROMISO.
    La asignación contra CUENTA-PARTIDA, idempotencia, registro y disparo son integración pendiente.
    No se genera una OT de A ni se asume una multa.
    """
    from datetime import date
    from .sintesis import monto
    if hecho.get('tipo')!=PEDIDO: raise ValueError('se espera un pedido aceptado en A')
    for k in ('ot','cliente','fecha_entrega','precio','multa'):
        if k not in hecho or hecho[k] is None: raise ValueError(f'falta {k}')
    for k in ('ot','cliente'):
        if not isinstance(hecho[k],str) or not hecho[k].strip(): raise ValueError(f'{k} obligatorio')
    f=hecho['fecha_entrega']
    if not isinstance(f,str) or date.fromisoformat(f).isoformat()!=f: raise ValueError('fecha de entrega inválida')
    return dict(origen_a=hecho['ot'],cliente=hecho['cliente'],fecha_entrega=f,
                monto=monto(hecho['precio']),multa=monto(hecho['multa']),estado='comprometido')

class EstadoPlan:
    """Receptor provisional en memoria, con copia transaccional e idempotencia por id externo.
    El registro de hechos es evidencia de CORRIDA, no tabla persistente nueva.
    No ejecuta el solver al registrar: devuelve horizonte solicitado para el coordinador.
    """
    def __init__(self,*,compromisos=None,documentos=None,tesoreria=None,partidas=None,parametros=None,recursos=None):
        from copy import deepcopy
        self._s=deepcopy(dict(compromisos=compromisos or {},documentos=documentos or {},tesoreria=tesoreria or {},partidas=partidas or {},parametros=parametros or {},recursos=recursos or {},hechos={}))
    def estado(self):
        from copy import deepcopy
        return deepcopy(self._s)
    def historial_maestro(self,clave):
        return self.estado()['parametros'].get(clave,[])
    def valor_vigente(self,clave,fecha):
        from .parametros import vigente
        return vigente(self.historial_maestro(clave),fecha)
    def registrar(self,h):
        from copy import deepcopy
        from datetime import date
        from .sintesis import monto
        from .parametros import cambiar
        try:
            if not isinstance(h,dict) or not isinstance(h.get('id'),str) or not h['id']:raise ValueError('id de evento externo requerido')
            h=deepcopy(h); ident=h['id'];tipo=h['tipo'];s=self.estado();alertas=[]
            if ident in s['hechos']:
                if s['hechos'][ident]!=h:raise ValueError('id ya usado con contenido distinto')
                return dict(aceptado=True,repetido=True,afectados=[],recalcular=None)
            if tipo not in TIPOS_EVENTO:raise ValueError('evento desconocido')
            date.fromisoformat(h['fecha']);af=[]
            if tipo==PEDIDO:
                c=compromiso_desde_pedido(h);cid=h['compromiso'];k=h['partida'];p=s['partidas'][k]
                if cid in s['compromisos'] or any(x.get('origen_a')==c['origen_a'] for x in s['compromisos'].values()):raise ValueError('pedido/compromiso duplicado')
                # importe asignado de recurso proviene de A/política, nunca se supone igual al precio.
                importe=monto(h['importe_comprometido']);disp=monto(p['asignado'])-monto(p['comprometido'])-monto(p['ejecutado'])
                if importe>disp:raise ValueError('disponible insuficiente')
                p['comprometido']=monto(p['comprometido'])+importe;c.update(id=cid,partida=k,importe_comprometido=importe);s['compromisos'][cid]=c;af=[cid]
            elif tipo==TIPOS_EVENTO[1]:
                c=s['compromisos'][h['compromiso']];q=monto(h['cantidad']);importe=monto(h['importe_a']);doc=h['documento'];p=s['partidas'][c['partida']]
                if c.get('tipo')!='COMPRA' or c['estado']!='comprometido' or doc in s['documentos']:raise ValueError('compra o documento inválido')
                total=monto(c['cantidad']);rec=monto(c.get('cantidad_recibida',0));saldo=monto(c.get('saldo_comprometido',c['importe_comprometido']))
                if not 0<q<=total-rec:raise ValueError('recepción excede cantidad pendiente o es cero')
                liberar=saldo if q==total-rec else saldo*q/(total-rec)
                if liberar>monto(p['comprometido']):raise ValueError('compromiso no concilia con partida')
                p['comprometido']=monto(p['comprometido'])-liberar;p['ejecutado']=monto(p['ejecutado'])+importe
                c['cantidad_recibida']=rec+q;c['saldo_comprometido']=saldo-liberar;c['importe_recibido']=monto(c.get('importe_recibido',0))+importe
                if q==total-rec:c['estado']='terminado';c['fecha_real']=h['fecha']
                if importe!=liberar:alertas.append('variación de precio contra compromiso')
                if monto(p['asignado'])-monto(p['comprometido'])-monto(p['ejecutado'])<0:alertas.append('partida sobreejecutada; hecho conservado')
                date.fromisoformat(h['vencimiento']);s['documentos'][doc]=dict(tipo='PAGAR',saldo=importe,vencimiento=h['vencimiento'],origen=c['id']);af=[c['id']]
            elif tipo==TIPOS_EVENTO[2]:
                r=s['recursos'][h['recurso']];a=date.fromisoformat(h['desde']);b=date.fromisoformat(h['hasta']);
                if a>b or h['accion'] not in ('parar','reiniciar'):raise ValueError('ventana/acción inválida')
                r.setdefault('ventanas',[]).append(dict(desde=h['desde'],hasta=h['hasta'],accion=h['accion'],evento=ident));af=[k for k,v in s['compromisos'].items() if v.get('recurso')==h['recurso'] and v['estado'] in ('comprometido','en_ejecucion')]
            elif tipo==TIPOS_EVENTO[3]:
                doc=s['documentos'][h['documento']];a=monto(h['monto']);tes=h['tesoreria'];saldo=monto(doc['saldo']);caja=s['tesoreria'][tes];
                from decimal import Decimal
                if isinstance(caja,bool) or not isinstance(caja,(Decimal,int,float)):raise ValueError('saldo tesorería inválido')
                caja=Decimal(str(caja));
                if not caja.is_finite():raise ValueError('saldo tesorería inválido')
                if doc['tipo'] not in ('COBRAR','PAGAR') or not 0<a<=saldo:raise ValueError('importe o documento inválido')
                nuevo=caja+a if doc['tipo']=='COBRAR' else caja-a
                if nuevo<0:alertas.append('tesorería negativa; pago real conservado, requiere conciliación')
                s['tesoreria'][tes]=nuevo;doc['saldo']=saldo-a;af=[doc.get('origen',h['documento'])]
            elif tipo==TIPOS_EVENTO[4]:
                c=s['compromisos'][h['compromiso']];q=monto(h['cantidad_mala']);
                if not q or q>monto(c['cantidad']):raise ValueError('cantidad no conforme inválida')
                c['cantidad_reproceso']=monto(c.get('cantidad_reproceso',0))+q;af=[c['id']]
            else:
                clave=h['entidad'];s['parametros'][clave]=cambiar(s['parametros'].get(clave,[]),h['valor'],h['vigencia']);af=[k for k,v in s['compromisos'].items() if v['estado']=='comprometido']
            s['hechos'][ident]=h;self._s=s
            return dict(aceptado=True,repetido=False,afectados=af,recalcular='cercano' if tipo not in (TIPOS_EVENTO[-1],) else 'cercano_y_lejano',pendiente='resolver y confirmar K4',alertas=alertas)
        except (KeyError,ValueError,TypeError,ArithmeticError) as e:
            return dict(aceptado=False,errores=[str(e)],afectados=[],recalcular=None)
