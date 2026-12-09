"""N8, prototipo MILP agregado V3. Backend oficial PuLP/CBC; SciPy/HiGHS solo verificación alternativa.
Importes unitarios/totales, recetas y flujos de conversión son datos publicados por A; no recosteo.
No sustituye todavía al motor de secuencias 0–48h ni al lector C39.
"""
from math import inf, isfinite
from collections import defaultdict

class Modelo:
    """Matriz común, validación independiente de la solución y dos backends explícitos."""

    def __init__(self):
        """Inicializa las columnas y restricciones de la matriz."""
        self.nombres = []
        self.lb = []
        self.ub = []
        self.ent = []
        self.filas = []
        self._ids = set()

    def var(self, n, l=0, u=inf, entero=False):
        """Agrega una variable con sus cotas y dominio."""
        if n in self._ids or not isinstance(n,
            str) or l > u or (l == inf) or (u == -inf) or (l != l) or (u != u):
            raise ValueError('variable inválida: ' + str(n))
        j = len(self.nombres)
        self.nombres.append(n)
        self._ids.add(n)
        self.lb.append(l)
        self.ub.append(u)
        self.ent.append(int(entero))
        return j

    def _coef(self, co):
        """Valida los índices y coeficientes de una expresión."""
        if any((type(j) is not int or not 0 <= j < len(self.nombres) or (not isfinite(k)) for j,
            k in co.items())):
            raise ValueError('coeficiente/índice inválido')
        return {j: k for j, k in co.items() if k}

    def restr(self, co, l=-inf, u=inf):
        """Agrega una restricción con límites inferior y superior."""
        if l > u or l != l or u != u or (l == inf) or (u == -inf):
            raise ValueError('cotas de restricción inválidas')
        self.filas.append((self._coef(co), l, u))

    def verificar(self, x, tol=1e-05, tol_rel=1e-07):
        """Comprueba cotas, integralidad y restricciones de una solución.

        Cada fila admite `tol` absoluta más `tol_rel` por su escala (el mayor de |l|, |u| y |coef·x|).
        CBC escribe la solución en texto con unos 8 dígitos significativos: en filas de caja de
        S/ 900,000 eso deja residuos de ~0.004 (relativo ~1e-8) que una tolerancia sólo absoluta
        rechazaba como solución inválida (S5, Marbell con PuLP/CBC)."""
        if x is None or len(x) != len(self.nombres):
            return False
        for v, l, u, e in zip(x, self.lb, self.ub, self.ent):
            # Las cotas también admiten la escala: en el paso lexicográfico la utilidad óptima
            # (p. ej. 21,578.708977) se fija como cota y CBC devuelve 21,578.709 (S18, RA-S18-1).
            holgura = tol + tol_rel * max([1.0] + [abs(b) for b in (l, u) if isfinite(b)])
            if not isfinite(v) or v < l - holgura or v > u + holgura or (e and abs(v - round(v)) > tol):
                return False
        for a, l, u in self.filas:
            coef = self._coef(a)
            escala = max([1.0] + [abs(b) for b in (l, u) if isfinite(b)] + [abs(k * x[j]) for j, k in coef.items()])
            holgura = tol + tol_rel * escala
            if not l - holgura <= total(a, x) <= u + holgura:
                return False
        return True

    def intervalo(self, a):
        """Obtiene cotas de una expresión lineal."""
        lo = hi = 0.0
        for j, k in self._coef(a).items():
            lo += k * (self.lb[j] if k > 0 else self.ub[j])
            hi += k * (self.ub[j] if k > 0 else self.lb[j])
        return (lo, hi)

    def resolver(self, c, backend, tiempo):
        """Resuelve la matriz y verifica el certificado de factibilidad."""
        c = self._coef(c)
        if not isfinite(tiempo) or tiempo <= 0:
            raise ValueError('tiempo de solver inválido')
        if any((not a and (not l <= 0 <= u) for a, l, u in self.filas)):
            return ('Infeasible', None)
        if not self.nombres:
            return ('Optimal', [])
        if backend == 'pulp':
            status, sol = self._resolver_pulp(c, tiempo)
        elif backend == 'scipy':
            status, sol = self._resolver_scipy(c, tiempo)
        else:
            raise ValueError('backend desconocido')
        if status == 'Optimal' and (not self.verificar(sol)):
            return ('Solución inválida', None)
        return (status, sol)

    def _resolver_pulp(self, c, tiempo):
        """Traduce la matriz a PuLP y exige prueba de optimalidad de CBC."""
        import pulp
        p = pulp.LpProblem('B_V3', pulp.LpMinimize)
        v = [pulp.LpVariable(f'x_{j}', None if l == -inf else l, None if u == inf else u,
            'Integer' if e else 'Continuous') for j,
            (l, u, e) in enumerate(zip(self.lb, self.ub, self.ent))]
        expr = lambda a: pulp.lpSum((k * v[j] for j, k in a.items()))
        p += expr(c)
        for a, l, u in self.filas:
            if not a:
                continue
            if l == u:
                p += expr(a) == l
            else:
                if l != -inf:
                    p += expr(a) >= l
                if u != inf:
                    p += expr(a) <= u
        # PuLP puede devolver status Optimal con incumbente sin prueba; comprobar sol_status.
        solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=tiempo, gapRel=0, gapAbs=0)
        # PuLP 2.9.0 divide los argumentos CBC por espacios. En Windows usar
        # una ruta temporal privada y su alias 8.3 cuando sea necesario.
        # No modificar opciones, modelo, tolerancias ni archivos de PuLP.
        import os
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            from tempfile import TemporaryDirectory
            with TemporaryDirectory(prefix='reyna-cbc-') as temporal:
                ruta = temporal
                if any(ch.isspace() for ch in ruta):
                    short = ctypes.windll.kernel32.GetShortPathNameW
                    short.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
                    short.restype = wintypes.DWORD
                    n = short(ruta, None, 0)
                    if not n:
                        raise RuntimeError('CBC: Windows no pudo obtener una ruta temporal corta')
                    buf = ctypes.create_unicode_buffer(n)
                    written = short(ruta, buf, n)
                    if not written or written >= n:
                        raise RuntimeError('CBC: Windows no pudo obtener una ruta temporal corta')
                    ruta = buf.value
                if any(ch.isspace() for ch in ruta) or not os.path.isdir(ruta):
                    raise RuntimeError('CBC: se requiere una carpeta temporal accesible sin espacios (alias 8.3 no disponible)')
                solver.tmpDir = ruta
                p.solve(solver)
        else:
            p.solve(solver)
        status = pulp.LpStatus[p.status]
        candidato = [pulp.value(x) if pulp.value(x) is not None else max(self.lb[j], min(0, self.ub[j]))
                     for j, x in enumerate(v)]
        if p.sol_status == pulp.LpSolutionIntegerFeasible:
            return ('Factible no óptima' if self.verificar(candidato) else 'Límite', None)
        if status == 'Optimal' and p.sol_status != pulp.LpSolutionOptimal:
            status = 'Límite'
        return status, candidato if status == 'Optimal' else None

    def _resolver_scipy(self, c, tiempo):
        """Traduce la misma matriz a HiGHS para comparación opcional."""
        import numpy as np
        from scipy.sparse import coo_matrix
        rr = []
        cc = []
        vv = []
        l = []
        u = []
        for i, (a, lo, hi) in enumerate(self.filas):
            for j, k in a.items():
                rr.append(i)
                cc.append(j)
                vv.append(k)
            l.append(lo)
            u.append(hi)
        mat = coo_matrix((vv, (rr, cc)), shape=(len(l), len(self.nombres))).tocsc()
        obj = np.zeros(len(self.nombres))
        for j, k in c.items():
            obj[j] = k
        from scipy.optimize import milp, Bounds, LinearConstraint
        r = milp(obj, integrality=self.ent, bounds=Bounds(self.lb, self.ub),
            constraints=LinearConstraint(mat, l, u), options={'time_limit': tiempo, 'mip_rel_gap': 0.0})
        status = {0: 'Optimal', 1: 'Límite', 2: 'Infeasible', 3: 'Unbounded'}.get(r.status, 'Error')
        if r.status == 1 and r.x is not None and self.verificar(r.x):
            return 'Factible no óptima', None
        sol = r.x if r.status == 0 else None
        return status, sol


