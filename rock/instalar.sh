#!/bin/bash
# Se corre EN el Rock (lo llama desplegar.sh). Instala Ollama 0.40.17 de usuario para el banco
# (puerto 11510, modelos en ~/models/ollama-banco) y reutiliza los modelos del catálogo que ya
# estén en los otros dos Ollama, sin bajarlos de nuevo. No toca el Ollama del sistema (:11434,
# agent-btc) ni el de LFM3 (:11500, lfm3-web y el Diario).
set -euo pipefail
V=0.40.17
D=~/ollama-$V
if [ ! -x "$D/bin/ollama" ]; then
  mkdir -p "$D"; cd "$D"
  echo "Bajando Ollama $V (~1,7 GB)…"
  curl -fL --retry 8 --retry-delay 5 -C - -sS -o ollama.tar.zst "https://github.com/ollama/ollama/releases/download/v$V/ollama-linux-arm64.tar.zst"
  zstd -dc ollama.tar.zst | tar -x && rm ollama.tar.zst
fi
"$D/bin/ollama" --version 2>&1 | tail -1
python3 ~/banco-modelos/rock/reutilizar.py ~/banco-modelos/modelos.json ~/models/ollama-banco \
  ~/models/ollama-lfm3 /usr/share/ollama/.ollama/models /var/lib/ollama/.ollama/models
