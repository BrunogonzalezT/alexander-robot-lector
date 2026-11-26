# Arranque de una sesión (red `mascota-red`, desde el 22 nov 2026)

0. **Al encender la mp1, no tener ninguna terminal abierta en `/dev/ttyACM0`** (screen, minicom, monitor serie del IDE). U-Boot pregunta el tamaño de la terminal (`ESC[6n`); si una terminal responde, la respuesta cae en el "Hit any key to stop autoboot" (1 s) y la placa se queda en el prompt `=>`. Lo mismo hace ModemManager al sondear el ST-LINK con comandos `AT` (se evita con la regla udev `99-stlink-sin-modemmanager.rules` en la laptop). Para *ver* la consola sin riesgo: `board/log_consola.py` (solo lee).
1. Encender **mp1 → cámara → cuerpo** (orden recomendado; ver tiempos medidos en `red_ap/mediciones.md`).
2. Laptop por cable: `ssh mp1c` (192.168.1.1). Si no responde, revisar si la mp1 se quedó en U-Boot (`/dev/ttyACM0`, escribir `boot`).
3. **Poner la hora de la mp1** (no tiene NTP ni RTC con pila):
   `ssh mp1c "date -s @$(date +%s)"`
4. Revisar la red: `ssh mp1c 'sh /home/root/red_ap/red_ap.sh estado'`. Debe salir hostapd `active`, `40-wlan0-ap.network` y 2 clientes:
   cámara `3c:8a:1f:c2:38:a0` (.10) y cuerpo `80:f3:da:53:f4:40` (.11).
5. Cámara: `ssh mp1c 'curl -s http://192.168.50.10/status'` (`"modo":"sta"`).
6. Visión: `python3 scripts/mascota_vivo.py --backend stai --model auto --src http://192.168.50.10:81/stream --mqtt localhost`.

## Regresar al SoftAP `mascota-cam` (solo si el AP en la mp1 falla)
**El orden importa.** Si la mp1 apaga el AP primero, la cámara se queda buscando `mascota-red` y ya nadie la alcanza (habría que grabarla por USB con RST).
1. `sh /home/root/red_ap/red_ap.sh camara-softap`: con el AP todavía encendido, graba por OTA el respaldo SoftAP (`camara_softap.bin`).
2. `sh /home/root/red_ap/red_ap.sh regresar`: la mp1 apaga hostapd y vuelve a `mascota-cam` (192.168.4.200). Se niega si la cámara sigue en modo estación.
3. Cuerpo: grabar por USB `firmware_sentidos/respaldo_red/cuerpo_mascota-cam/` (no tiene OTA).

Archivos en la mp1 (`/home/root/red_ap/`): `clave_red.secret` y `ota_pass.secret` (600, no se suben a git), `camara_softap.bin`, `espota.py`.

## U-Boot y arranque (22 nov)
- `extlinux.conf` (`/boot/mmc0_extlinux/`): `DEFAULT OpenSTLinux`, `PROMPT 0`, `TIMEOUT 10` (1 s; la unidad es 1/10 s; **nunca `TIMEOUT 0`**, que espera para siempre). Ya no sale el menú "Enter choice". Respaldo: `extlinux.conf.orig_20261122`.
- `bootdelay` de U-Boot sigue en 1 (no se tocó el entorno).
- **Riesgo visto:** en un reinicio la SD apareció a los 13 s de kernel (otra vez, a los 4 s) y el initrd se rindió: `root '/dev/disk/by-partuuid/…' doesn't exist`. La placa queda muda; se recupera con RESET.
- **Corregido (22 nov):** APPEND con `roottimeout=30 init_fatal_sh=1` (respaldo `extlinux.conf.antes_roottimeout_20261122`): el initrd espera la SD hasta 30 s y, si aun así no aparece, deja un shell en la consola (`/dev/ttyACM0`) en vez de quedarse mudo. 5 reinicios OK (`red_ap/mediciones.md`).

## Respaldo de la SD de la mp1 (22 nov)
- Imagen: `~/respaldo_mp1_sd_20261122.img.gz` (en la laptop; 5.2 GB sin comprimir, `gzip -t` OK). Se leyó con `dd` hasta el final de la última partición (`userfs`, sector 10 065 887), no la tarjeta completa de 117 GiB.
- Tabla de particiones: `~/respaldo_mp1_particiones_20261122.txt` (GPT, 11 particiones: fsbla1/2, metadata1/2, fip-a/b, u-boot-env, bootfs, vendorfs, rootfs `E91C4E10-…`, userfs).
- Incluye el estado de este día: AP `mascota-red`, `extlinux.conf` con `DEFAULT`/`PROMPT 0`/`TIMEOUT 10`, mosquitto y el código de visión.
- **Restaurar en otra SD** (de 8 GB o más; **borra la tarjeta destino**, confirma la letra con `lsblk` antes):
  ```
  lsblk                                   # identificar la SD nueva, p. ej. /dev/sdX (¡no el disco de la laptop!)
  gunzip -c ~/respaldo_mp1_sd_20261122.img.gz | sudo dd of=/dev/sdX bs=4M conv=fsync status=progress
  sudo sgdisk -e /dev/sdX                 # el GPT de respaldo no se copió: lo recrea al final de la tarjeta nueva
  sudo sgdisk -v /dev/sdX                 # verificar: "No problems found"
  ```
  Las PARTUUID se conservan, así que `extlinux.conf` (`root=PARTUUID=e91c4e10-…`) sirve sin cambios.
- Nota: la SD actual ya arrastra el aviso `GPT: Alternate GPT header not at the end of the disk` (el GPT dice que el disco termina en el sector 121 737 215 y la tarjeta tiene 244 342 783). No impide arrancar.
