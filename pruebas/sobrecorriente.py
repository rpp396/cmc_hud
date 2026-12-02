"""Sobrecorriente 50/51: arranque y reposición por rampa, no disparo bajo el arranque y tiempos contra la curva."""
from __future__ import annotations

import curvas
import motor

ID = "sobrecorriente"
TITULO = "Sobrecorriente 50/51"
DESCRIPCION = "Arranque, reposición y tiempos de disparo contra la curva (tiempo definido, IEC o IEEE)."
FASES = ("i1", "i2", "i3")

CAMPOS = [
    {"titulo": "Ajustes del relé", "campos": [
        {"id": "fases", "etiqueta": "Fases a probar", "tipo": "varias", "opciones": [[f, f.upper()] for f in FASES]},
        {"id": "arranque_A", "etiqueta": "Arranque (A sec.)", "tipo": "num", "min": 0, "paso": 0.01},
        {"id": "curva", "etiqueta": "Curva", "tipo": "sel",
         "opciones": [[c, curvas.NOMBRES[c]] for c in curvas.CURVAS]},
        {"id": "tms", "etiqueta": "TMS / TD", "tipo": "num", "min": 0, "paso": 0.01, "si": {"curva": "!DT"}},
        {"id": "t_def_s", "etiqueta": "Tiempo definido (s)", "tipo": "num", "min": 0, "paso": 0.01, "si": {"curva": "DT"}},
        {"id": "multiplos", "etiqueta": "Múltiplos del arranque", "tipo": "lista", "vacio": "2; 5; 10"},
        {"id": "bi_arranque", "etiqueta": "Entrada del arranque (BI)", "tipo": "num", "min": 1, "max": 10, "paso": 1,
         "vacio": "sin contacto"},
    ]},
    {"titulo": "Tolerancias y límites", "avanzado": True, "campos": [
        {"id": "tol_tiempo_pct", "etiqueta": "Tolerancia de tiempo (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "tol_tiempo_abs_s", "etiqueta": "Tolerancia mínima (s)", "tipo": "num", "min": 0, "paso": 0.005},
        {"id": "tol_arranque_pct", "etiqueta": "Tolerancia de arranque (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "reposicion_min", "etiqueta": "Reposición mínima", "tipo": "num", "min": 0, "max": 1, "paso": 0.01},
        {"id": "no_disparo_x", "etiqueta": "No disparo a (× arranque)", "tipo": "num", "min": 0, "max": 1, "paso": 0.01},
        {"id": "i_max_A", "etiqueta": "Corriente máxima (A)", "tipo": "num", "min": 0, "max": 12.5, "paso": 0.5},
        {"id": "rampa_paso_x", "etiqueta": "Escalón de la rampa (× arranque)", "tipo": "num", "min": 0.001, "paso": 0.005},
        {"id": "rampa_paso_s", "etiqueta": "Duración del escalón (s)", "tipo": "num", "min": 0, "paso": 0.1, "vacio": "automática"},
    ]},
]
DEFECTOS = {"fases": ["i1"], "arranque_A": 1.0, "curva": "IEC_NI", "tms": 0.1, "t_def_s": 0.3, "multiplos": [2, 5, 10],
            "bi_arranque": None, "tol_tiempo_pct": 5.0, "tol_tiempo_abs_s": 0.03, "tol_arranque_pct": 5.0,
            "reposicion_min": 0.9, "no_disparo_x": 0.9, "i_max_A": 10.0, "rampa_desde_x": 0.9, "rampa_hasta_x": 1.1,
            "rampa_paso_x": 0.01, "rampa_reposicion_x": 0.8, "rampa_paso_s": None}


def t_esperado(a: dict, m: float) -> float:
    return curvas.tiempo(a["curva"], m, t_def_s=a["t_def_s"], tms=a["tms"])


def paso_rampa_s(a: dict) -> float | None:
    """Duración de cada escalón; None = la rampa no se puede hacer (curva inversa sin contacto de arranque)."""
    if a["rampa_paso_s"]:
        return a["rampa_paso_s"]
    if a["bi_arranque"]:
        return 0.2
    return None if curvas.es_inversa(a["curva"]) else a["t_def_s"] + 0.2


def _rampas(a: dict) -> tuple[list[float], list[float]]:
    ip = a["arranque_A"]
    return (motor.escalones(a["rampa_desde_x"] * ip, a["rampa_hasta_x"] * ip, a["rampa_paso_x"] * ip),
            motor.escalones(a["rampa_hasta_x"] * ip, a["rampa_reposicion_x"] * ip, a["rampa_paso_x"] * ip))


def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    a["fases"] = motor.varias(a, "fases", FASES)
    a["curva"] = motor.opcion(a, "curva", curvas.CURVAS)
    a["arranque_A"] = motor.num(a, "arranque_A", 0.01, 12.5)
    a["tms"], a["t_def_s"] = motor.num(a, "tms", 0.001), motor.num(a, "t_def_s", 0.001, 60)
    a["multiplos"] = motor.lista(a, "multiplos", 1.01)
    a["bi_arranque"] = int(motor.num(a, "bi_arranque", 1, 10, opcional=True) or 0) or None
    if a["bi_arranque"] == a["bi_disparo"]:
        raise ValueError("La entrada del arranque y la del disparo no pueden ser la misma")
    for k, lo, hi in (("tol_tiempo_pct", 0, 100), ("tol_tiempo_abs_s", 0, 10), ("tol_arranque_pct", 0, 100),
                      ("reposicion_min", 0, 1), ("no_disparo_x", 0.01, 0.99), ("i_max_A", 0.1, motor.I_TOPE_A),
                      ("rampa_desde_x", 0.1, 0.999), ("rampa_hasta_x", 1.001, 3), ("rampa_paso_x", 0.001, 0.5),
                      ("rampa_reposicion_x", 0.05, 0.999)):
        a[k] = motor.num(a, k, lo, hi)
    a["rampa_paso_s"] = motor.num(a, "rampa_paso_s", 0.05, 30, opcional=True) or None
    if a["rampa_reposicion_x"] >= a["rampa_desde_x"]:
        raise ValueError("La rampa de reposición debe terminar por debajo del inicio de la de arranque")
    i_mayor = max(a["multiplos"][-1], a["rampa_hasta_x"]) * a["arranque_A"]
    if i_mayor > a["i_max_A"]:
        raise ValueError(f"La prueba llega a {i_mayor:g} A y la corriente máxima permitida es {a['i_max_A']:g} A")
    _rampas(a)
    return a


def _dur(a: dict) -> float:
    sube, baja = _rampas(a)
    paso_s = paso_rampa_s(a)
    t_min = t_esperado(a, a["multiplos"][0])
    return max(motor.dur_rampa(len(sube), len(baja), paso_s) if paso_s else 0, 2 + t_min * 1.5, 2 + min(30.0, 2 * t_min + 1))


def plan(a: dict) -> dict:
    ip = a["arranque_A"]
    m_max = max(20.0, a["multiplos"][-1] * 1.25)
    ms = [1.03 * (m_max / 1.03) ** (k / 79) for k in range(80)]
    esperados = []
    for m in a["multiplos"]:
        te = t_esperado(a, m)
        tt = motor.tol(te, a["tol_tiempo_pct"], a["tol_tiempo_abs_s"])
        esperados.append({"x": m, "y": te, "tol": tt,
                          "texto": f"{m:g}× · {m * ip:g} A\nesperado {motor.fmt(te)} s ± {motor.fmt(tt)} s"})
    con_rampa = paso_rampa_s(a) is not None
    i_max = max(a["multiplos"][-1], a["rampa_hasta_x"] if con_rampa else 0) * ip
    fases = ", ".join(f.upper() for f in a["fases"])
    ms_tabla = sorted({1.5, 2, 3, 5, 10, 20, *a["multiplos"]})
    tabla = {"columnas": ["Múltiplo", "Corriente", "Tiempo de curva"],
             "filas": [[f"{m:g}×", f"{motor.fmt(m * ip)} A", f"{motor.fmt(t_esperado(a, m))} s"] for m in ms_tabla],
             "resaltadas": [m in a["multiplos"] for m in ms_tabla]}
    return {
        "resumen": f"{curvas.NOMBRES[a['curva']]} · fases {fases}, hasta {i_max:g} A.",
        "formula": curvas.formula(a["curva"]) if curvas.es_inversa(a["curva"]) else f"t = {a['t_def_s']:g} s para M > 1",
        "tabla": tabla,
        "avisos": [] if con_rampa else ["La rampa de arranque se omite: con curva inversa hace falta el contacto de arranque "
                                        "o indicar la duración del escalón."],
        "inyecciones": len(a["fases"]) * (len(a["multiplos"]) + 1 + (1 if con_rampa else 0)),
        "dur_max_s": _dur(a), "canales": list(a["fases"]), "v_max": 0.0, "i_max": i_max,
        "cableado": [f"{fases} y N (grupo A) de la CMC a las entradas de corriente del relé."]
                    + ([f"Contacto de arranque a BI{a['bi_arranque']}."] if a["bi_arranque"] else []),
        "figura": {"x": {"titulo": "corriente en múltiplos del arranque", "log": True, "min": 1, "max": m_max, "sufijo": "×"},
                   "y": {"titulo": "tiempo de disparo", "log": True, "sufijo": " s"},
                   "lineas": [{"nombre": "curva del ajuste", "puntos": [[m, t_esperado(a, m)] for m in ms]}],
                   "verticales": [{"x": a["i_max_A"] / ip, "texto": "corriente máxima"}], "esperados": esperados},
    }


def correr(ctx: motor.Ctx, a: dict) -> None:
    ip = a["arranque_A"]
    ip_sim = ip * ctx.desvio
    for fase in a["fases"]:
        g = fase.upper()
        cero = {fase: [0.0, 0, 50]}
        paso_s = paso_rampa_s(a)
        if paso_s is None:
            ctx.anotar(g, "arranque (rampa)", f"{ip:g} A", "omitido", None,
                       nota="Curva inversa sin contacto de arranque: cerca del arranque el disparo tarda demasiado para una "
                            "rampa. Indicar la entrada del contacto de arranque o la duración del escalón.")
        else:
            sube, baja = _rampas(a)
            ctx.paso(f"{g}: rampa de arranque {sube[0]:g} → {sube[-1]:g} A", motor.dur_rampa(len(sube), len(baja), paso_s))
            r = ctx.rampa(sube, baja, lambda v: {fase: [v, 0, 50]}, paso_s, pre=cero,
                          ideal=lambda v, bajando: v >= ip_sim * (0.95 if bajando else 1.0),
                          demora=0.02 if a["bi_arranque"] else a["t_def_s"],
                          bit=(a["bi_arranque"] or a["bi_disparo"]) - 1)
            arr, rep = r["arranque"], r["reposicion"]
            rel = rep / arr if arr and rep else None
            ctx.anotar(g, "arranque (rampa)", f"{ip:g} A ± {a['tol_arranque_pct']:g} %",
                       "no arrancó" if arr is None else f"{arr:.3f} A",
                       arr is not None and abs(arr - ip) <= ip * a["tol_arranque_pct"] / 100, valor=arr)
            ctx.anotar(g, "reposición / arranque", f"≥ {a['reposicion_min']:g}",
                       "no repuso" if rel is None else f"{rel:.3f} ({rep:.3f} A)",
                       rel is not None and rel >= a["reposicion_min"], valor=rel)
            ctx.pausa()

        x = a["no_disparo_x"]
        dur = min(30.0, 2 * t_esperado(a, a["multiplos"][0]) + 1)
        ctx.paso(f"{g}: no disparo a {x:g} × arranque ({x * ip:g} A)", dur + 1)
        t = ctx.disparo(cero, {fase: [x * ip, 0, 50]}, dur, opera=x * ip >= ip_sim, demora=a["t_def_s"])
        ctx.anotar(g, f"no dispara a {x:g}× ({x * ip:g} A)", f"sin disparo en {dur:.1f} s",
                   "sin disparo" if t is None else f"disparó en {t:.4f} s", t is None, valor=t)
        ctx.pausa()

        for m in a["multiplos"]:
            te = t_esperado(a, m)
            tt = motor.tol(te, a["tol_tiempo_pct"], a["tol_tiempo_abs_s"])
            ctx.paso(f"{g}: tiempo a {m:g} × arranque ({m * ip:g} A)", te * 1.5 + 2)
            t = ctx.disparo(cero, {fase: [m * ip, 0, 50]}, te * 1.5 + 1, opera=m * ip >= ip_sim, demora=te)
            ctx.anotar(g, f"tiempo a {m:g}× ({m * ip:g} A)", f"{te:.3f} s ± {tt:.3f} s",
                       "no disparó" if t is None else f"{t:.4f} s", t is not None and abs(t - te) <= tt, valor=t,
                       multiplo=m, esperado_s=round(te, 4), tol_s=round(tt, 4),
                       **({"punto": {"x": m, "y": t}} if t is not None else {}))
            ctx.pausa()
