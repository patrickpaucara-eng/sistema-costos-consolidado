"""Certificación de S20 en el entorno oficial; no cambia el parámetro de S14."""
import argparse,subprocess,sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--historia',type=Path,required=True); ap.add_argument('--verdad',type=Path,required=True)
    ap.add_argument('--riesgo',type=Path,required=True,help='R-1 de A; no usar el fixture de juicio para certificar calibración')
    ap.add_argument('--cedulas-base',type=Path); a=ap.parse_args()
    try:
        import pulp
    except ImportError:
        raise SystemExit('NO CERTIFICADO: requiere PuLP/CBC (certifica Claude)')
    if not pulp.PULP_CBC_CMD(msg=False).available(): raise SystemExit('NO CERTIFICADO: CBC ausente')
    env=dict(os.environ,PYTHONPATH=str(ROOT/'src'))
    p=subprocess.run([sys.executable,'-m','pytest','-q','-rs','tests/planeamiento'],cwd=ROOT,env=env,capture_output=True,text=True)
    print(p.stdout,end=''); print(p.stderr,end='',file=sys.stderr)
    if p.returncode or ' skipped' in p.stdout: raise SystemExit('NO CERTIFICADO: pruebas incompletas')
    from certificar_cbc import comparar,tabla,medir
    tiempo,cambios=medir('pulp'); tabla(comparar('pulp'),tiempo,cambios)
    from evidencia_s20 import generar,capitulo
    d=generar(a.historia,a.verdad,ROOT/'docs/planeamiento/evidencias/sesion20',a.riesgo,a.cedulas_base)
    if any('fixture B' in x for x in d['riesgo']['faltantes']): raise SystemExit('NO CERTIFICADO: riesgo de juicio fixture B')
    capitulo(d,ROOT/'docs/entrega/contenido/MN02_7_estocastico_predictivo.md')
    print('S20 pruebas completas; S14 sigue apagada. Ejecutar tools/verificar.py y revisar los límites metodológicos.')

if __name__=='__main__': main()
