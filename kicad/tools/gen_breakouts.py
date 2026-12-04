"""Generate the switch tester breakout PCBs (KiCad 10) and their JLCPCB packages.

    uv run --no-project python kicad/tools/gen_breakouts.py             # boards + checks
    uv run --no-project python kicad/tools/gen_breakouts.py --package   # + DRC, renders, Gerbers zip

Standards are in pcb_design_decisions.md. Board coordinates equal Raspberry Pi Zero 2 W
coordinates (origin top-left, top view, header along the top edge).
Standard library only. Packaging needs kicad-cli (set KICAD_CLI to override the path).
"""
import argparse
import math
import os
import re
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path

KICAD_DIR = Path(__file__).resolve().parents[1]
KICAD_CLI = os.environ.get("KICAD_CLI", r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")

P = 2.54
# Raspberry Pi Zero 2 W mechanical drawing (RP-008358-DS): 65 x 30 mm, holes 3.5 mm from
# each edge, header centre line 3.5 mm from the top edge, header centred along the length.
BW, BH, CORNER_R = 65.0, 30.0, 3.0
HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)]
HOLE_D = 2.75            # M2.5 clearance, same as the Pi
HOLE_KEEPOUT = 3.0       # no copper within this radius of a hole centre (standoff / nut)
EDGE_CLEAR = 0.5         # copper to board edge
X_PIN1 = round(BW / 2 - 9.5 * P, 4)      # 8.37: J1 column 1 (Pi pins 1 and 2)
Y_EVEN = round(3.5 - P / 2, 4)           # 2.23: even row, outer edge
Y_ODD = round(3.5 + P / 2, 4)            # 4.77: odd row
ROW_GAP = 4 * P                          # 10.16 between connector rows
TRACK, NARROW = 0.3, 0.25
D45 = P / 2
X_LED, Y_R1 = 5.08, 8.0                  # LED column: R1 pad 1 (5V) at the top, D1 K at the bottom
Y_LED_K = round(Y_R1 + 7.62 + 3.78 + 2.54, 4)   # 21.94


def r4(v):
    return round(v, 4) + 0.0


def col(k):
    return r4(X_PIN1 + (k - 1) * P)


def half(k):
    return r4(col(k) + P / 2)


def U():
    return str(uuid.uuid4())


def rect(x1, y1, x2, y2, w, layer):
    return (f'\t\t(fp_rect (start {x1} {y1}) (end {x2} {y2}) (stroke (width {w}) (type default)) '
            f'(fill no) (layer "{layer}") (uuid "{U()}"))')


def fline(x1, y1, x2, y2, layer, w=0.12):
    return (f'\t\t(fp_line (start {x1} {y1}) (end {x2} {y2}) (stroke (width {w}) (type default)) '
            f'(layer "{layer}") (uuid "{U()}"))')


