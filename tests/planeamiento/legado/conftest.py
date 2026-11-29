"""Regression harness: find actual V3 spec; historical behavior remains explicit."""
import os
from planeamiento.especificacion import spec
os.environ.setdefault('SPEC_B',spec.__file__)
