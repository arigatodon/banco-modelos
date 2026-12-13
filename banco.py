#!/usr/bin/env python3
"""Banco de pruebas de modelos chicos (≤ 6B) sobre Ollama.

Uso:
  ./banco.py                              # todos los modelos instalados de modelos.json, todas las pruebas
  ./banco.py --modelos lfm3,qwen3.5:4b --pruebas noticia,juego
  ./banco.py --equipo rock --hilos 4 --esperar   # en el Rock: espera los modelos que se están bajando

Guarda cada resultado en resultados/<equipo>/<modelo>/<prueba>.json (más juego.html / voz.wav) y
rehace resultados/<equipo>/resumen.json después de cada modelo, para que la página se vaya llenando.
Una prueba ya hecha no se repite salvo con --rehacer. Solo usa la biblioteca estándar de Python.
"""
import argparse
import json
import os
import platform
import re
import struct
import sys
import time
import traceback
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

import pruebas as P

AQUI = Path(__file__).resolve().parent


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def slug(modelo):
    return re.sub(r"[^a-zA-Z0-9._-]", "_", modelo)


class ErrorModelo(Exception):
    pass


class Cliente:
    """Habla con Ollama, con llama-server para los d1 nuevos y, si la entrada trae "openai", con un
    llama-server cualquiera por /v1/chat/completions (para comparar llama.cpp, NPU, etc.). Acumula métricas."""

    def __init__(self, url, catalogo, hilos=None):
        self.url = url.rstrip("/")
        self.catalogo = {m["tag"]: m for m in catalogo}
        self.hilos = hilos
        self._info = {}
        self.sin_think = set()  # modelos que rechazan think=false
        self.reiniciar_metricas()

    # ── HTTP ──
    def pedir(self, ruta, cuerpo=None, timeout=1200, base=None, crudo=False, tipo="application/json"):
        datos = None
        if cuerpo is not None:
            datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
        req = urllib.request.Request((base or self.url) + ruta, data=datos,
                                     headers={"Content-Type": tipo} if datos else {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
        except urllib.error.HTTPError as e:
            texto = e.read().decode(errors="replace")[:400]
            raise ErrorModelo(f"HTTP {e.code} en {ruta}: {texto}") from None
        return b if crudo else json.loads(b)

    # ── información del modelo ──
    def entrada(self, m):
        return self.catalogo.get(m, {"tag": m})

    def externo(self, m):
        """URL del llama-server si el modelo no vive en Ollama."""
        e = self.entrada(m)
        return e.get("servidor") or e.get("openai")

    def info(self, m):
        if m not in self._info:
            e = self.entrada(m)
            if self.externo(m):  # llama-server (decisión o compatible con OpenAI)
                self._info[m] = {"capabilities": e.get("capacidades", ["decision"]), "details": {}}
            else:
                self._info[m] = self.pedir("/api/show", {"model": m}, timeout=30)
        return self._info[m]

    def capacidades(self, m):
        caps = set(self.info(m).get("capabilities") or [])
        caps |= set(self.entrada(m).get("capacidades_extra", []))
        caps -= set(self.entrada(m).get("sin", []))
        return caps

    def tiene(self, m, cap):
        return cap in self.capacidades(m)

    # ── métricas ──
    def reiniciar_metricas(self):
        self.acum = {"llamadas": 0, "segundos": 0.0, "carga_s": 0.0, "tokens_entrada": 0, "s_entrada": 0.0,
                     "tokens_salida": 0, "s_salida": 0.0}

    def sumar(self, r, segundos):
        a = self.acum
        a["llamadas"] += 1
        a["segundos"] += segundos
        a["carga_s"] += r.get("load_duration", 0) / 1e9
        a["tokens_entrada"] += r.get("prompt_eval_count", 0) or 0
        a["s_entrada"] += (r.get("prompt_eval_duration", 0) or 0) / 1e9
        a["tokens_salida"] += r.get("eval_count", 0) or 0
        a["s_salida"] += (r.get("eval_duration", 0) or 0) / 1e9

    def opciones(self, extra=None):
        o = {"num_ctx": 4096}
        if self.hilos:
            o["num_thread"] = self.hilos
        o.update(extra or {})
        return o

    # ── llamadas ──
    def chat(self, m, mensajes, formato=None, herramientas=None, opciones=None, timeout=1500, guardar_metricas=False):
        if self.entrada(m).get("openai"):
            return self.chat_openai(m, mensajes, formato, herramientas, opciones, timeout, guardar_metricas)
        cuerpo = {"model": m, "messages": mensajes, "stream": False, "options": self.opciones(opciones),
                  "keep_alive": "15m"}
        if formato:
            cuerpo["format"] = formato
        if herramientas:
            cuerpo["tools"] = herramientas
        # Se pide no razonar siempre: algunos (lfm3-audio) razonan sin declararlo en /api/show y gastan
        # todos los tokens pensando. Si el modelo rechaza la opción, se repite sin ella.
        if m not in self.sin_think:
            cuerpo["think"] = False
        t0 = time.time()
        try:
            r = self.pedir("/api/chat", cuerpo, timeout=timeout)
        except ErrorModelo as e:
            if "think" not in str(e) or "think" not in cuerpo:
                raise
            self.sin_think.add(m)
            del cuerpo["think"]
            r = self.pedir("/api/chat", cuerpo, timeout=timeout)
        s = time.time() - t0
        self.sumar(r, s)
        msg = r.get("message") or {}
        if not (msg.get("content") or msg.get("tool_calls")) and (r.get("eval_count") or 0) > 20:
            log(f"   ⚠ {m} escribió {r.get('eval_count')} tokens pero ningún texto (¿razonó todo?)")
        salida = {"texto": msg.get("content") or "", "llamadas": msg.get("tool_calls"), "segundos": round(s, 2),
                  "fin": r.get("done_reason"), "tokens_salida": r.get("eval_count")}
        if guardar_metricas:
            self.ultima = r
        return salida

    def chat_openai(self, m, mensajes, formato, herramientas, opciones, timeout, guardar_metricas):
        """Mismo contrato que chat(), pero contra llama-server (/v1/chat/completions)."""
        o = opciones or {}
        msgs = []
        for x in mensajes:
            if x.get("images"):
                partes = [{"type": "text", "text": x.get("content", "")}]
                for b in x["images"]:
                    tipo = "png" if b.startswith("iVBOR") else "jpeg"
                    partes.append({"type": "image_url", "image_url": {"url": f"data:image/{tipo};base64,{b}"}})
                msgs.append({"role": x["role"], "content": partes})
            else:
                msgs.append({"role": x["role"], "content": x.get("content", "")})
        cuerpo = {"model": m, "messages": msgs, "stream": False, "max_tokens": o.get("num_predict", 1024),
                  "chat_template_kwargs": {"enable_thinking": False}}
        if "temperature" in o:
            cuerpo["temperature"] = o["temperature"]
        if formato:
            cuerpo["response_format"] = ({"type": "json_object"} if formato == "json" else
                                         {"type": "json_schema", "json_schema": {"name": "salida", "schema": formato}})
        if herramientas:
            cuerpo["tools"] = herramientas
        t0 = time.time()
        r = self.pedir("/v1/chat/completions", cuerpo, timeout=timeout, base=self.entrada(m)["openai"])
        s = time.time() - t0
        t = r.get("timings") or {}
        # Se traduce a los nombres de Ollama para reutilizar sumar() y la medición de velocidad.
        nativo = {"prompt_eval_count": t.get("prompt_n", 0), "prompt_eval_duration": int((t.get("prompt_ms") or 0) * 1e6),
                  "eval_count": t.get("predicted_n", 0), "eval_duration": int((t.get("predicted_ms") or 0) * 1e6),
                  "load_duration": 0}
        self.sumar(nativo, s)
        ch = (r.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        if guardar_metricas:
            self.ultima = nativo
        return {"texto": msg.get("content") or "", "llamadas": msg.get("tool_calls"), "segundos": round(s, 2),
                "fin": ch.get("finish_reason"), "tokens_salida": nativo["eval_count"]}

    def chat_audio(self, m, pregunta, wav, opciones=None, timeout=1500):
        """Audio por la ruta compatible con OpenAI (la nativa no recibe audio en todas las versiones)."""
        o = opciones or {}
        cuerpo = {"model": m, "messages": [{"role": "user", "content": [
            {"type": "text", "text": pregunta},
            {"type": "input_audio", "input_audio": {"data": P.b64(wav), "format": "wav"}}]}],
            "temperature": o.get("temperature", 0), "max_tokens": o.get("num_predict", 300)}
        if m not in self.sin_think:
            cuerpo["reasoning_effort"] = "none"
        t0 = time.time()
        try:
            r = self.pedir("/v1/chat/completions", cuerpo, timeout=timeout)
        except ErrorModelo as e:
            if "reasoning" not in str(e) and "think" not in str(e):
                raise
            self.sin_think.add(m)
            cuerpo.pop("reasoning_effort", None)
            r = self.pedir("/v1/chat/completions", cuerpo, timeout=timeout)
        s = time.time() - t0
        self.acum["llamadas"] += 1
        self.acum["segundos"] += s
        texto = ((r.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        return {"texto": texto, "segundos": round(s, 2)}

    def transcribir(self, m, wav, timeout=1500):
        limite = "----banco" + uuid.uuid4().hex
        partes = []
        for nombre, valor in (("model", m), ("language", "es"), ("response_format", "json")):
            partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode())
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="audio.wav"\r\n'
                      f"Content-Type: audio/wav\r\n\r\n".encode() + Path(wav).read_bytes() + b"\r\n")
        partes.append(f"--{limite}--\r\n".encode())
        t0 = time.time()
        try:
            r = self.pedir("/v1/audio/transcriptions", b"".join(partes), timeout=timeout,
                           tipo=f"multipart/form-data; boundary={limite}")
            s = time.time() - t0
            self.acum["llamadas"] += 1
            self.acum["segundos"] += s
            return {"texto": r.get("text", ""), "segundos": round(s, 2), "via": "transcriptions"}
        except ErrorModelo as e:
            log(f"   /v1/audio/transcriptions no sirvió ({e}); pruebo por chat")
        r = self.chat_audio(m, "Transcribe exactamente este audio en español. Responde solo con la transcripción.", wav,
                            {"num_predict": 200})
        r["via"] = "chat"
        return r

    def hablar(self, m, texto, timeout=1500):
        voces = self.info(m).get("voices") or []
        voz = next((v for v in ("female-spanish", "male-spanish", "es", "spanish") if v in voces), None)
        cuerpo = {"model": m, "input": texto, "response_format": "wav"}
        if voz:
            cuerpo["voice"] = voz
        t0 = time.time()
        wav = self.pedir("/v1/audio/speech", cuerpo, timeout=timeout, crudo=True)
        s = time.time() - t0
        self.acum["llamadas"] += 1
        self.acum["segundos"] += s
        return {"wav": wav, "segundos": round(s, 2), "duracion": duracion_wav(wav), "voz": voz}

    def decidir(self, m, estado, preguntas, imagenes=None, timeout=900):
        e = self.entrada(m)
        cuerpo = {"model": m, "state": estado, "questions": preguntas}
        if imagenes:
            if e.get("servidor"):  # llama-server acepta data URLs
                cuerpo["images"] = [f"data:image/{'png' if str(i).endswith('png') else 'jpeg'};base64,{P.b64(i)}" for i in imagenes]
            else:
                cuerpo["images"] = [P.b64(i) for i in imagenes]
        t0 = time.time()
        r = self.pedir("/v1/systemone", cuerpo, timeout=timeout, base=e.get("servidor"))
        s = time.time() - t0
        self.acum["llamadas"] += 1
        self.acum["segundos"] += s
        self.acum["tokens_entrada"] += (r.get("usage") or {}).get("input_tokens", 0) or 0
        return {"respuestas": r.get("answers") or {}, "segundos": round(s, 2)}

    # ── memoria ──
    def ram_mb(self, m):
        if self.externo(m):
            return None
        try:
            for x in self.pedir("/api/ps", timeout=10).get("models", []):
                if x.get("name") == m or x.get("model") == m or x.get("name") == m + ":latest":
                    return round(x.get("size", 0) / 1e6)
        except (ErrorModelo, OSError):
            pass
        return None

    def descargar(self, m):
        if self.externo(m):
            return
        try:
            self.pedir("/api/generate", {"model": m, "keep_alive": 0}, timeout=60)
        except (ErrorModelo, OSError):
            pass


def duracion_wav(b):
    """Segundos de un WAV PCM (lee el encabezado; 0 si no se entiende)."""
    try:
        if b[:4] != b"RIFF":
            return 0.0
        i, tasa, bloque = 12, None, None
        while i + 8 <= len(b):
            cid, tam = b[i:i + 4], struct.unpack("<I", b[i + 4:i + 8])[0]
            if cid == b"fmt ":
                _, canales, tasa, _, bloque = struct.unpack("<HHIIH", b[i + 8:i + 22])
            if cid == b"data":
                tam = min(tam, len(b) - i - 8)
                return round(tam / (tasa * bloque), 2) if tasa and bloque else 0.0
            i += 8 + tam + (tam & 1)
    except struct.error:
        pass
    return 0.0


def carga_sistema():
    try:
        return float(Path("/proc/loadavg").read_text().split()[0])
    except OSError:
        return None


def instalados(c):
    try:
        return {x["name"].removesuffix(":latest") for x in c.pedir("/api/tags", timeout=15).get("models", [])} | \
               {x["name"] for x in c.pedir("/api/tags", timeout=15).get("models", [])}
    except (ErrorModelo, OSError) as e:
        log(f"Ollama no responde en {c.url}: {e}")
        return set()


def disponible(c, entrada, hay):
    base = entrada.get("servidor") or entrada.get("openai")
    if base:
        try:
            c.pedir("/health", base=base, timeout=10)
            return True
        except Exception:  # noqa: BLE001 — cualquier falla = no está
            return False
    return entrada["tag"] in hay


def correr_modelo(c, entrada, pruebas_pedidas, carpeta, rehacer):
    m = entrada["tag"]
    caps = c.capacidades(m)
    destino = carpeta / slug(m)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "info.json").write_text(json.dumps({
        "tag": m, "capacidades": sorted(caps), "detalles": c.info(m).get("details", {}),
        "catalogo": entrada}, ensure_ascii=False, indent=1))
    hizo = 0
    for pid in pruebas_pedidas:
        nombre, requiere, fn = P.PRUEBAS[pid]
        requisitos = requiere if isinstance(requiere, set) else {requiere}
        if not requisitos <= caps or pid in entrada.get("saltar", []):
            continue
        archivo = destino / f"{pid}.json"
        if archivo.exists() and not rehacer:
            continue
        log(f"▶ {m} · {nombre}")
        c.reiniciar_metricas()
        c.ultima = None
        carga0 = carga_sistema()
        t0 = time.time()
        try:
            res = fn(c, m)
            res["error"] = None
        except Exception as e:  # noqa: BLE001 — una prueba que falla no detiene el banco
            res = {"puntaje": 0, "detalle": [], "error": f"{type(e).__name__}: {e}"}
            log(f"   ✗ {res['error']}")
            if not isinstance(e, (ErrorModelo, OSError, TimeoutError)):
                traceback.print_exc()
        res.update({"modelo": m, "prueba": pid, "segundos": round(time.time() - t0, 1), "fecha": datetime.now().isoformat(timespec="seconds"),
                    "carga_sistema": carga0, "metricas": dict(c.acum), "ram_mb": c.ram_mb(m)})
        if c.ultima:
            u = c.ultima
            res["velocidad"] = {
                "carga_s": round(u.get("load_duration", 0) / 1e9, 2),
                "tokens_entrada": u.get("prompt_eval_count"),
                "entrada_tps": round(u["prompt_eval_count"] / (u["prompt_eval_duration"] / 1e9), 2) if u.get("prompt_eval_duration") else None,
                "tokens_salida": u.get("eval_count"),
                "salida_tps": round(u["eval_count"] / (u["eval_duration"] / 1e9), 2) if u.get("eval_duration") else None,
            }
        if "archivo" in res:
            nombre_archivo, contenido = res.pop("archivo")
            if contenido:
                (destino / nombre_archivo).write_bytes(contenido if isinstance(contenido, bytes) else contenido.encode())
                res["archivo"] = nombre_archivo
        archivo.write_text(json.dumps(res, ensure_ascii=False, indent=1))
        pts = res.get("puntaje")
        log(f"   {'—' if pts is None else f'{pts:.0%}'} en {res['segundos']} s" + (f" · {res['velocidad']['salida_tps']} t/s" if res.get("velocidad") else ""))
        hizo += 1
    c.descargar(m)
    return hizo


def resumir(carpeta, equipo, url, catalogo):
    """Junta todo en resumen.json para la página."""
    modelos = []
    orden = {m["tag"]: i for i, m in enumerate(catalogo)}
    for d in sorted(p for p in carpeta.iterdir() if p.is_dir()):
        info = json.loads((d / "info.json").read_text()) if (d / "info.json").exists() else {"tag": d.name}
        res = {}
        for f in d.glob("*.json"):
            if f.name != "info.json":
                r = json.loads(f.read_text())
                res[r["prueba"]] = r
        modelos.append({**info, "carpeta": d.name, "resultados": res})
    modelos.sort(key=lambda x: orden.get(x["tag"], 999))
    version = None
    try:
        version = json.load(urllib.request.urlopen(url + "/api/version", timeout=5)).get("version")
    except Exception:  # noqa: BLE001
        pass
    cpu = ""
    try:
        cpu = next((l.split(":", 1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
                    if l.startswith(("model name", "Model"))), "")
    except OSError:
        pass
    ram = None
    try:
        ram = round(int(Path("/proc/meminfo").read_text().split()[1]) / 1e6)
    except (OSError, ValueError):
        pass
    resumen = {"equipo": equipo, "actualizado": datetime.now().isoformat(timespec="seconds"),
               "ollama": version, "cpu": cpu or platform.machine(), "ram_gb": ram, "nucleos": os.cpu_count(),
               "pruebas": {k: v[0] for k, v in P.PRUEBAS.items()}, "modelos": modelos}
    (carpeta / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False))
    equipos = sorted(p.parent.name for p in carpeta.parent.glob("*/resumen.json"))
    (carpeta.parent / "equipos.json").write_text(json.dumps(equipos))


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--ollama", default=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
    a.add_argument("--equipo", default=platform.node() or "local")
    a.add_argument("--catalogo", default=str(AQUI / "modelos.json"))
    a.add_argument("--modelos", help="tags separados por coma (por defecto: todo el catálogo)")
    a.add_argument("--pruebas", help="ids separados por coma: " + ",".join(P.PRUEBAS))
    a.add_argument("--hilos", type=int, help="num_thread (en el Rock: 4, los núcleos A76)")
    a.add_argument("--rehacer", action="store_true", help="repetir pruebas ya hechas")
    a.add_argument("--esperar", action="store_true", help="volver a pasar cada 5 min por los modelos que faltan (mientras se bajan)")
    a.add_argument("--horas", type=float, default=12, help="con --esperar, rendirse después de tantas horas")
    o = a.parse_args()

    catalogo = json.loads(Path(o.catalogo).read_text())["modelos"]
    if o.modelos:
        pedidos = [x.strip() for x in o.modelos.split(",") if x.strip()]
        conocidos = {m["tag"] for m in catalogo}
        catalogo = [m for m in catalogo if m["tag"] in pedidos] + [{"tag": t} for t in pedidos if t not in conocidos]
    pruebas_pedidas = [p.strip() for p in o.pruebas.split(",")] if o.pruebas else list(P.PRUEBAS)
    for p in pruebas_pedidas:
        if p not in P.PRUEBAS:
            sys.exit(f"No conozco la prueba «{p}». Hay: {', '.join(P.PRUEBAS)}")

    c = Cliente(o.ollama, catalogo, o.hilos)
    carpeta = AQUI / "resultados" / slug(o.equipo)
    carpeta.mkdir(parents=True, exist_ok=True)
    hechos, inicio = set(), time.time()
    while True:
        hay = instalados(c)
        pendientes = []
        for e in catalogo:
            if e["tag"] in hechos:
                continue
            if not disponible(c, e, hay):
                if e.get("servidor") or e.get("openai"):  # llama-server aparte: no se espera
                    log(f"· {e['tag']}: no responde {e.get('servidor') or e.get('openai')}, lo salto")
                    hechos.add(e["tag"])
                else:
                    pendientes.append(e["tag"])
                continue
            try:
                correr_modelo(c, e, pruebas_pedidas, carpeta, o.rehacer)
            except Exception as ex:  # noqa: BLE001
                log(f"✗ {e['tag']}: {type(ex).__name__}: {ex}")
            hechos.add(e["tag"])
            resumir(carpeta, o.equipo, c.url, catalogo)
        if not o.esperar or not pendientes or time.time() - inicio > o.horas * 3600:
            break
        log(f"Faltan {len(pendientes)} modelos ({', '.join(pendientes[:6])}{'…' if len(pendientes) > 6 else ''}); reviso en 5 min")
        time.sleep(300)
    resumir(carpeta, o.equipo, c.url, catalogo)
    if pendientes:
        log("No estaban: " + ", ".join(pendientes))
    log(f"Listo: {carpeta / 'resumen.json'}")


if __name__ == "__main__":
    main()
