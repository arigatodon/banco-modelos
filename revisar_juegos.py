#!/usr/bin/env python3
"""Abre cada juego.html en Chromium sin red y anota si arranca, si se mueve y cómo se ve.

Uso:  ./revisar_juegos.py [resultados/<equipo>]     (por defecto, todos los equipos)

Para cada resultados/<equipo>/<modelo>/juego.html:
  - lo carga con page.set_content (sin red: toda petición se aborta), aprieta un botón
    «Jugar/Empezar» si hay, hace clic al centro, aprieta Espacio, Enter y flechas;
  - guarda juego.png (captura) y agrega a juego.json dos revisiones: «arranca sin errores
    de JavaScript» y «hay animación» (dos capturas a ~1 s de distancia son distintas);
  - recalcula el puntaje y luego rehace resumen.json.
Necesita Playwright (`pip install playwright && playwright install chromium`); corre en el portátil.
"""
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


AQUI = Path(__file__).resolve().parent
REVISIONES = ("arranca sin errores de JavaScript", "hay animación (la pantalla cambia)")


def revisar(pagina, html):
    errores = []
    pagina.on("pageerror", lambda e: errores.append(str(e)))
    pagina.set_content(html, wait_until="load", timeout=15000)
    time.sleep(1)
    # muchos juegos esperan un botón «Jugar/Empezar» o Espacio/Enter antes de partir
    botones = pagina.get_by_role("button", name=re.compile(r"jug|empez|comenz|inici|start|play", re.I))
    for i in range(min(botones.count(), 2)):
        try:
            botones.nth(i).click(timeout=1000)
        except Exception:  # noqa: BLE001 — botón tapado o invisible: seguir con lo demás
            pass
    pagina.mouse.click(400, 300)
    for tecla in ("Space", "Enter"):
        pagina.keyboard.press(tecla)
    time.sleep(2)
    a = pagina.screenshot()
    for tecla in ["ArrowLeft"] * 4 + ["ArrowRight"] * 6:
        pagina.keyboard.press(tecla)
        time.sleep(0.1)
    b = pagina.screenshot()
    return errores, a != b, b


def main():
    carpetas = [Path(a) for a in sys.argv[1:]] or [p.parent for p in (AQUI / "resultados").glob("*/resumen.json")]
    with sync_playwright() as p:
        nav = p.chromium.launch()
        for carpeta in carpetas:
            for html_f in sorted(carpeta.glob("*/juego.html")):
                json_f = html_f.with_name("juego.json")
                if not json_f.exists():
                    continue
                r = json.loads(json_f.read_text())
                ctx = nav.new_context(viewport={"width": 800, "height": 600})
                ctx.route("**/*", lambda ruta: ruta.abort())
                pagina = ctx.new_page()
                try:
                    errores, anima, png = revisar(pagina, html_f.read_text(errors="replace"))
                except Exception as e:  # noqa: BLE001 — un juego roto no detiene la revisión
                    errores, anima, png = [f"no cargó: {e}"], False, None
                finally:
                    ctx.close()
                if png:
                    html_f.with_name("juego.png").write_bytes(png)
                    r["captura"] = "juego.png"
                casos = [c for c in r.get("detalle", []) if c["caso"] not in REVISIONES]
                casos += [{"caso": REVISIONES[0], "ok": not errores, "nota": "; ".join(errores[:2])[:200]},
                          {"caso": REVISIONES[1], "ok": anima}]
                r["detalle"] = casos
                r["errores_js"] = errores[:5]
                # sin errores y con animación pesan el doble: un juego que no corre no es un juego
                pesos = [2 if c["caso"] in REVISIONES else 1 for c in casos]
                r["puntaje"] = sum(p for c, p in zip(casos, pesos) if c["ok"]) / sum(pesos)
                json_f.write_text(json.dumps(r, ensure_ascii=False, indent=1))
                print(f"{carpeta.name}/{html_f.parent.name}: {'✓' if not errores else '✗ ' + errores[0][:80]} · "
                      f"{'se mueve' if anima else 'quieto'} → {r['puntaje']:.0%}")
            # actualizar resumen.json en su lugar (no rehacerlo: puede venir del Rock, con otra CPU y otro Ollama)
            f = carpeta / "resumen.json"
            resumen = json.loads(f.read_text())
            for m in resumen["modelos"]:
                j = carpeta / m["carpeta"] / "juego.json"
                if j.exists():
                    m["resultados"]["juego"] = json.loads(j.read_text())
            f.write_text(json.dumps(resumen, ensure_ascii=False))
        nav.close()


if __name__ == "__main__":
    main()
