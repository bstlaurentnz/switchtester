# Breakout Board Wiring - Bally AS-2518-35 (also AS-2518-17, Stern M100 / M200)

> **This is the current breakout board, the AS-2518-35 breakout.** It replaces the original
> board, now called "AS-2518-17 breakout v1" (even header row only, uses BCM 1/20/21); see
> [wiring-as-2518-17-v1.md](wiring-as-2518-17-v1.md).
>
> Platform file: [platforms/as-2518-35.json](platforms/as-2518-35.json), shown in the web UI
> as "AS-2518-35 breakout". [platforms/stern-m200.json](platforms/stern-m200.json) uses the
> same pins for Strobes 0-4 and the returns.

Connects the Raspberry Pi GPIO header to the Bally switch matrix connectors (J2, J3 and J4-8
on the game). Supports:

- **AS-2518-17 and Stern M100 / M200:** 5 strobes x 8 returns, 40 switches, on J2/J3.
- **AS-2518-35:** the same 5x8 on J2/J3, plus **Strobe 5 on J4-8**, for 6x8 and 48 switches
  in games that use it (e.g. Medusa, switches 41-48). The -35 is assumed to be a superset
  of the -17. That assumption is based on the -35 running -17 games and on the Medusa tech
  chart, and has not yet been tested on a -35 machine.

5x8 games leave Strobe 5 unused, so the J4-8 lead can stay unplugged.

The "Wire (J2)" colours below are from Mata Hari (1978). Strobe 5's colour is from Medusa (1981).


## Signal Table

| Function  | BCM | Physical | J2    | J3    | J4    | Wire (J2)     |
|-----------|-----|----------|-------|-------|-------|---------------|
| Strobe 0  | 14  | 8        | J2-1  | J3-2  | --    | Wht-Red (51)  |
| Strobe 1  | 15  | 10       | J2-2  | J3-3  | --    | Gry-Yel (93)  |
| Strobe 2  | 18  | 12       | J2-3  | KEY   | --    | Wht-Blu (52)  |
| Strobe 3  | 27  | 13*      | J2-4  | --    | --    | Wht-Yel (53)  |
| Strobe 4  | 23  | 16       | J2-5  | --    | --    | Yel-Red (31)  |
| Strobe 5  | 24  | 18       | --    | --    | J4-8  | Orn-Blu (72) (Medusa, on J4) |
| Return I0 | 25  | 22       | J2-8  | J3-9  | --    | Wht-Grn (54)  |
| Return I1 | 8   | 24       | J2-9  | J3-10 | --    | Wht-Brn (56)  |
| Return I2 | 7   | 26       | J2-10 | J3-11 | --    | Wht-Orn (57)  |
| Return I3 | 5   | 29*      | J2-11 | J3-12 | --    | Wht-Blk (58)  |
| Return I4 | 6   | 31*      | J2-12 | J3-13 | --    | Brn (60)      |
| Return I5 | 12  | 32       | J2-13 | J3-14 | --    | Brn-Yel (63)  |
| Return I6 | 19  | 35*      | J2-14 | J3-15 | --    | Brn-Wht (65)  |
| Return I7 | 16  | 36       | J2-15 | J3-16 | --    | Orn (70)      |

BCM 27, 5, 6, 19 are on odd physical header pins (13, 29, 31, 35).
All others are on even physical header pins.


## Connector Notes

**J2** - 15-pin 0.100" Molex KK (playfield switches)

- Pin 6 is the KEY position (no pin in connector).
- Pin 7 is unused (no switch matrix signal).
- Strobes 0-4 on pins 1-5; Returns I0-I7 on pins 8-15.

**J3** - 16-pin 0.100" Molex KK (cabinet switches, Y-split from J2)

- Pin 4 is the KEY position (no pin in connector).
- Pins 1, 5-8 are not connected to any switch matrix signal.
- Strobe 0-1 only on pins 2-3; Returns I0-I7 on pins 9-16.
- Strobes 2-5 have no J3 connection.

**J4-8** - Strobe 5 (AS-2518-35 games only)

- A single flying lead from Pi header pin 18 (BCM 24) to pin 8 of the game's J4 plug.
- The Medusa tech chart labels it A4J4-8, Orn-Blu (72).
- Only the pin 8 signal is needed. The rest of the J4 plug can stay on the MPU or hang free.
  Check this against the game's schematic before connecting.


## Pi Header Usage

Even-side physical pins used: 8, 10, 12, 16, 18, 22, 24, 26, 32, 36
Odd-side physical pins used: 13, 29, 31, 35


## Wiring diagram

![AS-2518-35 breakout layout](switchtester-wiring-35.svg)

The diagram was exported from `switchtester-wiring.vsdx`. The Strobe 5 / J4-8 lead was added
directly in the SVG and is not yet in the Visio source.


## Platform definitions

[platforms/as-2518-35.json](platforms/as-2518-35.json) has 6 strobes, including Strobe 5 on
BCM 24. [platforms/stern-m200.json](platforms/stern-m200.json) has the same pins for Strobes
0-4 and the returns. [platforms/as-2518-17.json](platforms/as-2518-17.json) is the v1 board.
