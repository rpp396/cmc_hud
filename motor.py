"""Base común de las pruebas de cmc_hud: ajustes, límites, ejecución sobre cmc_bridge y guardado.

Cada prueba es un módulo de `pruebas/` con ID, TITULO, DESCRIPCION, CAMPOS, DEFECTOS, normalizar(datos),
plan(a) y correr(ctx, a). Acá está lo que comparten: el contexto `Ctx` (disparos, rampas, búsqueda de un
borde, anotación de resultados), el relé ideal del simulador y `ejecutar`, que arma la CMC, fija los
límites de seguridad de esa prueba, corre y guarda el JSON en resultados\\.
"""
from __future__ import annotations

import json
import math
import queue
import re
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

AQUI = Path(__file__).resolve().parent
BRIDGE_DIR = AQUI.parent / "cmc_bridge"
RESULTADOS = AQUI / "resultados"
AJUSTES = AQUI / "ajustes"

MARCA = "v4"          # solo en el simulador: canal que le dice al relé simulado "en este estado operás"
I_TOPE_A = 12.5       # por salida de corriente
SEQ_MAX_ESCALONES = 120

COMUNES = {"rele": "rele", "bi_disparo": 1, "umbral_V": None, "pausa_s": 2.0, "desvio_sim_pct": 0.0}
GRUPO_COMUN = {"titulo": "Contacto de disparo y generales", "avanzado": True, "campos": [
    {"id": "bi_disparo", "etiqueta": "Entrada del disparo (BI)", "tipo": "num", "min": 1, "max": 10, "paso": 1},
    {"id": "umbral_V", "etiqueta": "Umbral del contacto (V)", "tipo": "num", "min": 0, "paso": 1, "vacio": "contacto seco",
     "ayuda": "En blanco: contacto seco (libre de potencial). Con un valor: contacto con tensión, se activa por encima de ese umbral."},
    {"id": "pausa_s", "etiqueta": "Pausa entre inyecciones (s)", "tipo": "num", "min": 0, "paso": 0.5},
    {"id": "desvio_sim_pct", "etiqueta": "Desvío del relé simulado (%)", "tipo": "num", "paso": 1,
     "ayuda": "Solo en el simulador: corre los umbrales y tiempos del relé ideal para ver resultados FALLA."},
]}


def por_error(e: BaseException) -> dict:
    """Detención por una excepción: el mensaje solo para errores previstos, con el tipo para los inesperados."""
    previsto = isinstance(e, (RuntimeError, ValueError, TimeoutError, ConnectionError))
    return {"tipo": "error", "motivo": str(e) if previsto and str(e) else f"{type(e).__name__}: {e}"}


class Detenido(Exception):
    """El usuario pidió detener: el bridge apaga las salidas al recibirla."""


# ---------------------------------------------------------------- ajustes
def base(defectos: dict, datos: dict) -> dict:
    """Ajustes = comunes + los del módulo + lo que mandó el usuario, con los comunes ya validados."""
    # un campo vacío toma el valor por defecto
    a = {**COMUNES, **json.loads(json.dumps(defectos)), **{k: v for k, v in (datos or {}).items() if v not in (None, "")}}
    a["rele"] = re.sub(r"[^\w\-]+", "_", str(a.get("rele") or "").strip())[:60] or "rele"
    a["bi_disparo"] = int(num(a, "bi_disparo", 1, 10))
    a["umbral_V"] = num(a, "umbral_V", 0, 300, opcional=True) or None
    a["pausa_s"] = num(a, "pausa_s", 0, 60)
    a["desvio_sim_pct"] = num(a, "desvio_sim_pct", -50, 100)
    return a


def numero(valor: Any, nombre: str, minimo: float | None = None, maximo: float | None = None) -> float:
    try:
        v = float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"«{nombre}»: {valor!r} no es un número") from None
    if not math.isfinite(v):
        raise ValueError(f"«{nombre}»: valor no numérico")
    if minimo is not None and v < minimo or maximo is not None and v > maximo:
        raise ValueError(f"«{nombre}» = {v:g} está fuera de [{'' if minimo is None else f'{minimo:g}'}, "
                         f"{'' if maximo is None else f'{maximo:g}'}]")
    return v


