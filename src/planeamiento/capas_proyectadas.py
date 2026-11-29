"""S15: capas físicas/valoradas y diario de proyección, sin costear A.
No es un libro contable real. Materiales y tasas se toman de la publicación;
una diferencia de valorización exige evidencia, no una contrapartida ficticia.
"""
from collections import defaultdict
from decimal import Decimal
from .estado_optimo import _d, proyectar_optimo
from .c39 import validar_bloque

ZERO = Decimal(0)


def _positivo(x):
    """Magnitud finita no negativa."""
    x = _d(x)
    if x < 0:
        raise ValueError('Magnitud negativa')
    return x


def _unitarios(b, almacenes):
    """No mezcla precios de almacenes ni recalcula promedio ponderado."""
    precios = {r['producto']:_d(r['completo']) for r in b['costos_unitarios']}
    terminados = set(precios)
    for r in b['stock']:
        if r['almacen'] not in almacenes or r['recurso'] in terminados:
            continue
        k = r['recurso']
        precio = _d(r['costo_unitario'])
        if k in precios and precios[k]!=precio:
            raise ValueError('Material con valores de proveedor distintos')
        precios[k] = precio
    return precios


def _tarifas(b):
    """Una tasa explícita por actividad y período de la publicación."""
    return {(r['actividad'],r['periodo']):_d(r['tasa']) for r in b['tasas']}


class Capas:
    """Proyección de RUBRO-ESTADO: inventario, PEP y asientos sin transacciones reales."""

    def __init__(self,b,almacenes,apertura):
        self.b = validar_bloque(b)
        self.precios = _unitarios(self.b,almacenes)
        self.tasas = _tarifas(self.b)
        self.stock = defaultdict(lambda:ZERO)
        self.pep = defaultdict(lambda:ZERO)
        self.diario = []
        self.ids = set()
        self.apertura = dict(apertura)
        for r in self.b['stock']:
            if r['almacen'] in almacenes:
                self.stock[r['recurso']] += _positivo(r['cantidad'])
        for k,v in self.apertura.pop('pep',{}).items():
            self.pep[k] = _positivo(v)
        self.apertura['inventario'] = self.valor_inventario()
        self.apertura['pep'] = sum(self.pep.values(),ZERO)
        self.saldos = {k:_d(v) for k,v in self.apertura.items()}
        if sum(self.saldos.values(),ZERO)!=0:
            raise ValueError('Apertura contable de capas descuadrada')

    def valor_inventario(self):
        """Valor por unidad publicado; no suma costos de padres e hijos consumidos."""
        return sum((q*self.precios[k] for k,q in self.stock.items() if q),ZERO)

    def _asiento(self,m,partidas):
        """Registra cargos/abonos en cuentas suministradas, sin movimiento ficticio."""
        if not m.get('id') or m['id'] in self.ids or not m.get('fuente'):
            raise ValueError('Movimiento duplicado o sin procedencia')
        if set(partidas)-self.saldos.keys() or sum(partidas.values(),ZERO)!=0:
            raise ValueError('Partidas de proyección inválidas')
        self.ids.add(m['id'])
        for k,v in partidas.items():
            self.saldos[k] += v
        p = [dict(cuenta=k,debe=str(max(v,ZERO)),haber=str(max(-v,ZERO))) for k,v in partidas.items() if v]
        if p:
            self.diario.append(dict(id=m['id'],periodo=m['periodo'],fuente=m['fuente'],partidas=p))

    def _retirar(self,k,q):
        """Consume una capa existente, nunca usa stock negativo."""
        q = _positivo(q)
        if q>self.stock[k] or k not in self.precios:
            raise ValueError('Stock/valor publicado insuficiente '+k)
        self.stock[k] -= q
        return q*self.precios[k]

    def aplicar(self,m):
        """Aplica un hecho proyectado; el precio unitario no determina caja."""
        tipo = m['tipo']
        if tipo=='comprar':
            k,q = m['recurso'],_positivo(m['cantidad'])
            v = q*self.precios[k]
            self.stock[k] += q
            self._asiento(m,{'inventario':v,'cxp':-v})
        elif tipo=='consumir':
            v = self._retirar(m['recurso'],m['cantidad'])
            self.pep[m['lote']] += v
            self._asiento(m,{'pep':v,'inventario':-v})
        elif tipo=='actividad':
            v = _positivo(m['horas_productivas'])*self.tasas[m['actividad'],m['periodo_tasa']]
            self.pep[m['lote']] += v
            self._asiento(m,{'pep':v,'cxp':-v})
        elif tipo=='terminar':
            self._terminar(m)
        elif tipo=='vender':
            v = self._retirar(m['recurso'],m['cantidad'])
            p = _positivo(m['precio_total'])
            self._asiento(m,{'inventario':-v,'costo_ventas':v,'cxc':p,'ventas':-p})
        else:
            self._externo(m)
        if self.saldos['inventario']!=self.valor_inventario() or self.saldos['pep']!=sum(self.pep.values(),ZERO):
            raise ValueError('Capas y saldo contable no concilian')

    def _terminar(self,m):
        """Una salida conjunta se valora una vez; diferencias requieren conciliación explícita."""
        q = {k:_positivo(v) for k,v in m['salidas'].items()}
        if not q or not all(q.values()):
            raise ValueError('Salida de lote vacía')
        valor = sum((self.precios[k]*v for k,v in q.items()),ZERO)
        acumulado = self.pep[m['lote']]
        diferencia = acumulado-valor
        if diferencia:
            if not m.get('motivo_diferencia') or 'diferencia_periodo' not in m or _d(m['diferencia_periodo'])!=diferencia:
                raise ValueError('Diferencia PEP/completo sin conciliación publicada/declarada')
            # No se crea un ingreso por diferencia de valorización sin base metodológica.
            if diferencia<0:
                raise ValueError('Costo completo excede PEP: requiere conciliación de A')
        for k,v in q.items():
            self.stock[k] += v
        self.pep[m['lote']] = ZERO
        self._asiento(m,{'inventario':valor,'pep':-acumulado,'gasto_periodo':diferencia})

    def _externo(self,m):
        """Solo las políticas de pago/cobro y financiación mueven caja."""
        pares = {'cobrar':('caja','cxc'),'pagar':('cxp','caja'),
            'gasto':('gasto_periodo','cxp'),'interes':('gasto_periodo','cxp'),
            'impuesto':('gasto_periodo','cxp'),'aporte':('caja','capital'),
            'prestamo':('caja','deuda'),'amortizar':('deuda','caja'),
            'dividendo':('capital','caja')}
        if m['tipo'] not in pares:
            raise ValueError('Movimiento no soportado')
        a,b = pares[m['tipo']]
        v = _positivo(m['importe'])
        if m['tipo'] in ('cobrar','pagar','amortizar') and v>abs(self.saldos[b if m['tipo']=='cobrar' else a]):
            raise ValueError('Movimiento supera obligación/derecho')
        self._asiento(m,{a:v,b:-v})

    def cierre(self,t):
        """Capas por período: cantidad y valor, PEP por lote y caja."""
        return dict(periodo=t,inventario={k:dict(cantidad=str(q),valor=str(q*self.precios[k])) for k,q in self.stock.items() if q},
                    pep={k:str(v) for k,v in self.pep.items() if v},caja=str(self.saldos['caja']),
                    valor_inventario=str(self.valor_inventario()),valor_pep=str(sum(self.pep.values(),ZERO)))


