#!/bin/bash
# RKLLM oficial (NPU) con llm_demo: mide lectura y escritura con dos pedidos en español y guarda las respuestas.
# Uso: bench-rkllm.sh modelo.rkllm [max_tokens]   → ~/bench-opt/rkllm-<modelo>.log
set -u
M=$1; N=${2:-300}
DEMO=$HOME/rknn-llm/examples/rkllm_api_demo/deploy/build/native/llm_demo
export LD_LIBRARY_PATH=$HOME/rknn-llm/rkllm-runtime/Linux/librkllm_api/aarch64
out=$HOME/bench-opt/rkllm-$(basename "$M" .rkllm).log
if pgrep -f '[r]k-llama.cpp/build/bin/llama' >/dev/null; then echo "Hay un rk-llama.cpp usando la NPU; detenlo antes." >&2; exit 1; fi
p1="Escribe en 120 palabras una noticia con estos hechos y sin agregar otros: el Concejo Municipal de Cartagena aprobó el martes 9 de diciembre comprar un camión aljibe de 85 millones de pesos con fondos del Gobierno Regional, para 120 familias de Lo Zárate y El Turco sin agua potable; votaron 5 a favor y 1 abstención; llega en marzo de 2027; la concejala Ana Pérez dijo: «Es un paso, pero la solución definitiva es el APR»."
p2="Clasifica este mensaje de un vecino. Responde solo JSON con las claves categoria (agua|basura|caminos|seguridad|otro) y urgente (true|false): «Hace tres días que no pasa el camión del agua y tenemos una abuelita postrada.»"
echo "== $(date '+%F %T') $(basename "$M") carga $(cut -d' ' -f1 /proc/loadavg)" >> "$out"
printf '%s\n%s\nexit\n' "$p1" "$p2" | RKLLM_LOG_LEVEL=1 taskset -c 4-7 "$DEMO" "$M" "$N" 4096 >> "$out" 2>&1
grep -E "Prefill|Generate|robot:" "$out" | tail -8
