"""Direccional (67): bordes del sector de operación con un barrido de ángulo, y disparo / bloqueo.

Se inyectan tensiones y corrientes trifásicas equilibradas. El ángulo es lo que la corriente ATRASA a la
tensión de su misma fase (positivo = inductivo); cada fabricante expresa su ángulo característico con otra
referencia (p. ej. conexión en cuadratura), así que acá se ajusta lo que físicamente se inyecta.
"""
from __future__ import annotations

import math

import motor

ID = "direccional"
TITULO = "Direccional (67)"
DESCRIPCION = "Bordes del sector de operación por barrido de ángulo, disparo en el centro y bloqueo hacia atrás."

CAMPOS = [
    {"titulo": "Ajustes del relé", "campos": [
        {"id": "v_nom", "etiqueta": "Tensión fase-neutro (V)", "tipo": "num", "min": 1, "paso": 0.1},
        {"id": "i_A", "etiqueta": "Corriente de ensayo (A)", "tipo": "num", "min": 0.05, "max": 12.5, "paso": 0.1,
         "ayuda": "Por encima del arranque de la sobrecorriente direccional."},
        {"id": "angulo_centro", "etiqueta": "Centro del sector: I atrasa a V (°)", "tipo": "num", "min": -180, "max": 180, "paso": 1},
        {"id": "sector", "etiqueta": "Ancho total del sector (°)", "tipo": "num", "min": 10, "max": 350, "paso": 1},
        {"id": "t_s", "etiqueta": "Tiempo de disparo (s)", "tipo": "num", "min": 0, "paso": 0.01},
    ]},
    {"titulo": "Barrido y tolerancias", "avanzado": True, "campos": [
        {"id": "paso_grados", "etiqueta": "Escalón del barrido (°)", "tipo": "num", "min": 0.5, "max": 10, "paso": 0.5},
        {"id": "tol_grados", "etiqueta": "Tolerancia de los bordes (°)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "tol_tiempo_s", "etiqueta": "Tolerancia de tiempo (s)", "tipo": "num", "min": 0, "paso": 0.01},
    ]},
]
DEFECTOS = {"v_nom": 63.5, "i_A": 2.0, "angulo_centro": 45.0, "sector": 170.0, "t_s": 0.1, "paso_grados": 2.0,
            "tol_grados": 5.0, "tol_tiempo_s": 0.05}


def en_sector(angulo: float, centro: float, sector: float) -> bool:
    return abs((angulo - centro + 180) % 360 - 180) <= sector / 2


def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    for k, lo, hi in (("v_nom", 1, 300), ("i_A", 0.05, motor.I_TOPE_A), ("angulo_centro", -180, 180), ("sector", 10, 350),
                      ("t_s", 0, 10), ("paso_grados", 0.5, 10), ("tol_grados", 0, 45), ("tol_tiempo_s", 0, 5)):
        a[k] = motor.num(a, k, lo, hi)
    _barridos(a)
    return a


def _barridos(a: dict) -> tuple[list[float], list[float]]:
    """Desde el lado opuesto al centro hacia el centro, por cada lado: el primer disparo es un borde."""
    c, fuera = a["angulo_centro"], (360 - a["sector"]) / 2
    arranque = max(a["paso_grados"], fuera - 20)          # empieza 20° antes del borde esperado (o en el opuesto)
    return (motor.escalones(c - 180 + arranque, c, a["paso_grados"]), motor.escalones(c + 180 - arranque, c, a["paso_grados"]))


def fasores(a: dict, angulo: float) -> dict:
    return {**motor.trifasico("v", a["v_nom"]), **motor.trifasico("i", a["i_A"], fase=-angulo)}


def _xy(angulo: float) -> list[float]:   # la corriente dibujada respecto de V en el eje horizontal
    return [math.cos(math.radians(-angulo)), math.sin(math.radians(-angulo))]


def plan(a: dict) -> dict:
    c, s = a["angulo_centro"], a["sector"]
    b1, b2 = _barridos(a)
    paso_s = a["t_s"] + 0.2
    arco = [_xy(c - s / 2 + s * k / 60) for k in range(61)]
    return {"resumen": f"Sector de {s:g}° centrado en {c:g}° (I atrasa a V); {a['i_A']:g} A y {a['v_nom']:g} V trifásicos.",
            "avisos": [], "inyecciones": 4, "dur_max_s": max(motor.dur_rampa(max(len(b1), len(b2)), 0, paso_s), a["t_s"] * 2 + 3),
            "canales": ["v1", "v2", "v3", "i1", "i2", "i3"], "v_max": a["v_nom"], "i_max": a["i_A"],
            "cableado": ["V1–V3 y N a las tensiones del relé; I1–I3 y N (grupo A) a las corrientes.",
                         "Polaridad de las corrientes: entrando al relé por el borne de polaridad."],
            "figura": {"igual": True, "x": {"titulo": "en fase con V", "min": -1.25, "max": 1.25},
                       "y": {"titulo": "", "min": -1.25, "max": 1.25},
                       "lineas": [{"nombre": "sector de operación", "puntos": [[0, 0]] + arco + [[0, 0]], "relleno": True},
                                  {"nombre": "V (referencia)", "puntos": [[0, 0], [1.15, 0]], "estilo": "tenue"},
                                  {"nombre": "centro", "puntos": [[0, 0], _xy(c)], "estilo": "punteada"}],
                       "esperados": [{"x": _xy(b)[0], "y": _xy(b)[1], "texto": f"borde esperado {b:g}°"} for b in (c - s / 2, c + s / 2)]}}


def correr(ctx: motor.Ctx, a: dict) -> None:
    c, s, t = a["angulo_centro"], a["sector"], a["t_s"]
    c_sim = c + (ctx.desvio - 1) * 60          # el desvío gira el sector del relé simulado
    reposo = motor.trifasico("v", a["v_nom"])
    paso_s = t + 0.2
    bordes = []
    for nombre, barrido, esperado in (("borde inferior", _barridos(a)[0], c - s / 2), ("borde superior", _barridos(a)[1], c + s / 2)):
        ctx.paso(f"Barrido {barrido[0]:g}° → {barrido[-1]:g}°", motor.dur_rampa(len(barrido), 0, paso_s))
        r = ctx.rampa(barrido, [], lambda v: fasores(a, v), paso_s, pre=reposo,
                      ideal=lambda v, bajando: en_sector(v, c_sim, s), demora=t)
        b = r["arranque"]
        bordes.append(b)
        ctx.anotar("3F", nombre, f"{esperado:g}° ± {a['tol_grados']:g}°", "no operó" if b is None else f"{b:g}°",
                   b is not None and abs((b - esperado + 180) % 360 - 180) <= a["tol_grados"] + a["paso_grados"] / 2, valor=b,
                   **({"punto": {"x": _xy(b)[0], "y": _xy(b)[1]}} if b is not None else {}))
        ctx.pausa()
    if None not in bordes:
        medio = (bordes[0] + bordes[1]) / 2
        ctx.anotar("3F", "centro del sector", f"{c:g}° ± {a['tol_grados']:g}°", f"{medio:g}°", abs(medio - c) <= a["tol_grados"], valor=medio)

    ctx.paso(f"Disparo en el centro ({c:g}°)", t * 2 + 2)
    tr = ctx.disparo(reposo, fasores(a, c), t * 2 + 1, opera=en_sector(c, c_sim, s), demora=t)
    ctx.anotar("3F", f"dispara a {c:g}°", f"{motor.fmt(t)} s ± {motor.fmt(a['tol_tiempo_s'])} s",
               "no disparó" if tr is None else f"{tr:.4f} s", tr is not None and abs(tr - t) <= a["tol_tiempo_s"], valor=tr)
    ctx.pausa()
    atras = c + 180
    ctx.paso(f"Bloqueo hacia atrás ({atras:g}°)", t * 2 + 2)
    tr = ctx.disparo(reposo, fasores(a, atras), t * 2 + 1, opera=en_sector(atras, c_sim, s), demora=t)
    ctx.anotar("3F", f"no dispara a {atras:g}°", f"sin disparo en {motor.fmt(t * 2 + 1, 1)} s",
               "sin disparo" if tr is None else f"disparó en {tr:.4f} s", tr is None, valor=tr)