def num(a: dict, k: str, minimo: float | None = None, maximo: float | None = None, opcional: bool = False):
    if a.get(k) in (None, ""):
        if opcional:
            return None
        raise ValueError(f"Falta «{k}»")
    return numero(a[k], k, minimo, maximo)


def lista(a: dict, k: str, minimo: float | None = None, maximo: float | None = None, vacia: bool = False) -> list[float]:
    """Lista de números: acepta [2, 5] o "2; 5" (coma decimal permitida)."""
    v = a.get(k)
    if isinstance(v, str):
        v = [x for x in re.split(r"[;\s]+", v.strip()) if x]
    out = sorted({numero(x, k, minimo, maximo) for x in (v or [])})
    if not out and not vacia:
        raise ValueError(f"«{k}»: indicar al menos un valor")
    return out


def opcion(a: dict, k: str, validas) -> str:
    if a.get(k) not in validas:
        raise ValueError(f"«{k}» = {a.get(k)!r}; opciones: {', '.join(map(str, validas))}")
    return a[k]


def varias(a: dict, k: str, validas) -> list[str]:
    v = [x for x in validas if x in (a.get(k) or [])]
    if not v:
        raise ValueError(f"«{k}»: elegir al menos una opción")
    return v


def fmt(x: float | None, dec: int = 3, unidad: str = "") -> str:
    if x is None:
        return "—"
    s = f"{x:.{dec}f}"
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return ("0" if s in ("-0", "") else s) + (f" {unidad}" if unidad else "")


def tol(t: float, pct: float, minimo: float) -> float:
    return max(abs(t) * pct / 100, minimo)


def trifasico(prefijo: str, a: float, fase: float = 0.0, f: float = 50.0, canales=(1, 2, 3), sentido: int = 1) -> dict:
    """Terna equilibrada: prefijo "v" o "i"; fase = ángulo de la primera fase; sentido −1 = secuencia inversa."""
    return {f"{prefijo}{n}": [a, grados(fase - sentido * 120.0 * k), f] for k, n in enumerate(canales)}


def grados(x: float) -> float:
    """Ángulo llevado a (−180, 180]."""
    x = (x + 180.0) % 360.0 - 180.0
    return round(180.0 if x == -180.0 else x, 4)


def polar(z: complex) -> tuple[float, float]:
    return abs(z), math.degrees(math.atan2(z.imag, z.real))


def rect(modulo: float, grados: float) -> complex:
    return modulo * complex(math.cos(math.radians(grados)), math.sin(math.radians(grados)))


def escalones(inicio: float, fin: float, paso: float) -> list[float]:
    paso = abs(paso) if fin >= inicio else -abs(paso)
    if paso == 0:
        raise ValueError("El paso de la rampa no puede ser 0")
    n = int(math.floor((fin - inicio) / paso + 1e-9)) + 1
    if n > SEQ_MAX_ESCALONES:
        raise ValueError(f"La rampa de {inicio:g} a {fin:g} tiene {n} escalones (máximo {SEQ_MAX_ESCALONES}): agrandar el paso")
    return [round(inicio + k * paso, 9) for k in range(n)]


def dur_rampa(n_sube: int, n_baja: int, paso_s: float, pre_s: float = 0.5) -> float:
    return pre_s + (n_sube + n_baja) * paso_s


# ---------------------------------------------------------------- bridge y límites
def cargar_bridge(bridge_dir: Path | None = None, config: Path | None = None, sim: bool = False) -> dict:
    """Configuración del bridge; con sim=True fuerza el backend simulador."""
    bridge_dir = Path(bridge_dir or BRIDGE_DIR)
    if str(bridge_dir) not in sys.path:
        sys.path.insert(0, str(bridge_dir))
    from cmc_bridge.__main__ import load_config
    return load_config(str(config or bridge_dir / "bridge.local.json"), "sim" if sim else None)


