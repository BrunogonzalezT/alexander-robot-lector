#!/usr/bin/env bash
# Entorno de desarrollo en la PC (Linux): venv + dependencias + modelo de ST.
# Uso:  bash setup_pc.sh            (instala todo, incluido Ultralytics/PyTorch)
#       bash setup_pc.sh --lite     (sin PyTorch: solo el modelo TFLite de ST)
set -euo pipefail
cd "$(dirname "$0")"

PY=${PYTHON:-python3}
$PY -c 'import sys; assert sys.version_info >= (3,10), "Se requiere Python 3.10+"'

if [ ! -d .venv ]; then
  echo ">> Creando entorno virtual .venv"
  $PY -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip wheel

echo ">> Dependencias base"
pip install -r requirements-pc.txt

if [ "${1:-}" != "--lite" ]; then
  echo ">> Ultralytics (PyTorch CPU). Tarda unos minutos la primera vez."
  pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu \
    || echo "!! No se pudo instalar torch-cpu desde el índice de PyTorch; se instalará el de PyPI con ultralytics."
  pip install "ultralytics>=8.3,<9"
fi

pip install -e .

echo ">> Descargando el modelo de pose de ST (el mismo que usará la MP257)"
bash scripts/get_models.sh

echo
echo "Listo. Activa el entorno con:  source .venv/bin/activate"
echo "Prueba la cámara con:         python scripts/exp00_check_camera.py"
