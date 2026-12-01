# Switch Tester

Raspberry Pi tool for testing the switch matrix on Bally and Stern solid-state pinball
machines. Connects directly to the playfield switch harness, bypassing the MPU, to test
switches, diodes, and wiring continuity. The machine does not need to be powered on.

Supported platforms:

| Platform | Matrix | Games |
|----------|--------|-------|
| Bally AS-2518-17 | 5x8 | Mata Hari (1978) |
| Bally AS-2518-35 | 5x8 on J2/J3, plus Strobe 5 on J4-8 (6x8) | Medusa (1981) |
| Stern M100 / M200 | 5x8 | Meteor (same board as AS-2518-17) |
| Bally 6803 | 6x8 | Atlantis (1989) |

**AS-2518-35 compatibility (assumed):** the -35 is treated as a superset of the -17. Strobes
0-4 and returns I0-I7 are on the same J2/J3 pins. This is based on the -35 running -17 games
([Action Pinball](https://actionpinball.com/tech/ballyrom.php)). Some -35 games also use a
6th strobe on MPU connector **J4-8**. The Medusa tech chart puts switches 41-48 there: the
movable flipper end-of-stroke switch and the 7-bank drop targets. The **AS-2518-35 breakout**
handles all of these: J2/J3 for every -17, -35 and Stern M100/M200 game, plus a lead from Pi
header pin 18 (BCM 24) to J4-8 for Strobe 5. This has not yet been tested on a -35 machine.


## Hardware

A breakout board bridges the Raspberry Pi GPIO header to the game's switch connectors
(Molex KK 0.100"). No ground connection to the game is needed. The machine can remain
completely powered off.

GPIO pin assignments and connector positions for each platform are defined in
`platforms/*.json`. See the wiring documents for board layout:

- **AS-2518-35 breakout** (current; also AS-2518-17 and Stern M100 / M200): [wiring-as-2518-35.md](wiring-as-2518-35.md)
- AS-2518-17 breakout **v1** (original, even header row only, no Strobe 5): [wiring-as-2518-17-v1.md](wiring-as-2518-17-v1.md)
- Bally 6803 breakout: [wiring-bally-6803.md](wiring-bally-6803.md)


## Setup

Step-by-step install guides, by Pi:

| Pi | OS | Network | Guide |
|----|----|---------|-------|
| Raspberry Pi 5 | Raspberry Pi OS (64-bit) | Ethernet for SSH, WiFi as the SwitchTester AP | [deploy/pi5/README.md](deploy/pi5/README.md) |

For development on any Linux Pi, install [uv](https://docs.astral.sh/uv/) and run `uv sync`.
`RPi.GPIO` is Linux/ARM only and will not install on other platforms.


## Web UI (recommended)

The web interface runs on the Pi and lets you use a phone or tablet to view the switch
matrix while you are physically under the playfield -- no laptop needed.

### Captive portal deployment (Pi 5 / Raspberry Pi OS)

Full procedure in [deploy/pi5/README.md](deploy/pi5/README.md). In short, run the setup script once:

```bash
bash deploy/setup.sh
```

What it sets up:

- WiFi access point on `wlan0` -- SSID **SwitchTester**, no password
- Captive portal: any URL typed in a browser on that network opens the web UI
- HTTP/HTTPS traffic redirected to Flask on port 5000 via iptables
- `switchtester-web` systemd service starts automatically on boot
- Ethernet (`eth0`) is left unchanged -- SSH access over the network still works

After setup: connect your phone to **SwitchTester**, open any URL, and the web UI appears.
The Pi can still be reached via SSH over Ethernet.

### Web UI pages

| Page | What it shows | Screenshot |
|------|---------------|------------|
| Board picker | Pick the breakout board first | [board-picker.png](docs/screenshots/board-picker.png) |
| Board games | Games configured for that board | [board-games.png](docs/screenshots/board-games.png) |
| Game dashboard | Links to each test mode | [game-dashboard.png](docs/screenshots/game-dashboard.png) |
| Snapshot | One-shot read of the full matrix as a grid, which refreshes every second | [snapshot.png](docs/screenshots/snapshot.png) |
| Monitor | Live view -- updates in real time as switches open and close | [monitor.png](docs/screenshots/monitor.png) |
| Diode test | Lists any switches with shorted diodes | [diode-test.png](docs/screenshots/diode-test.png) |
| List | All switches with number, name, and wire colours | [switch-list.png](docs/screenshots/switch-list.png) |

The screenshots show Medusa on the AS-2518-35 breakout. They were taken on a development
machine with simulated GPIO: switches 6, 19, 33 and 44 are held closed, and switch 44 has a
shorted diode. They are not readings from a real machine.


## Connecting to the pinball machine

Unplug the switch harness connectors (J2/J3 for AS-2518-17, CJ3/CJ4 for 6803) and
plug them into the breakout board. Power the Pi from USB.

**The pinball machine does not need to be on. Connecting while it is on is not recommended.**

For AS-2518-17 and Stern: J2 is 15 pins (playfield), J3 is 16 pins (cabinet).
For Bally 6803: CJ4 is 15 pins (main), CJ3 is 15 pins (cabinet). Both are required
because CJ4 pin 6 is the KEY position -- Return I4 is only accessible via CJ3.


## CLI usage (alternative)

The command-line interface is useful for advanced operations like pin remapping.
It requires an SSH session on the Pi.

```bash
switch-tester games/mata_hari.json

# Or without the installed entry point
uv run -m switchtester.cli games/mata_hari.json
```

### Commands

| Key | Command |
|-----|---------|
| `m` | Monitor mode -- continuous scan, reports switch open/close events |
| `d` | Diode reverse bias test -- detects shorted diodes |
| `w` | Walk test -- guided switch-by-switch verification |
| `s` | Snapshot -- current matrix state as a table |
| `l` | List all switches with wire colours |
| `p` | Pin continuity -- connect a jumper to identify which two pins are shorted |
| `r` | Remap pins -- guided verification and correction of GPIO-to-connector wiring |
| `q` | Quit |

### Pin remapper

Run `r` at least once on a new board to confirm all pins are wired correctly.

The remapper walks through each strobe and return pin. Connect a jumper wire between
the pin under test and any other GPIO pin, then press Enter. The Pi detects which BCM
pair is shorted and confirms it matches the expected connector position. On a mismatch
it offers to swap the assignments and saves corrections back to the platform JSON.

This is super useful if you've realised you've miswired the breakout board and don't want to redo the whole thing.

### Pin continuity

Another useful way to test the breakoutboard once built before you plug into the pinball machine, this one tells you which two pins are connected, using the connector's names for them (e.g. J3-1). 

## Adding a game

Create a JSON file in `games/` following the structure of `games/mata_hari.json`. Set
`"platform"` to the name of a file in `platforms/`. `num_cols` and `num_rows` are
inferred automatically from the switch list.

## Adding a platform

Create a JSON file in `platforms/`:

```json
{
    "platform": "my-platform",
    "description": "...",
    "col_pins": [...],
    "row_pins": [...],
    "strobe_labels": [...],
    "return_labels": [...]
}
```

Then set `"platform": "my-platform"` in any game JSON that uses it.
