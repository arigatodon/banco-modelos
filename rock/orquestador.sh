#!/bin/bash
# Corre en orden, sin pisarse: ronda2 de velocidad → RKLLM (NPU) → calidad con llama-server → MoE grande.
cd ~/bench-opt
while systemctl --user is-active -q bench-ronda2; do sleep 20; done
echo "$(date +%T) ▶ RKLLM"
Q=~/models/npu/Qwen3.5-2B-rk3588
for i in $(seq 1 120); do [ -f $Q/.ok/qwen3.5-2b_w8a8_rk3588.rkllm ] && break; sleep 15; done
./bench-rkllm.sh $Q/qwen3.5-2b_w8a8_rk3588.rkllm 300
echo "$(date +%T) ▶ calidad llama-server"
~/banco-modelos/rock/correr-llamacpp.sh lfm3-1.7b-qad-q4_0 lfm3-omni-q4_0 qwen3.5-2b-q4_0 gemma4-e2b-qat-q4_0 lfm2.5-8b-a1b-q4_0 qwen3.5-4b-q4_0
G=~/models/gguf-bench
for i in $(seq 1 240); do [ -f $G/Qwen3.5-35B-A3B-UD-IQ4_NL.gguf.ok ] && break; sleep 30; done
./bench-cpu.sh build llamacpp-iq4_nl $G/Qwen3.5-35B-A3B-UD-IQ4_NL.gguf
~/banco-modelos/rock/correr-llamacpp.sh qwen3.5-35b-a3b-iq4_nl
echo "$(date +%T) FIN-TODO"
