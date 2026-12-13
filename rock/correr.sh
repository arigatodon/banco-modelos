#!/bin/bash
# Se corre EN el Rock. Lanza el banco en segundo plano (sigue aunque se corte el SSH).
# Mientras haya modelos bajándose, los espera. Uso: correr.sh [opciones extra de banco.py]
cd ~/banco-modelos
systemctl --user stop banco-correr 2>/dev/null || true
systemctl --user reset-failed banco-correr 2>/dev/null || true
systemd-run --user --unit=banco-correr --working-directory="$HOME/banco-modelos" \
  -p StandardOutput=append:"$HOME/banco-modelos/banco.log" -p StandardError=append:"$HOME/banco-modelos/banco.log" \
  /usr/bin/python3 banco.py --ollama http://127.0.0.1:11510 --equipo rock --hilos 4 --esperar "$@"
echo "Corriendo. Ver avance: tail -f ~/banco-modelos/banco.log"
