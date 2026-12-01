# Raspberry Pi 5 / Raspberry Pi OS

**This is the development platform.** For using the tester on a machine, the recommended
platform is the [Pi Zero 2 W with Alpine Linux](../alpine/README.md).

Install procedure for running the switch tester on a Raspberry Pi 5 with Raspberry Pi OS
(Debian 13 "trixie" based, 64-bit). The Pi 5 has Ethernet, so the setup is simpler
than the Zero 2 W:

- **Ethernet (`eth0`)** connects to your home network for SSH and internet.
- **WiFi (`wlan0`)** is the SwitchTester access point and captive portal.


## 1. Write the image

In Raspberry Pi Imager, choose **Raspberry Pi 5** and then **Raspberry Pi OS Lite (64-bit)**.
The desktop image also works, but the tester does not need a desktop.
In Imager's OS customisation:

- Hostname: `switchtester`
- Username and password of your choice
- Services: enable SSH, and add your public key (see `authorized_keys.example` for how to find it)
- WiFi: leave it blank. `wlan0` becomes the access point.
- Locale: `Pacific/Auckland`, keyboard `us`

Boot the Pi with an Ethernet cable to your router.


## 2. SSH in and install prerequisites

Find the Pi's IP in your router's DHCP list, or try `switchtester.local`.

```sh
ssh <user>@switchtester.local
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git python3-lgpio
curl -LsSf https://astral.sh/uv/install.sh | sh
exec $SHELL -l          # pick up ~/.local/bin on PATH
```

`python3-lgpio` is the GPIO library the Pi 5 needs. RPi.GPIO does not support the Pi 5's
RP1 GPIO chip. `tester.py` detects the Pi 5 and uses lgpio on `gpiochip4`.


## 3. Clone and run setup

```sh
mkdir -p ~/projects && cd ~/projects
git clone https://github.com/bstlaurentnz/switchtester.git
cd switchtester
```

**Check the router address first.** `deploy/setup.sh` pins DNS on `eth0` to `192.168.1.1`.
If your router uses a different address, edit the two `192.168.1.1` lines in the script
before you run it.

```sh
bash deploy/setup.sh
```

`setup.sh` does the following:

- Installs `dnsmasq`, `iptables-persistent` and `python3-lgpio`, if they are missing.
- Creates `.venv` with system site packages, so the venv can import the apt `lgpio`
  module, then runs `uv sync`.
- Creates the **SwitchTester** WiFi access point on `wlan0`: open network, `10.42.0.1/24`.
- Sets up `dnsmasq` to answer every DNS query on `wlan0` with `10.42.0.1` (captive portal).
- Adds iptables rules that redirect ports 80 and 443 on `wlan0` to Flask on port 5000, and saves them.
- Installs and starts the `switchtester-web` systemd service.

**Existing installs:** if `.venv` was created by a plain `uv sync`, it cannot import lgpio,
and `setup.sh` prints a warning. To fix it, run `rm -rf .venv` and then run `setup.sh` again.


## 4. Check it

```sh
.venv/bin/switch-tester games/mata_hari.json     # header shows "GPIO: lgpio (gpiochip4)"
systemctl status switchtester-web
nmcli con show --active                          # SwitchTester on wlan0
```

On a phone, join the **SwitchTester** WiFi and open any URL. The web UI should appear,
or browse to `http://10.42.0.1`.

Quick hardware check: on the board picker, choose your breakout board, then a game, then
**Snapshot**. Short header pin 8 to pin 22: col 0 / row 0 should close.
Pins 2 and 4 next to pin 8 are 5 V, so keep the jumper off them.


## Updating

```sh
cd ~/projects/switchtester && git pull
sudo systemctl restart switchtester-web
```


## Removing the access point

```sh
bash deploy/teardown.sh
```

This stops the AP, removes the dnsmasq captive-portal config and the iptables rules.
The `switchtester-web` service is left installed.
