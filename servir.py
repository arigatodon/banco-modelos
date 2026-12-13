#!/usr/bin/env python3
"""Sirve la página del banco y sus resultados.

Uso:  ./servir.py [--puerto 8775] [--host 0.0.0.0]

  /                         la página (web/index.html)
  /equipos                  equipos con resultados (resultados/<equipo>/resumen.json)
  /resultados/...           JSON, juegos (HTML) y audios generados
  /pruebas/...              fotos y audios de entrada
  POST /valorar             guarda tu nota (1–5) de una salida en resultados/<equipo>/valoraciones.json

El HTML que escribieron los modelos se sirve con `Content-Security-Policy: sandbox allow-scripts`:
aunque se abra directo, corre en un origen aislado y no puede tocar la página ni /valorar.
"""
import argparse
import json
import mimetypes
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RESULTADOS = AQUI / "resultados"
CERROJO = threading.Lock()
NOMBRE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")


class Manejador(BaseHTTPRequestHandler):
    def responder(self, codigo, cuerpo, tipo="application/json", extra=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    def error(self, codigo, mensaje):
        self.responder(codigo, json.dumps({"error": mensaje}, ensure_ascii=False).encode())

    def archivo(self, base, partes):
        if not all(NOMBRE.match(p) for p in partes):
            return self.error(404, "No existe")
        ruta = (base.joinpath(*partes)).resolve()
        if base.resolve() not in ruta.parents or not ruta.is_file():
            return self.error(404, "No existe")
        tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
        extra = {}
        if ruta.suffix == ".html":
            extra["Content-Security-Policy"] = "sandbox allow-scripts"
            tipo = "text/html; charset=utf-8"
        elif tipo.startswith("text/") or ruta.suffix == ".json":
            tipo += "; charset=utf-8"
        self.responder(200, ruta.read_bytes(), tipo, extra)

    def do_GET(self):
        ruta = self.path.split("?")[0]
        if ruta in ("/", "/index.html"):
            return self.responder(200, (AQUI / "web" / "index.html").read_bytes(), "text/html; charset=utf-8")
        if ruta == "/equipos":
            equipos = sorted(p.parent.name for p in RESULTADOS.glob("*/resumen.json"))
            return self.responder(200, json.dumps(equipos).encode())
        partes = [p for p in ruta.split("/") if p]
        if partes and partes[0] == "resultados":
            return self.archivo(RESULTADOS, partes[1:])
        if partes and partes[0] == "pruebas":
            return self.archivo(AQUI / "pruebas", partes[1:])
        self.error(404, "No existe")

    def do_POST(self):
        if self.path != "/valorar":
            return self.error(404, "No existe")
        origen = self.headers.get("Origin")
        if origen and origen.split("://", 1)[-1] != self.headers.get("Host", ""):
            return self.error(403, "Origen no permitido")
        try:
            largo = min(int(self.headers.get("Content-Length") or 0), 4096)
            d = json.loads(self.rfile.read(largo))
            equipo, modelo, prueba, nota = d["equipo"], d["modelo"], d["prueba"], d["nota"]
            if not all(isinstance(x, str) and NOMBRE.match(x) for x in (equipo, modelo, prueba)):
                raise ValueError("nombres inválidos")
            if nota is not None and (not isinstance(nota, int) or not 1 <= nota <= 5):
                raise ValueError("la nota va de 1 a 5")
        except (ValueError, KeyError, TypeError) as e:
            return self.error(400, f"Pedido inválido: {e}")
        carpeta = RESULTADOS / equipo
        if not (carpeta / "resumen.json").exists():
            return self.error(404, f"No hay resultados del equipo {equipo}")
        archivo = carpeta / "valoraciones.json"
        with CERROJO:
            todas = json.loads(archivo.read_text()) if archivo.exists() else {}
            clave = f"{modelo}|{prueba}"
            if nota is None:
                todas.pop(clave, None)
            else:
                todas[clave] = nota
            archivo.write_text(json.dumps(todas, ensure_ascii=False, indent=1))
        self.responder(200, json.dumps({"ok": True}).encode())

    def log_message(self, formato, *args):
        if args and str(args[1]) not in ("200", "304"):
            super().log_message(formato, *args)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--puerto", type=int, default=8775)
    p.add_argument("--host", default="127.0.0.1")
    a = p.parse_args()
    print(f"Banco de modelos en http://{a.host}:{a.puerto}  (Ctrl+C para salir)")
    try:
        ThreadingHTTPServer((a.host, a.puerto), Manejador).serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