def proyectar_capas(b,resultado,*,almacenes,apertura,movimientos):
    """Proyección 12 meses o T: concilia con el mismo óptimo y partida doble de N5."""
    c = Capas(b,almacenes,apertura)
    por = defaultdict(list)
    T = len(resultado['flujos'])
    for m in movimientos:
        if type(m.get('periodo')) is not int or not 0<=m['periodo']<T:
            raise ValueError('Período de capa inválido')
        por[m['periodo']].append(m)
    cierres = []
    for t in range(T):
        for m in por[t]:
            c.aplicar(m)
        cierre = c.cierre(t)
        _verificar_inventario(resultado,cierre,t)
        cierres.append(cierre)
    catalogo = {k:dict(tipo='ACTIVO') for k in ('caja','cxc','inventario','pep')}
    catalogo['caja']['caja'] = True
    catalogo.update({k:dict(tipo='PASIVO') for k in ('cxp','deuda')})
    catalogo['capital'] = dict(tipo='PATRIMONIO')
    catalogo['ventas'] = dict(tipo='INGRESO')
    catalogo.update({k:dict(tipo='GASTO') for k in ('costo_ventas','gasto_periodo')})
    estados = proyectar_optimo(resultado,catalogo=catalogo,apertura=c.apertura,movimientos=c.diario)
    return dict(capas=cierres,estados=estados,diario=c.diario)


def _verificar_inventario(resultado,cierre,t):
    """Contrasta cada recurso proyectado por V3; no solo la identidad contable."""
    for k,v in resultado.get('inventario',{}).items():
        recurso,periodo = k.rsplit(':',1)
        if int(periodo)!=t:
            continue
        cantidad = cierre['inventario'].get(recurso,{}).get('cantidad','0')
        if abs(_d(cantidad)-_d(v))>Decimal('0.00001'):
            raise ValueError('Capas no concilian con stock óptimo: '+k)
