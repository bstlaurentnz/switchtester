# Alpine Linux on Raspberry Pi Zero 2 W

**This is the recommended platform for using the switch tester on a machine.** For a
development setup, see [Pi 5 / Raspberry Pi OS](../pi5/README.md).

Install procedure for running the switch tester on a Pi Zero 2 W with Alpine Linux
(armv7, 32-bit) in **sys mode** (classic ext4 root). Diskless mode is tracked in
[issue #2](https://github.com/bstlaurentnz/switchtester/issues/2).

The Zero 2 W has 2.4 GHz WiFi but no Ethernet. Windows can only read and write the
SD card's FAT boot partition. WSL2 `wsl --mount` does not support SD card readers
([MS docs](https://learn.microsoft.com/en-us/windows/wsl/wsl2-mount-disk)). Everything
below is done either on that FAT partition or over SSH.


## Network modes

`switchtester-netmode` (OpenRC) owns `wlan0` and picks one mode at boot:

| Flag file on FAT partition | Mode | Reach the Pi at |
|----------------------------|------|-----------------|
| absent | WiFi client on your network (development) | `ssh switchtester@<dhcp-ip>`, `http://<dhcp-ip>:5000` |
| `switchtester-ap` present | SwitchTester AP and captive portal | join SSID `SwitchTester`, any URL; `ssh switchtester@10.42.0.1` |

The flag file is an empty file named `switchtester-ap` in the root of the FAT drive.
To switch modes, add or delete it from Windows and reboot, or switch on the Pi without
pulling the card:

```sh
doas switchtester-mode ap       # create flag, switch now (drops your client SSH session)
doas switchtester-mode client   # remove flag, switch now
switchtester-mode status
```


## Install

### 1. Write the image

Download the Alpine **armv7 Raspberry Pi** image (`alpine-rpi-<ver>-armv7.img.gz`). 32-bit is
preferred on the 512 MB Zero 2 W because it uses less memory than aarch64. aarch64 also works,
but the kernel and packages must match. Get it from https://alpinelinux.org/downloads/. In Raspberry Pi Imager, pick
"Use custom" and write it. Skip Imager's OS customisation, because it does not apply to Alpine.

The card now has a single FAT partition, and the rest is unallocated. That space becomes the ext4 root in step 4.

### 2. Headless first boot files

Alpine has no SSH or WiFi by default. The third-party
[alpine-linux-headless-bootstrap](https://github.com/macmpi/alpine-linux-headless-bootstrap)
overlay brings both up on first boot. Copy these files to the **root of the FAT drive**:

- `headless.apkovl.tar.gz` (repo root, gitignored)
- `wpa_supplicant.conf`: copy `wpa_supplicant.conf.example` from the repo root, fill in
  your SSID and password, and save it with **LF** line endings. The real file is gitignored.

- `authorized_keys` (optional, recommended): copy `authorized_keys.example` from the
  repo root, replace the placeholder with your SSH public key, and save with **LF** line
  endings. The real file is gitignored. Without it, see the overlay's README for the default login.

### 3. Boot and SSH in

Insert the card and power up. Find the Pi's IP in your router's DHCP leases and
`ssh root@<ip>`. The username must be `root`, because the bootstrap overlay only
allows root login. If your key is refused, make sure the FAT partition has the LF
version of `authorized_keys`, then reboot: the overlay only reads the file at boot.
This session is still diskless (running from RAM).

Run the standard setup. Choose `wlan0` and your network, and enable `openssh`.
At the disk prompts, answer as follows:

| Prompt | Answer |
|--------|--------|
| `No disks available. Try boot media /media/mmcblk0p1?` | `n` (`y` unmounts the kernel modules, so you would have to reboot) |
| `Which disk(s) would you like to use?` | `none` (`mmcblk0` + `sys` would erase the card you booted from) |
| `Enter where to store configs` | `none` |
| `Enter apk cache directory` | `none` |

```sh
setup-alpine
apk add wpa_supplicant linux-firmware-brcm e2fsprogs cfdisk
# Image has no on-card package cache; drop the local repo line to silence warnings
sed -i '\|/media/mmcblk0p1/apks|d' /etc/apk/repositories
```

`wpa_supplicant` and `linux-firmware-brcm` must be installed **before** step 4.
`setup-disk` copies the installed package list into the new system, so without them the
sys install boots with no WiFi and you are locked out.

### 4. Sys-mode install to the same card

Background: https://wiki.alpinelinux.org/wiki/Classic_install_or_sys_mode_on_Raspberry_Pi.
`setup-disk` on the Pi needs the FAT partition mounted at `/mnt/boot`. Otherwise it fails with
`ext4 is not supported. Only supported are: vfat`.

```sh
cfdisk /dev/mmcblk0            # new primary partition in free space, type 83 Linux, Write
mkfs.ext4 /dev/mmcblk0p2

# cfdisk can make the kernel re-read the table and drop the /dev node for p1.
# Recreate it if missing (179,1 from /proc/partitions).
mdev -s
[ -e /dev/mmcblk0p1 ] || mknod /dev/mmcblk0p1 b 179 1

mount /dev/mmcblk0p2 /mnt
mkdir -p /mnt/boot
mount -t vfat /dev/mmcblk0p1 /mnt/boot
setup-disk -m sys /mnt
```

`setup-disk` writes the kernel to FAT, sets `root=UUID=...` in `cmdline.txt`, and creates
`/mnt/etc/fstab`, which mounts FAT at `/boot`. It does **not** carry over the WiFi
credentials, the `wlan0` DHCP config, or the SSH key from the bootstrap session. Copy them in
before rebooting:

```sh
cp /mnt/boot/wpa_supplicant.conf /mnt/etc/wpa_supplicant/wpa_supplicant.conf
chmod 600 /mnt/etc/wpa_supplicant/wpa_supplicant.conf

grep -q wlan0 /mnt/etc/network/interfaces || cat >> /mnt/etc/network/interfaces <<'EOF'

auto wlan0
iface wlan0 inet dhcp
EOF

mkdir -p /mnt/root/.ssh
cp /mnt/boot/authorized_keys /mnt/root/.ssh/authorized_keys
chmod 700 /mnt/root/.ssh; chmod 600 /mnt/root/.ssh/authorized_keys
```

Check before rebooting:

```sh
cat /mnt/boot/cmdline.txt                                      # root=UUID=...
cat /mnt/etc/fstab                                             # / ext4, /boot vfat
grep -E 'wpa_supplicant|linux-firmware-brcm|openssh' /mnt/etc/apk/world
ls /mnt/etc/runlevels/*/ | grep -E 'wpa|sshd|networking'      # all three
grep -c 'ssid=' /mnt/etc/wpa_supplicant/wpa_supplicant.conf    # 1 or more
```

Remove the overlay and reboot:

```sh
rm /mnt/boot/headless.apkovl.tar.gz
sync; umount /mnt/boot /mnt; reboot
```

SSH back in as root. The host key changes because the bootstrap used temporary keys,
so clear the old entry with `ssh-keygen -R <ip>` on Windows if SSH complains. Once WiFi
has survived the reboot, delete `wpa_supplicant.conf` from the FAT partition: it holds your
WiFi password in plain text on a partition any computer can read.

### 5. Create the service user

The web service runs as the user `switchtester`:

```sh
adduser switchtester
apk add doas git
echo 'permit persist :wheel' > /etc/doas.d/doas.conf
addgroup switchtester wheel
mkdir -p /home/switchtester/.ssh
cp /root/.ssh/authorized_keys /home/switchtester/.ssh/
chown -R switchtester:switchtester /home/switchtester/.ssh
chmod 700 /home/switchtester/.ssh
```

### 6. Install the switch tester

```sh
ssh switchtester@<ip>
git clone https://github.com/bstlaurentnz/switchtester.git
cd switchtester
git switch rpi-zero2w            # until merged
doas sh deploy/alpine/setup.sh   # user defaults to switchtester
doas reboot
```

`setup.sh` does the following:

- Installs the packages: python3, build tools for RPi.GPIO, wpa_supplicant, hostapd, dnsmasq, iptables, and uv.
- Installs `uv` to `/usr/local/bin` (on the default PATH for every user), then runs `uv sync` as `switchtester`.
  Older installs put `uv` in `~switchtester/.local/bin`; re-running `setup.sh` adds the system-wide copy.
- Adds `switchtester` to group `gpio` and sets `/dev/gpiomem` to `root:gpio 0660`.
- Installs `usercfg.txt` on the FAT partition (`enable_uart=0`, `dtparam=spi=off`) and
  removes any serial console from `cmdline.txt` and `/etc/inittab`.
- Writes `/etc/switchtester/hostapd.conf` and `dnsmasq.conf`.
- Installs `switchtester-netmode` and `switchtester-web` into the default runlevel, and
  stops the stock `wpa_supplicant` service from managing `wlan0`.


## Why UART and SPI must be off

No BCM remap is needed: the Zero 2 W header matches the Pi 5. Several matrix pins share
hardware with peripherals, though:

| BCM | Peripheral | Used as |
|-----|------------|---------|
| 14, 15 | UART TX/RX | AS-2518-17 strobe 0/1; 6803 strobe 5 / return I7 |
| 7, 8 | SPI0 CE1/CE0 | returns (all platforms) |
| 10 | SPI0 MOSI | 6803 return I3 |

A serial console on 14/15 would drive login prompts into the matrix.


## Checks after reboot

```sh
cat /proc/cmdline                # no console=serial0 / ttyS0
ls /dev/spidev*                  # no such file
ls -l /dev/gpiomem               # crw-rw---- root gpio
switchtester-mode status
rc-service switchtester-web status
.venv/bin/switch-tester games/mata_hari.json   # prints "GPIO: RPi.GPIO"
```

Web UI log: `/var/log/switchtester-web.log`.


## Recovery

If the Pi does not come back on your WiFi, you have two options:

- Create `switchtester-ap` on the FAT drive and boot. Join `SwitchTester`, then `ssh switchtester@10.42.0.1`.
- Use a mini-HDMI monitor and a USB keyboard on the OTG port for a local console.


## Unverified on hardware

The following have not been tested on a real Zero 2 W yet:

- Alpine's default `config.txt` including `usercfg.txt`. `setup.sh` appends the include if it is missing.
- `uv` being in the Alpine repos. On armv7 it is not, so `setup.sh` falls back to the astral.sh
  installer and puts `uv` in `/usr/local/bin`, so it works for both root and `switchtester`.
- RPi.GPIO 0.7.1 building and detecting the board under musl. The fallback is
  `apk add py3-rpigpio` with a venv created by `uv venv --system-site-packages`.
- The FAT mount point. The scripts check `/media/mmcblk0p1`, `/boot` and `/boot/firmware`.
