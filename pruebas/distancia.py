"""Distancia (21): alcance y tiempo de cada zona con disparos a un lado y otro del borde.

Modelo de corriente constante: se fija la corriente de ensayo y la tensión de falla sale de la impedancia
(con k0 en las fallas a tierra). Si la tensión superara la nominal, se baja la corriente de ese disparo.
Impedancias en ohm secundarios, de secuencia positiva.
"""
from __future__ import annotations

import math

import motor

ID = "distancia"
TITULO = "Distancia (21)"
DESCRIPCION = "Alcance y tiempo de cada zona (mho o cuadrilateral) para fallas a tierra, bifásicas y trifásicas."
LAZOS = ("L1N", "L2N", "L3N", "L1L2", "L2L3", "L3L1", "L123")
GIRO = {"L1N": 0, "L2N": 1, "L3N": 2, "L1L2": 0, "L2L3": 1, "L3L1": 2, "L123": 0}   # rotación cíclica de fases

CAMPOS = [
    {"titulo": "Ajustes del relé", "campos": [
        {"id": "zonas", "etiqueta": "Zonas (ohm secundarios)", "tipo": "tabla", "columnas": [
            {"id": "nombre", "etiqueta": "Zona", "tipo": "texto"},
            {"id": "forma", "etiqueta": "Forma", "tipo": "sel", "opciones": [["mho", "mho"], ["quad", "cuadrilateral"]]},
            {"id": "alcance", "etiqueta": "Alcance Z (Ω)", "tipo": "num", "paso": 0.1},
            {"id": "r", "etiqueta": "Alcance R (Ω)", "tipo": "num", "paso": 0.1},
            {"id": "t_s", "etiqueta": "Tiempo (s)", "tipo": "num", "paso": 0.05},
            {"id": "dir", "etiqueta": "Dirección", "tipo": "sel", "opciones": [["adelante", "adelante"], ["atras", "atrás"]]}]},
        {"id": "angulo_linea", "etiqueta": "Ángulo de la línea (°)", "tipo": "num", "min": 30, "max": 89, "paso": 1},
        {"id": "k0_mod", "etiqueta": "k0 módulo", "tipo": "num", "min": 0, "max": 5, "paso": 0.01},
        {"id": "k0_ang", "etiqueta": "k0 ángulo (°)", "tipo": "num", "min": -180, "max": 180, "paso": 1},
        {"id": "lazos", "etiqueta": "Tipos de falla", "tipo": "varias",
         "opciones": [["L1N", "L1-N"], ["L2N", "L2-N"], ["L3N", "L3-N"], ["L1L2", "L1-L2"], ["L2L3", "L2-L3"], ["L3L1", "L3-L1"], ["L123", "trifásica"]]},
        {"id": "v_nom", "etiqueta": "Tensión nominal fase-neutro (V)", "tipo": "num", "min": 1, "paso": 0.1},
        {"id": "i_ensayo", "etiqueta": "Corriente de ensayo (A)", "tipo": "num", "min": 0.1, "max": 12.5, "paso": 0.1},
    ]},
    {"titulo": "Ensayos y tolerancias", "avanzado": True, "campos": [
        {"id": "factores", "etiqueta": "Disparos en (× alcance)", "tipo": "lista", "vacio": "0,95; 1,05"},
        {"id": "puntos", "etiqueta": "Puntos adicionales", "tipo": "tabla", "columnas": [
            {"id": "r", "etiqueta": "R (Ω)", "tipo": "num", "paso": 0.1}, {"id": "x", "etiqueta": "X (Ω)", "tipo": "num", "paso": 0.1}]},
        {"id": "buscar", "etiqueta": "Buscar el alcance de cada zona (más disparos)", "tipo": "bool"},
        {"id": "tol_alcance_pct", "etiqueta": "Tolerancia de alcance (%)", "tipo": "num", "min": 0.5, "max": 20, "paso": 0.5},
        {"id": "tol_tiempo_pct", "etiqueta": "Tolerancia de tiempo (%)", "tipo": "num", "min": 0, "paso": 0.5},
        {"id": "tol_tiempo_abs_s", "etiqueta": "Tolerancia mínima de tiempo (s)", "tipo": "num", "min": 0, "paso": 0.005},
        {"id": "i_min", "etiqueta": "Corriente mínima de un disparo (A)", "tipo": "num", "min": 0.05, "paso": 0.05},
    ]},
]
DEFECTOS = {"zonas": [{"nombre": "Z1", "forma": "mho", "alcance": 4.0, "r": 4.0, "t_s": 0.0, "dir": "adelante"},
                      {"nombre": "Z2", "forma": "mho", "alcance": 6.0, "r": 6.0, "t_s": 0.4, "dir": "adelante"}],
            "angulo_linea": 75.0, "k0_mod": 0.7, "k0_ang": 0.0, "lazos": ["L1N", "L1L2", "L123"], "v_nom": 63.5, "i_ensayo": 2.0,
            "factores": [0.95, 1.05], "puntos": [], "buscar": False, "tol_alcance_pct": 5.0, "tol_tiempo_pct": 5.0,
            "tol_tiempo_abs_s": 0.04, "i_min": 0.2}