def sumar(*xs):
    """Suma expresiones lineales dispersas."""
    r = defaultdict(float)
    for x in xs:
        for j, k in x.items():
            r[j] += k
    return dict(r)

def esc(a, k):
    """Multiplica una expresión por un escalar."""
    return {j: k * v for j, v in a.items()}

def total(a, x):
    """Evalúa una expresión en una solución."""
    return sum((k * x[j] for j, k in a.items()))

def term(j, k=1):
    """Construye un término lineal."""
    return {j: k}

def _agregar_ordenes(d, m, P, T, ordenes, vec, add, z, x, ventas, cost, pag, cob,
                     tarde, multa, cambio):
    """Agrega asignación, actividades, ventanas, cobros y costos de cada OT."""
    cobros_fuera = {}
    for o in ordenes:
        i = o['id']
        posibles = set(o.get('ventana', P))
        coef = o.get('receta', {})
        costo = vec(o['costo_venta_a'])
        pago = vec(o['pago_operativo'])
        precio = vec(o['precio_total'])
        from .plazos import tramos_orden, destinos_cobro
        plazos, por_dias = tramos_orden(o)
        desc = o.get('descuento', 0)
        inc = o.get('incobrable', 0)
        if abs(sum((f for _, f in plazos)) + desc + inc - 1) > 1e-08:
            raise ValueError('tramos/mermas de cobro no suman 1')
        for t in P:
            j = z[i, t] = m.var(f'z:{i}:{t}', 0, int(t in posibles), True)
            at = max(0, t - o['entrega'])
            mul = o['multa'] * at
            tarde[j] = at
            multa[j] = mul
            if 'comunicado' in o:
                cambio[j] = int(t != o['comunicado']) * d.get('penalizacion_cambio', 0)
            if 'en_curso' in o:
                m.restr(term(j), int(t == o['en_curso']), int(t == o['en_curso']))
            if not (t==0 and d.get('red_cercana') and o.get('cercana_red')):
                _asignacion_actividades(o, d, m, x, i, t, j)
            cobros_fuera = _flujos_orden(ventas, cost, pag, cob, add, t, j, precio, costo, pago, desc, inc, mul, destinos_cobro(d, t, plazos, por_dias), T, d, cobros_fuera)
        m.restr({z[i, t]: 1 for t in P}, 1 if o.get('comprometida', True) else 0, 1)
    return cobros_fuera


