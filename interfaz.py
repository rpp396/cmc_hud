"""Interfaz en el navegador para todas las pruebas de cmc_hud (solo esta PC: 127.0.0.1).

  python interfaz.py [--puerto 8765] [--abrir]      (con el Python del .venv de cmc_bridge; o interfaz.cmd)

La página habla con este servidor por JSON. Cada pedido que cambia algo lleva un token que solo conoce
la página servida acá, y el servidor solo acepta el nombre 127.0.0.1/localhost: otra página web abierta
en el navegador no puede iniciar una inyección.
"""
from __future__ import annotations

import argparse
import json
import queue
import re
import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import motor

AQUI = Path(__file__).resolve().parent
WEB = AQUI / "web"
ESTATICOS = {"app.js": "text/javascript", "figuras.js": "text/javascript", "estilos.css": "text/css"}
TOKEN = secrets.token_urlsafe(24)
MAX_CUERPO = 1024 * 1024


def _sin_parentesis(veredicto: str | None) -> str | None:   # resultados viejos: "APROBADA (simulada: …)"
    return re.sub(r"\s*\(.*$", "", veredicto) if veredicto else veredicto


class Sesion:
    """Estado de la prueba en curso (una sola a la vez, de cualquier módulo)."""

    def __init__(self, bridge_dir: Path, config: Path | None):
        self.bridge_dir, self.config = bridge_dir, config
        self.cfg_real = motor.cargar_bridge(bridge_dir, config, sim=False)
        from pruebas import MODULOS
        import cmc_bridge
        self.modulos = MODULOS
        self.info = {"bridge": cmc_bridge.__version__, "backend": self.cfg_real["backend"]}
        self.candado = threading.Lock()
        self.detener = threading.Event()
        self.ordenes: queue.Queue = queue.Queue()
        self.hilo: threading.Thread | None = None
        self.e: dict = {"corriendo": False, "deteniendo": False, "modulo": None, "sim": True, "paso": None, "t_paso": None,
                        "filas": [], "figura": None, "vivo": {}, "veredicto": None, "error": None, "archivo": None, "ajustes": None,
                        "detencion": None}

    def modulo(self, mid: str):
        if mid not in self.modulos:
            raise ValueError(f"Prueba desconocida: {mid!r}")
        return self.modulos[mid]

    def estado(self) -> dict:
        with self.candado:
            e = dict(self.e, filas=list(self.e["filas"]), vivo=dict(self.e["vivo"]))
        if e["corriendo"] and e["t_paso"] is not None:
            e["transcurrido_s"] = round(time.monotonic() - e["t_paso"], 1)
        del e["t_paso"]
        return e | self.info

    def plan(self, mid: str, datos: dict) -> dict:
        m = self.modulo(mid)
        a = m.normalizar(datos)
        p = m.plan(a)
        motor.limites(p, self.cfg_real)   # que ya avise si bridge.local.json no lo permite
        return {"ajustes": a, "plan": p}

    def iniciar(self, mid: str, datos: dict, sim: bool) -> dict:
        m = self.modulo(mid)
        a = m.normalizar(datos)
        cfg = motor.cargar_bridge(self.bridge_dir, self.config, sim)
        sim = cfg["backend"] == "sim"
        motor.limites(m.plan(a), cfg)
        with self.candado:
            if self.e["corriendo"]:
                raise ValueError("Ya hay una prueba en curso")
            self.detener.clear()
            while not self.ordenes.empty():
                self.ordenes.get_nowait()
            self.e.update(corriendo=True, deteniendo=False, modulo=mid, sim=sim, paso={"texto": "Conectando con la valija"},
                          t_paso=time.monotonic(), filas=[], figura=None, vivo={}, veredicto=None, error=None, archivo=None, ajustes=a,
                          detencion=None)
        self.hilo = threading.Thread(target=self._correr, args=(m, a, cfg), daemon=True)
        self.hilo.start()
        return {"ok": True}

    def _evento(self, tipo: str, d) -> None:
        with self.candado:
            if tipo == "paso":
                self.e.update(paso=d, t_paso=time.monotonic())
            elif tipo == "fila":
                self.e["filas"].append(d)
            elif tipo == "figura":
                self.e["figura"] = d
            elif tipo == "vivo":
                self.e["vivo"].update(d)

    def _correr(self, m, a: dict, cfg: dict) -> None:
        try:
            res = motor.ejecutar(m, a, cfg, self._evento, self.detener, self.ordenes)
            fin = {"veredicto": res["veredicto"], "error": res["error"], "archivo": Path(res["archivo"]).name,
                   "detencion": res["detencion"]}
        except BaseException as e:  # noqa: BLE001  (p.ej. el bridge no pudo crear CMEngine)
            fin = {"veredicto": "INCOMPLETA", "error": f"{type(e).__name__}: {e}", "detencion": motor.por_error(e)}
        with self.candado:
            self.e.update(fin, corriendo=False, deteniendo=False, paso=None, t_paso=None)

    def pedir_detener(self) -> dict:
        with self.candado:
            if self.e["corriendo"]:
                self.detener.set()
                self.e["deteniendo"] = True
        return {"ok": True}

    def orden(self, orden: str, datos: dict) -> dict:
        if orden not in ("aplicar", "apagar"):
            raise ValueError("Orden desconocida")
        with self.candado:
            if not self.e["corriendo"]:
                raise ValueError("No hay salidas encendidas")
        self.ordenes.put((orden, datos or {}))
        return {"ok": True}


