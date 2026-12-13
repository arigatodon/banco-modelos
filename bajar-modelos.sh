#!/bin/bash
# Baja los modelos de modelos.json que falten, en orden (los chicos primero). Reintenta 3 veces cada uno.
# Uso: ./bajar-modelos.sh [tag …]
#   Portátil: usa el Ollama del sistema (ollama en el PATH, :11434).
#   Rock:     OLLAMA_BIN=~/ollama-0.40.17/bin/ollama OLLAMA_HOST=127.0.0.1:11510 ./bajar-modelos.sh
O=${OLLAMA_BIN:-ollama}
cd "$(dirname "$0")"
if [ $# -gt 0 ]; then tags=("$@"); else
  mapfile -t tags < <(python3 -c 'import json; [print(m["tag"]) for m in json.load(open("modelos.json"))["modelos"] if not m.get("servidor")]')
fi
hay() { $O list | awk 'NR>1{print $1}' | grep -qx -e "$1" -e "$1:latest"; }
for t in "${tags[@]}"; do
  if hay "$t"; then echo "✓ $t ya está"; continue; fi
  for i in 1 2 3; do
    echo "$(date +%T) ↓ $t (intento $i)"
    $O pull "$t" 2>&1 | tr '\r' '\n' | grep -E "success|rror" | tail -2
    hay "$t" && break
    sleep 20
  done
done
echo "$(date +%T) FIN"; $O list
