"""Ensayo MN02 con C39 publicado de ensambladora 2025-03.
La demanda, caja, precios, pagos, precedencias y fechas son SUPUESTOS explícitos.
No modifica C39 ni pretende representar pedidos realmente aceptados.
"""
from .preparacion_c39 import diagnosticar
from .c39 import armar_modelo

HUELLA = '71c4538e46843209ee84054cdbd0c27930b2dd7fd02cd6a28a34ce672b535170'


def plan_ensayo(b):
    """Tres motores de prueba: D1, D2 y E1, con stock directo de A."""
    if diagnosticar(b)['huella'] != HUELLA:
        raise ValueError('Caso de ensayo requiere C39 ensambladora marzo 2025 exacto')
    propuestas = []
    ordenes = {}
    for tipo, precio, pago, insumos in (
        ('D1', 11000, 1000, ('CMP_BLOQUE_ALU', 'CMP_CULATA_ALU', 'KIT_MEC')),
        ('D2', 11000, 1000, ('CMP_BLOQUE_ALU', 'CMP_CULATA_ALU', 'KIT_MEC')),
        ('E1', 9000, 900, ('BATERIA', 'KIT_ELEC')),
    ):
        ot = 'ENSAYO-' + tipo
        propuestas.append(dict(ot=ot, producto='CMP_MOTOR_' + tipo, cantidad=1,
            fecha_plan=dict(fecha='2025-03-31', fuente='[SUPUESTO: ensayo B]', vigente_desde='2025-03-01')))
        ordenes[ot] = dict(precio_total=precio, pago_operativo=pago, multa=0,
                           cobranza_dias=[[0, 1]], consumo_pendiente=dict.fromkeys(insumos, 1))
    return dict(periodos=['2025-03'], M=1, caja_inicial=5000, caja_min=500,
                fecha_corte='2025-03-01', almacenes=['ALM_ENS'], ordenes=ordenes,
                propuestas_ensayo=propuestas, ir=0, igv=0,
                inductores_horas={r['actividad']: r['inductor'] for r in b['tasas']})


def modelo_ensayo(b):
    """Modelo agregado de ensayo. Recursos nulos de A son grupos de actividad."""
    return armar_modelo(b, plan_ensayo(b))


def plan_cercano_ensayo(b):
    """48 slots de una hora y secuencias SUPUESTAS; no son turnos publicados por A."""
    from datetime import datetime, timedelta
    from math import ceil
    p = plan_ensayo(b)
    tareas, perfiles = [], {}
    rutas = {'D1': ('MECANIZAR', 'ARMAR_MOT', 'PROBAR_MOT'),
             'D2': ('MECANIZAR', 'ARMAR_MOT', 'PROBAR_MOT'),
             'E1': ('BOBINAR', 'ARMAR_MOT', 'PROBAR_MOT')}
    for tipo, ruta in rutas.items():
        ot = 'ENSAYO-' + tipo
        horas = {r['insumo']: r['cantidad'] for r in b['recetas']
                 if r['producto'] == 'CMP_MOTOR_' + tipo and r['tipo'] == 'ACTIVIDAD'}
        ids = [ot + ':' + a for a in ruta]
        for i, a in enumerate(ruta):
            tareas.append(dict(id=ids[i], ot=ot, actividad=a, recursos=[a],
                               duracion=ceil(horas[a]), predecesoras=ids[i-1:i] if i else []))
        dist = {ident: int(j == 0) for j, ident in enumerate(ids)}
        perfiles[ot] = dict(materiales={m: dict(dist) for m in p['ordenes'][ot]['consumo_pendiente']}, pago=dict(dist))
    recursos = {r for t in tareas for r in t['recursos']}
    materiales = {m for o in p['ordenes'].values() for m in o['consumo_pendiente']}
    inicio = datetime(2025, 3, 1)
    p['cercano'] = dict(periodos=[0]*48, capacidad={r: [1]*48 for r in sorted(recursos)},
        tareas=tareas, fechas_slots=[(inicio + timedelta(hours=i)).isoformat() for i in range(48)],
        duracion_slot_h=1, reserva_intraperiodo=dict(modo='POR_ACTIVIDAD',
        llegadas_confirmadas={m: [0]*48 for m in sorted(materiales)}, cobros_confirmados=[0]*48,
        pagos_externos_slots=[0]*48, perfiles_actividad=perfiles))
    return p
