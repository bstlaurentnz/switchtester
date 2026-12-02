# Switch Tester

Raspberry Pi tool for testing the switch matrix on Bally and Stern solid-state pinball
machines. Connects your RPI directly to the playfield switch harness, bypassing the MPU, to test switches, diodes, and wiring continuity. The machine SHOULD NOT be powered on.

Supported platforms:

| Platform | Matrix | Games |
|----------|--------|-------|
| Bally AS-2518-17 | 5x8 | Mata Hari (1978) |
| Bally AS-2518-35 | 5x8 on J2/J3, plus Strobe 5 on J4-8 (6x8) | Medusa (1981) |
| Stern M100 / M200 | 5x8 | Meteor (same board as AS-2518-17) |
| Bally 6803 | 6x8 | Atlantis (1989) |

**AS-2518-35 compatibility (assumed): the -35 is treated as a superset of the -17. Strobes
0-4 and returns I0-I7 are on the same J2/J3 pins. Some -35 games also use a
6th strobe on MPU connector **J4-8**.  Centaur, Fathom, Medusa and Spectrum at least as far as I know had this extra stobe and thus need an extra connector on the breakout board.
 This has not yet been tested on a -35 machine.


## Hardware

A breakout board bridges the Raspberry Pi GPIO header to the game's switch connectors
(Molex KK 0.100"). No ground connection to the game is needed. The machine can remain
completely powered off.

GPIO pin assignments and connector positions for each platform are defined in
`platforms/*.json`. See the wiring documents for board layout:

- AS-2518-17 breakout **v1** (original, even header row only, no Strobe 5): [wiring-as-2518-17-v1.md](wiring-as-2518-17-v1.md)
- AS-2518-35 breakout (current; also AS-2518-17 and Stern M100 / M200): [wiring-as-2518-35.md](wiring-as-2518-35.md) 
- Bally 6803 breakout: [wiring-bally-6803.md](wiring-bally-6803.md)


## Setup

**Recommended: Raspberry Pi Zero 2 W running Alpine Linux.** It is small, cheap, boots in
seconds, and runs from a USB power bank under the playfield. Use the **Raspberry Pi 5** as a
development platform. It has Ethernet, more RAM and a faster CPU, which help when working on the code.

| Pi | Role | OS | Network | Guide |
|----|------|----|---------|-------|
| Raspberry Pi Zero 2 W | **Recommended** for use on a machine | Alpine Linux armv7 (sys mode) | WiFi only: home network client for setup, or SwitchTester AP, selected by a flag file on the SD card | [deploy/alpine/README.md](deploy/alpine/README.md) |
| Raspberry Pi 5 | Development | Raspberry Pi OS (64-bit) | Ethernet for SSH, WiFi as the SwitchTester AP | [deploy/pi5/README.md](deploy/pi5/README.md) |

For development on any Linux Pi, install [uv](https://docs.astral.sh/uv/) and run `uv sync`.
`RPi.GPIO` is Linux/ARM only and will not install on other platforms.

No pin remap is needed between them: the header and BCM numbering are identical. On the
Zero 2 W, the UART and SPI are turned off because they share pins with the switch matrix.


## Web UI (recommended)

The web interface runs on the Pi and lets you use a phone or tablet to view the switch
matrix while you are physically under the playfield -- no laptop needed.

| Page | What it shows | Screenshot |
|------|---------------|------------|
| Board picker | Pick the breakout board first | [board-picker.png](docs/screenshots/board-picker.png) |
| Board games | Games configured for that board | [board-games.png](docs/screenshots/board-games.png) |
| Game dashboard | Links to each test mode | [game-dashboard.png](docs/screenshots/game-dashboard.png) |
| Snapshot | Full matrix as a grid, refreshed every second. Column headers are the strobe number and its connector pins; row headers are the return number and its connector pins. Tap a switch to mark it tested (big green check); marks are saved in the browser per game until **Reset checks** | [snapshot.png](docs/screenshots/snapshot.png) |
| Monitor | Live view -- updates in real time as switches open and close | [monitor.png](docs/screenshots/monitor.png) |
| Diode test | Lists any switches with shorted diodes | [diode-test.png](docs/screenshots/diode-test.png) |
| List | All switches with number, name, and wire colours | [switch-list.png](docs/screenshots/switch-list.png) |

The screenshots show Medusa on the AS-2518-35 breakout. They were taken on a development
machine with simulated GPIO: switches 6, 19, 33 and 44 are held closed, and switch 44 has a
shorted diode. The snapshot also shows eight switches marked as tested. They are not readings from a real machine.

### Captive portal

Both Pis can run as a WiFi access point, SSID **SwitchTester**, with no password. Any URL
typed in a browser on that network opens the web UI, and the web UI starts automatically on boot.

**Pi Zero 2 W (recommended):** `doas sh deploy/alpine/setup.sh`. The Pi has a single WiFi
radio, so it is either a client on your home network (for setup and updates) or the
SwitchTester AP. The mode is chosen at boot by an empty `switchtester-ap` file on the SD
card's boot partition, or by `doas switchtester-mode ap|client`. See
[deploy/alpine/README.md](deploy/alpine/README.md).

**Pi 5 (development):** `bash deploy/setup.sh`. WiFi is always the AP, and Ethernet stays on
your home network for SSH. See [deploy/pi5/README.md](deploy/pi5/README.md).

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


## The use of AI in making this tool

Claude Code was used in the making of the code for this tool. The breakout board designs were human made (and it shows!) as was the initial dev environment and data entry. 

With further advances in AI since this project has started, the output has been more reliable. In particular, loading tech charts in to generate game definitions is now recommended via AI if you can.

## Disclaimer

This project is provided "as is", without warranty of any kind, express or implied.

You use it entirely at your own risk.

This tool connects directly to the wiring of pinball machines and to the GPIO pins of a Raspberry Pi. Incorrect wiring, a mis-wired breakout board, connecting while the machine is powered, or errors in the software or documentation can damage the pinball machine, its boards, the Raspberry Pi or other equipment, and can cause electric shock or fire. Pinball machines contain high voltages, including mains voltage and display supplies above 100 V, even when parts of the machine appear to be off.

The pin maps, wiring diagrams and game definitions in this repository are compiled from schematics, tech charts and hands-on testing. They may contain errors. Some are marked as untested. 

Always power the machine off and unplug it from the mains before connecting or disconnecting the switch tester.


## License

Released under the [MIT License](LICENSE). You may use, copy, modify and distribute this
project, including commercially and in closed-source work, provided the copyright notice
and licence text are kept. The licence includes the same "as is", no-liability terms as
the disclaimer above, and it covers the code, documentation and wiring diagrams in this repository.
