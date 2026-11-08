#!/bin/sh
# Preparación de la STM32MP257 (OpenSTLinux + X-LINUX-AI). Ejecutar EN LA PLACA como root.
# Requiere que la placa tenga internet (Ethernet o Wi-Fi) para usar apt.
set -e
cd "$(dirname "$0")"

echo ">> Paquetes de X-LINUX-AI (frameworks, STAI_MPU, OpenCV para Python, apps de ejemplo)"
apt-get update
apt-get install -y x-linux-ai-tool
# Instalación mínima (verificada con X-LINUX-AI v6.2.0 en STM32MP257F-DK):
#   componentes NPU + API Python STAI_MPU + modelo de pose + app de pose de ST (referencia)
# Para ver todos los paquetes disponibles:  x-linux-ai -l
apt-get install -y packagegroup-x-linux-ai-npu python3-libstai-mpu \
    pose-estimation-models-yolov8n stai-mpu-pose-estimation-python-ovx-npu

echo ">> Herramientas útiles para la cámara USB"
apt-get install -y v4l-utils || true

echo ">> Comprobaciones"
python3 -c "import numpy, cv2; print('numpy', numpy.__version__, '| opencv', cv2.__version__)"
python3 -c "from stai_mpu import stai_mpu_network; print('stai_mpu OK')"
v4l2-ctl --list-devices || ls /dev/video*

echo ">> Modelos de pose que trae X-LINUX-AI (NBG optimizado para la NPU):"
find /usr/local/x-linux-ai -iname '*pose*' \( -name '*.nb' -o -name '*.tflite' -o -name '*.onnx' \) 2>/dev/null || true

echo
echo "Listo. Ejecuta el experimento con:"
echo "  python3 scripts/exp01_pose_live.py --backend stai --model auto --src /dev/video7 --headless --stream 8080"