class Board:
    def __init__(self, name, title):
        self.name, self.title = name, title
        self.pads, self.segs, self.out = [], [], []   # pads: (x, y, dia, net, ref)

    # -------------------------------------------------------------- primitives
    def footprint(self, lib, ref, val, at, body, padlist, ref_at=(-2.8, 0), val_at=(-2.8, 2.4),
                  back=False):
        ax, ay = at
        s = "B" if back else "F"
        mir = " (justify mirror)" if back else ""

        def prop(name, v, x, y, layer):
            return (f'\t\t(property "{name}" "{v}" (at {x} {y} 0) (layer "{layer}") (uuid "{U()}") '
                    f'(effects (font (size 1 1) (thickness 0.15)){mir}))')

        lines = [f'\t(footprint "{lib}"', f'\t\t(layer "{s}.Cu")', f'\t\t(uuid "{U()}")',
                 f'\t\t(at {ax} {ay})', prop("Reference", ref, *ref_at, f"{s}.SilkS"),
                 prop("Value", val, *val_at, f"{s}.Fab"), '\t\t(attr through_hole)']
        lines += body
        for num, dx, dy, size, net in padlist:
            shape = "rect" if num == "1" else "circle"
            n = f' (net "{net}")' if net else ""
            # Back-side pads are written in top-view position; KiCad does not re-mirror on load.
            lines.append(f'\t\t(pad "{num}" thru_hole {shape} (at {dx} {dy}) (size {size} {size}) '
                         f'(drill 1) (layers "*.Cu" "*.Mask"){n} (uuid "{U()}"))')
            self.pads.append((r4(ax + dx), r4(ay + dy), size, net, f"{ref}-{num}"))
        lines.append('\t)')
        self.out.append("\n".join(lines))

    def hole(self, i, x, y):
        self.out.append("\n".join([
            '\t(footprint "MountingHole_2.75mm_M2.5"', '\t\t(layer "F.Cu")', f'\t\t(uuid "{U()}")',
            f'\t\t(at {x} {y})',
            f'\t\t(property "Reference" "H{i}" (at 0 -3.6 0) (layer "F.Fab") (uuid "{U()}") '
            f'(effects (font (size 1 1) (thickness 0.15))))',
            f'\t\t(property "Value" "M2.5" (at 0 3.6 0) (layer "F.Fab") (uuid "{U()}") '
            f'(effects (font (size 1 1) (thickness 0.15))))',
            '\t\t(attr exclude_from_pos_files exclude_from_bom)',
            *[f'\t\t(fp_circle (center 0 0) (end {HOLE_KEEPOUT} 0) (stroke (width 0.05) (type default)) '
              f'(fill no) (layer "{ly}") (uuid "{U()}"))' for ly in ("F.CrtYd", "B.CrtYd")],
            f'\t\t(pad "" np_thru_hole circle (at 0 0) (size {HOLE_D} {HOLE_D}) (drill {HOLE_D}) '
            f'(layers "*.Cu" "*.Mask") (uuid "{U()}"))',
            '\t)']))

    def route(self, net, layer, pts, width=TRACK):
        pts = [(r4(x), r4(y)) for x, y in pts]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            self.segs.append((x1, y1, x2, y2, width, layer, net))

    def text(self, s, x, y, size=0.8, thick=0.12):
        self.out.append(f'\t(gr_text "{s}" (at {r4(x)} {r4(y)} 0) (layer "F.SilkS") (uuid "{U()}") '
                        f'(effects (font (size {size} {size}) (thickness {thick}))))')

    # -------------------------------------------------------------- shared parts
    def outline(self):
        r, w, h = CORNER_R, BW, BH
        c = r * (1 - math.sqrt(0.5))

        def line(x1, y1, x2, y2):
            self.out.append(f'\t(gr_line (start {r4(x1)} {r4(y1)}) (end {r4(x2)} {r4(y2)}) '
                            f'(stroke (width 0.1) (type default)) (layer "Edge.Cuts") (uuid "{U()}"))')

        def arc(s, m, e):
            self.out.append(f'\t(gr_arc (start {r4(s[0])} {r4(s[1])}) (mid {r4(m[0])} {r4(m[1])}) '
                            f'(end {r4(e[0])} {r4(e[1])}) (stroke (width 0.1) (type default)) '
                            f'(layer "Edge.Cuts") (uuid "{U()}"))')
        line(r, 0, w - r, 0)
        arc((w - r, 0), (w - c, c), (w, r))
        line(w, r, w, h - r)
        arc((w, h - r), (w - c, h - c), (w - r, h))
        line(w - r, h, r, h)
        arc((r, h), (c, h - c), (0, h - r))
        line(0, h - r, 0, r)
        arc((0, r), (c, c), (r, 0))
        for i, (x, y) in enumerate(HOLES, 1):
            self.hole(i, x, y)

    def j1(self, nets, two_row):
        """40-pin Pi socket on the underside. nets: {pad number: net}."""
        pl = []
        if two_row:
            for k in range(1, 21):
                pl.append((str(2 * k - 1), r4((k - 1) * P), 0, 1.7, nets.get(2 * k - 1)))
                pl.append((str(2 * k), r4((k - 1) * P), -P, 1.7, nets.get(2 * k)))
            self.footprint("PinSocket_2x20_P2.54mm_Row", "J1", "Pi_GPIO_40pin_underside",
                           (col(1), Y_ODD),
                           [rect(-1.27, -3.81, 49.53, 1.27, 0.12, "B.SilkS"),
                            rect(-1.52, -4.06, 49.78, 1.52, 0.05, "B.CrtYd")],
                           pl, ref_at=(25, 3.0), val_at=(25, 4.4), back=True)
        else:
            for n in range(1, 21):
                pl.append((str(n), r4((n - 1) * P), 0, 1.7, nets.get(n)))
            self.footprint("PinSocket_1x20_P2.54mm_Row", "J1", "Pi_GPIO_even_pins_underside",
                           (col(1), Y_EVEN),
                           [rect(-1.27, -1.27, 49.53, 1.27, 0.12, "B.SilkS"),
                            rect(-1.52, -1.52, 49.78, 1.52, 0.05, "B.CrtYd")],
                           pl, ref_at=(25, 2.4), val_at=(25, 3.8), back=True)

    def conn(self, ref, val, x, y, npos, nets):
        pl = [(str(p), r4((p - 1) * P), 0, 1.7, nets[p]) for p in nets]
        end = r4((npos - 1) * P)
        self.footprint(val, ref, val, (x, y),
                       [rect(-1.27, -1.27, r4(end + 1.27), 1.27, 0.12, "F.SilkS"),
                        rect(-1.52, -1.52, r4(end + 1.52), 1.52, 0.05, "F.CrtYd")], pl)
        for p in nets:                                          # pin numbers above the row
            self.text(str(p), x + (p - 1) * P, y - 2.14)

    def led(self):
        """5V -> R1 1k -> D1 -> GND, vertical at X_LED. Callers route 5V to R1-1 and GND to D1-K."""
        self.footprint("R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal", "R1", "1k_0.25W",
                       (X_LED, Y_R1),
                       [rect(-1.3, 1.7, 1.3, 5.92, 0.12, "F.SilkS"),
                        rect(-1.6, -1.3, 1.6, 8.92, 0.05, "F.CrtYd")],
                       [("1", 0, 0, 1.8, "5V"), ("2", 0, 7.62, 1.8, "LED_A")],
                       ref_at=(2.6, 3.81), val_at=(2.6, 1.41))
        self.footprint("LED_D3.0mm", "D1", "LED_green_3mm", (X_LED, Y_LED_K),
                       [fline(-1.75, -0.27, -1.75, -2.27, "F.SilkS"),
                        fline(1.75, -0.27, 1.75, -2.27, "F.SilkS"),
                        rect(-2, -3.47, 2, 0.93, 0.05, "F.CrtYd")],
                       [("1", 0, 0, 1.8, "GND"), ("2", 0, -2.54, 1.8, "LED_A")],
                       ref_at=(3.5, -1.27), val_at=(3.5, -3.67))
        self.route("LED_A", "F.Cu", [(X_LED, Y_R1 + 7.62), (X_LED, Y_LED_K - 2.54)])
        self.text("K", X_LED - 1.7, Y_LED_K + 1.25)
        self.text("PWR", X_LED + 3.5, Y_LED_K - 4.3)

    # -------------------------------------------------------------- output + checks
    def write(self, path):
        hdr = ["(kicad_pcb", "\t(version 20260206)", '\t(generator "pcbnew")',
               '\t(generator_version "10.0")', "\t(general", "\t\t(thickness 1.6)", "\t)",
               '\t(paper "A4")', "\t(layers"]
        for num, nm, extra in ((0, "F.Cu", "signal"), (31, "B.Cu", "signal"),
                               (32, "B.Adhes", 'user "B.Adhesive"'), (33, "F.Adhes", 'user "F.Adhesive"'),
                               (34, "B.Paste", "user"), (35, "F.Paste", "user"),
                               (36, "B.SilkS", 'user "B.Silkscreen"'), (37, "F.SilkS", 'user "F.Silkscreen"'),
                               (38, "B.Mask", "user"), (39, "F.Mask", "user"),
                               (40, "Dwgs.User", 'user "User.Drawings"'), (41, "Cmts.User", 'user "User.Comments"'),
                               (44, "Edge.Cuts", "user"), (45, "Margin", "user"),
                               (46, "B.CrtYd", 'user "B.Courtyard"'), (47, "F.CrtYd", 'user "F.Courtyard"'),
                               (48, "B.Fab", "user"), (49, "F.Fab", "user")):
            hdr.append(f'\t\t({num} "{nm}" {extra})')
        hdr += ["\t)", "\t(setup", "\t\t(pad_to_mask_clearance 0.05)", "\t)"]
        segs = [f'\t(segment (start {a} {b}) (end {c} {d}) (width {w}) (layer "{ly}") (net "{n}") '
                f'(uuid "{U()}"))' for a, b, c, d, w, ly, n in self.segs]
        path.write_text("\n".join(hdr + self.out + segs) + "\n)\n", encoding="utf-8", newline="\n")

    def check(self):
        """Connectivity, shorts, min clearance, hole keep-out, edge clearance. Returns error list."""
        def spd(px, py, x1, y1, x2, y2):
            dx, dy = x2 - x1, y2 - y1
            L = dx * dx + dy * dy
            t = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
            return math.hypot(px - x1 - t * dx, py - y1 - t * dy)

        def ssd(a, b):
            def cr(o, p, q):
                return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
            p1, p2, p3, p4 = a[:2], a[2:4], b[:2], b[2:4]
            if cr(p3, p4, p1) * cr(p3, p4, p2) < 0 and cr(p1, p2, p3) * cr(p1, p2, p4) < 0:
                return 0.0
            return min(spd(*a[:2], *b[:4]), spd(*a[2:4], *b[:4]), spd(*b[:2], *a[:4]), spd(*b[2:4], *a[:4]))

        items = [("pad", p) for p in self.pads] + [("seg", s) for s in self.segs]
        parent = list(range(len(items)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        errors, min_gap, worst = [], 99.0, None
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                (ka, a), (kb, b) = items[i], items[j]
                na = a[3] if ka == "pad" else a[6]
                nb = b[3] if kb == "pad" else b[6]
                if ka == kb == "seg" and a[5] != b[5]:
                    continue
                if ka == kb == "pad":
                    gap = math.hypot(a[0] - b[0], a[1] - b[1]) - a[2] / 2 - b[2] / 2
                elif ka == "pad" or kb == "pad":
                    pd, sg = (a, b) if ka == "pad" else (b, a)
                    gap = spd(pd[0], pd[1], *sg[:4]) - pd[2] / 2 - sg[4] / 2
                    if spd(pd[0], pd[1], *sg[:4]) < 1e-6 or min(
                            math.hypot(sg[0] - pd[0], sg[1] - pd[1]),
                            math.hypot(sg[2] - pd[0], sg[3] - pd[1])) < pd[2] / 2:
                        gap = -1
                else:
                    gap = -1 if ssd(a, b) < 1e-6 else ssd(a, b) - a[4] / 2 - b[4] / 2
                if gap < 0 and ka == kb == "pad":
                    errors.append(f"pad overlap {a[4]} / {b[4]}")
                elif gap < 0:
                    if na != nb:
                        errors.append(f"SHORT {na} / {nb}")
                    parent[find(i)] = find(j)
                elif not (na == nb and na is not None) and gap < min_gap:
                    min_gap, worst = gap, (na, nb)
        groups = {}
        for i, (k, it) in enumerate(items):
            if k == "pad" and it[3]:
                groups.setdefault(it[3], set()).add(find(i))
        errors += [f"OPEN {n}: {len(g)} islands" for n, g in sorted(groups.items()) if len(g) != 1]

        def copper_points():
            for x, y, d, _, ref in self.pads:
                yield ref, (x, y, x, y), d / 2
            for s in self.segs:
                yield s[6], s[:4], s[4] / 2
        for ref, (x1, y1, x2, y2), rad in copper_points():
            for hx, hy in HOLES:
                if spd(hx, hy, x1, y1, x2, y2) - rad < HOLE_KEEPOUT:
                    errors.append(f"hole keep-out {ref} near ({hx}, {hy})")
            for x, y in ((x1, y1), (x2, y2)):
                if min(x, y, BW - x, BH - y) - rad < EDGE_CLEAR:
                    errors.append(f"edge clearance {ref} at ({x}, {y})")
        if min_gap < 0.29:
            errors.append(f"clearance {min_gap:.3f} mm below 0.295 ({worst})")
        print(f"[{self.name}] nets {len(groups)}, pads {len(self.pads)}, segments {len(self.segs)}, "
              f"min clearance {min_gap:.3f} mm")
        for e in errors:
            print(f"[{self.name}]   ERROR {e}")
        return errors


# ======================================================================= boards
def as2518_17():
    """1x20 J1 on the Pi even row; J1 pad n = Pi pin 2n. Pinout of platforms/as-2518-17.json."""
    b = Board("as2518-17-breakout", "AS-2518-17 breakout v3 - Pi socket on underside")
    F, B = "F.Cu", "B.Cu"
    y_j2 = r4(Y_EVEN + ROW_GAP)
    y_j3 = r4(y_j2 + ROW_GAP)
    b.outline()
    b.j1({1: "5V", 3: "GND", 4: "GPIO14", 5: "GPIO15", 6: "GPIO18", 8: "GPIO23", 9: "GPIO24",
          11: "GPIO25", 12: "GPIO8", 13: "GPIO7", 14: "GPIO1", 16: "GPIO12", 18: "GPIO16",
          19: "GPIO20", 20: "GPIO21"}, two_row=False)
    b.conn("J2", "PinHeader_1x15_P2.54mm_Row_Key6", col(4), y_j2, 15,
           {1: "GPIO14", 2: "GPIO15", 3: "GPIO18", 4: "GPIO24", 5: "GPIO23", 7: None, 8: "GPIO25",
            9: "GPIO8", 10: "GPIO7", 11: "GPIO1", 12: "GPIO20", 13: "GPIO12", 14: "GPIO21", 15: "GPIO16"})
    b.conn("J3", "PinHeader_1x16_P2.54mm_Row_Key4", col(3), y_j3, 16,
           {1: None, 2: "GPIO14", 3: "GPIO15", 5: None, 6: None, 7: None, 8: None, 9: "GPIO25",
            10: "GPIO8", 11: "GPIO7", 12: "GPIO1", 13: "GPIO20", 14: "GPIO12", 15: "GPIO21", 16: "GPIO16"})
    # Straight column links on top copper
    for k, net in ((4, "GPIO14"), (5, "GPIO15"), (11, "GPIO25"), (12, "GPIO8"), (16, "GPIO12"),
                   (18, "GPIO16")):
        b.route(net, F, [(col(k), Y_EVEN), (col(k), y_j2), (col(k), y_j3)])
    for k, net in ((6, "GPIO18"), (8, "GPIO23")):
        b.route(net, F, [(col(k), Y_EVEN), (col(k), y_j2)])
    for k, net in ((13, "GPIO7"), (14, "GPIO1")):
        b.route(net, F, [(col(k), Y_EVEN), (col(k), y_j2), (col(k), y_j3)])
    for k, net in ((15, "GPIO20"), (17, "GPIO21")):
        b.route(net, F, [(col(k), y_j2), (col(k), y_j3)])
    # Jumpers on bottom copper, separate channels below J1
    b.route("GPIO24", B, [(col(9), Y_EVEN), (col(9), Y_EVEN + 5.08), (col(7), Y_EVEN + 5.08), (col(7), y_j2)])
    b.route("GPIO20", B, [(col(19), Y_EVEN), (col(19), Y_EVEN + 3.8), (col(15), Y_EVEN + 3.8), (col(15), y_j2)])
    b.route("GPIO21", B, [(col(20), Y_EVEN), (col(20), Y_EVEN + 6.2), (col(17), Y_EVEN + 6.2), (col(17), y_j2)])
    # Power LED: 5V = J1 pad 1 (Pi pin 2), GND = J1 pad 3 (Pi pin 6)
    b.led()
    b.route("5V", F, [(col(1), Y_EVEN), (col(1), Y_R1), (X_LED, Y_R1)])
    b.route("GND", F, [(col(3), Y_EVEN), (col(3), 19.5), (col(3) - 2.44, Y_LED_K), (X_LED, Y_LED_K)])
    b.text("1", 6.6, Y_EVEN)
    b.text("20", 58.3, Y_EVEN)
    b.text(b.title, BW / 2, 27.9)
    return b


def bally_6803():
    """2x20 J1, pad n = Pi pin n. Pinout of platforms/bally-6803.json."""
    b = Board("bally-6803-breakout", "Bally 6803 breakout v1 - Pi socket on underside")
    F, B = "F.Cu", "B.Cu"
    y_cj4 = r4(Y_ODD + ROW_GAP)
    y_cj3 = r4(y_cj4 + ROW_GAP)
    b.outline()
    b.j1({2: "5V", 6: "GND", 8: "GPIO14", 10: "GPIO15", 12: "GPIO18", 15: "GPIO22", 16: "GPIO23",
          18: "GPIO24", 22: "GPIO25", 24: "GPIO8", 26: "GPIO7", 29: "GPIO5", 31: "GPIO6",
          32: "GPIO12", 33: "GPIO13", 36: "GPIO16"}, two_row=True)
    # Connector pin p sits half a pitch right of J1 column p + 3
    b.conn("CJ4", "PinHeader_1x15_P2.54mm_Row_Key6", half(4), y_cj4, 15,
           {1: "GPIO14", 2: "GPIO15", 3: "GPIO18", 4: "GPIO23", 5: None, 7: "GPIO22", 8: "GPIO25",
            9: "GPIO8", 10: "GPIO7", 11: "GPIO5", 12: "GPIO6", 13: "GPIO12", 14: "GPIO13", 15: "GPIO16"})
    b.conn("CJ3", "PinHeader_1x15_P2.54mm_Row_Key3", half(4), y_cj3, 15,
           {1: None, 2: "GPIO15", 4: "GPIO18", 5: "GPIO23", 6: "GPIO24", 7: "GPIO22", 8: "GPIO25",
            9: "GPIO8", 10: "GPIO7", 11: "GPIO5", 12: "GPIO6", 13: "GPIO12", 14: "GPIO13", 15: "GPIO16"})

    def even_drop(net, k, gap_k, stops):
        gx = half(gap_k)
        b.route(net, F, [(col(k), Y_EVEN), (gx, Y_EVEN + D45), (gx, Y_ODD + D45)], NARROW)
        b.route(net, F, [(gx, Y_ODD + D45)] + [(gx, y) for y in stops])

    def odd_drop(net, k, gap_k, stops):
        gx = half(gap_k)
        b.route(net, F, [(col(k), Y_ODD), (gx, Y_ODD + D45)] + [(gx, y) for y in stops])

    even_drop("GPIO14", 4, 4, [y_cj4])                  # S5 pin 8  -> CJ4-1
    even_drop("GPIO15", 5, 5, [y_cj4, y_cj3])           # I7 pin 10 -> CJ4-2, CJ3-2
    even_drop("GPIO18", 6, 6, [y_cj4])                  # I6 pin 12 -> CJ4-3
    even_drop("GPIO23", 8, 7, [y_cj4])                  # I5 pin 16 -> CJ4-4
    even_drop("GPIO24", 9, 9, [y_cj3])                  # I4 pin 18 -> through CJ4 key -> CJ3-6
    for k, net in ((11, "GPIO25"), (12, "GPIO8"), (13, "GPIO7"), (16, "GPIO12"), (18, "GPIO16")):
        even_drop(net, k, k, [y_cj4, y_cj3])
    odd_drop("GPIO5", 15, 14, [y_cj4, y_cj3])           # S4 pin 29
    odd_drop("GPIO6", 16, 15, [y_cj4, y_cj3])           # S3 pin 31
    odd_drop("GPIO13", 17, 17, [y_cj4, y_cj3])          # S1 pin 33
    # I3 pin 15 crosses I4: bottom copper, then straight CJ4-7 -> CJ3-7 on top
    b.route("GPIO22", B, [(col(8), Y_ODD), (col(8), Y_ODD + P), (half(10), Y_ODD + P), (half(10), y_cj4)])
    b.route("GPIO22", F, [(half(10), y_cj4), (half(10), y_cj3)])
    # CJ3 is one pin offset from CJ4 at the low end
    b.route("GPIO23", F, [(half(7), y_cj4), (half(7), y_cj4 + P), (half(8), y_cj4 + P), (half(8), y_cj3)])
    b.route("GPIO18", F, [(half(6), y_cj4), (half(6), y_cj4 + 2 * P), (half(7), y_cj4 + 2 * P), (half(7), y_cj3)])
    # Power LED: 5V = Pi pin 2 through the gap right of column 1; GND = Pi pin 6 through gap 3
    b.led()
    b.route("5V", F, [(col(1), Y_EVEN), (half(1), Y_EVEN + D45), (half(1), Y_ODD + D45)], NARROW)
    b.route("5V", F, [(half(1), Y_ODD + D45), (half(1), Y_R1), (X_LED, Y_R1)])
    b.route("GND", F, [(col(3), Y_EVEN), (half(3), Y_EVEN + D45), (half(3), Y_ODD + D45)], NARROW)
    b.route("GND", F, [(half(3), Y_ODD + D45), (half(3), 19.5), (half(3) - 2.44, Y_LED_K), (X_LED, Y_LED_K)])
    b.text("2", 6.6, Y_EVEN)
    b.text("1", 6.6, Y_ODD)
    b.text("40", 58.3, Y_EVEN)
    b.text("39", 58.3, Y_ODD)
    b.text(b.title, BW / 2, 27.9)
    return b


BOARDS = [as2518_17, bally_6803]


# ======================================================================= packaging
def project_files(d, name):
    """Minimal .kicad_pro / .kicad_sch if missing (KiCad fills in defaults on first open)."""
    pro = d / f"{name}.kicad_pro"
    if not pro.exists():
        pro.write_text('{\n  "meta": {\n    "filename": "%s.kicad_pro",\n    "version": 3\n  }\n}\n' % name,
                       encoding="utf-8", newline="\n")
    sch = d / f"{name}.kicad_sch"
    if not sch.exists():
        sch.write_text(f'(kicad_sch\n\t(version 20250610)\n\t(generator "gen_breakouts")\n'
                       f'\t(generator_version "10.0")\n\t(uuid "{U()}")\n\t(paper "A4")\n'
                       f'\t(lib_symbols\n\t)\n)\n', encoding="utf-8", newline="\n")


def cli(*args):
    r = subprocess.run([KICAD_CLI, *map(str, args)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"kicad-cli failed: {' '.join(map(str, args))}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def package(b, d):
    pcb = d / f"{b.name}.kicad_pcb"
    rpt = d / "drc.rpt"
    out = cli("pcb", "drc", "--severity-all", "-o", rpt, pcb)
    m = re.search(r"Found (\d+) violations", out)
    u = re.search(r"Found (\d+) unconnected", out)
    if not m or int(m[1]) or not u or int(u[1]):
        sys.exit(f"[{b.name}] DRC not clean, see {rpt}\n{out}")
    rpt.unlink()
    print(f"[{b.name}] DRC: 0 violations, 0 unconnected")
    for side in ("top", "bottom"):
        cli("pcb", "render", "--side", side, "-w", 1600, "-h", 1000, "-o", d / f"{b.name}-{side}.png", pcb)
    g = d / "jlcpcb"
    g.mkdir(exist_ok=True)
    for f in g.iterdir():           # clear old files (OneDrive can hold the folder itself open)
        f.unlink()
    cli("pcb", "export", "gerbers", "-o", g,
        "-l", "F.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts", "--subtract-soldermask", pcb)
    cli("pcb", "export", "drill", "-o", g, "--format", "excellon", "--excellon-units", "mm",
        "--excellon-separate-th", pcb)
    z = d / f"{b.name}-jlcpcb.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(g.iterdir()):
            zf.write(f, f.name)
    print(f"[{b.name}] {z.relative_to(KICAD_DIR)}: {', '.join(f.name for f in sorted(g.iterdir()))}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--package", action="store_true", help="run DRC, render PNGs, build JLCPCB zip")
    args = ap.parse_args()
    failed = False
    for make in BOARDS:
        b = make()
        d = KICAD_DIR / b.name
        d.mkdir(exist_ok=True)
        b.write(d / f"{b.name}.kicad_pcb")
        project_files(d, b.name)
        if b.check():
            failed = True
            continue
        if args.package:
            package(b, d)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