def _agregar_capacidad(d, m, P, ordenes, vec, add, z, x, y, terminal, pag, cost, red=None):
    """Agrega inversiones, límites de capacidad y restricciones de desfase."""
    for k in d.get('inversiones', []):
        j = y[k['id']] = m.var('inv:' + k['id'], 0, 1, True)
        terminal[j] = -k.get('valor_terminal', 0)
        add(pag, k['pago'], term(j, k['costo']))
        for t in P:
            # IGV del descuento comercial: requiere aclaración contractual. No se reduce base en prototipo.
            if t >= k['inicio'] and t < k['inicio'] + k['vida']:
                add(cost, t, term(j, k['costo'] / k['vida']))
    for r, cap in d.get('capacidad', {}).items():
        for t, c in enumerate(vec(cap)):
            a = {x[o['id'], act, r, t]: o['cantidad'] * rh[r] for o in ordenes for act,
                rh in o.get('actividades', {}).items() if r in rh and (o['id'],act,r,t) in x}
            for k in d.get('inversiones', []):
                if k['inicio'] <= t < k['inicio'] + k['vida']:
                    a[y[k['id']]] = -k.get('capacidad', {}).get(r, 0)
            if red and t == 0:
                a = sumar(a, red['horas'].get(r, {}))
            m.restr(a, u=c)
    for o in ordenes:
        if set(o.get('receta', {})) - set(d.get('materiales', {})):
            raise ValueError('material de receta sin balance')
    # Desfase conservador agregado: par de productos no comparte recurso durante lag períodos posteriores.
    por_id = {o['id']: o for o in ordenes}
    for regla in d.get('desfases', []):
        for (i, a, r, t), j in x.items():
            if por_id[i].get('producto') != regla['anterior']:
                continue
            for (ii, aa, rr, tt), jj in x.items():
                if i != ii and r == rr and (por_id[ii].get('producto') == regla['posterior']) and (0 <= tt - t <= regla['lag']):
                    m.restr({j: 1, jj: 1}, u=1)


def _receta_periodo(d,o,t):
    """En red cercana la venta retira PT; en lejos aplica receta agregada V3."""
    if t==0 and 'red_cercana' in d and o.get('cercana_red'):
        return {o['producto']:1}
    return o.get('receta',{})


def _agregar_materiales(d, m, P, T, ordenes, vec, add, z, b, stock, compras, pag, red=None):
    """Equilibra unidades de material y programa pagos sin recalcular el costo de A."""
    cxp_fuera = {}
    for mat, v in d.get('materiales', {}).items():
        for t in P:
            limite = vec(v['limite_compra'])[t]
            j = b[mat, t] = m.var(f'compra:{mat}:{t}', 0, limite)
            s = stock[mat, t] = m.var(f'stock:{mat}:{t}', 0, inf)
            uso = {z[o['id'], t]: o['cantidad'] * _receta_periodo(d,o,t).get(mat, 0) for o in ordenes}
            a = sumar(term(s), term(j, -1), uso, term(stock[mat, t - 1], -1) if t else {})
            rhs = vec(v.get('llegadas', 0))[t] + (v['inicial'] if t == 0 else 0)
            if red and t == 0:
                a = sumar(a, esc(red['netos'][mat], -1))
                rhs -= sum(d['red_cercana']['entregas'][mat])
            m.restr(a, rhs, rhs)
            precio = vec(v['precio_compra_a'])[t]
            add(compras, t, term(j, precio))
            from .plazos import destino_pago
            destino = destino_pago(d, t, v)
            if destino < T:
                add(pag, destino, term(j, precio * (1 + d.get('igv', 0))))
            else:
                cxp_fuera = sumar(cxp_fuera, term(j, precio * (1 + d.get('igv', 0))))
    return cxp_fuera


