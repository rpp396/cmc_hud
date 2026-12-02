"""Inyección manual: tensiones y corrientes fijas, con cambios en caliente y estado de la valija en vivo."""
from __future__ import annotations

import time

import motor

ID = "inyeccion"
TITULO = "Inyección manual"
DESCRIPCION = "Tensiones y corrientes a mano: encender, cambiar valores con las salidas encendidas y apagar."
MANUAL = True     # la interfaz muestra Encender / Aplicar cambios / Apagar
CANALES = ("v1", "v2", "v3", "v4", "i1", "i2", "i3", "i4", "i5", "i6")

CAMPOS = [
    {"titulo": "Salidas", "campos": [
        {"id": "canales", "etiqueta": "Fasores", "tipo": "tabla", "fija": True, "ancha": True, "columnas": [
            {"id": "canal", "etiqueta": "Salida", "tipo": "fijo"},
            {"id": "activo", "etiqueta": "Usar", "tipo": "bool"},
            {"id": "a", "etiqueta": "Amplitud (V o A rms)", "tipo": "num", "paso": 0.1},
            {"id": "p", "etiqueta": "Fase (°)", "tipo": "num", "paso": 1},
            {"id": "f", "etiqueta": "Frecuencia (Hz)", "tipo": "num", "paso": 0.1}]},
        {"id": "t_max_s", "etiqueta": "Apagar solo a los (s)", "tipo": "num", "min": 1, "paso": 1},
        {"id": "parar_con_bi", "etiqueta": "Apagar y medir el tiempo cuando se active la entrada de disparo", "tipo": "bool"},
    ]},
]
_F0 = {"v1": 0.0, "v2": -120.0, "v3": 120.0, "v4": 0.0, "i1": 0.0, "i2": -120.0, "i3": 120.0, "i4": 0.0, "i5": -120.0, "i6": 120.0}
DEFECTOS = {"canales": [{"canal": c.upper(), "activo": c in ("v1", "v2", "v3", "i1", "i2", "i3"), "a": 63.5 if c[0] == "v" else 1.0,
                         "p": _F0[c], "f": 50.0} for c in CANALES],
            "t_max_s": 30.0, "parar_con_bi": False}


def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    por_canal = {str(f.get("canal", "")).lower(): f for f in (a.get("canales") or [])}
    filas = []
    for c in CANALES:
        f = por_canal.get(c, {})
        filas.append({"canal": c.upper(), "activo": bool(f.get("activo")),
                      "a": motor.numero(f.get("a") or 0, f"amplitud de {c.upper()}", 0, 300 if c[0] == "v" else motor.I_TOPE_A),
                      "p": motor.numero(f.get("p") or 0, f"fase de {c.upper()}", -360, 360),
                      "f": motor.numero(f.get("f") if f.get("f") not in (None, "") else 50, f"frecuencia de {c.upper()}", 0, 1000)})
    a["canales"] = filas
    if not any(f["activo"] for f in filas):
        raise ValueError("Marcar al menos una salida para usar")
    a["t_max_s"] = motor.num(a, "t_max_s", 1, 3600)
    a["parar_con_bi"] = bool(a.get("parar_con_bi"))
    return a


def fasores(a: dict) -> dict:
    return {f["canal"].lower(): [f["a"], f["p"], f["f"]] for f in a["canales"] if f["activo"]}


def plan(a: dict) -> dict:
    activos = [f for f in a["canales"] if f["activo"]]
    v = [f["a"] for f in activos if f["canal"][0] == "V"]
    i = [f["a"] for f in activos if f["canal"][0] == "I"]
    return {"resumen": f"{len(activos)} salidas; hasta {max(v or [0]):g} V y {max(i or [0]):g} A, durante {a['t_max_s']:g} s como máximo.",
            "avisos": ["Con las salidas encendidas se pueden cambiar los valores de las salidas marcadas, hasta los límites de "
                       "bridge.local.json."] + (["I4–I6 necesitan el grupo de corriente B habilitado en la valija."]
                                                if any(f["canal"] in ("I4", "I5", "I6") for f in activos) else []),
            "inyecciones": 1, "dur_max_s": a["t_max_s"], "canales": [f["canal"].lower() for f in activos],
            "v_max": max(v or [0.0]), "i_max": max(i or [0.0]), "limites_bridge": True,
            "cableado": [f"{', '.join(f['canal'] for f in activos)} y N al equipo bajo prueba."],
            "figura": {"tipo": "fasores", "fasores": [{"nombre": f["canal"], "a": f["a"], "p": f["p"], "f": f["f"],
                                                       "clase": f["canal"][0].lower()} for f in activos]}}


