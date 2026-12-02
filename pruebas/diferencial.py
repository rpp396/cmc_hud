"""Diferencial (87): estabilidad, característica de frenado, tiempo y bloqueo por 2.º armónico.

Lado 1 en I1–I3 (grupo A) y lado 2 en I4–I6 (grupo B), siempre con ternas trifásicas equilibradas: así el
grupo vectorial y la eliminación de secuencia cero solo aportan un giro de fase, y las corrientes se
expresan en por unidad de la corriente nominal de cada lado (en amperes secundarios del TC).

Convención: corrientes positivas entrando al objeto protegido por los dos lados; el lado 2 atrasa al
lado 1 en índice×30°. Una corriente pasante es entonces I2 = I1 girada (180° − índice×30°). El primer
ensayo (estabilidad) confirma esa convención: si el relé dispara ahí, el grupo o la polaridad no coinciden.
"""
from __future__ import annotations

import motor

ID = "diferencial"
TITULO = "Diferencial (87)"
DESCRIPCION = "Estabilidad ante falla pasante, característica Idif–Ifrenado, tiempo y bloqueo por 2.º armónico."
FRENOS = {"media": "(|I1| + |I2|) / 2", "suma": "|I1| + |I2|", "max": "máx(|I1|, |I2|)"}

CAMPOS = [
    {"titulo": "Objeto protegido", "campos": [
        {"id": "in1_A", "etiqueta": "Lado 1: I nominal (A sec.)", "tipo": "num", "min": 0.05, "paso": 0.01,
         "ayuda": "Corriente nominal del objeto vista en el secundario del TC de ese lado (= 1 pu)."},
        {"id": "in2_A", "etiqueta": "Lado 2: I nominal (A sec.)", "tipo": "num", "min": 0.05, "paso": 0.01},
        {"id": "indice", "etiqueta": "Índice horario (lado 2 atrasa ×30°)", "tipo": "sel",
         "opciones": [[n, f"{n}  ({'Yy0 / Dd0' if n == 0 else 'p. ej. Yd' + str(n) + ' / Dy' + str(n)})"] for n in (0, 1, 5, 6, 7, 11)]},
    ]},
    {"titulo": "Característica (en pu)", "campos": [
        {"id": "freno", "etiqueta": "Corriente de frenado", "tipo": "sel", "opciones": [[k, v] for k, v in FRENOS.items()]},
        {"id": "idif_min", "etiqueta": "Idif> (pu)", "tipo": "num", "min": 0.05, "paso": 0.01},
        {"id": "codo1", "etiqueta": "Codo 1 (pu de frenado)", "tipo": "num", "min": 0, "paso": 0.1},
        {"id": "pend1_pct", "etiqueta": "Pendiente 1 (%)", "tipo": "num", "min": 0, "max": 200, "paso": 1},
        {"id": "codo2", "etiqueta": "Codo 2 (pu de frenado)", "tipo": "num", "min": 0, "paso": 0.1},
        {"id": "pend2_pct", "etiqueta": "Pendiente 2 (%)", "tipo": "num", "min": 0, "max": 200, "paso": 1},
        {"id": "t_max_s", "etiqueta": "Tiempo de disparo máximo (s)", "tipo": "num", "min": 0.01, "paso": 0.005},
        {"id": "arm2_pct", "etiqueta": "Bloqueo por 2.º armónico (%)", "tipo": "num", "min": 0, "max": 60, "paso": 1, "vacio": "no ensayar"},
    ]},
    {"titulo": "Ensayos y tolerancias", "avanzado": True, "campos": [
        {"id": "frenos_pu", "etiqueta": "Buscar la característica en (pu de frenado)", "tipo": "lista", "vacio": "0,5; 1; 2"},
        {"id": "pasante_pu", "etiqueta": "Corriente pasante de estabilidad (pu)", "tipo": "num", "min": 0.1, "paso": 0.1},
        {"id": "tol_pct", "etiqueta": "Tolerancia de Idif (%)", "tipo": "num", "min": 0.5, "max": 30, "paso": 0.5},
        {"id": "tol_abs_pu", "etiqueta": "Tolerancia mínima (pu)", "tipo": "num", "min": 0, "paso": 0.005},
        {"id": "resolucion_pu", "etiqueta": "Resolución de la búsqueda (pu)", "tipo": "num", "min": 0.002, "max": 0.2, "paso": 0.002},
        {"id": "i_max_A", "etiqueta": "Corriente máxima por salida (A)", "tipo": "num", "min": 0.5, "max": 12.5, "paso": 0.5},
    ]},
]
DEFECTOS = {"in1_A": 1.0, "in2_A": 1.0, "indice": 0, "freno": "media", "idif_min": 0.2, "codo1": 0.5, "pend1_pct": 25.0,
            "codo2": 2.0, "pend2_pct": 50.0, "t_max_s": 0.05, "arm2_pct": 15.0, "frenos_pu": [0.5, 1.0, 2.0],
            "pasante_pu": 1.0, "tol_pct": 5.0, "tol_abs_pu": 0.02, "resolucion_pu": 0.01, "i_max_A": 12.5}
