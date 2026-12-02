"""Secuencias definidas por el usuario: una lista de estados que corre el secuenciador de la CMC."""
from __future__ import annotations

import re

import motor

ID = "secuencia"
TITULO = "Secuencia de estados"
DESCRIPCION = "Estados definidos a mano (prefalla, falla, posfalla…) con tiempos de disparo medidos por la valija."
CANALES = ("v1", "v2", "v3", "i1", "i2", "i3")
FASE0 = {"v1": 0.0, "v2": -120.0, "v3": 120.0, "i1": 0.0, "i2": -120.0, "i3": 120.0}

_cols = [{"id": "nombre", "etiqueta": "Estado", "tipo": "texto"}, {"id": "dur_s", "etiqueta": "Duración (s)", "tipo": "num", "paso": 0.1}]
for _c in CANALES:
    _cols += [{"id": _c, "etiqueta": f"{_c.upper()} ({'V' if _c[0] == 'v' else 'A'})", "tipo": "num", "paso": 0.1},
              {"id": _c + "p", "etiqueta": f"{_c.upper()} (°)", "tipo": "num", "paso": 1}]
_cols += [{"id": "f", "etiqueta": "f (Hz)", "tipo": "num", "paso": 0.1},
          {"id": "bo", "etiqueta": "Salidas binarias cerradas", "tipo": "texto", "vacio": "p. ej. 1, 2"},
          {"id": "al_disparar", "etiqueta": "Al disparar", "tipo": "sel",
           "opciones": [["sigue", "no espera el disparo"], ["salta", "pasa al estado siguiente"], ["termina", "termina la secuencia"]]},
          {"id": "t_esp_s", "etiqueta": "Disparo esperado (s)", "tipo": "num", "paso": 0.01, "vacio": "sin evaluar"}]

