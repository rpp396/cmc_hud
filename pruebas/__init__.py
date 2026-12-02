"""Pruebas disponibles en cmc_hud, en el orden del menú."""
from . import (comtrade, diferencial, direccional, distancia, frecuencia, inyeccion, secuencia, sobrecorriente,
               tension, vf)

MODULOS = {m.ID: m for m in (inyeccion, secuencia, sobrecorriente, diferencial, distancia, vf, tension, frecuencia,
                             direccional, comtrade)}