T_INST = 0.03   # tiempo propio que se le supone al relé simulado en una zona instantánea


# ---------------------------------------------------------------- cálculo (sin valija)
def contorno(zona: dict, ang_linea: float, n: int = 72) -> list[list[float]]:
    """Borde de la zona en el plano R–X (lista cerrada de puntos)."""
    s = -1 if zona["dir"] == "atras" else 1
    if zona["forma"] == "mho":   # círculo que pasa por el origen, con el alcance como diámetro sobre el ángulo de línea
        c = motor.rect(zona["alcance"] / 2, ang_linea) * s
        return [[(c + motor.rect(zona["alcance"] / 2, 360 * k / n)).real, (c + motor.rect(zona["alcance"] / 2, 360 * k / n)).imag]
                for k in range(n + 1)]
    xr = zona["alcance"] * math.sin(math.radians(ang_linea))        # cuadrilateral simplificada: paralelogramo
    d = xr / math.tan(math.radians(ang_linea))
    pts = [(-zona["r"] / 2, 0.0), (zona["r"], 0.0), (zona["r"] + d, xr), (-zona["r"] / 2 + d, xr), (-zona["r"] / 2, 0.0)]
    return [[s * x, s * y] for x, y in pts]


def dentro(zona: dict, ang_linea: float, z: complex) -> bool:
    if zona["dir"] == "atras":
        z = -z
    if zona["forma"] == "mho":
        c = motor.rect(zona["alcance"] / 2, ang_linea)
        return abs(z - c) <= zona["alcance"] / 2 * (1 + 1e-9)
    xr = zona["alcance"] * math.sin(math.radians(ang_linea))
    r_base = z.real - z.imag / math.tan(math.radians(ang_linea))   # R llevado a X = 0 siguiendo el ángulo de línea
    return -1e-9 <= z.imag <= xr * (1 + 1e-9) and -zona["r"] / 2 - 1e-9 <= r_base <= zona["r"] * (1 + 1e-9)


def t_ideal(zonas: list[dict], ang_linea: float, z: complex, escala: float = 1.0) -> float | None:
    """Tiempo de la zona más rápida que contiene a z (None = no dispara). escala agranda las zonas (relé simulado)."""
    ts = [zn["t_s"] for zn in zonas if dentro(zn, ang_linea, z / escala)]
    return min(ts) if ts else None


def fasores_falla(lazo: str, z: complex, a: dict) -> tuple[dict, float]:
    """Fasores de V e I para una falla de impedancia z en el lazo dado. Devuelve (fasores, corriente usada)."""
    vn, i = a["v_nom"], a["i_ensayo"]
    k0 = motor.rect(a["k0_mod"], a["k0_ang"])
    if lazo.endswith("N"):
        zl, v_tope = z * (1 + k0), vn                 # V fase = I·Z·(1+k0)
    elif lazo == "L123":
        zl, v_tope = z, vn                            # V fase = I·Z
    else:
        zl, v_tope = 2 * z, math.sqrt(3) * vn         # V entre fases = 2·I·Z
    if abs(zl) * i > v_tope:
        i = v_tope / abs(zl)                          # la tensión de falla no puede pasar de la nominal
    v_f, fi = abs(zl) * i, math.degrees(math.atan2(zl.imag, zl.real))
    sanas = {"a": motor.rect(vn, 0), "b": motor.rect(vn, -120), "c": motor.rect(vn, 120)}
    cero = 0j
    if lazo.endswith("N"):
        v = dict(sanas, a=motor.rect(v_f, 0))
        ii = {"a": motor.rect(i, -fi), "b": cero, "c": cero}
    elif lazo == "L123":
        v = {k: motor.rect(v_f, g) for k, g in (("a", 0), ("b", -120), ("c", 120))}
        ii = {k: motor.rect(i, g - fi) for k, g in (("a", 0), ("b", -120), ("c", 120))}
    else:   # a-b: Va y Vb se acercan simétricamente al punto medio (−Vc/2); Vab conserva su dirección (+30°)
        medio, u = -sanas["c"] / 2, motor.rect(1, 30)
        v = {"a": medio + u * v_f / 2, "b": medio - u * v_f / 2, "c": sanas["c"]}
        ia = motor.rect(i, 30 - fi)
        ii = {"a": ia, "b": -ia, "c": cero}
    giro = GIRO[lazo]
    fases = ["a", "b", "c"]
    out = {}
    for k, rol in enumerate(fases):     # el rol "a" va a la fase 1+giro, girando todo −120° por paso
        n = (k + giro) % 3 + 1
        for pref, tabla in (("v", v), ("i", ii)):
            mod, ang = motor.polar(tabla[rol])
            out[f"{pref}{n}"] = [round(mod, 4), motor.grados(ang - 120 * giro), 50.0]
    return out, i


