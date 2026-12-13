#!/bin/bash
# Baja GGUF de Hugging Face para el banco optimizado del Rock (reanudable). Uso: bajar-gguf.sh
D=~/models/gguf-bench; mkdir -p "$D"; cd "$D"
while read -r repo archivo; do
  [ -z "$repo" ] && continue
  if [ -f "$archivo.ok" ]; then echo "✓ $archivo"; continue; fi
  echo "$(date +%T) ↓ $archivo"
  for i in 1 2 3 4 5; do
    curl -fL --retry 5 --retry-delay 10 -C - -sS -o "$archivo" "https://huggingface.co/$repo/resolve/main/$archivo" && { touch "$archivo.ok"; break; }
    sleep 15
  done
  ls -la "$archivo"
done <<'LISTA'
LiquidAI/LFM3-Omni-2B-GGUF LFM3-Omni-2B-Q4_0.gguf
LiquidAI/LFM3-Omni-2B-GGUF mmproj-LFM3-Omni-2B-Q8_0.gguf
LiquidAI/LFM3-1.7B-GGUF LFM3-1.7B-QAD-Q4_0.gguf
unsloth/Qwen3.5-2B-GGUF Qwen3.5-2B-Q4_0.gguf
unsloth/Qwen3.5-4B-GGUF Qwen3.5-4B-Q4_0.gguf
google/gemma-4-E2B-it-qat-q4_0-gguf gemma-4-E2B_q4_0-it.gguf
LiquidAI/LFM2.5-8B-A1B-GGUF LFM2.5-8B-A1B-Q4_0.gguf
unsloth/Qwen3.5-35B-A3B-GGUF Qwen3.5-35B-A3B-UD-IQ4_NL.gguf
LISTA
echo "$(date +%T) FIN"; du -sh "$D"