T_PROPIO = 0.025   # tiempo propio que se le supone al relé simulado


# ---------------------------------------------------------------- cálculo (sin valija)
def caracteristica(a: dict, ib: float) -> float:
    """Idif de disparo (pu) para una corriente de frenado ib (pu)."""
    s1, s2 = a["pend1_pct"] / 100, a["pend2_pct"] / 100
    if ib <= a["codo1"]:
        return a["idif_min"]
    if ib <= a["codo2"]:
        return a["idif_min"] + s1 * (ib - a["codo1"])
    return a["idif_min"] + s1 * (a["codo2"] - a["codo1"]) + s2 * (ib - a["codo2"])


def lados(freno: str, ib: float, idif: float) -> tuple[float, float]:
    """Módulos (pu) de las corrientes de cada lado, en oposición, que dan ese frenado y esa diferencial."""
    if freno == "media":
        return ib + idif / 2, ib - idif / 2
    if freno == "suma":
        return (ib + idif) / 2, (ib - idif) / 2
    return ib, ib - idif          # máx


def idif_maxima(freno: str, ib: float) -> float:
    """Mayor Idif alcanzable con ese frenado (alimentación por un solo lado)."""
    return {"media": 2 * ib, "suma": ib, "max": ib}[freno]


def fasores(a: dict, i1_pu: float, i2_pu: float, arm2: float = 0.0) -> dict:
    """Ternas equilibradas: lado 1 en fase 0°, lado 2 en oposición compensando el índice horario."""
    f = {**motor.trifasico("i", round(i1_pu * a["in1_A"], 4), 0.0, canales=(1, 2, 3)),
         **motor.trifasico("i", round(i2_pu * a["in2_A"], 4), 180.0 - 30.0 * a["indice"], canales=(4, 5, 6))}
    if arm2:
        f = {c: {"a": v[0], "p": v[1], "f": v[2], "harmonics": [[2, round(arm2, 4), 0]]} for c, v in f.items()}
    return f


# ---------------------------------------------------------------- ajustes y plan
def normalizar(datos: dict) -> dict:
    a = motor.base(DEFECTOS, datos)
    a["indice"] = int(motor.num(a, "indice", 0, 11))
    motor.opcion(a, "freno", tuple(FRENOS))
    for k, lo, hi in (("in1_A", 0.05, 12.5), ("in2_A", 0.05, 12.5), ("idif_min", 0.05, 2), ("codo1", 0, 10), ("pend1_pct", 0, 200),
                      ("codo2", 0, 20), ("pend2_pct", 0, 200), ("t_max_s", 0.01, 2), ("pasante_pu", 0.1, 20), ("tol_pct", 0.5, 30),
                      ("tol_abs_pu", 0, 1), ("resolucion_pu", 0.002, 0.2), ("i_max_A", 0.5, motor.I_TOPE_A)):
        a[k] = motor.num(a, k, lo, hi)
    a["arm2_pct"] = motor.num(a, "arm2_pct", 0, 60, opcional=True) or None
    if a["codo2"] < a["codo1"]:
        raise ValueError("El codo 2 debe ser mayor o igual que el codo 1")
    a["frenos_pu"] = motor.lista(a, "frenos_pu", 0.05, 20, vacia=True)
    for ib in a["frenos_pu"]:
        if caracteristica(a, ib) * 1.1 > idif_maxima(a["freno"], ib):
            raise ValueError(f"Con frenado {ib:g} pu la característica ({caracteristica(a, ib):.2f} pu) queda fuera de lo que se puede "
                             "inyectar con ese frenado: usar un frenado mayor")
    i_max = _i_max(a)
    if i_max > a["i_max_A"]:
        raise ValueError(f"La prueba llega a {i_max:.2f} A por salida y el máximo permitido es {a['i_max_A']:g} A: "
                         "bajar los frenados o la corriente pasante")
    return a


