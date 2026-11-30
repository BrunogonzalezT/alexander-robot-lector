#!/bin/sh
# Compila y corre las pruebas de la logica del cuerpo en la laptop (sin ESP32).
#   sh sentidos/pruebas_logica/correr.sh
set -e
D=$(dirname "$0")
OUT=${TMPDIR:-/tmp}/prueba_logica_$$
g++ -std=c++17 -Wall -Wextra -Werror -O1 -fsanitize=address,undefined -I"$D/../robot_lector" \
    "$D/../robot_lector/logica.cpp" "$D/prueba_logica.cpp" -o "$OUT"
"$OUT"; r=$?
rm -f "$OUT"
exit $r
