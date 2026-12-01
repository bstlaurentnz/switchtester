#!/bin/sh
# Remove the switchtester services from an Alpine install.
# Leaves wlan0 in client mode and restores the stock wpa_supplicant service.
#   doas sh deploy/alpine/teardown.sh

set -u

if [ "$(id -u)" -ne 0 ]; then
    echo "Run as root: doas sh $0" >&2
    exit 1
fi

rc-service switchtester-web stop 2>/dev/null || true
rc-update del switchtester-web default 2>/dev/null || true

# Switch to client first so SSH survives, then hand wlan0 back
/usr/local/sbin/switchtester-mode client 2>/dev/null || true
/usr/local/sbin/switchtester-mode down 2>/dev/null || true
rc-update del switchtester-netmode default 2>/dev/null || true

rm -f /etc/init.d/switchtester-web /etc/init.d/switchtester-netmode
rm -f /usr/local/sbin/switchtester-mode
rm -rf /etc/switchtester /run/switchtester

if [ -f /etc/network/interfaces ]; then
    sed -i -E 's/^# (auto|allow-hotplug) wlan0  # managed by switchtester-netmode$/\1 wlan0/' /etc/network/interfaces
fi
rc-update add wpa_supplicant boot 2>/dev/null || true
rc-service wpa_supplicant start 2>/dev/null || true
rc-service networking restart 2>/dev/null || true

echo "Removed. usercfg.txt (UART/SPI off) and GPIO group rules were left in place."