def limites(plan: dict, cfg: dict) -> dict:
    """Límites de seguridad para esta corrida: lo que el plan necesita, nunca más que bridge.local.json."""
    lim = cfg.get("limits") or {}
    v_cfg, i_cfg = float(lim.get("max_v_rms", 150)), min(I_TOPE_A, float(lim.get("max_i_rms", 15)))
    on_cfg = float(lim.get("max_on_s", 120))
    v, i, dur = float(plan.get("v_max") or 0), float(plan.get("i_max") or 0), float(plan["dur_max_s"])
    if v > v_cfg:
        raise ValueError(f"La prueba llega a {v:g} V y el límite de bridge.local.json es {v_cfg:g} V")
    if plan.get("limites_bridge"):   # inyección manual: los valores se cambian con las salidas encendidas
        v, i = (v_cfg if v else 0.0), (i_cfg if i else 0.0)
    if i > i_cfg:
        raise ValueError(f"La prueba llega a {i:g} A por salida y el límite es {i_cfg:g} A")
    if dur + 3 > on_cfg:
        raise ValueError(f"La inyección más larga dura {dur:.0f} s y bridge.local.json permite {on_cfg:g} s "
                         "encendido (limits.max_on_s): acortar la prueba o subir ese límite")
    return {"max_v_rms": round(v * 1.01 + 0.01, 3) if v else 0.0, "max_i_rms": round(i * 1.01 + 0.001, 4) if i else 0.0,
            "max_aux_v": 0.0, "max_on_s": min(on_cfg, dur + 10), "allowed_channels": list(plan["canales"])}


