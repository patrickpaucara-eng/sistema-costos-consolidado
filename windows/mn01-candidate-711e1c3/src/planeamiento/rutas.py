"""Ubicación de fuentes tanto en paquete ZIP autónomo como en árbol src/ del PR."""
from pathlib import Path

def fuentes():
    """Localiza las fuentes MN02 dentro del árbol de entrega."""
    p = Path(__file__).resolve()
    for padre in p.parents:
        for ruta in (padre / 'fuentes', padre / 'docs' / 'planeamiento' / 'fuentes'):
            if (ruta / 'contrato_A' / 'contrato.py').is_file():
                return ruta
    raise FileNotFoundError('fuentes MN02 ausentes')