# ---------------------------------------------------------------- ajustes y plan
def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    zonas = []
    for k, z in enumerate(a.get("zonas") or [], start=1):
        zn = {"nombre": str(z.get("nombre") or f"Z{k}")[:12], "forma": z.get("forma") or "mho", "dir": z.get("dir") or "adelante",
              "alcance": motor.numero(z.get("alcance"), f"alcance de la zona {k}", 0.05, 500),
              "t_s": motor.numero(z.get("t_s"), f"tiempo de la zona {k}", 0, 20)}
        zn["r"] = motor.numero(z.get("r") if z.get("r") not in (None, "") else zn["alcance"], f"alcance R de la zona {k}", 0.05, 500)
        motor.opcion(zn, "forma", ("mho", "quad"))
        motor.opcion(zn, "dir", ("adelante", "atras"))
        zonas.append(zn)
    if not zonas:
        raise ValueError("Cargar al menos una zona")
    a["zonas"] = zonas
    a["lazos"] = motor.varias(a, "lazos", LAZOS)
    for k, lo, hi in (("angulo_linea", 30, 89), ("k0_mod", 0, 5), ("k0_ang", -180, 180), ("v_nom", 1, 300),
                      ("i_ensayo", 0.1, motor.I_TOPE_A), ("tol_alcance_pct", 0.5, 20), ("tol_tiempo_pct", 0, 100),
                      ("tol_tiempo_abs_s", 0, 5), ("i_min", 0.05, 5)):
        a[k] = motor.num(a, k, lo, hi)
    a["factores"] = motor.lista(a, "factores", 0.1, 3, vacia=True)
    a["puntos"] = [{"r": motor.numero(p.get("r"), "R del punto", -500, 500), "x": motor.numero(p.get("x"), "X del punto", -500, 500)}
                   for p in (a.get("puntos") or [])]
    a["buscar"] = bool(a.get("buscar"))
    if not (a["factores"] or a["puntos"] or a["buscar"]):
        raise ValueError("No hay nada que ensayar: indicar factores de alcance, puntos o la búsqueda")
    for lazo, z, _ in ensayos(a):
        _, i = fasores_falla(lazo, z, a)
        if i < a["i_min"]:
            raise ValueError(f"El punto {abs(z):.2f} Ω en {lazo} necesitaría bajar la corriente a {i:.2f} A (mínimo {a['i_min']:g} A): "
                             "es una impedancia demasiado grande para la tensión nominal")
    return a


def ensayos(a: dict) -> list[tuple[str, complex, str]]:
    """(lazo, impedancia, descripción) de cada disparo previsto, sin la búsqueda."""
    out = []
    for lazo in a["lazos"]:
        for zn in a["zonas"]:
            ang = a["angulo_linea"] + (180 if zn["dir"] == "atras" else 0)
            for f in a["factores"]:
                out.append((lazo, motor.rect(zn["alcance"] * f, ang), f"{zn['nombre']} × {f:g}"))
        for p in a["puntos"]:
            out.append((lazo, complex(p["r"], p["x"]), f"punto R {p['r']:g} X {p['x']:g}"))
    return out


def _t_max(a: dict) -> float:
    return max(z["t_s"] for z in a["zonas"])


