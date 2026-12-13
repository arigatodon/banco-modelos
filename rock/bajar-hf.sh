#!/bin/bash
# Baja repos completos de Hugging Face (archivo por archivo, reanudable) a ~/models/npu/<repo>.
# Uso: bajar-hf.sh usuario/repo [usuario/repo …]
for repo in "$@"; do
  dest=~/models/npu/${repo#*/}; mkdir -p "$dest"
  echo "$(date +%T) ▶ $repo"
  curl -fsS "https://huggingface.co/api/models/$repo/tree/main?recursive=true" \
    | python3 -c "import json,sys;[print(f['path']) for f in json.load(sys.stdin) if f['type']=='file']" > "$dest/.lista"
  while read -r f; do
    [ -f "$dest/.ok/$f" ] && continue
    mkdir -p "$(dirname "$dest/$f")" "$(dirname "$dest/.ok/$f")"
    for i in 1 2 3 4 5; do
      curl -fL --retry 5 --retry-delay 10 -C - -sS -o "$dest/$f" "https://huggingface.co/$repo/resolve/main/$f" && { touch "$dest/.ok/$f"; break; }
      sleep 15
    done
  done < "$dest/.lista"
  echo "$(date +%T) ✓ $repo $(du -sh "$dest" | cut -f1)"
done
echo "$(date +%T) FIN"
