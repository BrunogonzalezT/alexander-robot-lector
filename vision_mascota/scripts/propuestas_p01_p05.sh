#!/bin/bash
# Copia P01 y P05 (cámara del robot) de la mp1, las agrega a 'ajuste' y vuelve a correr las propuestas.
#   scripts/propuestas_p01_p05.sh                              # plan B: solo lo que ya está en ajuste (P03/P04 robot)
#   scripts/propuestas_p01_p05.sh 20261126                     # P01 y P05 grabadas con mascota_vivo --guion exp02
#   scripts/propuestas_p01_p05.sh 20261126 robot mp1c P01      # sesión (record_exp02 = robot), alias ssh, participantes
#   scripts/propuestas_p01_p05.sh 20261126 robot2fpsb mp1c P05 # si se repitió una sesión (el grabador agrega b, c...)
# En la mp1 solo LEE (scp). En la laptop nunca pisa un archivo distinto que ya exista.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python; D=data/exp02
if [ $# -eq 0 ]; then
  MD="$D/reporte_propuestas_$(date +%Y%m%d_%H%M)_planB.md"
  echo "[plan B] sin sesiones nuevas: propuestas con lo que ya está en ajuste"
  exec $PY scripts/propuestas_exp02.py --md "$MD"
fi
FECHA=$1; SES=${2:-robot2fps}; HOST=${3:-mp1c}
[[ $FECHA =~ ^[0-9]{8}$ ]] || { echo "[!] la fecha va como AAAAMMDD"; exit 1; }; shift $(( $# < 3 ? $# : 3 ))
PARTS=("$@"); [ ${#PARTS[@]} -eq 0 ] && PARTS=(P01 P05)
NUEVAS=()
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
for p in "${PARTS[@]}"; do
  n="${FECHA}_${p}_${SES}"
  if ! scp -pq "$HOST:/home/root/vision_mascota/$D/$n.csv" "$HOST:/home/root/vision_mascota/$D/$n.json" "$TMP/"; then
    echo "[!] $n: no se pudo copiar (¿existe en la placa? ¿responde $HOST?)"; exit 1
  fi
  for e in csv json; do
    if [ -e "$D/$n.$e" ] && ! cmp -s "$TMP/$n.$e" "$D/$n.$e"; then echo "[!] $D/$n.$e ya existe y es distinto: no lo toco"; exit 1; fi
    cp -p "$TMP/$n.$e" "$D/$n.$e"
  done
  NUEVAS+=("$n")
done
MD="$D/reporte_propuestas_$(date +%Y%m%d_%H%M).md"
$PY scripts/propuestas_exp02.py --agregar "${NUEVAS[@]}" --md "$MD"
