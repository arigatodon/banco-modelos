#!/bin/bash
# Velocidad en CPU (4 núcleos A76) con llama-bench: lectura de 512 tokens (pp512) y escritura de 128 (tg128).
# Uso: bench-cpu.sh <build> <etiqueta> <gguf> [<gguf> …]   → agrega líneas a ~/bench-opt/cpu.jsonl
set -u
build=$1; etiqueta=$2; shift 2
for g in "$@"; do
  echo "$(date +%T) ▶ $etiqueta $(basename "$g") (carga $(cut -d' ' -f1 /proc/loadavg))"
  taskset -c 4-7 "$HOME/llama.cpp-bench/$build/bin/llama-bench" -m "$g" -t 4 -p 512 -n 128 -r 2 -o jsonl 2>>"$HOME/bench-opt/cpu.err" \
    | python3 -c "
import json,sys
for l in sys.stdin:
    d=json.loads(l); d['etiqueta']='$etiqueta'; d['archivo']='$(basename "$g")'; d['carga']=float(open('/proc/loadavg').read().split()[0])
    print(json.dumps(d)); sys.stderr.write(f\"   {'pp' if d['n_prompt'] else 'tg'} {d['avg_ts']:.1f} t/s\n\")" >> "$HOME/bench-opt/cpu.jsonl"
done