# ---------------------------------------------------------------- contexto de una corrida
class Ctx:
    def __init__(self, cmc, a: dict, sim: bool, evento: Callable[[str, Any], None], detener: threading.Event,
                 ordenes: "queue.Queue[tuple[str, dict]]"):
        self.cmc, self.a, self.sim, self.evento, self.detener, self.ordenes = cmc, a, sim, evento, detener, ordenes
        self.filas: list[dict] = []
        self.extra: dict = {}                       # lo que el módulo quiera dejar en el JSON de resultados
        self.bit = a["bi_disparo"] - 1
        self.desvio = 1 + (a["desvio_sim_pct"] / 100 if sim else 0.0)

    # ---- avisos a la interfaz
    def paso(self, texto: str, dur_max: float, detalle: str = "") -> None:
        if self.detener.is_set():
            raise Detenido()
        self.evento("paso", {"texto": texto, "detalle": detalle, "dur_max_s": round(dur_max, 1)})

    def anotar(self, grupo: str, paso: str, esperado: str, medido: str, ok: bool | None, **extra) -> dict:
        fila = {"grupo": grupo, "paso": paso, "esperado": esperado, "medido": medido,
                "estado": "—" if ok is None else "OK" if ok else "FALLA", **extra}
        self.filas.append(fila)
        self.evento("fila", fila)
        return fila

    def figura(self, fig: dict) -> None:
        """Reemplaza la figura del plan por una del resultado (queda también en el JSON guardado)."""
        self.extra["figura"] = fig
        self.evento("figura", fig)

    def pausa(self) -> None:
        """Reposición del relé entre inyecciones."""
        if not self.sim and self.detener.wait(self.a["pausa_s"]):
            raise Detenido()

    # ---- inyecciones
    def secuencia(self, estados: list[dict], opera: list[bool] | None = None, demora: float = 0.02,
                  bit: int | None = None) -> dict:
        """run_sequencer del bridge. opera[k] dice si el relé ideal está operado en el estado k (solo lo usa
        el simulador, que activa la entrada `demora` s después de entrar a un estado operado)."""
        if self.detener.is_set():
            raise Detenido()
        bit = self.bit if bit is None else bit
        if self.sim:
            self.cmc.be.rele = None
            if opera is not None:
                estados = [dict(e, phasors=dict(e.get("phasors", {}), **{MARCA: [1.0 if op else 0.0, 0, 50]}))
                           for e, op in zip(estados, opera)]
                self.cmc.be.rele = {"gen": "v(1:4)", "pickup": 0.5, "dropoff": 0.5, "delay_s": max(0.0, demora) * self.desvio,
                                    "reset_delay_s": 0.02, "bit": bit}
        return self.cmc.run_sequencer(estados, trip_mask=1 << bit)

    def disparo(self, pre: dict, falla: dict, dur: float, pre_s: float = 1.0, opera: bool = False,
                demora: float = 0.0) -> float | None:
        """Prefalla + falla que corta al disparar. Devuelve el tiempo de disparo (reloj de la CMC) o None."""
        pre = dict(pre)
        for c, f in falla.items():  # todo canal de la falla existe en la prefalla, con la misma forma de onda
            pre.setdefault(c, dict(f, a=0.0) if isinstance(f, dict) else [0.0, 0.0, f[2] if len(f) > 2 else 50.0])
        estados = [{"name": "prefalla", "duration": pre_s, "phasors": pre},
                   {"name": "falla", "duration": dur, "phasors": falla, "stop_on_trip": True}]
        res = self.secuencia(estados, [False, opera], demora)
        ultimo = res["results"][-1]
        return ultimo.get("trip_s") if ultimo.get("state") == "falla" else None

    def rampa(self, sube: list[float], baja: list[float], fasores: Callable[[float], dict], paso_s: float,
              pre: dict | None = None, pre_s: float = 0.5, ideal: Callable[[float, bool], bool] | None = None,
              demora: float = 0.02, bit: int | None = None) -> dict:
        """Rampa por escalones en el secuenciador: busca el arranque en `sube` y, si hay `baja`, la reposición.
        fasores(valor) da los fasores del escalón; ideal(valor, bajando) dice si el relé ideal está operado."""
        estados, opera = [], []
        if pre is not None:
            estados.append({"name": "pre", "duration": pre_s, "phasors": pre})
            opera.append(False)
        for k, v in enumerate(sube, start=1):
            estados.append({"name": f"a{k}", "duration": paso_s, "phasors": fasores(v), "on_trip": "r1" if baja else "end",
                            "on_timeout": "next" if k < len(sube) else "end"})
            opera.append(bool(ideal and ideal(v, False)))
        for k, v in enumerate(baja, start=1):
            estados.append({"name": f"r{k}", "duration": paso_s, "phasors": fasores(v), "trip_on": "fall", "on_trip": "end",
                            "on_timeout": "next" if k < len(baja) else "end"})
            opera.append(bool(ideal and ideal(v, True)))
        res = self.secuencia(estados, opera if ideal else None, demora, bit)
        valores = {f"a{k}": v for k, v in enumerate(sube, start=1)} | {f"r{k}": v for k, v in enumerate(baja, start=1)}
        hallado = {"a": None, "r": None}
        for r in res["results"]:
            nombre = str(r["state"])
            if nombre in valores and r.get("trip_s") is not None and hallado[nombre[0]] is None:
                hallado[nombre[0]] = valores[nombre]
        return {"arranque": hallado["a"], "reposicion": hallado["r"]}

    def buscar(self, dispara: Callable[[float], bool], no: float, si: float, resolucion: float,
               max_disparos: int = 10) -> tuple[float | None, str]:
        """Bisección entre un valor que no debería disparar (`no`) y uno que sí (`si`).
        Devuelve (menor valor hallado que dispara, nota)."""
        if not dispara(si):
            return None, f"no disparó ni con {si:g}"
        if dispara(no):
            return no, f"ya dispara con {no:g}: el borde está más allá del rango buscado"
        n = 2
        while abs(si - no) > resolucion and n < max_disparos:
            medio = (si + no) / 2
            if dispara(medio):
                si = medio
            else:
                no = medio
            n += 1
        return si, ""