def correr(ctx: motor.Ctx, a: dict) -> None:
    cmc, permitidos = ctx.cmc, set(plan(a)["canales"])
    ctx.paso("Salidas encendidas", a["t_max_s"], "Apagar termina la inyección.")
    cmc.set_phasors(fasores(a), on=True)
    t0, motivo, cambios = time.monotonic(), "tiempo máximo", 0
    try:
        while True:
            if ctx.detener.is_set():
                raise motor.Detenido()
            try:
                orden, datos = ctx.ordenes.get(timeout=0.15)
            except Exception:  # noqa: BLE001  (cola vacía)
                orden, datos = None, {}
            if orden == "apagar":
                motivo = "apagado por el usuario"
                break
            if orden == "aplicar":
                try:
                    nuevo = normalizar(dict(datos, bi_disparo=a["bi_disparo"]))
                    fuera = set(plan(nuevo)["canales"]) - permitidos
                    if fuera:
                        raise ValueError(f"{', '.join(sorted(c.upper() for c in fuera))} no estaba marcada al encender: apagar y volver a encender")
                    cmc.set_phasors({**{c: [0.0, 0.0, 50.0] for c in permitidos}, **fasores(nuevo)})
                    cambios += 1
                    ctx.evento("vivo", {"aviso": "Cambios aplicados."})
                except motor.Detenido:
                    raise
                except Exception as e:  # noqa: BLE001  (límites, valores inválidos): las salidas siguen como estaban
                    ctx.evento("vivo", {"aviso": f"No se aplicó: {e}"})
            transcurrido = time.monotonic() - t0
            mascara = cmc.read_binary_mask()
            sobrecarga = cmc.overloaded(cmc.status_register())
            ctx.evento("vivo", {"transcurrido_s": round(transcurrido, 1), "binarias": [bool(mascara >> k & 1) for k in range(10)],
                                "sobrecarga": sobrecarga})
            if sobrecarga:
                motivo = "sobrecarga en " + ", ".join(sobrecarga)
                break
            if a["parar_con_bi"] and mascara >> ctx.bit & 1:
                motivo = f"se activó BI{a['bi_disparo']}"
                break
            if transcurrido >= a["t_max_s"]:
                break
    finally:
        cmc.off()
    total = time.monotonic() - t0
    if motivo.startswith("sobrecarga"):
        ctx.extra["detencion"] = {"tipo": "aviso", "motivo": f"Se apagaron las salidas por {motivo} a los {total:.1f} s.",
                                  "detalle": "Circuito de corriente abierto o carga fuera de rango: revisar el cableado."}
    elif motivo == "tiempo máximo":
        ctx.extra["detencion"] = {"tipo": "aviso", "motivo": f"Se apagaron las salidas al llegar al tiempo máximo ({a['t_max_s']:g} s).",
                                  "detalle": "Se puede subir en «Apagar solo a los (s)», hasta el límite de bridge.local.json."}
    elif motivo.startswith("se activó"):
        ctx.extra["detencion"] = {"tipo": "info", "motivo": f"Se apagaron las salidas porque {motivo} a los {total:.1f} s."}
    ctx.anotar("Manual", "salidas encendidas", f"hasta {a['t_max_s']:g} s", f"{total:.1f} s ({motivo})",
               False if motivo.startswith("sobrecarga") else None,
               **({"nota": "Sobrecarga: circuito de corriente abierto o carga fuera de rango."} if motivo.startswith("sobrecarga") else {}))
    if a["parar_con_bi"]:
        activada = motivo.startswith("se activó")
        ctx.anotar("Manual", f"tiempo hasta BI{a['bi_disparo']}", "—", f"{total:.1f} s" if activada else "no se activó", None,
                   nota="Medido con el reloj de la PC (±0,2 s). Para tiempos precisos usar una secuencia.")
    if cambios:
        ctx.anotar("Manual", "cambios aplicados en caliente", "—", str(cambios), None)
