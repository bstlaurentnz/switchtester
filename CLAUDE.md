# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A Raspberry Pi tool that connects directly to the playfield switch harness of Bally and Stern
solid-state pinball machines (bypassing the MPU) to test switches, diodes, and wiring.
Game-specific switch definitions are loaded from JSON files.

Supported platforms:
- **Bally AS-2518-17** -- 5x8 matrix, J2 (15-pin) + J3 (16-pin) Molex KK connectors
- **Bally AS-2518-35** -- assumed superset of the -17 (untested on hardware): same 5x8 on J2/J3,
  plus Strobe 5 on MPU connector J4-8 used by some games (Medusa: switches 41-48).
- **Stern M100 / M200** -- functionally identical to AS-2518-17; uses the same breakout board

Breakout boards (platform files):
- **AS-2518-35 breakout** (`as-2518-35`, current) -- J2/J3 plus Strobe 5 on BCM 24 -> J4-8. Serves
  -17, -35 and Stern M100/M200 games; 5x8 games simply leave Strobe 5 unused.
  `stern-m200.json` has the same pins for Strobes 0-4 and the returns.
- **AS-2518-17 breakout v1** (`as-2518-17`, original) -- even header row only, no Strobe 5.
- **Bally 6803** -- 6x8 matrix, CJ3 (15-pin) + CJ4 (15-pin) Molex KK connectors

Supported games: Mata Hari (1978), Medusa (1981, AS-2518-35), Atlantis (1989). Adding a game requires only a JSON file.

Supported hosts (recommend the Zero 2 W first in all user-facing docs; the Pi 5 is the development platform):
- **Raspberry Pi Zero 2 W / Alpine Linux armv7 (sys mode)** -- RECOMMENDED for field use. RPi.GPIO via
  /dev/gpiomem; deployed with `deploy/alpine/setup.sh` (OpenRC, wpa_supplicant/hostapd/dnsmasq).
  See [deploy/alpine/README.md](deploy/alpine/README.md).
- **Raspberry Pi 5 / Raspberry Pi OS** -- DEVELOPMENT platform. lgpio on gpiochip4; deployed with
  `deploy/setup.sh` (systemd, NetworkManager). See [deploy/pi5/README.md](deploy/pi5/README.md).

Same 40-pin header and BCM numbering on both hosts, so platform JSONs need no remap. On the Zero 2 W the
UART (BCM 14/15) and SPI0 (BCM 7/8/10) must be disabled because they overlap matrix pins
(`deploy/alpine/usercfg.txt`).


## Development Commands

Uses `uv` for package management. `RPi.GPIO` is Linux/ARM-only and will not install on Windows.

```bash
# On the Pi -- CLI mode
uv sync
switch-tester games/mata_hari.json

# Or without the installed entry point
uv run -m switchtester.cli games/mata_hari.json

# Web UI (runs on port 5000)
switch-tester-web
uv run -m switchtester.web
```

No test suite exists. Manual testing requires a Raspberry Pi connected to a switch harness.


## Architecture

```
switchtester/tester.py  -- hardware logic (GPIO, scanning, diode test)
switchtester/cli.py     -- interactive commands and main() entry point
switchtester/web.py     -- Flask web UI
games/*.json            -- per-game switch definitions
platforms/*.json        -- per-platform GPIO pin assignments
deploy/alpine/          -- Zero 2 W / Alpine deployment (recommended host)
deploy/setup.sh         -- Pi 5 / Raspberry Pi OS deployment (development host)
```

**Key split:** `tester.py` contains no `print` or `input` -- it is pure hardware logic,
importable by both `cli.py` and `web.py` without pulling in either frontend.

### The `game` dict

`load_game(path)` in `tester.py` returns a dict that flows through nearly every function:

```python
{
    "game_name": str,
    "platform": str,
    "num_cols": int,               # derived from JSON max col + 1
    "num_rows": int,               # derived from JSON max row + 1
    "strobe_wires": {int: str},    # col index -> wire colour string
    "return_wires": {int: str},    # row index -> wire colour string
    "switch_map": {(col, row): (sw_num, name)},
    "strobe_labels": [str],        # connector position per strobe, e.g. "J2-1/J3-2"
    "return_labels": [str],        # connector position per return, e.g. "J2-8/J3-9"
}
```

### Scanning

`scan_matrix()` drives each row (return) low in turn and reads all cols (strobes). With the
diode cathode toward the row, this forward-biases the diode path and pulls the col input low
for any closed switch. Returns a `set` of `(col, row)` tuples; the monitor loop uses set
subtraction (`current - prev`, `prev - current`) to detect open/close events.