# ---------------------------------------------------------------- ejecución
def ejecutar(modulo, a: dict, cfg: dict, evento: Callable[[str, Any], None] | None = None,
             detener: threading.Event | None = None, ordenes: "queue.Queue | None" = None,
             salida: Path | None = None) -> dict:
    """Corre una prueba con los ajustes ya normalizados y guarda el JSON de resultados.
    Quien llama es responsable de haber pedido la confirmación si cfg no es el simulador."""
    from cmc_bridge.__main__ import build
    from cmc_bridge.device import SafetyLimits

    evento = evento or (lambda tipo, datos: None)
    detener = detener or threading.Event()
    sim = cfg["backend"] == "sim"
    plan = modulo.plan(a)
    lim = limites(plan, cfg)
    if sim:  # el canal de marca del relé simulado
        lim["allowed_channels"] = lim["allowed_channels"] + [MARCA]
        lim["max_v_rms"] = max(lim["max_v_rms"], 1.5)
    cmc = build(cfg)
    cmc.limits = SafetyLimits(**lim)

    # Detener: el bridge consulta la secuencia cada 50 ms con exec(); la excepción sale en ese hilo y
    # run_sequencer apaga las salidas (safe_off) antes de propagarla. Se lanza una sola vez.
    exec_original, avisado = cmc.exec, []

    def exec_vigilado(*args: Any, **kw: Any) -> str:
        if detener.is_set() and not avisado:
            avisado.append(True)
            raise Detenido()
        return exec_original(*args, **kw)

    cmc.exec = exec_vigilado
    ctx = Ctx(cmc, a, sim, evento, detener, ordenes or queue.Queue())
    error, info, detencion = None, None, None
    try:
        info = cmc.connect(serial=cfg["device"].get("serial"), ip=cfg["device"].get("ip"))
        entradas = []
        for bi in {a["bi_disparo"], a.get("bi_arranque")} - {None}:
            e = {"mod": 1, "grp": bi, "debounce": 0.002}
            e.update({"threshold": a["umbral_V"]} if a["umbral_V"] else {"dry": True})
            entradas.append(e)
        cmc.config_binary(entradas)
        reposo_activo = getattr(modulo, "reposo_activo", None)  # p.ej. mínima tensión: sin tensión ya está disparado
        if not (reposo_activo and reposo_activo(a)) and cmc.read_binary_mask() >> ctx.bit & 1:
            raise RuntimeError(f"BI{a['bi_disparo']} ya está activa en reposo: revisar el contacto de disparo")
        modulo.correr(ctx, a)
    except (Detenido, KeyboardInterrupt):
        error = "Detenida por el usuario"
    except Exception as e:  # noqa: BLE001
        error = f"{type(e).__name__}: {e}"
        detencion = por_error(e)
    finally:
        cmc.exec = exec_original
        cmc.disconnect()  # apaga salidas, AUX y binarias, y libera la valija
        cmc.be.close()

    fallas = [f for f in ctx.filas if f["estado"] == "FALLA"]
    evaluadas = [f for f in ctx.filas if f["estado"] != "—"]
    # detencion: por qué se cortó la prueba sin que lo pidiera el usuario (la interfaz lo muestra en un cartel)
    detencion = detencion or ctx.extra.pop("detencion", None)
    veredicto = "INCOMPLETA" if error else "NO APROBADA" if fallas else "APROBADA" if evaluadas else "TERMINADA"
    ahora = datetime.now()
    salida = Path(salida or RESULTADOS)
    salida.mkdir(parents=True, exist_ok=True)
    archivo = salida / f"{ahora:%Y%m%d_%H%M%S}_{modulo.ID}_{a['rele']}{'_sim' if sim else ''}.json"
    res = {"fecha": ahora.isoformat(timespec="seconds"), "modulo": modulo.ID, "simulada": sim, "valija": info,
           "ajustes": a, "resultados": ctx.filas, "error": error, "veredicto": veredicto,
           "detencion": detencion, **ctx.extra}
    archivo.write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return res | {"archivo": str(archivo)}
