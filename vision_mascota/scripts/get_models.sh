#!/usr/bin/env bash
# Descarga el YOLOv8n-pose cuantizado por tensor (256x256) de ST.
# Es el recomendado para la NPU de la STM32MP25 (~18 ms por inferencia).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models
NAME=yolov8n_256_quant_pt_uf_pose_coco-st.tflite
URL="https://github.com/stm32-hotspot/ultralytics/raw/refs/heads/main/examples/YOLOv8-STEdgeAI/stedgeai_models/pose_estimation/$NAME"
if [ -s "models/$NAME" ]; then echo "models/$NAME ya existe"; exit 0; fi
if command -v curl >/dev/null; then curl -fL -o "models/$NAME" "$URL"; else wget -O "models/$NAME" "$URL"; fi
echo "Modelo en models/$NAME"