`diode_scan()` reverses GPIO direction (cols -> outputs, rows -> inputs), drives each col low,
and returns a list of `(col, row)` tuples where reverse current flowed (shorted diode). Always
restores normal config before returning.

### Web UI

Flask app in `web.py`, served on port 5000. Routes:

| Route | Description |
|-------|-------------|
| `/` | Board selection -- lists platforms/*.json by `name`, with game counts |
| `/board/<platform>` | Game selection -- games whose `platform` matches |
| `/game/<slug>` | Dashboard for a game (links to all test modes) |
| `/game/<slug>/list` | All switches with switch number, name, and wire colours |
| `/game/<slug>/snapshot` | Matrix read shown as a grid, with strobe (ST) / return (I) numbers and connector positions as headers. Tap a switch to mark it tested; marks live in browser localStorage (key `switchtester:tested:<slug>`), per device |
| `/game/<slug>/diode` | Diode test -- lists switches with shorted diodes |
| `/game/<slug>/monitor` | Live monitor via server-sent events (SSE), 50 ms poll |

GPIO is shared between routes via a threading lock. Switching games re-runs `setup_gpio()`.
Walk test, pin continuity, and remap are CLI-only (they require interactive back-and-forth).

### Adding a new game

Set `"platform"` to the filename (without `.json`) of a file in `platforms/`; the
platform's `"platform"` field must match its filename. Give the platform a `"name"` -- it is
the label shown in the web UI's board picker.

Create a JSON file in `games/` following the schema in `games/mata_hari.json`. `num_cols`
and `num_rows` are inferred from the max col/row values in the switches list, so a 6x8
matrix (Bally 6803) works without any code changes.


## Deployment -- Pi Zero 2 W / Alpine (recommended)

`deploy/alpine/setup.sh` (POSIX sh, run as root). `switchtester-netmode` (OpenRC) owns wlan0:
an empty `switchtester-ap` file on the FAT boot partition selects AP + captive portal, otherwise
the Pi joins home WiFi as a client for development over SSH. `switchtester-mode ap|client|status`
switches without pulling the card. Full procedure in [deploy/alpine/README.md](deploy/alpine/README.md).


## Deployment (Captive Portal) -- Pi 5 / Raspberry Pi OS (development)

`deploy/setup.sh` configures the Pi as a self-contained WiFi access point so a phone or
tablet can use the web UI without a router. Run it once on the Pi:

```bash
bash deploy/setup.sh
```

What it does:

1. Installs `dnsmasq` and `iptables-persistent` if missing
2. Creates a WiFi AP on `wlan0` -- SSID **SwitchTester**, IP `10.42.0.1/24`
3. Configures `dnsmasq` to answer all DNS queries on `wlan0` with `10.42.0.1`
   (captive-portal redirect -- any URL opens the web UI)
4. Adds iptables rules to redirect port 80 and 443 on `wlan0` to Flask on port 5000
5. Installs and enables a systemd service (`switchtester-web`) that runs `switch-tester-web`
   automatically on boot
6. Leaves `eth0` working normally for SSH and internet access from the Pi itself

After setup: connect a phone to **SwitchTester** WiFi, open any URL, and the web UI appears.
The Pi can still be accessed via SSH over Ethernet.


## Hardware Reference

### Bally AS-2518-17 / Stern M100 / Stern M200

Switch matrix: 5 columns x 8 rows (40 switches). Active-low strobes and returns.
1N4148 diode per switch (cathode toward row / anode toward col strobe).
0.047 uF ceramic disc cap across certain contacts.

J2 is a 15-pin 0.100" Molex KK (playfield switches). Pin 6 is KEY.
J3 is a 16-pin 0.100" Molex KK (cabinet switches). Pin 4 is KEY.
No ground connection to the game is needed.

Strobes 0-1 reach both J2 and J3. Strobes 2-4 are J2 only. Strobe 5 (AS-2518-35 only) is on J4-8.

Two breakout boards exist. The table below is the **AS-2518-35 breakout** (current). **v1** uses only
the even header row (Strobe 3 = BCM 24, Returns I3/I4/I6 = BCM 1/20/21, no Strobe 5) -- see
[wiring-as-2518-17-v1.md](wiring-as-2518-17-v1.md).

| Function  | BCM | Phys | J2    | J3    |
|-----------|-----|------|-------|-------|
| Strobe 0  | 14  | 8    | J2-1  | J3-2  |
| Strobe 1  | 15  | 10   | J2-2  | J3-3  |
| Strobe 2  | 18  | 12   | J2-3  | --    |
| Strobe 3  | 27  | 13*  | J2-4  | --    |
| Strobe 4  | 23  | 16   | J2-5  | --    |
| Strobe 5  | 24  | 18   | --    | J4-8 (-35 only) |
| Return I0 | 25  | 22   | J2-8  | J3-9  |
| Return I1 | 8   | 24   | J2-9  | J3-10 |
| Return I2 | 7   | 26   | J2-10 | J3-11 |
| Return I3 | 5   | 29*  | J2-11 | J3-12 |
| Return I4 | 6   | 31*  | J2-12 | J3-13 |
| Return I5 | 12  | 32   | J2-13 | J3-14 |
| Return I6 | 19  | 35*  | J2-14 | J3-15 |
| Return I7 | 16  | 36   | J2-15 | J3-16 |

\* Odd-side physical header pins (BCM 27, 5, 6, 19).

AS-2518-35 breakout: [wiring-as-2518-35.md](wiring-as-2518-35.md) and
[switchtester-wiring-35.svg](switchtester-wiring-35.svg).
v1: [wiring-as-2518-17-v1.md](wiring-as-2518-17-v1.md) and
[switchtester-wiring-17-v1.svg](switchtester-wiring-17-v1.svg).


### Bally AS-2518-35

Assumed superset of the AS-2518-17 (not yet verified on a machine). J2/J3 carry strobes 0-4
and returns I0-I7 on the same pins as the -17. Some games add **Strobe 5 on J4-8**: the
Medusa tech chart lists it as A4J4-8, wire Orn-Blu (72), and uses it for switches 41-48.

The AS-2518-35 breakout (`platforms/as-2518-35.json`, table above) carries Strobe 5 on BCM 24
(header pin 18) to J4-8. Games that do not use Strobe 5 just leave it unused.


### Bally 6803

Switch matrix: 6 columns x 8 rows (48 switches). Active-low strobes and returns.
1N4148 diode per switch (cathode toward row / anode toward col strobe).

CJ4 is a 15-pin 0.100" Molex KK. Pin 6 is KEY -- Return I4 is inaccessible via CJ4
and must be wired via CJ3-6 instead.
CJ3 is a 15-pin 0.100" Molex KK. Pin 3 is KEY.
No ground connection to the game is needed.

| Function  | BCM | Phys | CJ4    | CJ3    |
|-----------|-----|------|--------|--------|
| Strobe 0  | 16  | 36   | CJ4-15 | CJ3-15 |
| Strobe 1  | 13  | 33*  | CJ4-14 | CJ3-14 |
| Strobe 2  | 12  | 32   | CJ4-13 | CJ3-13 |
| Strobe 3  | 6   | 31*  | CJ4-12 | CJ3-12 |
| Strobe 4  | 5   | 29*  | CJ4-11 | CJ3-11 |
| Strobe 5  | 14  | 8    | CJ4-1  | --     |
| Return I0 | 7   | 26   | CJ4-10 | CJ3-10 |
| Return I1 | 8   | 24   | CJ4-9  | CJ3-9  |
| Return I2 | 25  | 22   | CJ4-8  | CJ3-8  |
| Return I3 | 10  | 19*  | CJ4-7  | CJ3-7  |
| Return I4 | 24  | 18   | KEY    | CJ3-6  |
| Return I5 | 23  | 16   | CJ4-4  | CJ3-5  |
| Return I6 | 18  | 12   | CJ4-3  | CJ3-4  |
| Return I7 | 15  | 10   | CJ4-2  | CJ3-2  |

\* Odd-side physical header pins (BCM 13, 6, 5, 10).
CJ4-5 is unused by the game's switch matrix.

See [wiring-bally-6803.md](wiring-bally-6803.md) for full board layout and
[switchtester-wiring-6803.svg](switchtester-wiring-6803.svg) for the diagram.


## Planned Features (not yet implemented)

- Cap testing via GPIO edge timing (detect missing/dead 0.047 uF caps)
- Physical button on Pi to cycle test modes
- Status LED
- JSON definitions for additional games
- Alpine diskless mode on the Zero 2 W (power-cut resilience) --
  [issue #2](https://github.com/bstlaurentnz/switchtester/issues/2)


## Coding Preferences

- Python 3 only (not MicroPython, not Arduino C)
- UTF-8 basic ASCII only -- no smart quotes, em-dashes, or curly quotes
- No emojis
- Metric units, Celsius, prices in NZD
- Admit uncertainty directly rather than speculating
