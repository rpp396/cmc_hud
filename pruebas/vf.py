"""Sobreexcitación V/f (24): no disparo bajo el arranque y tiempos contra etapas o una curva por puntos."""
from __future__ import annotations

import math

import motor

ID = "vf"
TITULO = "Sobreexcitación V/f (24)"
DESCRIPCION = "Tiempos de disparo contra etapas de tiempo definido o una curva por puntos, subiendo V o bajando f."

CAMPOS = [
    {"titulo": "Ajustes del relé", "campos": [
        {"id": "v_nom", "etiqueta": "Tensión nominal fase-neutro (V)", "tipo": "num", "min": 1, "paso": 0.1},
        {"id": "f_nom", "etiqueta": "Frecuencia nominal (Hz)", "tipo": "sel", "opciones": [[50, "50"], [60, "60"]]},
        {"id": "variar", "etiqueta": "Para subir V/f", "tipo": "sel", "opciones": [["V", "subir la tensión"], ["f", "bajar la frecuencia"]]},
        {"id": "tipo", "etiqueta": "Característica", "tipo": "sel",
         "opciones": [["etapas", "etapas de tiempo definido"], ["curva", "curva por puntos (interpolada)"]]},
        {"id": "tabla", "etiqueta": "Etapas o puntos de la curva", "tipo": "tabla", "columnas": [
            {"id": "vf_pu", "etiqueta": "V/f (pu)", "tipo": "num", "paso": 0.01},
            {"id": "t_s", "etiqueta": "Tiempo (s)", "tipo": "num", "paso": 0.1}]},
        {"id": "puntos_pu", "etiqueta": "Ensayar en V/f (pu)", "tipo": "lista", "vacio": "1,15; 1,25"},
    ]},
    {"titulo": "Tolerancias", "avanzado": True, "campos": [
        {"id": "margen_pu", "etiqueta": "No disparo: margen bajo el arranque (pu)", "tipo": "num", "min": 0.005, "max": 0.2, "paso": 0.005},
        {"id": "t_no_disparo_s", "etiqueta": "No disparo: tiempo de espera (s)", "tipo": "num", "min": 1, "max": 60, "paso": 1},
        {"id": "tol_tiempo_pct", "etiqueta": "Tolerancia de tiempo (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "tol_tiempo_abs_s", "etiqueta": "Tolerancia mínima (s)", "tipo": "num", "min": 0, "paso": 0.01},
    ]},
]
DEFECTOS = {"v_nom": 63.5, "f_nom": 50, "variar": "V", "tipo": "etapas",
            "tabla": [{"vf_pu": 1.1, "t_s": 10.0}, {"vf_pu": 1.2, "t_s": 2.0}], "puntos_pu": [1.15, 1.25],
            "margen_pu": 0.03, "t_no_disparo_s": 5.0, "tol_tiempo_pct": 5.0, "tol_tiempo_abs_s": 0.05}


def t_esperado(tabla: list[dict], tipo: str, pu: float) -> float | None:
    """Tiempo de disparo a `pu`; None por debajo del arranque. tabla ordenada por V/f creciente."""
    if pu < tabla[0]["vf_pu"]:
        return None
    if tipo == "etapas":   # opera la etapa más rápida entre las que ya arrancaron
        return min(e["t_s"] for e in tabla if e["vf_pu"] <= pu)
    for p0, p1 in zip(tabla, tabla[1:]):
        if p0["vf_pu"] <= pu <= p1["vf_pu"]:   # interpolación lineal en V/f y logarítmica en tiempo
            k = (pu - p0["vf_pu"]) / (p1["vf_pu"] - p0["vf_pu"])
            return math.exp(math.log(p0["t_s"]) + k * (math.log(p1["t_s"]) - math.log(p0["t_s"])))
    return tabla[-1]["t_s"]


def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    a["v_nom"] = motor.num(a, "v_nom", 1, 300)
    a["f_nom"] = int(motor.num(a, "f_nom", 50, 60))
    motor.opcion(a, "variar", ("V", "f"))
    motor.opcion(a, "tipo", ("etapas", "curva"))
    tabla = []
    for k, fila in enumerate(a.get("tabla") or [], start=1):
        tabla.append({"vf_pu": motor.numero(fila.get("vf_pu"), f"V/f de la fila {k}", 1.001, 2.0),
                      "t_s": motor.numero(fila.get("t_s"), f"tiempo de la fila {k}", 0.01, 600)})
    if not tabla:
        raise ValueError("Cargar al menos una etapa o punto de la curva")
    a["tabla"] = sorted(tabla, key=lambda e: e["vf_pu"])
    if len({e["vf_pu"] for e in tabla}) < len(tabla):
        raise ValueError("Hay dos filas con el mismo V/f")
    a["puntos_pu"] = motor.lista(a, "puntos_pu", 1.001, 2.0)
    if a["puntos_pu"][0] < a["tabla"][0]["vf_pu"]:
        raise ValueError(f"El punto {a['puntos_pu'][0]:g} pu está por debajo del arranque ({a['tabla'][0]['vf_pu']:g} pu)")
    for k, lo, hi in (("margen_pu", 0.005, 0.2), ("t_no_disparo_s", 1, 60), ("tol_tiempo_pct", 0, 100), ("tol_tiempo_abs_s", 0, 10)):
        a[k] = motor.num(a, k, lo, hi)
    return a


def fasores(a: dict, pu: float) -> dict:
    if a["variar"] == "V":
        return motor.trifasico("v", a["v_nom"] * pu, f=float(a["f_nom"]))
    return motor.trifasico("v", a["v_nom"], f=round(a["f_nom"] / pu, 4))


def plan(a: dict) -> dict:
    tabla, pts = a["tabla"], a["puntos_pu"]
    arr = tabla[0]["vf_pu"]
    tiempos = [t_esperado(tabla, a["tipo"], p) for p in pts]
    x_max = max(pts[-1], tabla[-1]["vf_pu"]) + 0.05
    xs = [arr + (x_max - arr) * k / 100 for k in range(101)]
    v_max = a["v_nom"] * (pts[-1] if a["variar"] == "V" else 1)
    como = f"hasta {v_max:.1f} V a {a['f_nom']} Hz" if a["variar"] == "V" else f"{a['v_nom']:g} V bajando hasta {a['f_nom'] / pts[-1]:.2f} Hz"
    return {"resumen": f"Arranque {arr:g} pu; {len(pts)} tiempos, {como}.", "avisos": [],
            "inyecciones": len(pts) + 1, "dur_max_s": max(max(tiempos) * 1.5 + 2, a["t_no_disparo_s"] + 1),
            "canales": ["v1", "v2", "v3"], "v_max": v_max, "i_max": 0.0,
            "cableado": ["V1, V2, V3 y N de la CMC a las entradas de tensión del relé."],
            "figura": {"x": {"titulo": "V/f (pu)", "min": 1.0, "max": x_max},
                       "y": {"titulo": "tiempo de disparo", "log": True, "sufijo": " s"},
                       "lineas": [{"nombre": "característica", "puntos": [[x, t_esperado(tabla, a["tipo"], x)] for x in xs]}],
                       "verticales": [{"x": arr, "texto": "arranque"}],
                       "esperados": [{"x": p, "y": t, "tol": motor.tol(t, a["tol_tiempo_pct"], a["tol_tiempo_abs_s"]),
                                      "texto": f"{p:g} pu\nesperado {motor.fmt(t)} s"} for p, t in zip(pts, tiempos)]}}


def correr(ctx: motor.Ctx, a: dict) -> None:
    tabla = a["tabla"]
    arr_sim = tabla[0]["vf_pu"] * (1 + (ctx.desvio - 1) * 0.2)   # el desvío corre poco el arranque y de lleno el tiempo
    reposo = fasores(a, 1.0)
    pu = round(tabla[0]["vf_pu"] - a["margen_pu"], 4)
    ctx.paso(f"No disparo a {pu:g} pu", a["t_no_disparo_s"] + 1)
    t = ctx.disparo(reposo, fasores(a, pu), a["t_no_disparo_s"], opera=pu >= arr_sim, demora=1.0)
    ctx.anotar("V/f", f"no dispara a {pu:g} pu", f"sin disparo en {a['t_no_disparo_s']:g} s",
               "sin disparo" if t is None else f"disparó en {t:.3f} s", t is None, valor=t)
    ctx.pausa()
    for pu in a["puntos_pu"]:
        te = t_esperado(tabla, a["tipo"], pu)
        tt = motor.tol(te, a["tol_tiempo_pct"], a["tol_tiempo_abs_s"])
        ctx.paso(f"Tiempo de disparo a {pu:g} pu", te * 1.5 + 2)
        t = ctx.disparo(reposo, fasores(a, pu), te * 1.5 + 1, opera=pu >= arr_sim, demora=te)
        ctx.anotar("V/f", f"tiempo a {pu:g} pu", f"{motor.fmt(te)} s ± {motor.fmt(tt)} s",
                   "no disparó" if t is None else f"{t:.3f} s", t is not None and abs(t - te) <= tt, valor=t,
                   **({"punto": {"x": pu, "y": t}} if t is not None else {}))
        ctx.pausa()
