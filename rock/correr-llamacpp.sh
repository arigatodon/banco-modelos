#!/bin/bash
# Se corre EN el Rock. Prueba con llama-server (no Ollama) los modelos de modelos-llamacpp.json:
# levanta un llama-server por modelo en :8096 (4 núcleos A76), corre el banco y lo apaga.
# Uso: rock/correr-llamacpp.sh [tag …]   (sin tags: todos los que tengan el GGUF bajado)
# Variables: PRUEBAS (por defecto velocidad,noticia,clasificar,calculo,herramientas,vision,ocr),
#            LLAMA_SERVER (por defecto ~/llama.cpp-bench/build/bin/llama-server), EQUIPO (rock-llamacpp)
cd ~/banco-modelos
G=~/models/gguf-bench
SRV=${LLAMA_SERVER:-$HOME/llama.cpp-bench/build/bin/llama-server}
PRUEBAS=${PRUEBAS:-velocidad,noticia,clasificar,calculo,herramientas,vision,ocr}
EQUIPO=${EQUIPO:-rock-llamacpp}
mapfile -t filas < <(python3 -c '
import json,sys
pedidos=sys.argv[1:]
for m in json.load(open("modelos-llamacpp.json"))["modelos"]:
    if not pedidos or m["tag"] in pedidos:
        print(m["tag"], m["gguf"], m.get("mmproj",""))' "$@")
for fila in "${filas[@]}"; do
  read -r tag gguf mmproj <<<"$fila"
  [ -f "$G/$gguf.ok" ] || { echo "$(date +%T) · $tag: falta $gguf"; continue; }
  extra=(); [ -n "$mmproj" ] && [ -f "$G/$mmproj.ok" ] && extra=(--mmproj "$G/$mmproj")
  systemctl --user stop banco-llamacpp 2>/dev/null; systemctl --user reset-failed banco-llamacpp 2>/dev/null
  systemd-run --user --unit=banco-llamacpp -p StandardOutput=append:"$HOME/bench-opt/server-$tag.log" -p StandardError=append:"$HOME/bench-opt/server-$tag.log" \
    taskset -c 4-7 "$SRV" -m "$G/$gguf" "${extra[@]}" -t 4 -c 8192 --jinja --host 127.0.0.1 --port 8096 --alias "$tag" --no-webui >/dev/null
  for i in $(seq 1 120); do curl -sf http://127.0.0.1:8096/health >/dev/null && break; sleep 2; done
  echo "$(date +%T) ▶ $tag (servidor listo)"
  python3 banco.py --ollama http://127.0.0.1:11510 --catalogo modelos-llamacpp.json --modelos "$tag" --equipo "$EQUIPO" --pruebas "$PRUEBAS" ${REHACER:+--rehacer}
  systemctl --user stop banco-llamacpp
done
echo "$(date +%T) FIN"