def plan(a: dict) -> dict:
    lista_ens = ensayos(a)
    n = len(lista_ens) + (len(a["lazos"]) * len(a["zonas"]) * 7 if a["buscar"] else 0)
    ext = max(max(abs(c) for p in contorno(z, a["angulo_linea"]) for c in p) for z in a["zonas"])
    ext = max([ext] + [abs(z.real) for _, z, _ in lista_ens] + [abs(z.imag) for _, z, _ in lista_ens]) * 1.15
    vistos, esperados = set(), []
    for _, z, desc in lista_ens:
        if (z.real, z.imag) not in vistos:
            vistos.add((z.real, z.imag))
            t = t_ideal(a["zonas"], a["angulo_linea"], z)
            esperados.append({"x": z.real, "y": z.imag, "texto": f"{desc}\n{abs(z):.2f} Ω · " + ("no dispara" if t is None else f"dispara en {motor.fmt(t)} s")})
    linea = motor.rect(ext, a["angulo_linea"])
    return {"resumen": f"{len(a['zonas'])} zonas, {len(a['lazos'])} tipos de falla; {a['i_ensayo']:g} A y hasta {a['v_nom']:g} V.",
            "avisos": ["La forma cuadrilateral es un paralelogramo simplificado: sirve para elegir y dibujar los puntos, "
                       "no reproduce la característica exacta del fabricante."] if any(z["forma"] == "quad" for z in a["zonas"]) else [],
            "inyecciones": n, "dur_max_s": 1 + _t_max(a) * 1.5 + 1.5, "canales": ["v1", "v2", "v3", "i1", "i2", "i3"],
            "v_max": a["v_nom"], "i_max": a["i_ensayo"],
            "cableado": ["V1–V3 y N a las tensiones del relé; I1–I3 y N (grupo A) a las corrientes.",
                         "Dirección «adelante» = corriente entrando al relé por el borne de polaridad."],
            "figura": {"igual": True, "x": {"titulo": "R (Ω sec.)", "min": -ext, "max": ext}, "y": {"titulo": "X (Ω sec.)", "min": -ext, "max": ext},
                       "lineas": [{"nombre": z["nombre"], "puntos": contorno(z, a["angulo_linea"]), "serie": k} for k, z in enumerate(a["zonas"])]
                                 + [{"nombre": "ángulo de línea", "puntos": [[-linea.real, -linea.imag], [linea.real, linea.imag]], "estilo": "punteada"}],
                       "esperados": esperados}}


# ---------------------------------------------------------------- ejecución
def correr(ctx: motor.Ctx, a: dict) -> None:
    zonas, ang = a["zonas"], a["angulo_linea"]
    pre = motor.trifasico("v", a["v_nom"])
    t_max = _t_max(a)

    def tiro(lazo: str, z: complex) -> float | None:
        fas, _ = fasores_falla(lazo, z, a)
        t_sim = t_ideal(zonas, ang, z, ctx.desvio)
        return ctx.disparo(pre, fas, t_max * 1.5 + 1, opera=t_sim is not None, demora=max(t_sim or 0, T_INST))

    for lazo, z, desc in ensayos(a):
        te = t_ideal(zonas, ang, z)
        ctx.paso(f"{lazo}: {desc} ({abs(z):.2f} Ω)", t_max * 1.5 + 2)
        t = tiro(lazo, z)
        if te is None:
            ok, esperado = t is None, "sin disparo"
        else:
            tt = motor.tol(te, a["tol_tiempo_pct"], a["tol_tiempo_abs_s"])
            # una zona instantánea se acepta hasta la tolerancia mínima más el tiempo propio del relé
            ok = t is not None and (t <= te + tt + 0.04 if te == 0 else abs(t - te) <= tt)
            esperado = f"≤ {motor.fmt(tt + 0.04)} s" if te == 0 else f"{motor.fmt(te)} s ± {motor.fmt(tt)} s"
        ctx.anotar(lazo, f"{desc} ({abs(z):.2f} Ω)", esperado, "sin disparo" if t is None else f"{t:.4f} s", ok, valor=t,
                   punto={"x": z.real, "y": z.imag})
        ctx.pausa()

    if not a["buscar"]:
        return
    orden = sorted(zonas, key=lambda zn: zn["t_s"])
    for lazo in a["lazos"]:
        for zn in zonas:
            ang_z = ang + (180 if zn["dir"] == "atras" else 0)
            mas_lentas = [o["t_s"] for o in orden if o["t_s"] > zn["t_s"]]
            limite = (zn["t_s"] + mas_lentas[0]) / 2 if mas_lentas else t_max * 1.5 + 1   # separa «esta zona» de «la siguiente»

            def en_zona(mod: float, lazo=lazo, ang_z=ang_z, limite=limite) -> bool:
                ctx.paso(f"{lazo}: buscando el alcance de {zn['nombre']} ({mod:.3f} Ω)", t_max * 1.5 + 2)
                t = tiro(lazo, motor.rect(mod, ang_z))
                ctx.pausa()
                return t is not None and t < limite

            # «dispara» = cae fuera de la zona, para que la bisección devuelva el primer valor de afuera
            hallado, nota = ctx.buscar(lambda m: not en_zona(m), zn["alcance"] * 0.8, zn["alcance"] * 1.2, zn["alcance"] * 0.01, 9)
            tol_z = zn["alcance"] * a["tol_alcance_pct"] / 100
            p = motor.rect(hallado, ang_z) if hallado is not None else None
            ctx.anotar(lazo, f"alcance de {zn['nombre']}", f"{motor.fmt(zn['alcance'])} Ω ± {motor.fmt(tol_z)} Ω",
                       "no hallado" if hallado is None else f"{hallado:.3f} Ω", hallado is not None and not nota and abs(hallado - zn["alcance"]) <= tol_z,
                       valor=hallado, **({"nota": nota} if nota else {}), **({"punto": {"x": p.real, "y": p.imag}} if p else {}))
