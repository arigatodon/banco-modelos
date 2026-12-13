"""Copia al Ollama del banco los modelos del catálogo que ya existan en otros almacenes de Ollama.

Uso: reutilizar.py modelos.json <destino> <origen> [<origen> …]
Con MODELOS=tag1,tag2 en el entorno, solo esos.
Mismo dueño → enlace duro (no ocupa espacio); si no se puede, copia. Solo lee los orígenes.
"""
import json
import os
import shutil
import sys
from pathlib import Path

catalogo, destino, *origenes = sys.argv[1:]
destino = Path(destino).expanduser()
tags = [m["tag"] for m in json.load(open(catalogo))["modelos"] if not m.get("servidor")]
if os.environ.get("MODELOS"):
    tags = [t for t in tags if t in os.environ["MODELOS"].split(",")]
RAICES = ["manifests/registry.ollama.ai/library", "manifests-v2/ollama.com/library"]


def manifiesto(base, tag):
    nombre, _, etiqueta = tag.partition(":")
    for raiz in RAICES:
        p = base / raiz / nombre / (etiqueta or "latest")
        if p.is_file():
            return raiz, p
    return None, None


for tag in tags:
    if manifiesto(destino, tag)[1]:
        continue
    for origen in map(lambda o: Path(o).expanduser(), origenes):
        raiz, mf = manifiesto(origen, tag) if os.access(origen, os.R_OK) else (None, None)
        if not mf:
            continue
        try:
            m = json.loads(mf.read_text())
            digests = [m["config"]["digest"]] + [l["digest"] for l in m.get("layers", [])]
            (destino / "blobs").mkdir(parents=True, exist_ok=True)
            for d in digests:
                src = origen / "blobs" / d.replace(":", "-")
                dst = destino / "blobs" / src.name
                if dst.exists():
                    continue
                try:
                    os.link(src, dst)
                except OSError:
                    shutil.copy2(src, dst)
            nuevo = destino / mf.relative_to(origen)
            nuevo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(mf, nuevo)
            print(f"✓ {tag} ← {origen}")
            break
        except (OSError, KeyError, ValueError) as e:
            print(f"✗ {tag} desde {origen}: {e}")
os.system(f"du -sh {destino}")
