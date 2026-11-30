#!/bin/sh
# Compila logica.cpp como biblioteca y corre el cuerpo simulado contra el broker.
#   sh sentidos/pruebas_logica/cuerpo_simulado.sh [HOST]
set -e
D=$(cd "$(dirname "$0")" && pwd)
SO=${TMPDIR:-/tmp}/logica_cuerpo.so
g++ -std=c++17 -O1 -shared -fPIC -I"$D/../robot_lector" "$D/../robot_lector/logica.cpp" "$D/envoltura.cpp" -o "$SO"
PY=${PY:-"$D/../../vision_mascota/.venv/bin/python"}
exec "$PY" -I "$D/cuerpo_simulado.py" "$SO" "${1:-localhost}"