CAMPOS = [
    {"titulo": "Secuencia", "campos": [
        {"id": "estados", "etiqueta": "Estados", "tipo": "tabla", "ancha": True, "columnas": _cols},
        {"id": "tol_tiempo_pct", "etiqueta": "Tolerancia de tiempo (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "tol_tiempo_abs_s", "etiqueta": "Tolerancia mínima (s)", "tipo": "num", "min": 0, "paso": 0.005},
    ]},
]


def _estado(nombre: str, dur: float, v: float, i: float, al: str = "sigue", t_esp=None) -> dict:
    e = {"nombre": nombre, "dur_s": dur, "f": 50.0, "bo": "", "al_disparar": al, "t_esp_s": t_esp}
    for c in CANALES:
        e[c], e[c + "p"] = (v if c[0] == "v" else i), FASE0[c]
    return e


DEFECTOS = {"estados": [_estado("prefalla", 1.0, 63.5, 0.0), dict(_estado("falla", 2.0, 63.5, 0.0, "termina", 0.3), v1=30.0, i1=5.0, i1p=-60.0),
                        _estado("posfalla", 0.5, 63.5, 0.0)],
            "tol_tiempo_pct": 5.0, "tol_tiempo_abs_s": 0.03}


def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    estados, nombres = [], set()
    for k, e in enumerate(a.get("estados") or [], start=1):
        nombre = str(e.get("nombre") or f"estado{k}").strip()[:20]
        if nombre in nombres or nombre in ("end", "next"):
            raise ValueError(f"Nombre de estado repetido o reservado: {nombre!r}")
        nombres.add(nombre)
        n = {"nombre": nombre, "dur_s": motor.numero(e.get("dur_s"), f"duración de {nombre}", 0.01, 800),
             "f": motor.numero(e.get("f") if e.get("f") not in (None, "") else 50, f"frecuencia de {nombre}", 0, 1000),
             "al_disparar": e.get("al_disparar") or "sigue",
             "t_esp_s": None if e.get("t_esp_s") in (None, "") else motor.numero(e["t_esp_s"], f"disparo esperado de {nombre}", 0, 800)}
        motor.opcion(n, "al_disparar", ("sigue", "salta", "termina"))
        if n["t_esp_s"] is not None and n["al_disparar"] == "sigue":
            raise ValueError(f"{nombre}: para evaluar el disparo, el estado tiene que esperarlo (saltar o terminar al disparar)")
        for c in CANALES:
            n[c] = motor.numero(e.get(c) or 0, f"{c.upper()} de {nombre}", 0, 300 if c[0] == "v" else motor.I_TOPE_A)
            n[c + "p"] = motor.numero(e.get(c + "p") or 0, f"fase de {c.upper()} en {nombre}", -360, 360)
        bo = [int(x) for x in re.findall(r"\d+", str(e.get("bo") or ""))]
        if any(not 1 <= b <= 4 for b in bo):
            raise ValueError(f"{nombre}: las salidas binarias van de 1 a 4")
        n["bo"] = ", ".join(map(str, sorted(set(bo))))
        estados.append(n)
    if not estados:
        raise ValueError("Cargar al menos un estado")
    if len(estados) > 60:
        raise ValueError("Máximo 60 estados")
    a["estados"] = estados
    a["tol_tiempo_pct"], a["tol_tiempo_abs_s"] = motor.num(a, "tol_tiempo_pct", 0, 100), motor.num(a, "tol_tiempo_abs_s", 0, 10)
    return a


def _usados(a: dict) -> list[str]:
    return [c for c in CANALES if any(e[c] > 0 for e in a["estados"])]


def _barras(estados: list[dict], inicios: list[float] | None = None, fin: float | None = None) -> list[dict]:
    t, out = 0.0, []
    for k, e in enumerate(estados):
        t0 = inicios[k] if inicios else t
        t1 = (inicios[k + 1] if inicios and k + 1 < len(inicios) else fin) if inicios else t + e["dur_s"]
        out.append({"nombre": e["nombre"], "t0": round(t0, 4), "t1": round(t1 if t1 is not None else t0 + e["dur_s"], 4)})
        t += e["dur_s"]
    return out


def plan(a: dict) -> dict:
    usados = _usados(a)
    if not usados:
        raise ValueError("Todos los canales están en cero en todos los estados")
    total = sum(e["dur_s"] for e in a["estados"])
    v_max = max([e[c] for e in a["estados"] for c in usados if c[0] == "v"] or [0.0])
    i_max = max([e[c] for e in a["estados"] for c in usados if c[0] == "i"] or [0.0])
    return {"resumen": f"{len(a['estados'])} estados, {total:g} s en total; hasta {v_max:g} V y {i_max:g} A.", "avisos": [],
            "inyecciones": 1, "dur_max_s": total, "canales": usados, "v_max": v_max, "i_max": i_max,
            "cableado": [f"{', '.join(c.upper() for c in usados)} y N al relé."]
                        + (["Salidas binarias de la CMC según la secuencia."] if any(e["bo"] for e in a["estados"]) else []),
            "figura": {"tipo": "tiempo", "barras": _barras(a["estados"]), "marcas": [], "titulo": "secuencia prevista (s)"}}


def correr(ctx: motor.Ctx, a: dict) -> None:
    usados = _usados(a)
    con_bo = any(e["bo"] for e in a["estados"])
    estados = []
    for e in a["estados"]:
        st = {"name": e["nombre"], "duration": e["dur_s"], "phasors": {c: [e[c], e[c + "p"], e["f"]] for c in usados}}
        if con_bo:
            st["binary_outputs"] = {b.strip(): True for b in e["bo"].split(",") if b.strip()}
        if e["al_disparar"] == "termina":
            st["stop_on_trip"] = True
        elif e["al_disparar"] == "salta":
            st["on_trip"] = "next"
        estados.append(st)
    evaluados = [e for e in a["estados"] if e["t_esp_s"] is not None]
    total = sum(e["dur_s"] for e in a["estados"])
    ctx.paso(f"Secuencia de {len(estados)} estados", total + 1)
    # relé simulado: opera en los estados que tienen un disparo esperado, con el tiempo del primero
    res = ctx.secuencia(estados, [e["t_esp_s"] is not None for e in a["estados"]] if evaluados else None,
                        demora=evaluados[0]["t_esp_s"] if evaluados else 0.0)
    por_nombre = {e["nombre"]: e for e in a["estados"]}
    ejecutados, inicios, marcas = [], [], []
    for r in res["results"]:
        e = por_nombre.get(str(r["state"]))
        if e is None:
            continue
        ejecutados.append(e)
        inicios.append(float(r.get("start_s") or 0.0))
        t = r.get("trip_s")
        if t is not None:
            marcas.append({"t": round(inicios[-1] + t, 4), "texto": f"disparo en {e['nombre']}: {t:.4f} s"})
        if e["al_disparar"] == "sigue":
            ctx.anotar(e["nombre"], "estado sin espera de disparo", "—", f"{e['dur_s']:g} s", None)
        elif e["t_esp_s"] is None:
            ctx.anotar(e["nombre"], "tiempo de disparo", "sin evaluar", "sin disparo" if t is None else f"{t:.4f} s", None, valor=t)
        else:
            tt = motor.tol(e["t_esp_s"], a["tol_tiempo_pct"], a["tol_tiempo_abs_s"])
            ctx.anotar(e["nombre"], "tiempo de disparo", f"{motor.fmt(e['t_esp_s'])} s ± {motor.fmt(tt)} s",
                       "sin disparo" if t is None else f"{t:.4f} s", t is not None and abs(t - e["t_esp_s"]) <= tt, valor=t)
    for e in a["estados"]:
        if e not in ejecutados:
            ctx.anotar(e["nombre"], "no se ejecutó", "—", "la secuencia terminó antes", None)
    fin = res.get("off_s")
    ctx.figura({"tipo": "tiempo", "barras": _barras(ejecutados, inicios, fin), "marcas": marcas,
                "titulo": "secuencia ejecutada, reloj de la valija (s)"})
    ctx.extra["linea_de_tiempo"] = res.get("linea_de_tiempo")
