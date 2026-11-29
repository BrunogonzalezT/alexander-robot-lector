#!/bin/bash
# Validación fija del detector en la NPU (26 nov 2026) con los cuadros de P01 webcam.
#   scripts/validar_npu.sh ~/Descargas/yolo26_320_qdq_int8_od_coco_80.nb [mp1c]
# 1) copia el .nb a /home/root/npu_prueba/models de la mp1 y a models/ de la laptop (no pisa uno distinto)
# 2) probar_nb.py (motor y ms)  3) comparar_detector.py correr sobre los 1417 cuadros (~15 min)
# 4) trae el CSV (solo números) y aplica la regla: sale 0 si se acepta, 1 si no.
# No toca /home/root/vision_mascota ni borra nada.
set -euo pipefail
cd "$(dirname "$0")/.."
NB=${1:?ruta al .nb}; HOST=${2:-mp1c}; N=$(basename "$NB"); P=/home/root/npu_prueba
[ -e "models/$N" ] && ! cmp -s "$NB" "models/$N" && { echo "[!] models/$N ya existe y es distinto"; exit 1; }
cp -p "$NB" "models/$N"
ssh "$HOST" "pgrep -af '[m]ascota_vivo|[r]ecord_exp02' && { echo '[!] la mp1 está grabando'; exit 1; }; test -d $P/cuadros/20261109_P01_guion_frames" \
  || { echo "[!] mp1 ocupada o faltan los cuadros en $P"; exit 1; }
tar --exclude=__pycache__ -czf - src scripts/comparar_detector.py scripts/probar_nb.py 2>/dev/null | ssh "$HOST" "tar -xzf - -C $P 2>/dev/null"
scp -q "models/$N" "$HOST:$P/models/"
ssh "$HOST" "cd $P && python3 scripts/probar_nb.py models/$N 2>&1 | grep -v '^[WI] '"
SAL=data/detector/cmp_npu_P01webcam_$(date +%Y%m%d_%H%M).csv; mkdir -p data/detector
ssh "$HOST" "cd $P && nice -n 5 python3 scripts/comparar_detector.py correr data/exp02/20261109_P01_guion.csv \
  --cuadros cuadros/20261109_P01_guion_frames --npu-model models/$N --out data/detector/cmp.csv 2>&1 | grep -v '^[WI] \|dlopen\|Loading dyn'"
scp -q "$HOST:$P/data/detector/cmp.csv" "$SAL"
.venv/bin/python scripts/comparar_detector.py analizar "$SAL"