def _i_max(a: dict) -> float:
    pu1, pu2 = [a["pasante_pu"], 2 * a["idif_min"] * 1.2], [a["pasante_pu"]]
    for ib in a["frenos_pu"]:
        i1, i2 = lados(a["freno"], ib, caracteristica(a, ib) * 1.5)
        pu1.append(i1)
        pu2.append(i2)
    arm = (1 + ((a["arm2_pct"] or 0) * 1.4 / 100) ** 2) ** 0.5     # RMS total con el armónico
    return max(max(pu1) * a["in1_A"] * arm, max(pu2) * a["in2_A"])


def plan(a: dict) -> dict:
    x_max = max(a["frenos_pu"] + [a["codo2"], a["pasante_pu"]]) * 1.25
    xs = sorted({0.0, a["codo1"], a["codo2"], x_max} | {x_max * k / 40 for k in range(41)})
    car = [[x, caracteristica(a, x)] for x in xs]
    k = a["tol_pct"] / 100
    banda = lambda s: [[x, max(0.0, y + s * max(y * k, a["tol_abs_pu"]))] for x, y in car]  # noqa: E731
    un_lado = [[x, idif_maxima(a["freno"], x)] for x in (0.0, x_max)]
    n = 2 + len(a["frenos_pu"]) * 8 + (2 if a["arm2_pct"] else 0)
    return {"resumen": f"Índice {a['indice']}, Idif> {a['idif_min']:g} pu, pendientes {a['pend1_pct']:g} % y {a['pend2_pct']:g} %; "
                       f"hasta {_i_max(a):.2f} A por salida.",
            "avisos": ["Necesita las seis salidas de corriente: I1–I3 (grupo A) e I4–I6 (grupo B). Si la valija tiene los "
                       "grupos en paralelo o en serie, cambiar la configuración de amplificadores antes de probar."],
            "inyecciones": n, "dur_max_s": 2 + max(1.0, a["t_max_s"] * 4), "canales": [f"i{k}" for k in range(1, 7)], "v_max": 0.0, "i_max": _i_max(a),
            "cableado": ["I1–I3 y N (grupo A) a las corrientes del lado 1 del relé.",
                         "I4–I6 y N (grupo B) a las corrientes del lado 2.",
                         "Polaridad: corriente entrando al objeto protegido por los dos lados."],
            "figura": {"x": {"titulo": f"corriente de frenado {FRENOS[a['freno']]} (pu)", "min": 0, "max": x_max},
                       "y": {"titulo": "corriente diferencial (pu)", "min": 0, "max": max(caracteristica(a, x_max) * 1.4, a["idif_min"] * 3)},
                       "lineas": [{"nombre": "característica", "puntos": car},
                                  {"nombre": "tolerancia", "puntos": banda(1), "estilo": "punteada"},
                                  {"puntos": banda(-1), "estilo": "punteada"},
                                  {"nombre": "alimentación por un lado", "puntos": un_lado, "estilo": "tenue"}],
                       "esperados": [{"x": ib, "y": caracteristica(a, ib), "texto": f"frenado {ib:g} pu\nIdif esperada {caracteristica(a, ib):.3f} pu"}
                                     for ib in a["frenos_pu"]]}}