# ---------------------------------------------------------------- archivos
def carpeta_ajustes(mid: str) -> Path:
    return motor.AJUSTES / mid


def archivos_ajustes(mid: str) -> list[str]:
    c = carpeta_ajustes(mid)
    return sorted(f.stem for f in c.glob("*.json")) if c.is_dir() else []


def historial(mid: str | None) -> list[dict]:
    out = []
    for f in sorted(motor.RESULTADOS.glob("*.json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        m = d.get("modulo", "sobrecorriente")
        if mid and m != mid:
            continue
        out.append({"archivo": f.name, "modulo": m, "fecha": d.get("fecha"), "rele": d.get("ajustes", {}).get("rele"),
                    "simulada": d.get("simulada"), "veredicto": _sin_parentesis(d.get("veredicto"))})
        if len(out) >= 20:
            break
    return out


def resultado(nombre: str) -> dict | None:
    f = next((f for f in motor.RESULTADOS.glob("*.json") if f.name == nombre), None)
    if f is None:
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    d["modulo"] = d.get("modulo", "sobrecorriente")
    d["veredicto"] = _sin_parentesis(d.get("veredicto"))
    for fila in d.get("resultados", []):          # formato de la primera versión de sobrecorriente
        if "grupo" not in fila and "fase" in fila:
            fila["grupo"] = str(fila["fase"]).upper()
        if "punto" not in fila and fila.get("multiplo") and fila.get("valor") is not None:
            fila["punto"] = {"x": fila["multiplo"], "y": fila["valor"]}
    return d


def modulos_json(s: Sesion) -> list[dict]:
    out = []
    for m in s.modulos.values():
        out.append({"id": m.ID, "titulo": m.TITULO, "descripcion": m.DESCRIPCION, "manual": getattr(m, "MANUAL", False),
                    "campos": m.CAMPOS + [motor.GRUPO_COMUN],
                    "defectos": json.loads(json.dumps({**motor.COMUNES, **m.DEFECTOS})), "guardados": archivos_ajustes(m.ID)})
    return out


# ---------------------------------------------------------------- HTTP
class Manejador(BaseHTTPRequestHandler):
    sesion: Sesion
    server_version = "cmc_hud"

    def log_message(self, *a) -> None:  # sin ruido en la consola
        pass

    def _enviar(self, cuerpo: bytes, tipo: str, codigo: int = 200) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _json(self, obj, codigo: int = 200) -> None:
        self._enviar(json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json", codigo)

    def _anfitrion_ok(self) -> bool:
        puerto = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{puerto}", f"localhost:{puerto}")

    def do_GET(self) -> None:
        if not self._anfitrion_ok():
            return self._json({"error": "anfitrión no permitido"}, 403)
        ruta, _, consulta = self.path.partition("?")
        partes = [p for p in ruta.split("/") if p]
        s = self.sesion
        try:
            if ruta == "/":
                html = (WEB / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN)
                self._enviar(html.encode("utf-8"), "text/html")
            elif len(partes) == 2 and partes[0] == "web" and partes[1] in ESTATICOS:
                self._enviar((WEB / partes[1]).read_bytes(), ESTATICOS[partes[1]])
            elif ruta == "/api/modulos":
                self._json({"modulos": modulos_json(s), **s.info})
            elif ruta == "/api/estado":
                self._json(s.estado())
            elif len(partes) == 4 and partes[:2] == ["api", "ajustes"]:
                mid, nombre = partes[2], partes[3]
                s.modulo(mid)
                f = next((f for f in carpeta_ajustes(mid).glob("*.json") if f.stem == nombre), None) if carpeta_ajustes(mid).is_dir() else None
                self._json(json.loads(f.read_text(encoding="utf-8")) if f else {"error": "no existe"}, 200 if f else 404)
            elif ruta == "/api/historial":
                mid = dict(p.split("=", 1) for p in consulta.split("&") if "=" in p).get("modulo")
                self._json(historial(mid))
            elif len(partes) == 3 and partes[:2] == ["api", "resultado"]:
                d = resultado(partes[2])
                self._json(d if d else {"error": "no existe"}, 200 if d else 404)
            else:
                self._json({"error": "no existe"}, 404)
        except ValueError as e:
            self._json({"error": str(e)}, 400)

    def do_POST(self) -> None:
        if not self._anfitrion_ok() or not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            return self._json({"error": "pedido no autorizado: recargar la página"}, 403)
        s = self.sesion
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 <= n <= MAX_CUERPO:
                raise ValueError("cuerpo demasiado grande")
            d = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/plan":
                self._json(s.plan(str(d.get("modulo")), d.get("ajustes") or {}))
            elif self.path == "/api/iniciar":
                self._json(s.iniciar(str(d.get("modulo")), d.get("ajustes") or {}, bool(d.get("sim", True))))
            elif self.path == "/api/detener":
                self._json(s.pedir_detener())
            elif self.path == "/api/orden":
                self._json(s.orden(str(d.get("orden")), d.get("ajustes") or {}))
            elif self.path == "/api/guardar":
                mid = str(d.get("modulo"))
                a = s.modulo(mid).normalizar(d.get("ajustes") or {})
                carpeta_ajustes(mid).mkdir(parents=True, exist_ok=True)
                (carpeta_ajustes(mid) / f"{a['rele']}.json").write_text(json.dumps(a, indent=2, ensure_ascii=False), encoding="utf-8")
                self._json({"ok": True, "nombre": a["rele"], "guardados": archivos_ajustes(mid)})
            else:
                self._json({"error": "no existe"}, 404)
        except ValueError as e:  # ajustes inválidos, JSON roto: mensaje para el usuario
            self._json({"error": str(e)}, 400)
        except Exception as e:  # noqa: BLE001
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Interfaz local de las pruebas de cmc_hud")
    ap.add_argument("--puerto", type=int, default=8765)
    ap.add_argument("--abrir", action="store_true", help="abrir el navegador")
    ap.add_argument("--bridge-dir", type=Path, default=motor.BRIDGE_DIR)
    ap.add_argument("--config", type=Path, help="configuración del bridge (por defecto bridge.local.json)")
    args = ap.parse_args(argv)
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding="utf-8", errors="replace")

    Manejador.sesion = Sesion(args.bridge_dir, args.config)
    srv = ThreadingHTTPServer(("127.0.0.1", args.puerto), Manejador)
    url = f"http://127.0.0.1:{args.puerto}/"
    print(f"cmc_hud en {url}  (cmc_bridge {Manejador.sesion.info['bridge']}; Ctrl+C para salir)")
    if args.abrir:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        Manejador.sesion.detener.set()
        if Manejador.sesion.hilo:
            Manejador.sesion.hilo.join(timeout=15)  # que la prueba en curso apague y libere la valija
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
