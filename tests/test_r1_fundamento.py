"""R1: ficha de fundamento. Oráculo del método estadístico: caso MINCUAD de Oria (SEM 03, hoja «02 Caso MINCUAD»,
filas 4–27): horas máquina R² 0.9655036, R² ajustado 0.9639356, b 6.0001206, a 57538.1357; horas MOD R² 0.3018999,
R² ajustado 0.2701681. Datos copiados en tests/datos/oria_mincuad/mincuad.csv con su fila de origen."""
import csv, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'src'))
from reyna_local import fundamento as F, contrato
D = list(csv.DictReader(open(pathlib.Path(__file__).parent / 'datos/oria_mincuad/mincuad.csv')))


def test_mincuad_horas_maquina():
    r = F.regresion([(float(x['horas_maquina']), float(x['cif_hm'])) for x in D])
    assert r['n'] == 24 and abs(r['r2'] - 0.9655036495) < 1e-8 and abs(r['r2_ajustado'] - 0.9639356336) < 1e-8
    assert abs(r['b'] - 6.0001206028) < 1e-8 and abs(r['a'] - 57538.1357043) < 1e-5
    assert abs(r['b_ic95'][0] - 5.4986558333) < 1e-3 and abs(r['b_ic95'][1] - 6.5015853723) < 1e-3   # Excel: 5.4987 – 6.5016
    assert F.nivel(r) == 'sustentado'


def test_mincuad_horas_mod_no_proporcional():
    r = F.regresion([(float(x['horas_mod']), float(x['cif_hmod'])) for x in D])
    assert abs(r['r2'] - 0.3018999244) < 1e-8 and abs(r['r2_ajustado'] - 0.2701681028) < 1e-8
    assert F.nivel(r) == 'débil'


def test_pocos_datos():
    assert F.nivel(F.regresion([(1, 2), (2, 4), (3, 7)])) == 'sin datos suficientes'


def test_servitec_publica_ficha():
    from reyna_local import resultados as RS
    libro = str(pathlib.Path(__file__).resolve().parents[1] / 'casos/libros/segundo.xlsx')
    r = RS.construir(libro, 'SRV', 'SERVITEC', '2025-08')
    assert contrato.validar(r) == []
    fu = r['fundamento']; a = {x['codigo']: x for x in fu['actividades']}
    assert abs(a['PRU']['tasa'] - 19.0) < 1e-6 and a['PRU']['capacidad_practica'] == 200 and a['PRU']['ocio_horas'] == 24
    assert a['BOB']['base_tasa'].startswith('uso') and abs(a['BOB']['tasa'] - 9500 / 550) < 1e-6
    assert all(x['proporcionalidad']['nivel'] in ('sin datos suficientes', 'débil', 'moderado', 'sustentado') for x in fu['actividades'])
    assert all(x['relevancia'] is not None for x in fu['actividades'])
