# Breakout Board v1 Wiring - Bally AS-2518-17 / Stern M100 / M200

> **This is the v1 (original) breakout board.** The current board is the AS-2518-35
> breakout; see [wiring-as-2518-35.md](wiring-as-2518-35.md).
>
> | | v1 (this document) | AS-2518-35 breakout |
> |---|---|---|
> | Pi header pins | Even (edge) row only | Even row plus odd pins 13, 29, 31, 35 |
> | Strobe 5 (J4-8, for AS-2518-35 6x8 games) | No | Yes (BCM 24, pin 18) |
> | Uses BCM 1 (HAT EEPROM ID_SC) | Yes (Return I3) | No |
> | Uses BCM 20/21 (PCM) | Yes (Returns I4, I6) | No |
> | Platform file | [platforms/as-2518-17.json](platforms/as-2518-17.json) | [platforms/as-2518-35.json](platforms/as-2518-35.json) ([platforms/stern-m200.json](platforms/stern-m200.json) has the same 5x8 pins) |
> | Web UI board name | AS-2518-17 breakout v1 | AS-2518-35 breakout |
>
> v1 works on the Pi 5 and the Pi Zero 2 W. BCM 1 is only touched by the firmware at boot.

![AS-2518-17 breakout v1 layout](switchtester-wiring-17-v1.svg)


## Board Layout

Perfboard: 20 columns x 5 rows, 0.100" pitch

- Row 1: Raspberry Pi even-numbered GPIO header pins (2x20 socket, even side)
- Row 2: (spare) - leaves room to solder jumpers
- Row 3: J2 - 15 pin 0.100" Molex KK (playfield switches)
- Row 4: (spare) - leaves room to solder jumpers
- Row 5: J3 - 16 pin 0.100" Molex KK (cabinet switches)


## Pin Assignments

| Col | Pi Phys | J2 | J3 | Notes |
|-----|---------|----|----|-------|
| 1 | 2 (5V) | -- | -- | |
| 2 | 4 (5V) | -- | -- | |
| 3 | 6 (GND) | -- | J3-1 (self test, nc) | |
| 4 | 8 (BCM 14) | J2-1 Strobe 0 | J3-2 Strobe 0 | direct |
| 5 | 10 (BCM 15) | J2-2 Strobe 1 | J3-3 Strobe 1 | direct |
| 6 | 12 (BCM 18) | J2-3 Strobe 2 | J3-4 KEY | direct (J2 only) |
| 7 | 14 (GND) | J2-4 Strobe 3 | J3-5 blank | jumper to col 9 |
| 8 | 16 (BCM 23) | J2-5 Strobe 4 | J3-6 blank | direct (J2 only) |
| 9 | 18 (BCM 24) | J2-6 KEY | J3-7 blank | Strobe 3 jumper dest |
| 10 | 20 (GND) | J2-7 unused | J3-8 blank | |
| 11 | 22 (BCM 25) | J2-8 Return I0 | J3-9 Return I0 | direct |
| 12 | 24 (BCM 8) | J2-9 Return I1 | J3-10 Return I1 | direct |
| 13 | 26 (BCM 7) | J2-10 Return I2 | J3-11 Return I2 | direct |
| 14 | 28 (BCM 1) | J2-11 Return I3 | J3-12 Return I3 | direct |
| 15 | 30 (GND) | J2-12 Return I4 | J3-13 Return I4 | jumper to col 19 |
| 16 | 32 (BCM 12) | J2-13 Return I5 | J3-14 Return I5 | direct |
| 17 | 34 (GND) | J2-14 Return I6 | J3-15 Return I6 | jumper to col 20 |
| 18 | 36 (BCM 16) | J2-15 Return I7 | J3-16 Return I7 | direct |
| 19 | 38 (BCM 20) | -- | -- | Return I4 jumper dest |
| 20 | 40 (BCM 21) | -- | -- | Return I6 jumper dest |

The original version of this table, and the original diagram, had BCM 16 and BCM 20 swapped
on cols 18 and 19. Physical pin 36 is BCM 16 and pin 38 is BCM 20; the table and diagram
above are corrected. `platforms/as-2518-17.json` was already correct.


## Signal Summary

| Function  | BCM | Physical | J2    | J3    |
|-----------|-----|----------|-------|-------|
| Strobe 0  | 14  | 8        | J2-1  | J3-2  |
| Strobe 1  | 15  | 10       | J2-2  | J3-3  |
| Strobe 2  | 18  | 12       | J2-3  | --    |
| Strobe 3  | 24  | 18       | J2-4  | --    |
| Strobe 4  | 23  | 16       | J2-5  | --    |
| Return I0 | 25  | 22       | J2-8  | J3-9  |
| Return I1 | 8   | 24       | J2-9  | J3-10 |
| Return I2 | 7   | 26       | J2-10 | J3-11 |
| Return I3 | 1   | 28       | J2-11 | J3-12 |
| Return I4 | 20  | 38       | J2-12 | J3-13 |
| Return I5 | 12  | 32       | J2-13 | J3-14 |
| Return I6 | 21  | 40       | J2-14 | J3-15 |
| Return I7 | 16  | 36       | J2-15 | J3-16 |


## Jumper Wires

3 jumper wires on the underside of the perfboard:

1. Col 7 --> col 9: Strobe 3 (2 columns, J2-4 only)
2. Col 15 --> col 19: Return I4 (4 columns, J2-12 and J3-13 soldered together)
3. Col 17 --> col 20: Return I6 (3 columns, J2-14 and J3-15 soldered together)


## Pi Header Usage

Even-side physical pins used: 8, 10, 12, 16, 18, 22, 24, 26, 28, 32, 36, 38, 40
Odd-side physical pins used: none


## Platform definition

[platforms/as-2518-17.json](platforms/as-2518-17.json) contains the BCM pin arrays and
connector labels for this board. Games using it: [games/mata_hari.json](games/mata_hari.json).
