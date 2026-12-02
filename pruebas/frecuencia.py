"""Frecuencia 81: arranque y reposición por rampa de frecuencia, no disparo y tiempo definido."""
from __future__ import annotations

import motor

from . import _umbral

ID = "frecuencia"
TITULO = "Frecuencia 81"
DESCRIPCION = "Sub o sobrefrecuencia con tiempo definido, con tensión nominal trifásica."

CAMPOS = [
    {"titulo": "Ajustes del relé", "campos": [
        {"id": "funcion", "etiqueta": "Función", "tipo": "sel", "opciones": [["81U", "81U · subfrecuencia"], ["81O", "81O · sobrefrecuencia"]]},
        {"id": "f_nom", "etiqueta": "Frecuencia nominal (Hz)", "tipo": "sel", "opciones": [[50, "50"], [60, "60"]]},
        {"id": "arranque_Hz", "etiqueta": "Arranque (Hz)", "tipo": "num", "min": 40, "max": 70, "paso": 0.01},
        {"id": "t_s", "etiqueta": "Tiempo de disparo (s)", "tipo": "num", "min": 0, "paso": 0.01},
        {"id": "v_nom", "etiqueta": "Tensión aplicada fase-neutro (V)", "tipo": "num", "min": 1, "paso": 0.1},
    ]},
    {"titulo": "Rampa y tolerancias", "avanzado": True, "campos": [
        {"id": "margen_Hz", "etiqueta": "Margen de la rampa (Hz)", "tipo": "num", "min": 0.02, "max": 2, "paso": 0.01},
        {"id": "paso_Hz", "etiqueta": "Escalón de la rampa (Hz)", "tipo": "num", "min": 0.001, "max": 0.5, "paso": 0.001},
        {"id": "tol_arranque_Hz", "etiqueta": "Tolerancia de arranque (Hz)", "tipo": "num", "min": 0, "paso": 0.005},
        {"id": "histeresis_max_Hz", "etiqueta": "Reposición: diferencia máxima (Hz)", "tipo": "num", "min": 0, "paso": 0.01},
        {"id": "salto_Hz", "etiqueta": "Salto para medir el tiempo (Hz)", "tipo": "num", "min": 0.05, "max": 5, "paso": 0.05},
        {"id": "tol_tiempo_pct", "etiqueta": "Tolerancia de tiempo (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "tol_tiempo_abs_s", "etiqueta": "Tolerancia mínima (s)", "tipo": "num", "min": 0, "paso": 0.005},
    ]},
]
DEFECTOS = {"funcion": "81U", "f_nom": 50, "arranque_Hz": 49.0, "t_s": 0.5, "v_nom": 63.5, "margen_Hz": 0.1, "paso_Hz": 0.01,
            "tol_arranque_Hz": 0.03, "histeresis_max_Hz": 0.06, "salto_Hz": 0.5, "tol_tiempo_pct": 5.0, "tol_tiempo_abs_s": 0.05}


def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    motor.opcion(a, "funcion", ("81U", "81O"))
    a["f_nom"] = int(motor.num(a, "f_nom", 50, 60))
    for k, lo, hi in (("arranque_Hz", 40, 70), ("t_s", 0, 30), ("v_nom", 1, 300), ("margen_Hz", 0.02, 2), ("paso_Hz", 0.001, 0.5),
                      ("tol_arranque_Hz", 0, 1), ("histeresis_max_Hz", 0, 2), ("salto_Hz", 0.05, 5),
                      ("tol_tiempo_pct", 0, 100), ("tol_tiempo_abs_s", 0, 10)):
        a[k] = motor.num(a, k, lo, hi)
    _umbral.validar(_p(a))
    _umbral.rampas(_p(a))
    return a


def _p(a: dict) -> dict:
    return {"grupo": a["funcion"], "unidad": "Hz", "dec": 3, "sentido": 1 if a["funcion"] == "81O" else -1,
            "umbral": a["arranque_Hz"], "t_s": a["t_s"], "reposo": float(a["f_nom"]),
            "fasores": lambda f: motor.trifasico("v", a["v_nom"], f=f),
            "margen": a["margen_Hz"], "paso": a["paso_Hz"], "paso_s": a["t_s"] + 0.2, "pre_s": 1.0,
            "tol_umbral": a["tol_arranque_Hz"], "hist_max": a["histeresis_max_Hz"], "salto": a["salto_Hz"],
            "no_disparo": a["margen_Hz"], "tol_t_pct": a["tol_tiempo_pct"], "tol_t_abs": a["tol_tiempo_abs_s"]}


def plan(a: dict) -> dict:
    p = _p(a)
    f_min, f_max = _umbral.extremos(p)
    return {"resumen": f"Función {a['funcion']}, arranque {a['arranque_Hz']:g} Hz en {a['t_s']:g} s; "
                       f"{a['v_nom']:g} V entre {f_min:.2f} y {f_max:.2f} Hz.",
            "avisos": [], "inyecciones": 3, "dur_max_s": _umbral.duracion(p), "canales": ["v1", "v2", "v3"],
            "v_max": a["v_nom"], "i_max": 0.0,
            "cableado": ["V1, V2, V3 y N de la CMC a las entradas de tensión del relé."],
            "figura": _umbral.figura(p, "frecuencia (Hz)")}


def correr(ctx: motor.Ctx, a: dict) -> None:
    _umbral.correr(ctx, _p(a))
