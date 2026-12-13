#!/bin/bash
# Trae los resultados del Rock al portátil (para verlos con ./servir.py o publicarlos).
set -euo pipefail
destino="${1:-usuario@mi-rock}"
aqui="$(cd "$(dirname "$0")/.." && pwd)"
rsync -a "$destino:banco-modelos/resultados/" "$aqui/resultados/"
python3 -c "import json,pathlib; r=pathlib.Path('$aqui/resultados'); (r/'equipos.json').write_text(json.dumps(sorted(p.parent.name for p in r.glob('*/resumen.json'))))"
echo "Listo: $aqui/resultados"