# ---------------------------------------------------------------- ejecución
def correr(ctx: motor.Ctx, a: dict) -> None:
    cero = fasores(a, 0.0, 0.0)
    dur = max(1.0, a["t_max_s"] * 4)

    def opera_ideal(ib: float, idif: float, arm2_pct: float = 0.0) -> bool:
        if a["arm2_pct"] and arm2_pct >= a["arm2_pct"]:
            return False
        return idif >= caracteristica(a, ib) * ctx.desvio

    def tiro(ib: float, idif: float) -> float | None:
        i1, i2 = lados(a["freno"], ib, idif)
        t = ctx.disparo(cero, fasores(a, i1, i2), dur, opera=opera_ideal(ib, idif), demora=T_PROPIO)
        ctx.pausa()
        return t

    p = a["pasante_pu"]
    ctx.paso(f"Estabilidad: corriente pasante de {p:g} pu", dur + 1, "Si dispara acá, revisar el índice horario y la polaridad.")
    t = ctx.disparo(cero, fasores(a, p, p), dur, opera=False)
    ctx.anotar("Estabilidad", f"corriente pasante {p:g} pu", f"sin disparo en {motor.fmt(dur, 1)} s",
               "sin disparo" if t is None else f"disparó en {t:.4f} s", t is None, valor=t,
               **({"nota": "Disparó con corriente pasante: el índice horario, la polaridad o las corrientes nominales no coinciden "
                           "con el relé. Los ensayos siguientes no son válidos hasta corregirlo."} if t is not None else {}),
               punto={"x": _freno(a, p, p), "y": 0.0})
    ctx.pausa()

    ib0 = _freno(a, 2 * a["idif_min"], 0.0)
    ctx.paso(f"Tiempo de disparo con {2 * a['idif_min']:g} pu por el lado 1", dur + 1)
    t = ctx.disparo(cero, fasores(a, 2 * a["idif_min"], 0.0), dur, opera=opera_ideal(ib0, 2 * a["idif_min"]), demora=T_PROPIO)
    ctx.anotar("Tiempo", f"Idif = 2 × Idif> por el lado 1", f"≤ {motor.fmt(a['t_max_s'])} s", "no disparó" if t is None else f"{t:.4f} s",
               t is not None and t <= a["t_max_s"], valor=t)
    ctx.pausa()

    for ib in a["frenos_pu"]:
        esperado = caracteristica(a, ib)
        tol = max(esperado * a["tol_pct"] / 100, a["tol_abs_pu"])
        techo = min(esperado * 1.5, idif_maxima(a["freno"], ib))

        def dispara(idif: float, ib=ib) -> bool:
            ctx.paso(f"Característica con frenado {ib:g} pu: Idif {idif:.3f} pu", dur + 1)
            return tiro(ib, idif) is not None

        hallado, nota = ctx.buscar(dispara, esperado * 0.5, techo, a["resolucion_pu"], 9)
        ctx.anotar("Característica", f"frenado {ib:g} pu", f"{esperado:.3f} pu ± {tol:.3f} pu",
                   "no disparó" if hallado is None else f"{hallado:.3f} pu",
                   hallado is not None and not nota and abs(hallado - esperado) <= tol + a["resolucion_pu"], valor=hallado,
                   **({"nota": nota} if nota else {}), **({"punto": {"x": ib, "y": hallado}} if hallado is not None else {}))

    if a["arm2_pct"]:
        idif = 2 * a["idif_min"]
        for pct, debe_disparar in ((a["arm2_pct"] * 1.4, False), (a["arm2_pct"] * 0.6, True)):
            con_arm = fasores(a, idif, 0.0, pct / 100)
            pre = {c: dict(v, a=0.0) for c, v in con_arm.items()}
            ctx.paso(f"2.º armónico de {pct:.0f} %: {'debe disparar' if debe_disparar else 'debe bloquear'}", dur + 1)
            t = ctx.disparo(pre, con_arm, dur, opera=opera_ideal(ib0, idif, pct), demora=T_PROPIO)
            ctx.anotar("2.º armónico", f"{pct:.0f} % de 2.º armónico", "dispara" if debe_disparar else "bloquea (sin disparo)",
                       "sin disparo" if t is None else f"disparó en {t:.4f} s", (t is not None) == debe_disparar, valor=t)
            ctx.pausa()


def _freno(a: dict, i1: float, i2: float) -> float:
    return {"media": (i1 + i2) / 2, "suma": i1 + i2, "max": max(i1, i2)}[a["freno"]]
