"""Corre una prueba de cmc_hud desde la línea de comandos (con el Python del .venv de cmc_bridge).

  python correr.py                                    lista las pruebas
  python correr.py sobrecorriente --sim               ajustes por defecto, en el simulador
  python correr.py distancia ajustes\\distancia\\linea1.json          valija real (muestra el resumen y espera Enter)
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from pathlib import Path

import motor


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pruebas de relés con la CMC sobre cmc_bridge")
    ap.add_argument("modulo", nargs="?", help="nombre de la prueba")
    ap.add_argument("ajustes", nargs="?", type=Path, help="JSON de ajustes (sin archivo: valores por defecto)")
    ap.add_argument("--sim", action="store_true", help="usar el simulador de cmc_bridge (no toca la valija)")
    ap.add_argument("--desvio", type=float, help="desvío del relé simulado en %% (para ver resultados FALLA)")
    ap.add_argument("--bridge-dir", type=Path, default=motor.BRIDGE_DIR)
    ap.add_argument("--config", type=Path, help="configuración del bridge (por defecto bridge.local.json)")
    ap.add_argument("--salida", type=Path, default=motor.RESULTADOS)
    args = ap.parse_args(argv)
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding="utf-8", errors="replace")

    cfg = motor.cargar_bridge(args.bridge_dir, args.config, args.sim)
    from pruebas import MODULOS
    if args.modulo not in MODULOS:
        print("Pruebas disponibles:")
        for m in MODULOS.values():
            print(f"  {m.ID:<15} {m.TITULO}: {m.DESCRIPCION}")
        return 0 if args.modulo is None else 1
    modulo = MODULOS[args.modulo]
    if getattr(modulo, "MANUAL", False) and not args.sim:
        raise SystemExit("La inyección manual con la valija se maneja desde la interfaz (interfaz.cmd).")
    try:
        datos = json.loads(args.ajustes.read_text(encoding="utf-8")) if args.ajustes else {}
        if args.desvio is not None:
            datos["desvio_sim_pct"] = args.desvio
        a = modulo.normalizar(datos)
        plan = modulo.plan(a)
        motor.limites(plan, cfg)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    sim = cfg["backend"] == "sim"
    print(f"{modulo.TITULO} · {a['rele']}   [{'SIMULADOR' if sim else 'VALIJA REAL'}]\n{plan['resumen']}")
    for aviso in plan["avisos"]:
        print(f"  Aviso: {aviso}")
    if not sim:
        print(f"\n*** {plan['inyecciones']} inyecciones, hasta {plan['v_max']:g} V y {plan['i_max']:g} A. ***")
        for linea in plan["cableado"] + [f"Contacto de disparo a BI{a['bi_disparo']}.", "Test Universe cerrado."]:
            print(f"  - {linea}")
        try:
            input("Enter para inyectar, Ctrl+C para cancelar: ")
        except (KeyboardInterrupt, EOFError):
            print("\nCancelado: no se inyectó nada.")
            return 1

    def evento(tipo: str, d) -> None:
        if tipo == "fila":
            print(f"  [{d['estado']:5}] {d['grupo']:<14} {d['paso']:<34} esperado {d['esperado']:<24} medido {d['medido']}")

    detener = threading.Event()
    ordenes = None
    if getattr(modulo, "MANUAL", False):   # en el simulador: encender 2 s y apagar
        import queue
        ordenes = queue.Queue()
        threading.Timer(2.0, lambda: ordenes.put(("apagar", {}))).start()
    try:
        res = motor.ejecutar(modulo, a, cfg, evento, detener, ordenes, args.salida)
    except KeyboardInterrupt:
        detener.set()
        raise
    if res["detencion"]:
        d = res["detencion"]
        print(f"\n{'ERROR' if d['tipo'] == 'error' else 'DETENIDA'}: {d['motivo']}" + (f"\n  {d['detalle']}" if d.get("detalle") else ""))
    elif res["error"]:
        print(f"\nERROR: {res['error']}")
    n, fallas = len(res["resultados"]), sum(f["estado"] == "FALLA" for f in res["resultados"])
    print(f"\n{res['veredicto']}{' (simulada: no valida el relé)' if sim else ''}: {fallas} con falla de {n} pasos. "
          f"Resultados: {res['archivo']}")
    return 0 if res["veredicto"] in ("APROBADA", "TERMINADA") else 2


if __name__ == "__main__":
    sys.exit(main())
