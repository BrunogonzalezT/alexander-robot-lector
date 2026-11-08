#!/bin/sh
# =====================================================================
#  wifi_setup.sh - Conecta la STM32MP257F-DK a una red Wi-Fi
#
#  1) Cambia SOLO estas dos líneas:
SSID="PON_AQUI_TU_RED"
PASS="PON_AQUI_TU_CLAVE"
#
#  2) Ejecuta en la placa (como root):
#        sh wifi_setup.sh 2>&1 | tee wifi_diag.txt
#
#  IMPORTANTE: el Wi-Fi de la DK solo funciona en 2.4 GHz.
#  Si tu módem tiene "MiRed" y "MiRed_5G", usa la que NO dice 5G.
# =====================================================================

IFACE=wlan0
COUNTRY=MX
CONF=/etc/wpa_supplicant/wpa_supplicant-$IFACE.conf
NETFILE=/etc/systemd/network/51-wireless.network

ok()   { echo "  [OK]  $*"; }
warn() { echo "  [!!]  $*"; }
step() { echo; echo "== $* =="; }

diagnostico() {
    step "DIAGNÓSTICO (cópiame todo esto)"
    echo "--- wpa_cli status";               wpa_cli -i "$IFACE" status 2>&1
    echo "--- ip addr";                      ip -br a
    echo "--- rfkill";                       (rfkill list 2>/dev/null || cat /sys/class/rfkill/*/soft 2>/dev/null)
    echo "--- journal wpa_supplicant";       journalctl -u "wpa_supplicant@$IFACE" -n 40 --no-pager 2>&1
    echo "--- journal networkd";             journalctl -u systemd-networkd -n 20 --no-pager 2>&1
    echo "--- dmesg wifi";                   dmesg | grep -i -E "brcm|wlan|cfg80211|sdio" | tail -25
    LOGS=$(journalctl -u "wpa_supplicant@$IFACE" -n 80 --no-pager 2>/dev/null)
    echo
    echo "== Posible causa =="
    if echo "$LOGS" | grep -q -E "4-Way Handshake failed|WRONG_KEY|reason=15"; then
        warn "CONTRASEÑA INCORRECTA (falló el saludo de 4 vías). Revisa mayúsculas y símbolos."
    elif echo "$LOGS" | grep -q "NETWORK-NOT-FOUND"; then
        warn "La placa NO VE la red '$SSID'. ¿Es de 5 GHz? ¿Está bien escrito el nombre?"
    elif echo "$LOGS" | grep -q -i -E "SAE|PMF|ieee80211w"; then
        warn "La red podría ser solo WPA3. Pon el módem en 'WPA2/WPA3' o 'WPA2-PSK'."
    else
        warn "Sin causa clara. Mándame este reporte completo."
    fi
    exit 1
}

# ---------------------------------------------------------------------
step "0. Revisando datos"
if [ "$SSID" = "PON_AQUI_TU_RED" ] || [ -z "$SSID" ]; then
    warn "Edita el archivo y pon el nombre de tu red en SSID=\"...\""; exit 1
fi
if [ "$(id -u)" != "0" ]; then warn "Ejecuta como root"; exit 1; fi
if [ -n "$PASS" ]; then
    LEN=$(printf %s "$PASS" | wc -c)
    if [ "$LEN" -lt 8 ] || [ "$LEN" -gt 63 ]; then
        warn "La contraseña debe tener entre 8 y 63 caracteres (tiene $LEN)"; exit 1
    fi
fi
ok "Red: '$SSID'"

# ---------------------------------------------------------------------
step "1. ¿Existe la interfaz $IFACE?"
if [ ! -d "/sys/class/net/$IFACE" ]; then
    warn "No existe $IFACE: el driver de Wi-Fi no cargó."
    dmesg | grep -i -E "brcm|wlan|sdio" | tail -20
    exit 1
fi
ok "$IFACE existe"

# ---------------------------------------------------------------------
step "2. Desbloqueando el radio y deteniendo procesos previos"
if command -v rfkill >/dev/null 2>&1; then
    rfkill unblock all
else
    for f in /sys/class/rfkill/*/soft; do [ -e "$f" ] && echo 0 > "$f"; done
fi
for svc in connman NetworkManager; do
    if systemctl is-active --quiet "$svc" 2>/dev/null; then
        warn "$svc estaba activo y puede pelear con la configuración: lo detengo"
        systemctl stop "$svc"; systemctl disable "$svc" 2>/dev/null
    fi
done
systemctl stop "wpa_supplicant@$IFACE" wpa_supplicant 2>/dev/null
killall wpa_supplicant 2>/dev/null
sleep 1
ip link set "$IFACE" up || { warn "No pude levantar $IFACE"; diagnostico; }
sleep 2
ok "Estado de $IFACE: $(cat /sys/class/net/$IFACE/operstate)"

# ---------------------------------------------------------------------
step "3. Buscando redes (2.4 GHz)"
if command -v iw >/dev/null 2>&1; then
    SCAN=$(iw dev "$IFACE" scan 2>/dev/null)
    echo "$SCAN" | awk '/^BSS/{f=""} /freq:/{f=$2} /SSID:/{sub(/^[ \t]*SSID: /,""); if($0!="") printf "     %-32s %s MHz\n",$0,f}' | sort -u | head -25
    if echo "$SCAN" | grep -q "SSID: $SSID\$"; then
        ok "La red '$SSID' SÍ se ve"
    else
        warn "No veo '$SSID' en la lista. Si tu red es de 5 GHz, la placa no la puede usar."
        warn "Sigo intentando por si la red está oculta..."
    fi
else
    warn "No está 'iw'; me salto el escaneo"
fi

# ---------------------------------------------------------------------
step "4. Escribiendo la configuración"
mkdir -p /etc/wpa_supplicant /etc/systemd/network
[ -f "$CONF" ] && cp "$CONF" "$CONF.bak"
{
    echo "ctrl_interface=/var/run/wpa_supplicant"
    echo "ctrl_interface_group=0"
    echo "update_config=1"
    echo "country=$COUNTRY"
    echo "ap_scan=1"
    if [ -n "$PASS" ]; then
        wpa_passphrase "$SSID" "$PASS" | awk '/^[ \t]*#psk=/{next} /^}$/{print "\tscan_ssid=1"} {print}'
    else
        printf 'network={\n\tssid="%s"\n\tscan_ssid=1\n\tkey_mgmt=NONE\n}\n' "$SSID"
    fi
} > "$CONF"
chmod 600 "$CONF"
printf '[Match]\nName=%s\n\n[Network]\nDHCP=ipv4\n' "$IFACE" > "$NETFILE"
ok "Configuración en $CONF y $NETFILE"

# ---------------------------------------------------------------------
step "5. Conectando"
systemctl daemon-reload
systemctl enable "wpa_supplicant@$IFACE" >/dev/null 2>&1
systemctl restart systemd-networkd
systemctl restart "wpa_supplicant@$IFACE"

i=0; STATE=""
while [ $i -lt 30 ]; do
    STATE=$(wpa_cli -i "$IFACE" status 2>/dev/null | sed -n 's/^wpa_state=//p')
    [ "$STATE" = "COMPLETED" ] && break
    sleep 1; i=$((i + 1))
done
if [ "$STATE" != "COMPLETED" ]; then
    warn "No se asoció a la red (estado: ${STATE:-desconocido})"
    diagnostico
fi
ok "Asociado a '$SSID'"

# ---------------------------------------------------------------------
step "6. Obteniendo IP"
i=0; IP=""
while [ $i -lt 20 ]; do
    IP=$(ip -4 -o addr show "$IFACE" | awk '{print $4}' | cut -d/ -f1 | head -1)
    [ -n "$IP" ] && break
    sleep 1; i=$((i + 1))
done
if [ -z "$IP" ] && command -v udhcpc >/dev/null 2>&1; then
    warn "networkd no dio IP; intento con udhcpc"
    udhcpc -i "$IFACE" -q -n -t 5 >/dev/null 2>&1
    IP=$(ip -4 -o addr show "$IFACE" | awk '{print $4}' | cut -d/ -f1 | head -1)
fi
[ -z "$IP" ] && { warn "Asociado pero sin IP (problema de DHCP del módem)"; diagnostico; }
ok "IP: $IP"

# ---------------------------------------------------------------------
step "7. Probando internet"
if ping -c 2 -W 3 8.8.8.8 >/dev/null 2>&1; then ok "Internet OK"; else warn "Sin salida a internet"; fi
if ping -c 1 -W 3 google.com >/dev/null 2>&1; then
    ok "DNS OK"
else
    warn "Sin DNS: agrego 8.8.8.8 a /etc/resolv.conf"
    echo "nameserver 8.8.8.8" >> /etc/resolv.conf
fi

step "LISTO"
echo "  La conexión queda guardada y se reconecta sola al reiniciar."
echo "  Desde tu PC (en la misma red) entra con:"
echo
echo "      ssh root@$IP"
echo
