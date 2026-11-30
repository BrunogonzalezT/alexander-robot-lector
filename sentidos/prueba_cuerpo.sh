#!/bin/sh
# Prueba del cuerpo SIN vision: publica estados falsos como lo haria mascota_vivo.
# Correr en la mp1 (broker local):   sh prueba_cuerpo.sh            (una vuelta)
#                                    sh prueba_cuerpo.sh 3          (3 vueltas)
#                                    HOST=192.168.50.1 sh prueba_cuerpo.sh   (desde otra maquina)
# Publica cada 2 s. El cuerpo sigue la sesion en cuanto llega el primer mensaje.
# Ctrl+C para cortar. Para probar tambien la voz: sentidos/vision_falsa.py --prueba
#
# Que debe verse en el cuerpo (logica.cpp, 29 nov: sin gracia, energia pausada fuera de LEYENDO/NO_LEYENDO):
#   LEYENDO            -> ojo abierto, "Leyendo mm:ss" (energia ya en 100)
#   NO_LEYENDO/celular -> ojo enojado (parpado plano), "Veo un celular"; energia -13 % en 20 s
#   LEYENDO            -> festejo REGRESO 2 s; energia +8 %
#   DUDA               -> el ojo mira a los lados, "¿Sigues ahí?"; la energia NO cambia
#   NO_LEYENDO/ausente -> enojado, "¿Dónde estás?"; energia -13 %
#   LEYENDO            -> REGRESO y leyendo
# Al terminar: 6 s sin mensajes = SIN_VISION; 1 min despues RESUMEN (10 s) y SIN_SESION.
# El estado del cuerpo se ve en:  mosquitto_sub -t mascota/cuerpo/estado

HOST=${HOST:-localhost}
TOPICO=mascota/vision/estado
VUELTAS=${1:-1}
SESION=$(date +%Y%m%d_%H%M%S)

# paso <estado> <motivo|null> <d> <segundos>
paso() {
  estado=$1; motivo=$2; d=$3; dur=$4
  [ "$motivo" = null ] && m=null || m="\"$motivo\""
  case $motivo in ausente) pres=0.10 ;; *) pres=0.95 ;; esac
  case $motivo in celular) cel=0.60 ;; *) cel=0.00 ;; esac
  echo "$(date +%H:%M:%S)  $estado ($motivo)  ${dur} s"
  t=0
  while [ $t -lt $dur ]; do
    mosquitto_pub -h "$HOST" -t "$TOPICO" -m \
      "{\"ts\":$(date +%s),\"sesion\":\"$SESION\",\"estado\":\"$estado\",\"motivo\":$m,\"d\":$d,\"umbral\":3.1,\"presencia\":$pres,\"libro\":0.50,\"celular\":$cel,\"segundos_en_estado\":$t}" \
      || { echo "mosquitto_pub fallo (broker en $HOST?)"; exit 1; }
    sleep 2
    t=$((t + 2))
  done
}

v=1
while [ $v -le $VUELTAS ]; do
  echo "=== vuelta $v/$VUELTAS (sesion $SESION, broker $HOST)"
  paso LEYENDO    null          1.2 20
  paso NO_LEYENDO celular       1.5 20
  paso LEYENDO    null          1.3 16
  paso DUDA       mirando_fuera 4.2 12
  paso NO_LEYENDO ausente       0.0 20
  paso LEYENDO    null          1.1 16
  v=$((v + 1))
done
echo "fin: en 6 s sin mensajes el cuerpo pasa a SIN_VISION (y al minuto, a RESUMEN)"
