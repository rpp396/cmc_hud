"""Tiempo de operación teórico de una función de sobrecorriente (50/51).

M = I / arranque. TMS/TD es el multiplicador de tiempo del relé (time dial).

DT                     t = t_def_s
IEC 60255-151          t = TMS · k / (M^α − 1)
IEEE C37.112 / ANSI    t = TD · (A / (M^p − 1) + B)
US (SEL U1–U5)         misma forma que IEEE, con las constantes de esos relés

Las curvas ANSI son las que traen con ese nombre varios relés (p. ej. ABB serie 615); las moderadamente,
muy y extremadamente inversas coinciden con las IEEE. IEC STI (tiempo corto) no está en la norma IEC:
es la que usan varios fabricantes. Cada fabricante puede escalar el dial de otra forma: si los tiempos
medidos quedan todos corridos por un factor fijo, revisar cómo define el TD el relé.
"""
from __future__ import annotations

IEC = {  # nombre: (k, α, descripción)
    "IEC_NI": (0.14, 0.02, "IEC NI · normal inversa"),
    "IEC_VI": (13.5, 1.0, "IEC VI · muy inversa"),
    "IEC_EI": (80.0, 2.0, "IEC EI · extremadamente inversa"),
    "IEC_LTI": (120.0, 1.0, "IEC LTI · inversa de tiempo largo"),
    "IEC_STI": (0.05, 0.04, "IEC STI · inversa de tiempo corto"),
}
TIPO_A = {  # nombre: (A, B, p, descripción)
    "IEEE_MI": (0.0515, 0.1140, 0.02, "IEEE MI · moderadamente inversa"),
    "IEEE_VI": (19.61, 0.491, 2.0, "IEEE VI · muy inversa"),
    "IEEE_EI": (28.2, 0.1217, 2.0, "IEEE EI · extremadamente inversa"),
    "ANSI_NI": (0.0086, 0.0185, 0.02, "ANSI NI · normal inversa"),
    "ANSI_MI": (0.0515, 0.1140, 0.02, "ANSI MI · moderadamente inversa"),
    "ANSI_VI": (19.61, 0.491, 2.0, "ANSI VI · muy inversa"),
    "ANSI_EI": (28.2, 0.1217, 2.0, "ANSI EI · extremadamente inversa"),
    "ANSI_LTI": (0.086, 0.185, 0.02, "ANSI LTI · inversa de tiempo largo"),
    "ANSI_LTVI": (28.55, 0.712, 2.0, "ANSI LTVI · muy inversa de tiempo largo"),
    "ANSI_LTEI": (64.07, 0.250, 2.0, "ANSI LTEI · extremadamente inversa de tiempo largo"),
    "US_U1": (0.0104, 0.0226, 0.02, "US U1 · moderadamente inversa (SEL)"),
    "US_U2": (5.95, 0.180, 2.0, "US U2 · inversa (SEL)"),
    "US_U3": (3.88, 0.0963, 2.0, "US U3 · muy inversa (SEL)"),
    "US_U4": (5.64, 0.02434, 2.0, "US U4 · extremadamente inversa (SEL)"),
    "US_U5": (0.00342, 0.00262, 0.02, "US U5 · inversa de tiempo corto (SEL)"),
}
IEEE = TIPO_A   # nombre anterior, por compatibilidad
CURVAS = ["DT", *IEC, *TIPO_A]
NOMBRES = {"DT": "DT · tiempo definido", **{c: v[-1] for c, v in IEC.items()}, **{c: v[-1] for c, v in TIPO_A.items()}}
FAMILIAS = {"DT": "Tiempo definido", "IEC": "IEC 60255-151", "IEEE": "IEEE C37.112", "ANSI": "ANSI", "US": "US (SEL)"}


def familia(curva: str) -> str:
    return curva.upper().split("_")[0]


def es_inversa(curva: str) -> bool:
    return curva.upper() != "DT"


def tiempo(curva: str, multiplo: float, *, t_def_s: float = 0.0, tms: float = 1.0) -> float:
    """Tiempo de disparo esperado en s a `multiplo` veces el arranque (multiplo > 1)."""
    c = curva.upper()
    if multiplo <= 1:
        raise ValueError(f"múltiplo {multiplo:g}: por debajo del arranque no hay disparo")
    if c == "DT":
        return float(t_def_s)
    if c in IEC:
        k, alfa, _ = IEC[c]
        return tms * k / (multiplo ** alfa - 1)
    if c in TIPO_A:
        a, b, p, _ = TIPO_A[c]
        return tms * (a / (multiplo ** p - 1) + b)
    raise ValueError(f"curva desconocida {curva!r}; disponibles: {', '.join(CURVAS)}")


def formula(curva: str) -> str:
    """La ecuación de la curva con sus constantes, para mostrarla junto al ajuste."""
    c = curva.upper()
    if c == "DT":
        return "t = tiempo definido"
    if c in IEC:
        k, alfa, _ = IEC[c]
        return f"t = TMS · {k:g} / (M^{alfa:g} − 1)"
    a, b, p, _ = TIPO_A[c]
    return f"t = TD · ({a:g} / (M^{p:g} − 1) + {b:g})"
