"""Cuantil de Student con gl enteros, sin dependencia nueva para el EXE.

Con t = sqrt(gl) tan(theta), la CDF positiva es 1/2 + 1/2 veces
la integral de cos(theta)^(gl-1) normalizada por su integral hasta pi/2.
La recurrencia de integración por partes y bisección son deterministas.
"""
import numpy as np


def _integral(theta, k):
    """Integral de cos(u)^k, de 0 a theta, mediante recurrencia par/impar."""
    seno = np.sin(theta)
    coseno = np.cos(theta)
    if k % 2:
        valor, inicio = seno, 3
    else:
        valor, inicio = theta, 2
    potencia = coseno ** (inicio - 1)
    for j in range(inicio, k + 1, 2):
        valor = (seno * potencia + (j - 1) * valor) / j
        potencia *= coseno * coseno
    return valor


def cuantil_t(p, gl):
    """Inversa vectorizada para 0 < p < 1, gl positivo entero."""
    if type(gl) is not int or gl < 1:
        raise ValueError('Student: grados de libertad inválidos')
    p = np.asarray(p, dtype=float)
    if not np.isfinite(p).all() or np.any((p <= 0) | (p >= 1)):
        raise ValueError('Student: probabilidades fuera de (0,1)')
    k = gl - 1
    destino = 2 * np.abs(p - .5) * _integral(np.array(np.pi / 2), k)
    lo = np.zeros_like(p)
    hi = np.full_like(p, np.pi / 2)
    for _ in range(52):
        medio = (lo + hi) / 2
        menor = _integral(medio, k) < destino
        lo = np.where(menor, medio, lo)
        hi = np.where(menor, hi, medio)
    return np.sign(p - .5) * np.sqrt(gl) * np.tan((lo + hi) / 2)
