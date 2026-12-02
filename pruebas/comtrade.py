"""Reproducción de un registro COMTRADE con la valija (API Realtime del bridge) y medición del disparo."""
from __future__ import annotations

import math
from pathlib import Path

import motor

ID = "comtrade"
TITULO = "Reproducir COMTRADE"
DESCRIPCION = "Reinyecta una oscilografía (.cfg/.dat o .cff) y mide el tiempo de disparo desde el inicio."
SALIDAS = ("v1", "v2", "v3", "i1", "i2", "i3")   # Realtime solo admite V1–V3 e I1–I3

CAMPOS = [
    {"titulo": "Registro", "campos": [
        {"id": "archivo", "etiqueta": "Archivo (.cfg, .dat o .cff, ruta completa)", "tipo": "texto", "vacio": "D:\\registros\\falla.cfg"},
        {"id": "mapeo", "etiqueta": "Qué canal del registro va a cada salida", "tipo": "tabla", "fija": True, "columnas": [
            {"id": "salida", "etiqueta": "Salida", "tipo": "fijo"},
            {"id": "canal", "etiqueta": "Canal del registro", "tipo": "texto", "vacio": "sin usar"}]},
        {"id": "lado", "etiqueta": "Valores a inyectar", "tipo": "sel",
         "opciones": [["secondary", "secundarios (usa la relación del registro)"], ["primary", "primarios tal cual"]]},
        {"id": "escala", "etiqueta": "Escala", "tipo": "num", "min": 0.001, "max": 100, "paso": 0.05},
        {"id": "t_inicio", "etiqueta": "Desde (s)", "tipo": "num", "min": 0, "paso": 0.01, "vacio": "inicio"},
        {"id": "t_fin", "etiqueta": "Hasta (s)", "tipo": "num", "min": 0, "paso": 0.01, "vacio": "final"},
        {"id": "medir", "etiqueta": "Medir el disparo en la entrada binaria", "tipo": "bool"},
    ]},
]
DEFECTOS = {"archivo": "", "mapeo": [{"salida": s.upper(), "canal": ""} for s in SALIDAS], "lado": "secondary", "escala": 1.0,
            "t_inicio": None, "t_fin": None, "medir": True}


def _leer(a: dict):
    motor.cargar_bridge()
    from cmc_bridge import comtrade as ct
    from cmc_bridge.dialect import REALTIME_MAX_FS
    try:
        rec = ct.read(a["archivo"])
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"No se pudo leer el registro: {e}") from None
    fs = min(float(rec.fs), REALTIME_MAX_FS)
    try:
        prep = ct.prepare_playback(rec, mapeo(a), fs, a["lado"], a["escala"], a["t_inicio"], a["t_fin"])
    except (KeyError, ValueError, IndexError) as e:
        nombres = ", ".join(c.name for c in rec.analog)
        raise ValueError(f"Canal del registro no encontrado ({e}). Canales disponibles: {nombres}") from None
    return rec, prep, fs


def mapeo(a: dict) -> dict:
    return {f["salida"].lower(): f["canal"] for f in a["mapeo"] if f["canal"]}


def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    a["archivo"] = str(a.get("archivo") or "").strip().strip('"')
    if not a["archivo"]:
        raise ValueError("Indicar la ruta del registro COMTRADE")
    if not Path(a["archivo"]).is_file():
        raise ValueError(f"No existe el archivo {a['archivo']}")
    por_salida = {str(f.get("salida", "")).lower(): str(f.get("canal") or "").strip() for f in (a.get("mapeo") or [])}
    a["mapeo"] = [{"salida": s.upper(), "canal": por_salida.get(s, "")} for s in SALIDAS]
    motor.opcion(a, "lado", ("secondary", "primary"))
    a["escala"] = motor.num(a, "escala", 0.001, 100)
    a["t_inicio"], a["t_fin"] = motor.num(a, "t_inicio", 0, 3600, opcional=True), motor.num(a, "t_fin", 0, 3600, opcional=True)
    a["medir"] = bool(a.get("medir"))
    if not mapeo(a):
        motor.cargar_bridge()
        from cmc_bridge import comtrade as ct
        try:
            nombres = ", ".join(c.name for c in ct.read(a["archivo"]).analog)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"No se pudo leer el registro: {e}") from None
        raise ValueError(f"Escribir en la tabla qué canal va a cada salida. Canales del registro: {nombres}")
    _, prep, _ = _leer(a)
    if prep["n"] == 0:
        raise ValueError("El recorte (desde / hasta) no deja ninguna muestra")
    return a


def plan(a: dict) -> dict:
    rec, prep, fs = _leer(a)
    dur = prep["n"] / fs
    rms = {s: pk / math.sqrt(2) for s, pk in prep["peaks"].items()}      # el bridge compara pico/√2 contra el límite
    v_max = max([x for s, x in rms.items() if s[0] == "v"] or [0.0])
    i_max = max([x for s, x in rms.items() if s[0] == "i"] or [0.0])
    base = {"v": max([pk for s, pk in prep["peaks"].items() if s[0] == "v"] or [1.0]) or 1.0,
            "i": max([pk for s, pk in prep["peaks"].items() if s[0] == "i"] or [1.0]) or 1.0}
    salto = max(1, prep["n"] // 500)
    lineas = [{"nombre": s.upper(), "serie": k, "fina": True,
               "puntos": [[round(j / fs, 5), round(float(y) / base[s[0]], 4)] for j, y in list(enumerate(sig))[::salto]]}
              for k, (s, sig) in enumerate(prep["signals"].items())]
    return {"resumen": f"{dur:.3f} s a {fs:g} muestras/s; picos equivalentes a {v_max:.1f} V y {i_max:.2f} A rms.",
            "avisos": list(rec.warnings)[:3] + [f"El gráfico está en por unidad del pico: 1 = {base['v']:.1f} V en tensiones y {base['i']:.2f} A en corrientes."],
            "inyecciones": 1, "dur_max_s": dur + 1, "canales": list(prep["signals"]), "v_max": v_max, "i_max": i_max,
            "cableado": [f"{', '.join(s.upper() for s in prep['signals'])} y N al relé."],
            "figura": {"x": {"titulo": "tiempo (s)", "min": 0, "max": dur}, "y": {"titulo": "por unidad del pico", "min": -1.1, "max": 1.1},
                       "lineas": lineas, "esperados": []}}


def correr(ctx: motor.Ctx, a: dict) -> None:
    p = plan(a)
    ctx.paso("Reproduciendo el registro", p["dur_max_s"] + 5)
    res = ctx.cmc.play_comtrade(a["archivo"], mapeo(a), side=a["lado"], scale=a["escala"], t_start=a["t_inicio"], t_stop=a["t_fin"],
                                trip_mask=1 << ctx.bit if a["medir"] else 0)
    ctx.anotar("Registro", "reproducción", f"{p['dur_max_s'] - 1:.3f} s", f"{res.get('elapsed_s', 0):.3f} s",
               None if not res.get("underflow") else False)
    if a["medir"]:
        t = res.get("trip_s")
        ctx.anotar("Registro", f"disparo en BI{a['bi_disparo']}", "—", "sin disparo" if t is None else f"{t:.4f} s desde el inicio", None,
                   valor=t, **({"punto": {"x": t, "y": 0.0}} if t is not None else {}))