def _agregar_prestamos(d, m, P, T, vec, add, L, cob, amort, inter, cost):
    """Construye desembolsos, amortización e intereses de cada perfil."""
    deuda_fuera = {}
    for p in d.get('perfiles', []):
        mult = p.get('multiplo', 1000)
        coef = p['coef']
        lim = vec(p['limite'])
        for s in P:
            # Por defecto no se permite trasladar deuda fuera del horizonte.
            j = L[s, p['id']] = m.var(f"prestamo:{s}:{p['id']}", 0,
                int(lim[s] // mult) if s + len(coef) < T or d.get('permitir_deuda_terminal', False) else 0,
                True)
            add(cob, s, term(j, mult))
            for n, (a, i) in enumerate(coef, 1):
                if s + n < T:
                    add(amort, s + n, term(j, mult * a))
                    add(inter, s + n, term(j, mult * i))
                    add(cost, s + n, term(j, mult * i))
                else:
                    deuda_fuera = sumar(deuda_fuera, term(j, mult * a))
    if 'tope_credito_nuevo' in d:
        _limitar_credito(d, m, L)
    return deuda_fuera


def _limitar_credito(d, m, L):
    """Límite acumulado de nuevos desembolsos; no cambia el objetivo V3."""
    multiplo={p['id']:p.get('multiplo',1000) for p in d.get('perfiles',[])}
    m.restr({j:multiplo[p] for (_,p),j in L.items()},u=d['tope_credito_nuevo'])


def _agregar_igv(d, m, P, T, add, ventas, compras, igvp):
    """Calcula créditos fiscales y obligaciones de IGV por período."""
    igv_fuera = {}
    # IGV: saldo a favor y pago no pueden coexistir; fecha de pago configurable.
    tau = d.get('igv', 0)
    favor = {}
    igv_pago = {}
    max_favor = d.get('igv_favor_inicial', 0)
    for t in P:
        if not tau:
            continue
        # Cotas conservadoras por intervalo, independientes del Big-M ingresado.
        max_favor += max(0, m.intervalo(compras[t])[1]) * tau
        max_pago = max(0, m.intervalo(ventas[t])[1]) * tau
        f = favor[t] = m.var(f'igv_favor:{t}', 0, max_favor)
        p = igv_pago[t] = m.var(f'igv_pago:{t}', 0, max_pago)
        bb = m.var(f'igv_signo:{t}', 0, 1, True)
        m.restr({f: 1, bb: -max_favor}, u=0)
        m.restr({p: 1, bb: max_pago}, u=max_pago)
        a = sumar(term(f), term(p, -1), term(favor[t - 1], -1) if t else {}, esc(compras[t], -tau),
            esc(ventas[t], tau))
        rhs = d.get('igv_favor_inicial', 0) if t == 0 else 0
        m.restr(a, rhs, rhs)
        from .plazos import destino_igv
        k = destino_igv(d, t)
        if k < T:
            add(igvp, k, term(p))
        else:
            igv_fuera = sumar(igv_fuera, term(p))
    return favor, igv_fuera


def _agregar_ir(d, m, P, T, add, ext, ventas, cost, irc):
    """Calcula IR por ejercicio, compensación de pérdidas y su calendario de pago."""
    ir_fuera = {}
    # IR anual: pérdidas por cohorte, límites de compensación, sin recosteo.
    ejercicios = d.get('ejercicios', [list(P)])
    ir = d.get('ir', 0)
    from .politicas_vigencia import politica_arrastre
    politica = politica_arrastre(d.get('arrastre', 'A'), d.get('politica_arrastre'))
    sistema = politica['sistema']
    impuestos = []
    perdidas = {}
    comps = defaultdict(list)
    gastos = ext('gasto_devengado')
    ingresos_ext = ext('ingreso_devengado_externo')
    if sorted((t for e in ejercicios for t in e)) != list(P):
        raise ValueError('ejercicios no particionan horizonte')
    # Cohortes negativas son previas al primer ejercicio, si A las acredita.
    aperturas = {int(k): v for k, v in d.get('perdidas_apertura', {}).items()}
    if any((k >= 0 or not isfinite(v) or v < 0 for k, v in aperturas.items())):
        raise ValueError('cohorte de apertura inválida')
    ir_fuera = _ir_por_ejercicio(ejercicios, ventas, cost, gastos, ingresos_ext, m, perdidas, ir, impuestos, sistema, aperturas, politica, comps, d, T, add, irc, ir_fuera)
    for j, vs in comps.items():
        if j < 0:
            m.restr({v: 1 for v in vs}, u=aperturas[j])
        else:
            m.restr(sumar({v: 1 for v in vs}, term(perdidas[j], -1)), u=0)
    return ejercicios, impuestos, gastos, ingresos_ext, ir_fuera


def _agregar_caja(d, m, P, vec, ext, caja, cob, pag, amort, inter, igvp, irc):
    """Impone la caja mínima y concilia los movimientos del horizonte."""
    # Caja con cobros y compras; aportes/dividendos no se incorporan a utilidad.
    for t in P:
        c = caja[t] = m.var(f'caja:{t}', vec(d['caja_min'])[t], inf)
        a = sumar(term(c), term(caja[t - 1], -1) if t else {}, esc(cob[t], -1), pag[t], amort[t], inter[t],
            igvp[t], irc[t])
        rhs = (d['caja_inicial'] if t == 0 else 0) + ext('cobros_externos')[t] - ext('pagos_externos')[t] + ext('aportes')[t] - ext('dividendos')[t]
        m.restr(a, rhs, rhs)


def _extraer_flujos(d, P, sol, L, ejercicios, impuestos, y, ext, cob, pag, amort,
                    inter, igvp, irc, caja, ventas, ingresos_ext, cost, gastos):
    """Extrae flujos de la solución sin contabilizar dos veces los desembolsos."""
    # Extraer movimientos de la matriz: cob incluye desembolsos, no duplicarlos.
    flujos = []
    for t in P:
        prestamo = sum((float(sol[j]) * next((k.get('multiplo', 1000) for k in d.get('perfiles',
            []) if k['id'] == p)) for (s, p), j in L.items() if s == t))
        dev_ir = sum((float(sol[j]) for e, j in zip(ejercicios, impuestos) if t == e[-1]))
        dep = sum((float(sol[y[k['id']]]) * k['costo'] / k['vida'] for k in d.get('inversiones',
            []) if k['inicio'] <= t < k['inicio'] + k['vida']))
        flujos.append(dict(periodo=t, cobros=float(total(cob[t], sol)) - prestamo + ext('cobros_externos')[t],
            desembolsos=prestamo, aportes=ext('aportes')[t],
            pagos=float(total(pag[t], sol)) + ext('pagos_externos')[t],
            amortizacion=float(total(amort[t], sol)), interes=float(total(inter[t], sol)),
            igv=float(total(igvp[t], sol)), ir=float(total(irc[t], sol)), dividendos=ext('dividendos')[t],
            caja_final=float(sol[caja[t]]), ventas=float(total(ventas[t], sol)),
            ingresos_externos=ingresos_ext[t],
            costos_y_gastos=float(total(cost[t], sol)) + gastos[t] - dep - float(total(inter[t], sol)),
            depreciacion=dep, interes_devengado=float(total(inter[t], sol)), ir_devengado=dev_ir))
    return flujos


def _resolver_niveles(m, objetivos, fino, backend, tiempo):
    """Optimiza las prioridades sucesivas dentro de un único presupuesto temporal."""
    from time import monotonic
    fin = monotonic() + tiempo
    niveles = []
    if fino:
        objetivos.append(fino['fin'])
    for ob in objetivos:
        restante = fin - monotonic()
        if restante <= 0:
            return 'Límite', None, niveles
        status, sol = m.resolver(ob, backend, restante)
        if sol is None:
            return status, None, niveles
        v = float(total(ob, sol))
        niveles.append(v)
        m.restr(ob, v - 1e-07, v + 1e-07)
    return 'Optimal', sol, niveles


def _preparar_corrida(d, criterio, fijaciones):
    """Única construcción de matriz para solver y consulta de sustento."""
    from .validacion_datos import validar_datos
    from .politicas_vigencia import preparar_modelo
    d = preparar_modelo(d)
    from .elegibilidad import motivos_modelo
    motivos = motivos_modelo(d)
    if motivos:
        return d, None, None, None, motivos
    validar_datos(d)
    if 'red_cercana' in d and d.get('activar_s14') is not True:
        raise ValueError('S14 experimental desactivada: usar PLAN V3 o activar_s14=True')
    from .calendario import validar_slots_fechados
    validar_slots_fechados(d)
    ctx = _componentes_modelo(d)
    _armar_matriz(d, ctx)
    m, P, cost, ventas, impuestos, terminal = (ctx['m'], ctx['P'], ctx['cost'], ctx['ventas'], ctx['impuestos'], ctx['terminal'])
    cambio, tarde, multa, fino = (ctx['cambio'], ctx['tarde'], ctx['multa'], ctx['fino'])
    for nombre, val in (fijaciones or {}).items():
        j = m.nombres.index(nombre)
        m.restr(term(j), val, val)
    utilidad = sumar(*(sumar(cost[t], esc(ventas[t], -1)) for t in P), {j: 1 for j in impuestos}, terminal,
        cambio)
    if criterio not in ('lexicografico', 'neto_con_multa'):
        raise ValueError('criterio inválido')
    objetivos = [tarde, multa, utilidad] if criterio == 'lexicografico' else [utilidad]
    if ctx['red']:
        objetivos.append(ctx['red']['fin'])
    return d, ctx, utilidad, objetivos, []


def optimizar(d, *, backend='pulp', criterio='lexicografico', tiempo=30, fijaciones=None, evidencia=None):
    """Datos explícitos: T, M (cota válida), caja inicial/mínima, órdenes, capacidad,
    materiales, perfiles, flujos externos, ejercicios y tasas. Índice de período 0..T-1.
    Costo de venta y pago operativo por OT son importes totales externos, distintos.
    Criterio alternativo neto_con_multa solo para contrastar conflicto de instancia (g).
    """
    d, ctx, utilidad, objetivos, motivos = _preparar_corrida(d, criterio, fijaciones)
    if motivos:
        return dict(estado='Abstencion', backend=backend, criterio=criterio, motivos_abstencion=motivos)
    m, fino = ctx['m'], ctx['fino']
    status, sol, niveles = _resolver_niveles(m, objetivos, fino, backend, tiempo)
    if sol is None:
        return _resultado_no_optimo(d, status, backend, criterio)
    sol_solver = list(sol)
    sol_resultado = list(sol)
    resultado = _resultado_optimo(d, ctx, sol_resultado, utilidad, niveles, backend, criterio)
    if evidencia is not None:
        evidencia.update(variables=list(m.nombres), valores=[float(v) for v in sol_solver],
                         auditoria_caja_solver=resultado.get('auditoria_caja_solver'))
    return _completar_resultado(d,ctx,sol_resultado,resultado)


def _completar_resultado(d,ctx,sol,resultado):
    """Certifica vistas nuevas solo cuando se declararon sus datos."""
    if ctx['red']:
        from .acople_red import extraer_red
        extraer_red(d, ctx, sol, resultado)
    if 'capas_proyectadas' in d:
        from .capas_proyectadas import proyectar_capas
        resultado['capas_proyectadas'] = proyectar_capas(d['bloque_c39_capas'],resultado,**d['capas_proyectadas'])
    return resultado



def _resultado_no_optimo(d, status, backend, criterio):
    """No emite instrucciones; adjunta cotas suficientes si la instancia es infactible."""
    r = dict(estado=status, backend=backend, criterio=criterio)
    if status == 'Infeasible':
        from .diagnostico import diagnosticar_infactibilidad
        r['diagnostico'] = diagnosticar_infactibilidad(d)
    return r


def _asignacion_actividades(o, d, m, x, i, t, j):
    """Impone una asignación por actividad de cada orden."""
    for a, rh in o.get('actividades', {}).items():
        aa = {}
        for r, h in rh.items():
            if r not in d['capacidad'] or h < 0:
                raise ValueError('recurso/horas inválidos')
            k = x[i, a, r, t] = m.var(f'x:{i}:{a}:{r}:{t}', 0, 1, True)
            aa[k] = 1
        m.restr(sumar(aa, term(j, -1)), 0, 0)


def _flujos_orden(ventas, cost, pag, cob, add, t, j, precio, costo, pago, desc, inc, mul, destinos, T, d, cobros_fuera):
    """Acumula ventas, costos, pagos y cobros dentro o fuera del horizonte."""
    add(ventas, t, term(j, precio[t]))
    add(cost, t, term(j, costo[t] + precio[t] * (desc + inc) + mul))
    add(pag, t, term(j, pago[t] + mul))
    for destino, f in destinos:
        if destino < t or f < 0:
            raise ValueError('plazo inválido')
        if destino < T:
            add(cob, destino, term(j, precio[t] * f * (1 + d.get('igv', 0))))
        else:
            cobros_fuera = sumar(cobros_fuera, term(j, precio[t] * f * (1 + d.get('igv', 0))))
    return cobros_fuera


def _ir_por_ejercicio(ejercicios, ventas, cost, gastos, ingresos_ext, m, perdidas, ir, impuestos, sistema, aperturas, politica, comps, d, T, add, irc, ir_fuera):
    """Construye impuesto anual y compensaciones por cohorte."""
    for h, e in enumerate(ejercicios):
        u = sumar(*(sumar(ventas[t], esc(cost[t], -1)) for t in e))
        g = sum((gastos[t] - ingresos_ext[t] for t in e))
        lo, hi = m.intervalo(u)
        mp = max(0, hi - g)
        mn = max(0, g - lo)
        up = m.var(f'u+:{h}', 0, mp)
        un = perdidas[h] = m.var(f'u-:{h}', 0, mn)
        sg = m.var(f'signo_u:{h}', 0, 1, True)
        tax = m.var(f'ir:{h}', 0, mp * ir)
        impuestos.append(tax)
        m.restr({up: 1, sg: -mp}, u=0)
        m.restr({un: 1, sg: mn}, u=mn)
        m.restr(sumar(term(up), term(un, -1), esc(u, -1)), -g, -g)
        co = {}
        if sistema in ('A', 'B'):
            for j in sorted([*aperturas, *range(h)]):
                if politica['anos'] is not None and h - j > politica['anos']:
                    continue
                limite = aperturas[j] if j < 0 else m.ub[perdidas[j]]
                v = m.var(f'comp:{j}:{h}', 0, min(limite, mp))
                co[v] = 1
                comps[j].append(v)
            m.restr(sumar(co, term(up, -politica['fraccion'])), u=0)
        m.restr(sumar(term(tax), term(up, -ir), esc(co, ir)), 0, 0)
        k = d.get('ir_pago', {}).get(h, d.get('ir_pago', {}).get(str(h), e[-1]))
        if k is not None and k < T:
            add(irc, k, term(tax))
        else:
            ir_fuera = sumar(ir_fuera, term(tax))
    return ir_fuera


def _operaciones_periodo(d, T):
    """Prepara las operaciones de series del horizonte."""
    def vec(v):
        """Expande un escalar a todos los períodos."""
        return [v] * T if isinstance(v, (int, float)) else v

    def add(arr, t, a):
        """Acumula una expresión en un período."""
        arr[t] = sumar(arr[t], a)

    def ext(k):
        """Lee una serie de flujos externos."""
        return vec(d.get(k, 0))
    return vec, add, ext


def _componentes_modelo(d):
    """Prepara las colecciones independientes de variables y flujos."""
    T = d['T']
    P = range(T)
    M = d['M']
    m = Modelo()
    z = {}
    x = {}
    b = {}
    stock = {}
    L = {}
    caja = {}
    y = {}
    cost = [{} for _ in P]
    cob = [{} for _ in P]
    pag = [{} for _ in P]
    ventas = [{} for _ in P]
    compras = [{} for _ in P]
    amort = [{} for _ in P]
    inter = [{} for _ in P]
    tarde = {}
    multa = {}
    cambio = {}
    terminal = {}
    igvp = [{} for _ in P]
    irc = [{} for _ in P]
    if T < 1 or M <= 0:
        raise ValueError('horizonte/cota inválidos')

    vec, add, ext = _operaciones_periodo(d, T)
    return dict(
        T=T, P=P, m=m, z=z, x=x, b=b,
        stock=stock, L=L, caja=caja, y=y, cost=cost, cob=cob,
        pag=pag, ventas=ventas, compras=compras, amort=amort, inter=inter, tarde=tarde,
        multa=multa, cambio=cambio, terminal=terminal, igvp=igvp, irc=irc, vec=vec,
        add=add, ext=ext
    )


def _grupo(ctx, nombre, construir, *args, **kwargs):
    """Registra filas por familia para diagnóstico, sin modificar la matriz."""
    a = len(ctx['m'].filas)
    r = construir(*args, **kwargs)
    ctx.setdefault('grupos_restricciones', {})[nombre] = list(range(a, len(ctx['m'].filas)))
    return r


def _armar_matriz(d, ctx):
    """Agrega las restricciones financieras, operativas y del horizonte cercano."""
    T, P, m, z, x, b = (ctx['T'], ctx['P'], ctx['m'], ctx['z'], ctx['x'], ctx['b'])
    stock, L, caja, y, cost, cob = (ctx['stock'], ctx['L'], ctx['caja'], ctx['y'], ctx['cost'], ctx['cob'])
    pag, ventas, compras, amort, inter, tarde = (ctx['pag'], ctx['ventas'], ctx['compras'], ctx['amort'], ctx['inter'], ctx['tarde'])
    multa, cambio, terminal, igvp, irc, vec = (ctx['multa'], ctx['cambio'], ctx['terminal'], ctx['igvp'], ctx['irc'], ctx['vec'])
    add, ext = (ctx['add'], ctx['ext'])
    ordenes = d.get('ordenes', [])
    ids = [o['id'] for o in ordenes]
    if len(set(ids)) != len(ids):
        raise ValueError('OT duplicada')
    cobros_fuera = _grupo(ctx, "ordenes", _agregar_ordenes, d, m, P, T, ordenes, vec, add, z, x, ventas, cost,
                                     pag, cob, tarde, multa, cambio)
    red = None
    if 'red_cercana' in d:
        from .acople_red import agregar_red
        red = _grupo(ctx, "red", agregar_red, d, ctx)
    _grupo(ctx, "capacidad", _agregar_capacidad, d, m, P, ordenes, vec, add, z, x, y, terminal, pag, cost, red)
    cxp_fuera = _grupo(ctx, "materiales", _agregar_materiales, d, m, P, T, ordenes, vec, add, z, b, stock, compras, pag, red)
    deuda_fuera = _grupo(ctx, "prestamos", _agregar_prestamos, d, m, P, T, vec, add, L, cob, amort, inter, cost)
    favor, igv_fuera = _grupo(ctx, "igv", _agregar_igv, d, m, P, T, add, ventas, compras, igvp)
    ejercicios, impuestos, gastos, ingresos_ext, ir_fuera = _grupo(ctx, "ir", _agregar_ir, 
        d, m, P, T, add, ext, ventas, cost, irc)
    _grupo(ctx, "caja", _agregar_caja, d, m, P, vec, ext, caja, cob, pag, amort, inter, igvp, irc)
    fino = None
    if 'cercano' in d:
        from .programacion import agregar_cercano
        fino = _grupo(ctx, "cercano", agregar_cercano, m, d['cercano'], z, T, asignacion=x, ordenes=ordenes)
        from .reserva_slots import agregar_reservas
        _grupo(ctx, "reservas", agregar_reservas, d, ctx, fino)
        cambio = sumar(cambio, esc(fino['cambio'], d.get('penalizacion_cambio', 0)))
    if red:
        from .acople_red import caja_red
        _grupo(ctx, 'caja_red', caja_red, d, ctx, red)
        cambio = sumar(cambio, esc(red['cambio'], d.get('penalizacion_cambio', 0)))
    ctx.update(red=red, cobros_fuera=cobros_fuera, cxp_fuera=cxp_fuera, deuda_fuera=deuda_fuera, favor=favor, igv_fuera=igv_fuera, ejercicios=ejercicios, impuestos=impuestos, gastos=gastos, ingresos_ext=ingresos_ext, ir_fuera=ir_fuera, fino=fino, cambio=cambio)


def _resultado_optimo(d, ctx, sol, utilidad, niveles, backend, criterio):
    """Extrae y verifica las salidas de la solución certificada."""
    P, L, ejercicios, impuestos, y, ext = (ctx['P'], ctx['L'], ctx['ejercicios'], ctx['impuestos'], ctx['y'], ctx['ext'])
    cob, pag, amort, inter, igvp, irc = (ctx['cob'], ctx['pag'], ctx['amort'], ctx['inter'], ctx['igvp'], ctx['irc'])
    caja, ventas, ingresos_ext, cost, gastos, vec = (ctx['caja'], ctx['ventas'], ctx['ingresos_ext'], ctx['cost'], ctx['gastos'], ctx['vec'])
    fino, z, x, cobros_fuera, cxp_fuera, igv_fuera = (ctx['fino'], ctx['z'], ctx['x'], ctx['cobros_fuera'], ctx['cxp_fuera'], ctx['igv_fuera'])
    favor, T, ir_fuera, deuda_fuera, stock, b = (ctx['favor'], ctx['T'], ctx['ir_fuera'], ctx['deuda_fuera'], ctx['stock'], ctx['b'])
    cambio = (ctx['cambio'])
    flujos = _extraer_flujos(d, P, sol, L, ejercicios, impuestos, y, ext, cob, pag,
                             amort, inter, igvp, irc, caja, ventas, ingresos_ext, cost, gastos)
    from .proyeccion import reconstruir_caja_desde_flujos
    saldos, auditoria_caja = reconstruir_caja_desde_flujos(flujos, d['caja_inicial'])
    minimos = vec(d['caja_min'])
    if len(minimos) != len(saldos):
        raise ValueError('horizonte de caja no coincide con los mínimos declarados')
    from decimal import Decimal
    if any(Decimal(str(saldo)) < Decimal(str(minimo)) for saldo, minimo in zip(saldos, minimos)):
        raise ValueError('caja reconstruida perfora el mínimo declarado')
    for t, saldo in enumerate(saldos):
        sol[caja[t]] = saldo
        flujos[t]['caja_final'] = saldo
    if not ctx['m'].verificar(sol):
        raise ValueError('la solución CBC deja de ser factible al reconstruir caja desde flujos')
    from .proyeccion import verificar_flujos
    verificar_flujos(flujos, d['caja_inicial'], vec(d['caja_min']))
    max_residuo_caja_solver = max((abs(x['residuo_solver']) for x in auditoria_caja), default=0.0)
    max_desviacion_acumulada = max((abs(x['desviacion_solver_acumulada']) for x in auditoria_caja), default=0.0)
    resultado = dict(estado='Optimal', backend=backend, criterio=criterio, flujos=flujos,
        programacion_fina=[dict(id=i, recurso=r, inicio=t) for (i, r, t),
        j in fino['op'].items() if sol[j] > 0.5] if fino else [],
        programacion={i: t for (i, t), j in z.items() if sol[j] > 0.5},
        asignacion=[(i, a, r, t) for (i, a, r, t), j in x.items() if sol[j] > 0.5],
        caja=[float(sol[caja[t]]) for t in P], impuesto=[float(sol[j]) for j in impuestos],
        cxc_terminal=float(total(cobros_fuera, sol)), cxp_terminal=float(total(cxp_fuera, sol)),
        igv_por_pagar_terminal=float(total(igv_fuera, sol)),
        igv_favor_terminal=float(sol[favor[T - 1]]) if favor else 0.0,
        ir_por_pagar_terminal=float(total(ir_fuera, sol)), deuda_terminal=float(total(deuda_fuera, sol)),
        inventario={f'{k}:{t}': float(sol[j]) for (k, t), j in stock.items()},
        prestamos={f'{s}:{p}': float(sol[j]) * next((k.get('multiplo',
        1000) for k in d['perfiles'] if k['id'] == p)) for (s, p), j in L.items()},
        compras={f'{k}:{t}': float(sol[j]) for (k, t), j in b.items()},
        utilidad=float(-total(sumar(utilidad, esc(cambio, -1)), sol) - sum(gastos) + sum(ingresos_ext)),
        niveles=niveles,
        auditoria_caja_solver=dict(metodo='saldo reconstruido desde los flujos reportados, sin redondeo; valor bruto CBC y residuo preservados',
            restricciones_reverificadas=True, residuo_fila_maximo_solver=max_residuo_caja_solver,
            desviacion_acumulada_maxima_solver=max_desviacion_acumulada,
            por_periodo=auditoria_caja),
        advertencia='No certifica C39; caja y materiales por período, no por slot; deuda terminal no valora interés futuro')
    if 'c39_huella' in d:
        from .c39 import valorizar_actividades
        resultado['valor_actividades_a'] = valorizar_actividades(d, resultado['asignacion'])
        resultado['advertencia'] = ('[SUPUESTO: fixture B]; ' if d.get('fixture_c39') else 'C39 validado localmente; ') + 'requiere K4; caja y materiales por período, no por slot; no certifica operación'
    if d.get('cercano', {}).get('reserva_intraperiodo') is not None:
        modo = d['cercano']['reserva_intraperiodo'].get('modo', 'CONSERVADORA')
        from .auditoria_slots import auditar_slots
        resultado['saldos_slots'] = auditar_slots(d, resultado)
        resultado['reserva_intraperiodo'] = f'Certificada para política {modo} declarada; no equivale a hechos reales'
    return resultado
