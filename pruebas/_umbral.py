"""Prueba genérica de una función con un umbral y tiempo definido (27/59, 81…): arranque y reposición
por rampa, no disparo antes del umbral y tiempo de disparo con un salto.

Parámetros `p` (los arma cada módulo):
  grupo, unidad, dec           texto de la magnitud ("V", "Hz") y decimales
  sentido                      +1 opera por encima del umbral, −1 por debajo
  umbral, t_s, reposo          umbral, tiempo definido y valor de reposo (prefalla)
  fasores(valor) -> dict       fasores para un valor de la magnitud
  margen, paso, paso_s, pre_s  la rampa va de umbral ∓ margen a umbral ± margen
  tol_umbral, hist_max         tolerancia del arranque y máxima diferencia arranque–reposición
  salto, no_disparo            distancia al umbral del ensayo de tiempo y del de no disparo
  tol_t_pct, tol_t_abs
"""
from __future__ import annotations

import motor


def rampas(p: dict) -> tuple[list[float], list[float]]:
    s, u, m = p["sentido"], p["umbral"], p["margen"]
    return motor.escalones(u - s * m, u + s * m, p["paso"]), motor.escalones(u + s * m, u - 2 * s * m, p["paso"])


def extremos(p: dict) -> tuple[float, float]:
    """Menor y mayor valor de la magnitud que se va a inyectar."""
    s, u = p["sentido"], p["umbral"]
    vals = [p["reposo"], u - 2 * s * p["margen"], u + s * p["margen"], u + s * p["salto"]]
    return min(vals), max(vals)


def duracion(p: dict) -> float:
    sube, baja = rampas(p)
    return max(motor.dur_rampa(len(sube), len(baja), p["paso_s"], p["pre_s"]), p["pre_s"] + p["t_s"] * 2 + 2)


def validar(p: dict) -> None:
    s = p["sentido"]
    if s * (p["reposo"] - p["umbral"]) >= 0:
        raise ValueError(f"El valor de reposo ({p['reposo']:g} {p['unidad']}) ya está del lado de operación del umbral "
                         f"({p['umbral']:g} {p['unidad']})")
    if p["paso_s"] <= p["t_s"]:
        raise ValueError(f"Cada escalón de la rampa ({p['paso_s']:g} s) debe durar más que el tiempo de disparo ({p['t_s']:g} s)")


def figura(p: dict, titulo_x: str) -> dict:
    s, u, t = p["sentido"], p["umbral"], p["t_s"]
    lejos = u + s * max(p["salto"] * 1.5, p["margen"] * 2)
    tt = motor.tol(t, p["tol_t_pct"], p["tol_t_abs"])
    return {"x": {"titulo": titulo_x}, "y": {"titulo": "tiempo de disparo (s)", "min": 0, "max": max(t * 2, 0.2)},
            "lineas": [{"nombre": "ajuste", "puntos": [[u, max(t * 2, 0.2)], [u, t], [lejos, t]]}],
            "verticales": [{"x": p["reposo"], "texto": "reposo"}],
            "esperados": [{"x": u + s * p["salto"], "y": t, "tol": tt,
                           "texto": f"{motor.fmt(u + s * p['salto'], p['dec'], p['unidad'])}\nesperado {motor.fmt(t)} s ± {motor.fmt(tt)} s"}]}


def correr(ctx: motor.Ctx, p: dict) -> None:
    s, u, t, un, dec, g = p["sentido"], p["umbral"], p["t_s"], p["unidad"], p["dec"], p["grupo"]
    f = lambda x: motor.fmt(x, dec, un)  # noqa: E731
    corr = (ctx.desvio - 1) * abs(p["salto"]) * s            # corrimiento del umbral del relé simulado
    hist_ideal = 0.3 * p["hist_max"]

    def ideal(v: float, bajando: bool) -> bool:
        return s * (v - (u + corr - (s * hist_ideal if bajando else 0))) >= 0

    sube, baja = rampas(p)
    ctx.paso(f"{g}: rampa de arranque {f(sube[0])} → {f(sube[-1])}", motor.dur_rampa(len(sube), len(baja), p["paso_s"], p["pre_s"]))
    r = ctx.rampa(sube, baja, p["fasores"], p["paso_s"], pre=p["fasores"](p["reposo"]), pre_s=p["pre_s"], ideal=ideal, demora=t)
    arr, rep = r["arranque"], r["reposicion"]
    ctx.anotar(g, "arranque (rampa)", f"{f(u)} ± {f(p['tol_umbral'])}", "no arrancó" if arr is None else f(arr),
               arr is not None and abs(arr - u) <= p["tol_umbral"] + 1e-9, valor=arr,
               **({"punto": {"x": arr, "y": t}} if arr is not None else {}))
    ctx.anotar(g, "reposición", f"a menos de {f(p['hist_max'])} del arranque", "no repuso" if rep is None else f(rep),
               arr is not None and rep is not None and abs(rep - arr) <= p["hist_max"] + 1e-9, valor=rep)
    ctx.pausa()

    v_no = u - s * p["no_disparo"]
    dur = 2 * t + 1
    ctx.paso(f"{g}: no disparo con {f(v_no)}", p["pre_s"] + dur)
    tr = ctx.disparo(p["fasores"](p["reposo"]), p["fasores"](v_no), dur, p["pre_s"], opera=ideal(v_no, False), demora=t)
    ctx.anotar(g, f"no dispara con {f(v_no)}", f"sin disparo en {motor.fmt(dur, 1)} s",
               "sin disparo" if tr is None else f"disparó en {tr:.4f} s", tr is None, valor=tr)
    ctx.pausa()

    v_si = u + s * p["salto"]
    tt = motor.tol(t, p["tol_t_pct"], p["tol_t_abs"])
    ctx.paso(f"{g}: tiempo de disparo con {f(v_si)}", p["pre_s"] + t * 1.5 + 1)
    tr = ctx.disparo(p["fasores"](p["reposo"]), p["fasores"](v_si), t * 1.5 + 1, p["pre_s"], opera=ideal(v_si, False), demora=t)
    ctx.anotar(g, f"tiempo con {f(v_si)}", f"{motor.fmt(t)} s ± {motor.fmt(tt)} s", "no disparó" if tr is None else f"{tr:.4f} s",
               tr is not None and abs(tr - t) <= tt, valor=tr, **({"punto": {"x": v_si, "y": tr}} if tr is not None else {}))
    ctx.pausa()
