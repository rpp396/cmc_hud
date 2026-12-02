"""Tensión 27/59: arranque y reposición por rampa, no disparo y tiempo definido."""
from __future__ import annotations

import motor

from . import _umbral

ID = "tension"
TITULO = "Tensión 27/59"
DESCRIPCION = "Mínima o máxima tensión con tiempo definido: arranque, reposición y tiempo de disparo."
MODOS = ("trifasica", "v1", "v2", "v3")

CAMPOS = [
    {"titulo": "Ajustes del relé", "campos": [
        {"id": "funcion", "etiqueta": "Función", "tipo": "sel", "opciones": [["59", "59 · máxima tensión"], ["27", "27 · mínima tensión"]]},
        {"id": "modo", "etiqueta": "Tensiones que varían", "tipo": "sel",
         "opciones": [["trifasica", "las tres fases"], ["v1", "solo V1"], ["v2", "solo V2"], ["v3", "solo V3"]]},
        {"id": "v_nom", "etiqueta": "Tensión nominal fase-neutro (V)", "tipo": "num", "min": 1, "paso": 0.1},
        {"id": "arranque_V", "etiqueta": "Arranque fase-neutro (V)", "tipo": "num", "min": 1, "paso": 0.1},
        {"id": "t_s", "etiqueta": "Tiempo de disparo (s)", "tipo": "num", "min": 0, "paso": 0.01},
    ]},
    {"titulo": "Rampa y tolerancias", "avanzado": True, "campos": [
        {"id": "margen_pct", "etiqueta": "Margen de la rampa (% del arranque)", "tipo": "num", "min": 0.5, "max": 30, "paso": 0.5},
        {"id": "paso_pct", "etiqueta": "Escalón de la rampa (%)", "tipo": "num", "min": 0.05, "max": 5, "paso": 0.05},
        {"id": "tol_arranque_pct", "etiqueta": "Tolerancia de arranque (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "histeresis_max_pct", "etiqueta": "Reposición: diferencia máxima (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "salto_pct", "etiqueta": "Salto para medir el tiempo (%)", "tipo": "num", "min": 1, "max": 50, "paso": 1},
        {"id": "tol_tiempo_pct", "etiqueta": "Tolerancia de tiempo (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "tol_tiempo_abs_s", "etiqueta": "Tolerancia mínima (s)", "tipo": "num", "min": 0, "paso": 0.005},
        {"id": "pre_s", "etiqueta": "Prefalla con tensión nominal (s)", "tipo": "num", "min": 0.2, "max": 20, "paso": 0.5},
    ]},
]
DEFECTOS = {"funcion": "59", "modo": "trifasica", "v_nom": 63.5, "arranque_V": 70.0, "t_s": 0.5, "margen_pct": 5.0,
            "paso_pct": 0.5, "tol_arranque_pct": 3.0, "histeresis_max_pct": 6.0, "salto_pct": 15.0, "tol_tiempo_pct": 5.0,
            "tol_tiempo_abs_s": 0.03, "pre_s": 1.0}


def reposo_activo(a: dict) -> bool:
    return a["funcion"] == "27"   # sin tensión aplicada, una mínima tensión ya tiene el disparo dado


def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    motor.opcion(a, "funcion", ("27", "59"))
    motor.opcion(a, "modo", MODOS)
    for k, lo, hi in (("v_nom", 1, 300), ("arranque_V", 1, 300), ("t_s", 0, 30), ("margen_pct", 0.5, 30), ("paso_pct", 0.05, 5),
                      ("tol_arranque_pct", 0, 50), ("histeresis_max_pct", 0, 50), ("salto_pct", 1, 50),
                      ("tol_tiempo_pct", 0, 100), ("tol_tiempo_abs_s", 0, 10), ("pre_s", 0.2, 20)):
        a[k] = motor.num(a, k, lo, hi)
    _umbral.validar(_p(a))
    _umbral.rampas(_p(a))
    return a


def _p(a: dict) -> dict:
    u, vn = a["arranque_V"], a["v_nom"]

    def fasores(v: float) -> dict:
        if a["modo"] == "trifasica":
            return motor.trifasico("v", v)
        return dict(motor.trifasico("v", vn), **{a["modo"]: [v, {"v1": 0.0, "v2": -120.0, "v3": 120.0}[a["modo"]], 50.0]})

    return {"grupo": "3F" if a["modo"] == "trifasica" else a["modo"].upper(), "unidad": "V", "dec": 2,
            "sentido": 1 if a["funcion"] == "59" else -1, "umbral": u, "t_s": a["t_s"], "reposo": vn, "fasores": fasores,
            "margen": u * a["margen_pct"] / 100, "paso": u * a["paso_pct"] / 100, "paso_s": a["t_s"] + 0.2, "pre_s": a["pre_s"],
            "tol_umbral": u * a["tol_arranque_pct"] / 100, "hist_max": u * a["histeresis_max_pct"] / 100,
            "salto": u * a["salto_pct"] / 100, "no_disparo": u * a["margen_pct"] / 100,
            "tol_t_pct": a["tol_tiempo_pct"], "tol_t_abs": a["tol_tiempo_abs_s"]}


def plan(a: dict) -> dict:
    p = _p(a)
    _, v_max = _umbral.extremos(p)
    return {"resumen": f"Función {a['funcion']}, arranque {a['arranque_V']:g} V en {a['t_s']:g} s; hasta {v_max:.1f} V fase-neutro.",
            "avisos": ["Mínima tensión: el contacto puede estar cerrado en reposo; cada ensayo empieza con tensión nominal."]
                      if a["funcion"] == "27" else [],
            "inyecciones": 3, "dur_max_s": _umbral.duracion(p), "canales": ["v1", "v2", "v3"], "v_max": v_max, "i_max": 0.0,
            "cableado": ["V1, V2, V3 y N de la CMC a las entradas de tensión del relé."],
            "figura": _umbral.figura(p, "tensión fase-neutro (V)")}


def correr(ctx: motor.Ctx, a: dict) -> None:
    _umbral.correr(ctx, _p(a))
