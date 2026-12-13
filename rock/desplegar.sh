#!/bin/bash
# Copia el banco al Rock, instala Ollama del banco y la página (:8775). Uso: [MODELOS=tag1,tag2] rock/desplegar.sh [usuario@host]
set -euo pipefail
destino="${1:-usuario@mi-rock}"
aqui="$(cd "$(dirname "$0")/.." && pwd)"
ssh "$destino" 'mkdir -p ~/banco-modelos ~/.config/systemd/user'
rsync -a --exclude resultados --exclude "*.pyc" --exclude __pycache__ --exclude banco.log "$aqui/" "$destino:banco-modelos/"
ssh "$destino" "MODELOS='${MODELOS:-}' bash ~/banco-modelos/rock/instalar.sh" && ssh "$destino" '
  cp ~/banco-modelos/rock/*.service ~/.config/systemd/user/ &&
  systemctl --user daemon-reload &&
  systemctl --user enable --now ollama-banco banco-web &&
  systemctl --user restart banco-web &&
  sleep 3 && curl -s http://127.0.0.1:11510/api/version && echo &&
  OLLAMA_HOST=127.0.0.1:11510 ~/ollama-0.40.17/bin/ollama list'
