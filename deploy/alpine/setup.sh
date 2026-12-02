#!/bin/sh
# Alpine Linux (sys mode) setup for Raspberry Pi Zero 2 W.
#
# Run as root from the repo checkout. The web service runs as <user>
# (default: switchtester, which must already exist):
#   doas sh deploy/alpine/setup.sh [user]
#
# Idempotent: safe to re-run after pulling changes.
# See deploy/alpine/README.md for the full install procedure.

set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "Run as root: doas sh $0 [user]" >&2
    exit 1
fi

SERVICE_USER=${1:-switchtester}
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
    echo "User '$SERVICE_USER' does not exist. Create it first: adduser $SERVICE_USER" >&2
    exit 1
fi

cd "$(dirname "$0")/../.."
INSTALL_DIR=$(pwd)
HERE="$INSTALL_DIR/deploy/alpine"
CONF_DIR=/etc/switchtester

find_bootfs() {
    for d in /media/mmcblk0p1 /boot /boot/firmware; do
        if [ -f "$d/config.txt" ]; then
            echo "$d"
            return 0
        fi
    done
    return 1
}

# ---------- Packages ----------
echo "== Installing packages"
apk add --no-progress \
    git python3 python3-dev build-base linux-headers \
    wpa_supplicant hostapd dnsmasq iptables linux-firmware-brcm

# uv must be on the default PATH for every user (root and the service user),
# so install it system-wide rather than into a per-user ~/.local/bin.
if ! command -v uv >/dev/null 2>&1; then
    if ! apk add --no-progress uv; then
        echo "uv not in apk repos, installing to /usr/local/bin via astral.sh installer"
        apk add --no-progress curl
        mkdir -p /usr/local/bin
        curl -LsSf https://astral.sh/uv/install.sh \
            | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
    fi
fi
UV=$(command -v uv || true)
if [ -z "$UV" ]; then
    echo "ERROR: uv not found after install (expected /usr/local/bin/uv)" >&2
    exit 1
fi
echo "uv: $UV ($("$UV" --version))"

# ---------- Python deps (as service user) ----------
echo "== uv sync"
chown -R "$SERVICE_USER" "$INSTALL_DIR"
su "$SERVICE_USER" -c "cd '$INSTALL_DIR' && '$UV' sync"

# ---------- GPIO permissions ----------
echo "== GPIO permissions"
addgroup -S gpio 2>/dev/null || true
addgroup "$SERVICE_USER" gpio 2>/dev/null || true
if [ -f /etc/mdev.conf ] && ! grep -q '^gpiomem' /etc/mdev.conf; then
    echo 'gpiomem root:gpio 0660' >> /etc/mdev.conf
fi
if [ -d /etc/udev/rules.d ]; then
    echo 'KERNEL=="gpiomem", GROUP="gpio", MODE="0660"' > /etc/udev/rules.d/99-switchtester-gpio.rules
fi
# Apply now without waiting for a reboot
[ -e /dev/gpiomem ] && chgrp gpio /dev/gpiomem && chmod 0660 /dev/gpiomem

# ---------- Free UART / SPI pins ----------
echo "== Boot config (UART/SPI off)"
if BOOTFS=$(find_bootfs); then
    mount -o remount,rw "$BOOTFS" 2>/dev/null || true
    cp "$HERE/usercfg.txt" "$BOOTFS/usercfg.txt"
    if ! grep -q '^include usercfg.txt' "$BOOTFS/config.txt"; then
        echo 'include usercfg.txt' >> "$BOOTFS/config.txt"
    fi
    # Strip any serial console from the kernel command line
    if [ -f "$BOOTFS/cmdline.txt" ]; then
        sed -i -E 's/ ?console=(serial0|ttyS0|ttyAMA0)(,[0-9]+)?//g' "$BOOTFS/cmdline.txt"
    fi
    sync
else
    echo "WARNING: FAT boot partition not found -- check UART/SPI manually"
fi
# No login getty on the UART
sed -i -E 's/^(ttyS0|ttyAMA0|serial0)(::)/#\1\2/' /etc/inittab

# ---------- WiFi client config ----------
echo "== WiFi client config"
mkdir -p /etc/wpa_supplicant
if [ ! -f /etc/wpa_supplicant/wpa_supplicant.conf ]; then
    for src in "$INSTALL_DIR/wpa_supplicant.conf" "${BOOTFS:-/nonexistent}/wpa_supplicant.conf"; do
        if [ -f "$src" ]; then
            tr -d '\r' < "$src" > /etc/wpa_supplicant/wpa_supplicant.conf
            chmod 600 /etc/wpa_supplicant/wpa_supplicant.conf
            echo "Copied $src"
            break
        fi
    done
fi
[ -f /etc/wpa_supplicant/wpa_supplicant.conf ] || \
    echo "WARNING: no /etc/wpa_supplicant/wpa_supplicant.conf -- client mode will fail"

# ---------- AP + captive portal config ----------
echo "== AP config"
mkdir -p "$CONF_DIR"
cat > "$CONF_DIR/hostapd.conf" <<EOF
interface=wlan0
driver=nl80211
ssid=SwitchTester
country_code=NZ
hw_mode=g
channel=6
auth_algs=1
wmm_enabled=1
EOF

cat > "$CONF_DIR/dnsmasq.conf" <<EOF
# Only serve the AP interface
interface=wlan0
bind-interfaces
except-interface=lo

# Resolve ALL domains to the Pi (captive portal)
address=/#/10.42.0.1
no-resolv
no-hosts

# DHCP for AP clients
dhcp-range=10.42.0.10,10.42.0.250,255.255.255.0,12h
dhcp-option=option:router,10.42.0.1
dhcp-option=option:dns-server,10.42.0.1
dhcp-leasefile=/run/switchtester/dnsmasq.leases
EOF

# ---------- Services ----------
echo "== Services"
mkdir -p /usr/local/sbin /etc/init.d
install -m 0755 "$HERE/switchtester-mode" /usr/local/sbin/switchtester-mode
install -m 0755 "$HERE/switchtester-netmode.initd" /etc/init.d/switchtester-netmode
sed -e "s|@INSTALL_DIR@|$INSTALL_DIR|g" -e "s|@SERVICE_USER@|$SERVICE_USER|g" \
    "$HERE/switchtester-web.initd" > /etc/init.d/switchtester-web
chmod 0755 /etc/init.d/switchtester-web

# switchtester-netmode owns wlan0 from now on: stop other managers touching it
for svc in wpa_supplicant hostapd dnsmasq; do
    for lvl in boot default; do
        rc-update del "$svc" "$lvl" 2>/dev/null || true
    done
done
if [ -f /etc/network/interfaces ]; then
    sed -i -E 's/^(auto|allow-hotplug) wlan0$/# \1 wlan0  # managed by switchtester-netmode/' /etc/network/interfaces
fi

rc-update add switchtester-netmode default
rc-update add switchtester-web default

echo
echo "Done. Reboot to apply UART/SPI changes and the network mode:"
echo "  doas reboot"
echo
echo "Client mode (default): http://<pi-ip>:5000"
echo "AP mode: create 'switchtester-ap' on the FAT boot partition (or run"
echo "  doas switchtester-mode ap), then join WiFi 'SwitchTester'."
