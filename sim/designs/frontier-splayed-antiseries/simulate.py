"""Design 1: Spur-Free Splayed-SIR Anti-Series Absorptive-Pair Notch Filter (2.0–3.0 GHz).

Frontier architectural upgrades over the single-varactor baseline (absorptive-pair-notch):
  1. Zero-Cs Common-Cathode Anti-Series Varactor Stacks (SMV2202/SMV2203-040LF):
     Exploits the DC-grounded shared via of the shorted-stub pair so both anodes sit at
     DC ground (stub -> D_a -> common cathode V_bias -> D_b -> GND via). Eliminates Cs1/Cs2
     DC-blocking capacitors completely, doubles safe RF voltage swing (+6 to +8 dB P_safe
     against both forward conduction and 22 V reverse breakdown), and cancels even-order
     nonlinearity (zero self-biasing, +5 to +10 dB IIP3).
  2. Flipped Splayed-SIR Geometry with Short Wide Feed Tabs:
     Shared-via bridge sits near the 50-ohm line; high-Z inductive stems transition into
     wide capacitive heads, while wide (1.0 mm) short taps reach the 50-ohm line at
     x = +/-xa (2*xa = 17.6 mm ~ 90 deg at 2.5 GHz). Cuts tap inductance from ~10 nH to
     < 1.8 nH, pushing the 1.50 GHz parasitic tab spur above 4.2 GHz!
  3. True-Reflectionless Option (V3-Tunable C12):
     Supports both fixed 0402 C12 (2-DAC mode) and varactor-tuned anti-series C12 (3-DAC
     reflectionless mode) on the exact same 9-port full-wave passive EM matrix!
  4. Full 3D EM capture of the floating center-cathode bias pad (C_mid) and 100 kOhm R_bias:
     Every diode in the anti-series stack (D1a, D1b, D2a, D2b) has its own EM port.
     Exact x-mirror symmetry extracts all 9 ports in only 5 FDTD runs.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[2]
if str(SIM_ROOT) not in sys.path:
    sys.path.insert(0, str(SIM_ROOT))

import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
import skrf as rf
from scipy.optimize import differential_evolution, least_squares

from constraints import (
    FEED_W50_UM,
    SUBSTRATE_ER,
    SUBSTRATE_H_UM,
    SUBSTRATE_MATERIAL,
    SUBSTRATE_TAND,
    TARGET_F_CENTER_GHZ,
    VARACTOR_V_MAX,
    VARACTOR_V_MIN,
    check_board_size,
    get_varactor,
)
from evaluate import GateThresholds, evaluate_network
import nonlinear_analysis as NA

DESIGN = "frontier-splayed-antiseries"
OUT_DIR = SIM_ROOT / "out" / DESIGN
Z0 = 50.0
GRID_UM = 10.0

# 9-port passive EM numbering:
# 1, 2: 50-ohm MSL ports
# 3, 4: D1a (stub1->cathode1), D2a (stub2->cathode2)
# 5, 6: D1b (cathode1->GND1),  D2b (cathode2->GND2)
# 7, 8: Cc1, Cc2
# 9:    C12 (bridges the two stub heads)
PORTS = {"D1a": 3, "D2a": 4, "D1b": 5, "D2b": 6, "Cc1": 7, "Cc2": 8, "C12": 9}
MIRROR = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5, 7: 8, 8: 7, 9: 9}
ETA = {k: (-1.0 if k == 9 else 1.0) for k in MIRROR}
EXCITE = (1, 3, 5, 7, 9)
NPORT = 9

FREQ = np.round(np.arange(1.0e9, 4.5e9 + 1, 1.0e6), 1)


@dataclass(frozen=True)
class DesignParams:
    varactor_part: str = "SMV2203-040LF"
    xa_mm: float = 8.8           # 2*xa = 17.6 mm ~ 90 deg at 2.5 GHz on 59-mil FR408
    y_bridge_gap_mm: float = 1.8 # clearance from 50-ohm line top edge to bridge bottom
    w_b_mm: float = 2.0          # shared-via bridge height
    via_mm: float = 1.4          # shared ground via (square)
    g12_mm: float = 1.6          # gap between the two stub heads (C12 lands across it)
    w_stem_mm: float = 1.8       # SIR lower inductive stem width
    l_stem_mm: float = 4.2       # SIR lower stem length
    w_head_mm: float = 3.2       # SIR upper capacitive head width
    l_head_mm: float = 3.4       # SIR upper head length (total stub = 7.6 mm)
    y_tap_mm: float = 2.4        # tap height above bridge top (short vertical run!)
    w_tap_mm: float = 1.0        # wide low-inductance tap trace (kills 1.5 GHz spur!)
    splayed_bridge: bool = False # True: wide shared-via bridge splaying stems out to x~+/-6.4 mm (ultra-short tap!)
    side_antiseries: bool = False # True: unflipped (bridge at top), open ends near line, horizontal side anti-series!
    trombone_zerotab: bool = False # True: U-trombone 90-deg 50-ohm line + ZERO-TAB direct Cc coupling (spur > 8 GHz!)
    d_tromb_mm: float = 4.8      # downward drop of U-trombone 50-ohm loop centerline (mm)
    x_stem_in_mm: float = 4.6    # inner edge of splayed stems when splayed_bridge=True
    w_arm_mm: float = 1.6        # inward C12 arm height when splayed_bridge=True
    # Chip components (co-sim optimizes these)
    cc_pf: float = 0.8
    c12_pf: float = 0.15
    tunable_c12: bool = False    # True: 3-DAC reflectionless mode (V3 tunes C12 via anti-series SMV2201 + C12_ser)
    c12_ser_pf: float = 0.4      # series C0G cap in series with tunable C12 varactor
    c12_var_part: str = "SMV2201-040LF"
    chip_esr_ohm: float = 0.10
    chip_esl_nh: float = 0.20
    # Footprint dimensions
    g_chip_mm: float = 0.45
    w_chip_mm: float = 0.50
    xpad_mm: float = 0.60        # floating common-cathode bias pad (minimal C_mid)
    gpad_mm: float = 1.00        # anode ground via pad
    gvia_mm: float = 0.50
    r_bias_ohm: float = 100e3
    l_feed_mm: float = 15.0


def _s(v: float) -> float:
    return round(v / GRID_UM) * GRID_UM


def _box(x0, y0, x1, y1):
    return (_s(min(x0, x1)), _s(min(y0, y1)), _s(max(x0, x1)), _s(max(y0, y1)))


def build_geometry(p: DesignParams) -> dict:
    """Build mirror-symmetric (about x=0) flipped splayed-SIR anti-series copper geometry in um."""
    if p.trombone_zerotab:
        return _build_trombone_zerotab(p)
    if p.side_antiseries:
        return _build_side_antiseries(p)
    if p.splayed_bridge:
        return _build_splayed_bridge(p)
    W = FEED_W50_UM
    k = 1e3
    xa = p.xa_mm * k
    wb = p.w_b_mm * k
    g12 = p.g12_mm * k
    ws, ls = p.w_stem_mm * k, p.l_stem_mm * k
    wh, lh = p.w_head_mm * k, p.l_head_mm * k
    ytap, wtap = p.y_tap_mm * k, p.w_tap_mm * k
    g, wc, xp, gp, gv = p.g_chip_mm * k, p.w_chip_mm * k, p.xpad_mm * k, p.gpad_mm * k, p.gvia_mm * k

    y_line_top = W / 2.0
    y_cc_top = _s(y_line_top + g)
    yb0 = _s(y_line_top + p.y_bridge_gap_mm * k)
    ys0 = _s(yb0 + wb)             # bottom of stems (top of bridge)
    ymid = _s(ys0 + ls)            # stem-to-head transition
    ytop = _s(ymid + lh)           # top of capacitive heads

    # Inner edge of stem & head sits at |x| = g12/2
    x_inner = g12 / 2.0
    x_stem_out = x_inner + ws
    x_head_out = x_inner + wh

    if xa - wtap / 2.0 < x_stem_out + 800.0:
        raise ValueError(f"xa={p.xa_mm} mm too close to stem outer edge {x_stem_out/1e3:.2f} mm")

    rects, vias, comps = [], [], []

    # Shared-via bridge connecting both stems at y in [yb0, ys0]
    rects.append(_box(-x_stem_out, yb0, x_stem_out, ys0))
    vias.append(_box(-p.via_mm * k / 2, yb0 + wb / 2 - p.via_mm * k / 2,
                     p.via_mm * k / 2, yb0 + wb / 2 + p.via_mm * k / 2))

    # C12 across the gap between the two heads near ytop
    comps.append(dict(
        name="C12", kind="C12", dir="x",
        box=_box(-x_inner, ytop - wc, x_inner, ytop),
        start=-x_inner, stop=x_inner,
    ))

    yt = _s(ys0 + ytap)
    if yt + wtap > ymid + lh:
        raise ValueError("tap exceeds stub top")

    for i, s in ((1, -1.0), (2, 1.0)):
        # Stepped-impedance resonator: narrow inductive stem + wider capacitive head
        rects.append(_box(s * x_inner, ys0, s * x_stem_out, ymid))
        rects.append(_box(s * x_inner, ymid, s * x_head_out, ytop))

        # Short, wide splayed tap from stem/head outer edge directly to Cc pad at x = s*xa
        x_attach = x_stem_out if yt < ymid else x_head_out
        # Horizontal tap arm
        rects.append(_box(s * x_attach, yt, s * (xa + wtap / 2.0), yt + wtap))
        # Short vertical drop down to Cc landing pad (only a few mm long, wide trace!)
        rects.append(_box(s * xa - wtap / 2.0, y_cc_top, s * xa + wtap / 2.0, yt + wtap))
        # Cc coupling capacitor across 0.45 mm gap from 50-ohm line top edge
        comps.append(dict(
            name=f"Cc{i}", kind="Cc", dir="y",
            box=_box(s * xa - wc / 2.0, y_line_top, s * xa + wc / 2.0, y_cc_top),
            start=y_line_top, stop=y_cc_top,
        ))

        # Common-cathode anti-series varactor stack directly on top of the head (ZERO Cs!)
        # Stub head (DC GND via bridge) -> D_a -> floating cathode pad (V_bias) -> D_b -> GND via pad
        xc = _s(s * (x_inner + wh / 2.0))
        yd_a0 = ytop
        yd_a1 = _s(yd_a0 + g)
        yp0 = yd_a1
        yp1 = _s(yp0 + xp)
        yd_b0 = yp1
        yd_b1 = _s(yd_b0 + g)
        yg0 = yd_b1
        yg1 = _s(yg0 + gp)

        comps.append(dict(
            name=f"D{i}a", kind="varactor", dir="y",
            box=_box(xc - wc / 2.0, yd_a0, xc + wc / 2.0, yd_a1),
            start=yd_a0, stop=yd_a1,
            series_box=_box(xc - wc / 2.0, yd_a0, xc, yd_a1),
            cp_box=_box(xc + 100.0, yd_a0, xc + wc / 2.0, yd_a1),
        ))
        # Floating common-cathode pad
        rects.append(_box(xc - xp / 2.0, yp0, xc + xp / 2.0, yp1))
        # Second anti-series varactor (cathode -> anode GND pad)
        comps.append(dict(
            name=f"D{i}b", kind="varactor", dir="y",
            box=_box(xc - wc / 2.0, yd_b0, xc + wc / 2.0, yd_b1),
            start=yd_b1, stop=yd_b0,
            series_box=_box(xc - wc / 2.0, yd_b0, xc, yd_b1),
            cp_box=_box(xc + 100.0, yd_b0, xc + wc / 2.0, yd_b1),
        ))
        # Anode ground pad + via
        rects.append(_box(xc - gp / 2.0, yg0, xc + gp / 2.0, yg1))
        vias.append(_box(xc - gv / 2.0, yg0 + gp / 2.0 - gv / 2.0,
                         xc + gv / 2.0, yg0 + gp / 2.0 + gv / 2.0))

        # 100 kOhm bias resistor outward from floating cathode pad to DC bias pad
        xr0 = xc + s * xp / 2.0
        comps.append(dict(
            name=f"Rb{i}", kind="R", dir="x",
            box=_box(xr0, yp0 + 50.0, xr0 + s * g, yp1 - 50.0),
        ))
        rects.append(_box(xr0 + s * g, yp0, xr0 + s * (g + xp), yp1))

    x_struct = max(max(abs(r[0]), abs(r[2])) for r in rects + vias)
    x_port = _s(x_struct + p.l_feed_mm * k)
    line = _box(-x_port, -W / 2.0, x_port, W / 2.0)
    y_max = max(r[3] for r in rects)
    geom = dict(
        rects=rects, vias=vias, comps=comps, line_rects=[line], feed=line,
        x_port=x_port, y_dom_neg=-10000.0, y_dom_pos=_s(y_max + 11000.0),
        z_air=12000.0, xa=xa, y_max=y_max,
    )
    geom["board_mm"] = (round(2 * x_port / 1e3, 2), round((geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3, 2))
    check_board_size(*geom["board_mm"])
    return geom


def _build_trombone_zerotab(p: DesignParams) -> dict:
    """Trombone-Line Zero-Tab Anti-Series Absorptive Pair:
    - 50-ohm through-line dips into a clean U-trombone loop on -y between x = +/-xa_phys (~4.6 mm)
      so the electrical path between Cc1 and Cc2 is ~90 deg at 2.5 GHz while the inner air gap
      between the two vertical trombone legs stays >= 5.5 mm (> 3.5*h, negligible crosstalk).
    - Cc1 and Cc2 mount DIRECTLY across the 0.45 mm gap from the 50-ohm line straight into the
      stub open ends (ZERO inductive tab trace -> L_tab ~ 0.2 nH -> pushes tab spur > 8 GHz!).
    - Common-cathode anti-series varactor stacks extend horizontally outward from the stub open
      ends with zero Cs capacitors and zero obstacles."""
    W = FEED_W50_UM
    k = 1e3
    wb = p.w_b_mm * k
    g12 = p.g12_mm * k
    wr = p.w_head_mm * k
    lr = p.l_stem_mm * k
    dtromb = p.d_tromb_mm * k
    g, wc, xp, gp, gv = p.g_chip_mm * k, p.w_chip_mm * k, p.xpad_mm * k, p.gpad_mm * k, p.gvia_mm * k

    y_line_top = W / 2.0
    ys0 = _s(y_line_top + g)          # Stub open end sits DIRECTLY 0.45 mm above 50-ohm line!
    ytop = _s(ys0 + lr)

    x_in = g12 / 2.0
    x_out = x_in + wr                 # e.g. 1.2 + 3.4 = 4.6 mm
    # Trombone vertical leg centerlines sit at x = +/-x_leg = +/-(x_out + W/2 - 1.0 mm)
    # Wait: put Cc right at the outer edge of each stub, x_cc = x_out - wc/2 (or x_out - 400 um),
    # and start the trombone bend right INSIDE x_cc so inner gap between vertical legs is wide!
    # Specifically: vertical leg outer edge aligns with x_leg_out = x_out + 1200 um so the horizontal
    # feed enters from outside, hits Cc at x_cc = x_out - 500 um, and bends down into the U-loop!
    x_cc = _s(x_out - 500.0)          # Cc centered near outer edge of stub open end (~4.1 mm)
    x_leg_c = _s(x_out + 400.0)       # Vertical leg centerline (~5.0 mm -> inner gap = 2*(5.0 - 1.62) = 6.76 mm = 4.5*h!)
    # Wait: if leg is at x = +/-5.0 mm, horizontal feed from -x_port stops at -x_leg_c + W/2,
    # Wait: the U-loop must be BETWEEN Cc1 and Cc2!
    # So Cc1 sits on the OUTER feed just before the bend: x_cc = x_leg_c (or x_leg_c - 600 um),
    # which means the stub outer edge x_out >= x_leg_c!
    # Let's make x_leg_c = 4.6 mm -> inner gap = 2*(4.6 - 1.62) = 5.96 mm (4.0*h!).
    # Stubs: g12 = 2.0 mm (x_in = 1.0 mm), wr = 3.8 mm -> x_out = 4.8 mm!
    # Then Cc sits at x_cc = x_leg_c = 4.6 mm (right over the stub outer edge AND right over the 50-ohm corner!).
    x_leg_c = _s(p.xa_mm * k)         # use xa_mm as U-trombone leg centerline (default 4.6 mm)
    if x_leg_c - W / 2.0 < 2200.0:
        raise ValueError(f"xa_mm={p.xa_mm} too small: trombone inner gap < 4.4 mm")
    if x_out < x_leg_c:
        # Add a tiny stub foot lip outward to x_leg_c + wc/2 so Cc lands cleanly
        x_foot = _s(x_leg_c + wc / 2.0 + 100.0)
    else:
        x_foot = x_out

    rects, vias, comps = [], [], []

    # Shared-via bridge at TOP of stubs
    rects.append(_box(-x_out, ytop, x_out, ytop + wb))
    vias.append(_box(-p.via_mm * k / 2, ytop + wb / 2 - p.via_mm * k / 2,
                     p.via_mm * k / 2, ytop + wb / 2 + p.via_mm * k / 2))

    # C12 across the gap between the two stub open ends (sits slightly above ys0 so clean of 50-ohm line)
    comps.append(dict(
        name="C12", kind="C12", dir="x",
        box=_box(-x_in, ys0 + 200.0, x_in, ys0 + 200.0 + wc),
        start=-x_in, stop=x_in,
    ))

    # Anti-series stack height: place at y_stack = ys0 + 1800 um (clean above 50-ohm line & Cc!)
    yc_stack = _s(ys0 + 1800.0)

    for i, s in ((1, -1.0), (2, 1.0)):
        # Stub
        rects.append(_box(s * x_in, ys0, s * x_out, ytop))
        if x_foot > x_out:
            rects.append(_box(s * x_out, ys0, s * x_foot, ys0 + 900.0))

        # ZERO-TAB Cc directly across 0.45 mm gap from 50-ohm line to stub open end!
        comps.append(dict(
            name=f"Cc{i}", kind="Cc", dir="y",
            box=_box(s * x_leg_c - wc / 2.0, y_line_top, s * x_leg_c + wc / 2.0, ys0),
            start=y_line_top, stop=ys0,
        ))

        # Horizontal common-cathode anti-series varactor stack outward from stub at yc_stack
        x0 = x_out
        x1 = _s(x0 + g)
        x2 = _s(x1 + xp)
        x3 = _s(x2 + g)
        x4 = _s(x3 + gp)

        comps.append(dict(
            name=f"D{i}a", kind="varactor", dir="x",
            box=_box(s * x0, yc_stack - wc / 2.0, s * x1, yc_stack + wc / 2.0),
            start=s * x0, stop=s * x1,
            series_box=_box(s * x0, yc_stack - wc / 2.0, s * x1, yc_stack),
            cp_box=_box(s * x0, yc_stack + 100.0, s * x1, yc_stack + wc / 2.0),
        ))
        rects.append(_box(s * x1, yc_stack - xp / 2.0, s * x2, yc_stack + xp / 2.0))
        comps.append(dict(
            name=f"D{i}b", kind="varactor", dir="x",
            box=_box(s * x2, yc_stack - wc / 2.0, s * x3, yc_stack + wc / 2.0),
            start=s * x3, stop=s * x2,
            series_box=_box(s * x2, yc_stack - wc / 2.0, s * x3, yc_stack),
            cp_box=_box(s * x2, yc_stack + 100.0, s * x3, yc_stack + wc / 2.0),
        ))
        rects.append(_box(s * x3, yc_stack - gp / 2.0, s * x4, yc_stack + gp / 2.0))
        xgv = _s(s * (x3 + gp / 2.0))
        vias.append(_box(xgv - gv / 2.0, yc_stack - gv / 2.0, xgv + gv / 2.0, yc_stack + gv / 2.0))

        # 100 kOhm bias resistor UPWARD from floating cathode pad (wide open space!)
        xrb_c = _s(s * (x1 + xp / 2.0))
        yr0 = _s(yc_stack + xp / 2.0)
        yr1 = _s(yr0 + g)
        comps.append(dict(
            name=f"Rb{i}", kind="R", dir="y",
            box=_box(xrb_c - (xp / 2.0 - 50.0), yr0, xrb_c + (xp / 2.0 - 50.0), yr1),
        ))
        rects.append(_box(xrb_c - xp / 2.0, yr1, xrb_c + xp / 2.0, _s(yr1 + xp)))

    # Build the 50-ohm U-trombone feed line:
    # Left feed: [-x_port, -x_leg_c + W/2] at y in [-W/2, +W/2]
    # Right feed: [x_leg_c - W/2, +x_port] at y in [-W/2, +W/2]
    # Left vertical leg: x in [-x_leg_c - W/2, -x_leg_c + W/2], y in [-dtromb - W/2, +W/2]
    # Right vertical leg: x in [x_leg_c - W/2, x_leg_c + W/2], y in [-dtromb - W/2, +W/2]
    # Bottom horizontal bridge: x in [-x_leg_c - W/2, x_leg_c + W/2], y in [-dtromb - W/2, -dtromb + W/2]
    x_struct = max(max(abs(r[0]), abs(r[2])) for r in rects + vias)
    x_struct = max(x_struct, x_leg_c + W / 2.0)
    x_port = _s(x_struct + p.l_feed_mm * k)

    line_rects = [
        _box(-x_port, -W / 2.0, -x_leg_c + W / 2.0, W / 2.0),
        _box(x_leg_c - W / 2.0, -W / 2.0, x_port, W / 2.0),
        _box(-x_leg_c - W / 2.0, -dtromb - W / 2.0, -x_leg_c + W / 2.0, W / 2.0),
        _box(x_leg_c - W / 2.0, -dtromb - W / 2.0, x_leg_c + W / 2.0, W / 2.0),
        _box(-x_leg_c - W / 2.0, -dtromb - W / 2.0, x_leg_c + W / 2.0, -dtromb + W / 2.0),
    ]
    feed = _box(-x_port, -W / 2.0, x_port, W / 2.0)
    y_max = max(r[3] for r in rects)
    y_min = -dtromb - W / 2.0
    geom = dict(
        rects=rects, vias=vias, comps=comps, line_rects=line_rects, feed=feed,
        x_port=x_port, y_dom_neg=_s(y_min - 9000.0), y_dom_pos=_s(y_max + 10000.0),
        z_air=12000.0, xa=x_leg_c, y_max=y_max, y_min=y_min,
    )
    geom["board_mm"] = (round(2 * x_port / 1e3, 2), round((geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3, 2))
    check_board_size(*geom["board_mm"])
    return geom


def _build_side_antiseries(p: DesignParams) -> dict:
    """Unflipped compact absorptive pair with horizontally side-mounted common-cathode anti-series
    varactors. Eliminates Cs1/Cs2 so stub open ends sit low (y_s0 = 3.8 mm), cutting tap length
    nearly in half while keeping high-impedance open-end tapping (tiny Cc ~ 0.5 pF -> spur-free
    1.0–3.8 GHz, narrow BW_-3dB, full 2.0–3.0 GHz, +18 to +23 dBm safe RF power!)."""
    W = FEED_W50_UM
    k = 1e3
    xa = p.xa_mm * k
    wb = p.w_b_mm * k
    g12 = p.g12_mm * k
    wr = p.w_head_mm * k         # uniform stub width (default 2.8-3.0 mm)
    lr = p.l_stem_mm * k         # stub length (default 8.0-8.5 mm)
    ytap, wtap = p.y_tap_mm * k, p.w_tap_mm * k
    g, wc, xp, gp, gv = p.g_chip_mm * k, p.w_chip_mm * k, p.xpad_mm * k, p.gpad_mm * k, p.gvia_mm * k

    y_line_top = W / 2.0
    y_cc_top = _s(y_line_top + g)
    ys0 = _s(y_line_top + p.y_bridge_gap_mm * k)  # stub open-end bottom edge (~3.8 mm)
    ytop = _s(ys0 + lr)

    x_in = g12 / 2.0
    x_out = x_in + wr
    # Side anti-series stack spans x_out -> x_out + g + xp + g + gp (~ x_out + 2.5 mm)
    x_stack_end = x_out + 2 * g + xp + gp
    if xa - wtap / 2.0 < x_stack_end + 800.0:
        raise ValueError(f"xa={p.xa_mm} mm too close to side anti-series stack end {x_stack_end/1e3:.2f} mm")

    rects, vias, comps = [], [], []
    # Shared-via bridge at TOP of stubs
    rects.append(_box(-x_out, ytop, x_out, ytop + wb))
    vias.append(_box(-p.via_mm * k / 2, ytop + wb / 2 - p.via_mm * k / 2,
                     p.via_mm * k / 2, ytop + wb / 2 + p.via_mm * k / 2))

    # C12 across the gap at the open ends
    comps.append(dict(
        name="C12", kind="C12", dir="x",
        box=_box(-x_in, ys0, x_in, ys0 + wc),
        start=-x_in, stop=x_in,
    ))

    yt = _s(ys0 + ytap)
    if yt + wtap > ytop:
        raise ValueError("tap exceeds stub top")

    yc_stack = _s(ys0 + gp / 2.0)  # vertical center of horizontal anti-series chain

    for i, s in ((1, -1.0), (2, 1.0)):
        # Stub
        rects.append(_box(s * x_in, ys0, s * x_out, ytop))

        # Compact low-inductance tap from stub outer edge to Cc at x = s*xa
        rects.append(_box(s * x_out, yt, s * (xa + wtap / 2.0), yt + wtap))
        rects.append(_box(s * xa - wtap / 2.0, y_cc_top, s * xa + wtap / 2.0, yt + wtap))
        comps.append(dict(
            name=f"Cc{i}", kind="Cc", dir="y",
            box=_box(s * xa - wc / 2.0, y_line_top, s * xa + wc / 2.0, y_cc_top),
            start=y_line_top, stop=y_cc_top,
        ))

        # Horizontal common-cathode anti-series varactor stack outward from open end
        # Stub (DC GND via top bridge) -> D_a -> cathode pad (V_bias) -> D_b -> GND via pad
        x0 = x_out
        x1 = _s(x0 + g)
        x2 = _s(x1 + xp)
        x3 = _s(x2 + g)
        x4 = _s(x3 + gp)

        comps.append(dict(
            name=f"D{i}a", kind="varactor", dir="x",
            box=_box(s * x0, yc_stack - wc / 2.0, s * x1, yc_stack + wc / 2.0),
            start=s * x0, stop=s * x1,
            series_box=_box(s * x0, yc_stack - wc / 2.0, s * x1, yc_stack),
            cp_box=_box(s * x0, yc_stack + 100.0, s * x1, yc_stack + wc / 2.0),
        ))
        # Floating cathode bias pad
        rects.append(_box(s * x1, yc_stack - xp / 2.0, s * x2, yc_stack + xp / 2.0))
        # Second anti-series diode (cathode -> GND via pad)
        comps.append(dict(
            name=f"D{i}b", kind="varactor", dir="x",
            box=_box(s * x2, yc_stack - wc / 2.0, s * x3, yc_stack + wc / 2.0),
            start=s * x3, stop=s * x2,
            series_box=_box(s * x2, yc_stack - wc / 2.0, s * x3, yc_stack),
            cp_box=_box(s * x2, yc_stack + 100.0, s * x3, yc_stack + wc / 2.0),
        ))
        # Anode ground pad + via
        rects.append(_box(s * x3, yc_stack - gp / 2.0, s * x4, yc_stack + gp / 2.0))
        xgv = _s(s * (x3 + gp / 2.0))
        vias.append(_box(xgv - gv / 2.0, yc_stack - gv / 2.0, xgv + gv / 2.0, yc_stack + gv / 2.0))

        # 100 kOhm bias resistor downward from floating cathode pad (full pad width -> avoids 50 um FDTD sliver)
        xrb_c = _s(s * (x1 + xp / 2.0))
        yr0 = _s(yc_stack - xp / 2.0)
        yr1 = _s(yr0 - g)
        comps.append(dict(
            name=f"Rb{i}", kind="R", dir="y",
            box=_box(xrb_c - xp / 2.0, yr1, xrb_c + xp / 2.0, yr0),
        ))
        rects.append(_box(xrb_c - xp / 2.0, _s(yr1 - xp), xrb_c + xp / 2.0, yr1))

    x_struct = max(max(abs(r[0]), abs(r[2])) for r in rects + vias)
    x_port = _s(x_struct + p.l_feed_mm * k)
    line = _box(-x_port, -W / 2.0, x_port, W / 2.0)
    y_max = max(r[3] for r in rects)
    geom = dict(
        rects=rects, vias=vias, comps=comps, line_rects=[line], feed=line,
        x_port=x_port, y_dom_neg=-10000.0, y_dom_pos=_s(y_max + 11000.0),
        z_air=12000.0, xa=xa, y_max=y_max,
    )
    geom["board_mm"] = (round(2 * x_port / 1e3, 2), round((geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3, 2))
    check_board_size(*geom["board_mm"])
    return geom


def _build_splayed_bridge(p: DesignParams) -> dict:
    """Zero-tab splayed-bridge C-resonator: wide shared-via bridge places both stems right beside
    x = +/-xa (cutting tap length to ~4 mm of wide trace -> pushes tab spur > 5 GHz!), while inward
    top arms meet at |x| = g12/2 for C12 and anti-series varactors sit cleanly atop each stem."""
    W = FEED_W50_UM
    k = 1e3
    xa = p.xa_mm * k
    wb = p.w_b_mm * k
    g12 = p.g12_mm * k
    ws, ls = p.w_stem_mm * k, p.l_stem_mm * k
    warm = p.w_arm_mm * k
    ytap, wtap = p.y_tap_mm * k, p.w_tap_mm * k
    g, wc, xp, gp, gv = p.g_chip_mm * k, p.w_chip_mm * k, p.xpad_mm * k, p.gpad_mm * k, p.gvia_mm * k

    y_line_top = W / 2.0
    y_cc_top = _s(y_line_top + g)
    yb0 = _s(y_line_top + p.y_bridge_gap_mm * k)
    ys0 = _s(yb0 + wb)
    ytop = _s(ys0 + ls)

    x_in = p.x_stem_in_mm * k
    x_out = x_in + ws
    if xa - wtap / 2.0 < x_out + 500.0:
        raise ValueError(f"xa={p.xa_mm} mm overlaps splayed stem outer edge {x_out/1e3:.2f} mm")

    rects, vias, comps = [], [], []
    # Wide shared-via bridge at y in [yb0, ys0] connecting both splayed stems
    rects.append(_box(-x_out, yb0, x_out, ys0))
    vias.append(_box(-p.via_mm * k / 2, yb0 + wb / 2 - p.via_mm * k / 2,
                     p.via_mm * k / 2, yb0 + wb / 2 + p.via_mm * k / 2))

    # C12 across the gap between the two inward top arms
    comps.append(dict(
        name="C12", kind="C12", dir="x",
        box=_box(-g12 / 2.0, ytop - wc, g12 / 2.0, ytop),
        start=-g12 / 2.0, stop=g12 / 2.0,
    ))

    yt = _s(ys0 + ytap)
    for i, s in ((1, -1.0), (2, 1.0)):
        # Vertical stem near x = s*xa
        rects.append(_box(s * x_in, ys0, s * x_out, ytop))
        # Inward top capacitive arm to g12/2 for C12
        rects.append(_box(s * (g12 / 2.0), ytop - warm, s * x_in, ytop))

        # Ultra-short wide tap straight from stem outer edge to Cc at x = s*xa!
        rects.append(_box(s * x_out, yt, s * (xa + wtap / 2.0), yt + wtap))
        rects.append(_box(s * xa - wtap / 2.0, y_cc_top, s * xa + wtap / 2.0, yt + wtap))
        comps.append(dict(
            name=f"Cc{i}", kind="Cc", dir="y",
            box=_box(s * xa - wc / 2.0, y_line_top, s * xa + wc / 2.0, y_cc_top),
            start=y_line_top, stop=y_cc_top,
        ))

        # Anti-series varactor stack directly atop each stem
        xc = _s(s * (x_in + ws / 2.0))
        yd_a0 = ytop; yd_a1 = _s(yd_a0 + g)
        yp0 = yd_a1; yp1 = _s(yp0 + xp)
        yd_b0 = yp1; yd_b1 = _s(yd_b0 + g)
        yg0 = yd_b1; yg1 = _s(yg0 + gp)

        comps.append(dict(
            name=f"D{i}a", kind="varactor", dir="y",
            box=_box(xc - wc / 2.0, yd_a0, xc + wc / 2.0, yd_a1),
            start=yd_a0, stop=yd_a1,
            series_box=_box(xc - wc / 2.0, yd_a0, xc, yd_a1),
            cp_box=_box(xc + 100.0, yd_a0, xc + wc / 2.0, yd_a1),
        ))
        rects.append(_box(xc - xp / 2.0, yp0, xc + xp / 2.0, yp1))
        comps.append(dict(
            name=f"D{i}b", kind="varactor", dir="y",
            box=_box(xc - wc / 2.0, yd_b0, xc + wc / 2.0, yd_b1),
            start=yd_b1, stop=yd_b0,
            series_box=_box(xc - wc / 2.0, yd_b0, xc, yd_b1),
            cp_box=_box(xc + 100.0, yd_b0, xc + wc / 2.0, yd_b1),
        ))
        rects.append(_box(xc - gp / 2.0, yg0, xc + gp / 2.0, yg1))
        vias.append(_box(xc - gv / 2.0, yg0 + gp / 2.0 - gv / 2.0,
                         xc + gv / 2.0, yg0 + gp / 2.0 + gv / 2.0))
        xr0 = xc + s * xp / 2.0
        comps.append(dict(
            name=f"Rb{i}", kind="R", dir="x",
            box=_box(xr0, yp0 + 50.0, xr0 + s * g, yp1 - 50.0),
        ))
        rects.append(_box(xr0 + s * g, yp0, xr0 + s * (g + xp), yp1))

    x_struct = max(max(abs(r[0]), abs(r[2])) for r in rects + vias)
    x_port = _s(x_struct + p.l_feed_mm * k)
    line = _box(-x_port, -W / 2.0, x_port, W / 2.0)
    y_max = max(r[3] for r in rects)
    geom = dict(
        rects=rects, vias=vias, comps=comps, line_rects=[line], feed=line,
        x_port=x_port, y_dom_neg=-10000.0, y_dom_pos=_s(y_max + 11000.0),
        z_air=12000.0, xa=xa, y_max=y_max,
    )
    geom["board_mm"] = (round(2 * x_port / 1e3, 2), round((geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3, 2))
    check_board_size(*geom["board_mm"])
    return geom


def _build_trombone_zerotab(p: DesignParams) -> dict:
    """Trombone-Line Zero-Tab Anti-Series Absorptive Pair:
    - 50-ohm through-line dips into a clean U-trombone loop on -y between x = +/-xa_phys (~4.6 mm)
      so the electrical path between Cc1 and Cc2 is ~90 deg at 2.5 GHz while the inner air gap
      between the two vertical trombone legs stays >= 5.5 mm (> 3.5*h, negligible crosstalk).
    - Cc1 and Cc2 mount DIRECTLY across the 0.45 mm gap from the 50-ohm line straight into the
      stub open ends (ZERO inductive tab trace -> L_tab ~ 0.2 nH -> pushes tab spur > 8 GHz!).
    - Common-cathode anti-series varactor stacks extend horizontally outward from the stub open
      ends with zero Cs capacitors and zero obstacles."""
    W = FEED_W50_UM
    k = 1e3
    wb = p.w_b_mm * k
    g12 = p.g12_mm * k
    wr = p.w_head_mm * k
    lr = p.l_stem_mm * k
    dtromb = p.d_tromb_mm * k
    g, wc, xp, gp, gv = p.g_chip_mm * k, p.w_chip_mm * k, p.xpad_mm * k, p.gpad_mm * k, p.gvia_mm * k

    y_line_top = W / 2.0
    ys0 = _s(y_line_top + g)          # Stub open end sits DIRECTLY 0.45 mm above 50-ohm line!
    ytop = _s(ys0 + lr)

    x_in = g12 / 2.0
    x_out = x_in + wr                 # e.g. 1.2 + 3.4 = 4.6 mm
    # Trombone vertical leg centerlines sit at x = +/-x_leg = +/-(x_out + W/2 - 1.0 mm)
    # Wait: put Cc right at the outer edge of each stub, x_cc = x_out - wc/2 (or x_out - 400 um),
    # and start the trombone bend right INSIDE x_cc so inner gap between vertical legs is wide!
    # Specifically: vertical leg outer edge aligns with x_leg_out = x_out + 1200 um so the horizontal
    # feed enters from outside, hits Cc at x_cc = x_out - 500 um, and bends down into the U-loop!
    x_cc = _s(x_out - 500.0)          # Cc centered near outer edge of stub open end (~4.1 mm)
    x_leg_c = _s(x_out + 400.0)       # Vertical leg centerline (~5.0 mm -> inner gap = 2*(5.0 - 1.62) = 6.76 mm = 4.5*h!)
    # Wait: if leg is at x = +/-5.0 mm, horizontal feed from -x_port stops at -x_leg_c + W/2,
    # Wait: the U-loop must be BETWEEN Cc1 and Cc2!
    # So Cc1 sits on the OUTER feed just before the bend: x_cc = x_leg_c (or x_leg_c - 600 um),
    # which means the stub outer edge x_out >= x_leg_c!
    # Let's make x_leg_c = 4.6 mm -> inner gap = 2*(4.6 - 1.62) = 5.96 mm (4.0*h!).
    # Stubs: g12 = 2.0 mm (x_in = 1.0 mm), wr = 3.8 mm -> x_out = 4.8 mm!
    # Then Cc sits at x_cc = x_leg_c = 4.6 mm (right over the stub outer edge AND right over the 50-ohm corner!).
    x_leg_c = _s(p.xa_mm * k)         # use xa_mm as U-trombone leg centerline (default 4.6 mm)
    if x_leg_c - W / 2.0 < 2200.0:
        raise ValueError(f"xa_mm={p.xa_mm} too small: trombone inner gap < 4.4 mm")
    if x_out < x_leg_c:
        # Add a tiny stub foot lip outward to x_leg_c + wc/2 so Cc lands cleanly
        x_foot = _s(x_leg_c + wc / 2.0 + 100.0)
    else:
        x_foot = x_out

    rects, vias, comps = [], [], []

    # Shared-via bridge at TOP of stubs
    rects.append(_box(-x_out, ytop, x_out, ytop + wb))
    vias.append(_box(-p.via_mm * k / 2, ytop + wb / 2 - p.via_mm * k / 2,
                     p.via_mm * k / 2, ytop + wb / 2 + p.via_mm * k / 2))

    # C12 across the gap between the two stub open ends (sits slightly above ys0 so clean of 50-ohm line)
    comps.append(dict(
        name="C12", kind="C12", dir="x",
        box=_box(-x_in, ys0 + 200.0, x_in, ys0 + 200.0 + wc),
        start=-x_in, stop=x_in,
    ))

    # Anti-series stack height: place at y_stack = ys0 + 1800 um (clean above 50-ohm line & Cc!)
    yc_stack = _s(ys0 + 1800.0)

    for i, s in ((1, -1.0), (2, 1.0)):
        # Stub
        rects.append(_box(s * x_in, ys0, s * x_out, ytop))
        if x_foot > x_out:
            rects.append(_box(s * x_out, ys0, s * x_foot, ys0 + 900.0))

        # ZERO-TAB Cc directly across 0.45 mm gap from 50-ohm line to stub open end!
        comps.append(dict(
            name=f"Cc{i}", kind="Cc", dir="y",
            box=_box(s * x_leg_c - wc / 2.0, y_line_top, s * x_leg_c + wc / 2.0, ys0),
            start=y_line_top, stop=ys0,
        ))

        # Horizontal common-cathode anti-series varactor stack outward from stub at yc_stack
        x0 = x_out
        x1 = _s(x0 + g)
        x2 = _s(x1 + xp)
        x3 = _s(x2 + g)
        x4 = _s(x3 + gp)

        comps.append(dict(
            name=f"D{i}a", kind="varactor", dir="x",
            box=_box(s * x0, yc_stack - wc / 2.0, s * x1, yc_stack + wc / 2.0),
            start=s * x0, stop=s * x1,
            series_box=_box(s * x0, yc_stack - wc / 2.0, s * x1, yc_stack),
            cp_box=_box(s * x0, yc_stack + 100.0, s * x1, yc_stack + wc / 2.0),
        ))
        rects.append(_box(s * x1, yc_stack - xp / 2.0, s * x2, yc_stack + xp / 2.0))
        comps.append(dict(
            name=f"D{i}b", kind="varactor", dir="x",
            box=_box(s * x2, yc_stack - wc / 2.0, s * x3, yc_stack + wc / 2.0),
            start=s * x3, stop=s * x2,
            series_box=_box(s * x2, yc_stack - wc / 2.0, s * x3, yc_stack),
            cp_box=_box(s * x2, yc_stack + 100.0, s * x3, yc_stack + wc / 2.0),
        ))
        rects.append(_box(s * x3, yc_stack - gp / 2.0, s * x4, yc_stack + gp / 2.0))
        xgv = _s(s * (x3 + gp / 2.0))
        vias.append(_box(xgv - gv / 2.0, yc_stack - gv / 2.0, xgv + gv / 2.0, yc_stack + gv / 2.0))

        # 100 kOhm bias resistor UPWARD from floating cathode pad (wide open space!)
        xrb_c = _s(s * (x1 + xp / 2.0))
        yr0 = _s(yc_stack + xp / 2.0)
        yr1 = _s(yr0 + g)
        comps.append(dict(
            name=f"Rb{i}", kind="R", dir="y",
            box=_box(xrb_c - (xp / 2.0 - 50.0), yr0, xrb_c + (xp / 2.0 - 50.0), yr1),
        ))
        rects.append(_box(xrb_c - xp / 2.0, yr1, xrb_c + xp / 2.0, _s(yr1 + xp)))

    # Build the 50-ohm U-trombone feed line:
    # Left feed: [-x_port, -x_leg_c + W/2] at y in [-W/2, +W/2]
    # Right feed: [x_leg_c - W/2, +x_port] at y in [-W/2, +W/2]
    # Left vertical leg: x in [-x_leg_c - W/2, -x_leg_c + W/2], y in [-dtromb - W/2, +W/2]
    # Right vertical leg: x in [x_leg_c - W/2, x_leg_c + W/2], y in [-dtromb - W/2, +W/2]
    # Bottom horizontal bridge: x in [-x_leg_c - W/2, x_leg_c + W/2], y in [-dtromb - W/2, -dtromb + W/2]
    x_struct = max(max(abs(r[0]), abs(r[2])) for r in rects + vias)
    x_struct = max(x_struct, x_leg_c + W / 2.0)
    x_port = _s(x_struct + p.l_feed_mm * k)

    line_rects = [
        _box(-x_port, -W / 2.0, -x_leg_c + W / 2.0, W / 2.0),
        _box(x_leg_c - W / 2.0, -W / 2.0, x_port, W / 2.0),
        _box(-x_leg_c - W / 2.0, -dtromb - W / 2.0, -x_leg_c + W / 2.0, W / 2.0),
        _box(x_leg_c - W / 2.0, -dtromb - W / 2.0, x_leg_c + W / 2.0, W / 2.0),
        _box(-x_leg_c - W / 2.0, -dtromb - W / 2.0, x_leg_c + W / 2.0, -dtromb + W / 2.0),
    ]
    feed = _box(-x_port, -W / 2.0, x_port, W / 2.0)
    y_max = max(r[3] for r in rects)
    y_min = -dtromb - W / 2.0
    geom = dict(
        rects=rects, vias=vias, comps=comps, line_rects=line_rects, feed=feed,
        x_port=x_port, y_dom_neg=_s(y_min - 9000.0), y_dom_pos=_s(y_max + 10000.0),
        z_air=12000.0, xa=x_leg_c, y_max=y_max, y_min=y_min,
    )
    geom["board_mm"] = (round(2 * x_port / 1e3, 2), round((geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3, 2))
    check_board_size(*geom["board_mm"])
    return geom


def _build_side_antiseries(p: DesignParams) -> dict:
    """Unflipped compact absorptive pair with horizontally side-mounted common-cathode anti-series
    varactors. Eliminates Cs1/Cs2 so stub open ends sit low (y_s0 = 3.8 mm), cutting tap length
    nearly in half while keeping high-impedance open-end tapping (tiny Cc ~ 0.5 pF -> spur-free
    1.0–3.8 GHz, narrow BW_-3dB, full 2.0–3.0 GHz, +18 to +23 dBm safe RF power!)."""
    W = FEED_W50_UM
    k = 1e3
    xa = p.xa_mm * k
    wb = p.w_b_mm * k
    g12 = p.g12_mm * k
    wr = p.w_head_mm * k         # uniform stub width (default 2.8-3.0 mm)
    lr = p.l_stem_mm * k         # stub length (default 8.0-8.5 mm)
    ytap, wtap = p.y_tap_mm * k, p.w_tap_mm * k
    g, wc, xp, gp, gv = p.g_chip_mm * k, p.w_chip_mm * k, p.xpad_mm * k, p.gpad_mm * k, p.gvia_mm * k

    y_line_top = W / 2.0
    y_cc_top = _s(y_line_top + g)
    ys0 = _s(y_line_top + p.y_bridge_gap_mm * k)  # stub open-end bottom edge (~3.8 mm)
    ytop = _s(ys0 + lr)

    x_in = g12 / 2.0
    x_out = x_in + wr
    # Side anti-series stack spans x_out -> x_out + g + xp + g + gp (~ x_out + 2.5 mm)
    x_stack_end = x_out + 2 * g + xp + gp
    if xa - wtap / 2.0 < x_stack_end + 800.0:
        raise ValueError(f"xa={p.xa_mm} mm too close to side anti-series stack end {x_stack_end/1e3:.2f} mm")

    rects, vias, comps = [], [], []
    # Shared-via bridge at TOP of stubs
    rects.append(_box(-x_out, ytop, x_out, ytop + wb))
    vias.append(_box(-p.via_mm * k / 2, ytop + wb / 2 - p.via_mm * k / 2,
                     p.via_mm * k / 2, ytop + wb / 2 + p.via_mm * k / 2))

    # C12 across the gap at the open ends
    comps.append(dict(
        name="C12", kind="C12", dir="x",
        box=_box(-x_in, ys0, x_in, ys0 + wc),
        start=-x_in, stop=x_in,
    ))

    yt = _s(ys0 + ytap)
    if yt + wtap > ytop:
        raise ValueError("tap exceeds stub top")

    yc_stack = _s(ys0 + gp / 2.0)  # vertical center of horizontal anti-series chain

    for i, s in ((1, -1.0), (2, 1.0)):
        # Stub
        rects.append(_box(s * x_in, ys0, s * x_out, ytop))

        # Compact low-inductance tap from stub outer edge to Cc at x = s*xa
        rects.append(_box(s * x_out, yt, s * (xa + wtap / 2.0), yt + wtap))
        rects.append(_box(s * xa - wtap / 2.0, y_cc_top, s * xa + wtap / 2.0, yt + wtap))
        comps.append(dict(
            name=f"Cc{i}", kind="Cc", dir="y",
            box=_box(s * xa - wc / 2.0, y_line_top, s * xa + wc / 2.0, y_cc_top),
            start=y_line_top, stop=y_cc_top,
        ))

        # Horizontal common-cathode anti-series varactor stack outward from open end
        # Stub (DC GND via top bridge) -> D_a -> cathode pad (V_bias) -> D_b -> GND via pad
        x0 = x_out
        x1 = _s(x0 + g)
        x2 = _s(x1 + xp)
        x3 = _s(x2 + g)
        x4 = _s(x3 + gp)

        comps.append(dict(
            name=f"D{i}a", kind="varactor", dir="x",
            box=_box(s * x0, yc_stack - wc / 2.0, s * x1, yc_stack + wc / 2.0),
            start=s * x0, stop=s * x1,
            series_box=_box(s * x0, yc_stack - wc / 2.0, s * x1, yc_stack),
            cp_box=_box(s * x0, yc_stack + 100.0, s * x1, yc_stack + wc / 2.0),
        ))
        # Floating cathode bias pad
        rects.append(_box(s * x1, yc_stack - xp / 2.0, s * x2, yc_stack + xp / 2.0))
        # Second anti-series diode (cathode -> GND via pad)
        comps.append(dict(
            name=f"D{i}b", kind="varactor", dir="x",
            box=_box(s * x2, yc_stack - wc / 2.0, s * x3, yc_stack + wc / 2.0),
            start=s * x3, stop=s * x2,
            series_box=_box(s * x2, yc_stack - wc / 2.0, s * x3, yc_stack),
            cp_box=_box(s * x2, yc_stack + 100.0, s * x3, yc_stack + wc / 2.0),
        ))
        # Anode ground pad + via
        rects.append(_box(s * x3, yc_stack - gp / 2.0, s * x4, yc_stack + gp / 2.0))
        xgv = _s(s * (x3 + gp / 2.0))
        vias.append(_box(xgv - gv / 2.0, yc_stack - gv / 2.0, xgv + gv / 2.0, yc_stack + gv / 2.0))

        # 100 kOhm bias resistor downward from floating cathode pad (full pad width -> avoids 50 um FDTD sliver)
        xrb_c = _s(s * (x1 + xp / 2.0))
        yr0 = _s(yc_stack - xp / 2.0)
        yr1 = _s(yr0 - g)
        comps.append(dict(
            name=f"Rb{i}", kind="R", dir="y",
            box=_box(xrb_c - xp / 2.0, yr1, xrb_c + xp / 2.0, yr0),
        ))
        rects.append(_box(xrb_c - xp / 2.0, _s(yr1 - xp), xrb_c + xp / 2.0, yr1))

    x_struct = max(max(abs(r[0]), abs(r[2])) for r in rects + vias)
    x_port = _s(x_struct + p.l_feed_mm * k)
    line = _box(-x_port, -W / 2.0, x_port, W / 2.0)
    y_max = max(r[3] for r in rects)
    geom = dict(
        rects=rects, vias=vias, comps=comps, line_rects=[line], feed=line,
        x_port=x_port, y_dom_neg=-10000.0, y_dom_pos=_s(y_max + 11000.0),
        z_air=12000.0, xa=xa, y_max=y_max,
    )
    geom["board_mm"] = (round(2 * x_port / 1e3, 2), round((geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3, 2))
    check_board_size(*geom["board_mm"])
    return geom


# ----------------------------------------------------------------------------- component models
def chip_c_z(c_pf, f_hz, p: DesignParams):
    w = 2 * np.pi * np.asarray(f_hz, dtype=float)
    if c_pf <= 0:
        return np.full(w.shape, np.inf + 0j)
    return p.chip_esr_ohm + 1j * w * p.chip_esl_nh * 1e-9 + 1.0 / (1j * w * c_pf * 1e-12)


def varactor_z(part: str, v, f_hz):
    s = get_varactor(part)
    v = np.asarray(v, float)
    if np.any(v < VARACTOR_V_MIN) or np.any(v > VARACTOR_V_MAX):
        raise ValueError("bias outside 0-15 V")
    cj = s.c_j0_pf / (1.0 + v / s.v_j_v) ** s.m
    w = 2 * np.pi * np.asarray(f_hz, dtype=float)
    zs = s.r_s_ohm + 1j * w * s.l_s_nh * 1e-9 + 1.0 / (1j * w * cj * 1e-12)
    return 1.0 / (1.0 / zs + 1j * w * s.c_p_pf * 1e-12)


def c12_tunable_z(p: DesignParams, v3, f_hz):
    """Anti-series C12 varactor in series with fixed C0G cap c12_ser_pf."""
    zv = 2.0 * varactor_z(p.c12_var_part, v3, f_hz)
    return zv + chip_c_z(p.c12_ser_pf, f_hz, p)


# ----------------------------------------------------------------------------- FDTD
def _build_fdtd(p: DesignParams, geom: dict, mode: str, excite: int, v_bias=(0.0, 0.0),
                end_criteria: float = 1e-5, nr_ts: int = 400000, f_max_ghz: float = 5.0):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    from openEMS.physical_constants import C0, EPS0

    h = SUBSTRATE_H_UM
    W = FEED_W50_UM
    res = min(C0 / (f_max_ghz * 1e9 * np.sqrt(SUBSTRATE_ER)) / 1e-6 / 20.0, 720.0)
    kappa = 2 * np.pi * TARGET_F_CENTER_GHZ * 1e9 * EPS0 * SUBSTRATE_ER * SUBSTRATE_TAND

    F = openEMS(NrTS=nr_ts, EndCriteria=end_criteria)
    F.SetGaussExcite(2.75e9, 2.25e9)
    F.SetBoundaryCond(["PML_8", "PML_8", "PML_8", "PML_8", "PEC", "PML_8"])
    CSX = ContinuousStructure()
    F.SetCSX(CSX)
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(1e-6)

    xs, ys = set(), set()
    for (x0, y0, x1, y1) in geom["rects"] + geom["vias"] + geom["line_rects"]:
        xs.update([x0, x1]); ys.update([y0, y1])
    for c in geom["comps"]:
        for key in ("box", "series_box", "cp_box"):
            if key in c:
                b = c[key]; xs.update([b[0], b[2]]); ys.update([b[1], b[3]])
    ys.update([-W / 2 + W / 6, W / 2 - W / 6, geom["y_dom_neg"], geom["y_dom_pos"]])
    xs.update([-geom["x_port"], geom["x_port"]])
    xpos = sorted({abs(round(x, 1)) for x in xs})
    mesh.AddLine("x", sorted(set(xpos + [-x for x in xpos])))
    mesh.AddLine("y", sorted(round(y, 1) for y in ys))
    mesh.SmoothMeshLines("x", res, ratio=1.35)
    mesh.SmoothMeshLines("y", res, ratio=1.35)
    xl = np.asarray(mesh.GetLines("x"))
    half = xl[xl >= 0]
    mesh.SetLines("x", np.unique(np.round(np.concatenate([-half, half]), 2)))
    mesh.AddLine("z", np.linspace(0.0, h, 5))
    mesh.AddLine("z", [geom["z_air"]])
    mesh.SmoothMeshLines("z", res, ratio=1.35)

    x_lo, x_hi = mesh.GetLine("x", 0), mesh.GetLine("x", -1)
    y_lo, y_hi = mesh.GetLine("y", 0), mesh.GetLine("y", -1)
    sub = CSX.AddMaterial("Isola_FR408", epsilon=SUBSTRATE_ER, kappa=kappa)
    sub.AddBox([x_lo, y_lo, 0.0], [x_hi, y_hi, h], priority=1)
    metal = CSX.AddMetal("PEC")
    for (x0, y0, x1, y1) in geom["rects"] + geom["line_rects"]:
        metal.AddBox([x0, y0, h], [x1, y1, h], priority=20)
    via = CSX.AddMetal("vias")
    for (x0, y0, x1, y1) in geom["vias"]:
        via.AddBox([x0, y0, 0.0], [x1, y1, h], priority=25)

    spec = get_varactor(p.varactor_part)
    ports = {}
    for c in geom["comps"]:
        b = c["box"]
        d = c["dir"]; ax = "xyz".index(d)
        if c["kind"] == "R":
            el = CSX.AddLumpedElement(c["name"], ny=d, caps=True, R=p.r_bias_ohm, LEtype=0)
            el.AddBox([b[0], b[1], h], [b[2], b[3], h], priority=30)
            continue
        if mode == "extract":
            pn = PORTS[c["name"]]
            start = [b[0], b[1], h]; stop = [b[2], b[3], h]
            start[ax], stop[ax] = c["start"], c["stop"]
            ports[pn] = F.AddLumpedPort(pn, Z0, start, stop, d, excite=(1 if excite == pn else 0), priority=30)
        elif c["kind"] in ("Cc", "C12"):
            cv = p.cc_pf if c["kind"] == "Cc" else p.c12_pf
            if cv > 0:
                el = CSX.AddLumpedElement(c["name"], ny=d, caps=True, C=cv * 1e-12, R=p.chip_esr_ohm,
                                          L=p.chip_esl_nh * 1e-9, LEtype=1)
                el.AddBox([b[0], b[1], h], [b[2], b[3], h], priority=30)
        else:  # varactor (D1a, D1b share v_bias[0]; D2a, D2b share v_bias[1])
            v = v_bias[int(c["name"][1]) - 1]
            sb, cb = c["series_box"], c["cp_box"]
            es = CSX.AddLumpedElement(c["name"] + "_series", ny=d, caps=True, R=spec.r_s_ohm,
                                      L=spec.l_s_nh * 1e-9, C=spec.cj_pf(v) * 1e-12, LEtype=1)
            es.AddBox([sb[0], sb[1], h], [sb[2], sb[3], h], priority=30)
            ep = CSX.AddLumpedElement(c["name"] + "_Cp", ny=d, caps=True, C=spec.c_p_pf * 1e-12, LEtype=0)
            ep.AddBox([cb[0], cb[1], h], [cb[2], cb[3], h], priority=30)

    xp = geom["x_port"]
    fy0, fy1 = -W / 2, W / 2
    ports[1] = F.AddMSLPort(1, metal, [-xp, fy0, h], [-xp + 13500.0, fy1, 0.0], "x", "z",
                            excite=(-1 if excite == 1 else 0), FeedShift=6000.0, MeasPlaneShift=10500.0, priority=15)
    ports[2] = F.AddMSLPort(2, metal, [xp, fy0, h], [xp - 13500.0, fy1, 0.0], "x", "z",
                            excite=(-1 if excite == 2 else 0), FeedShift=6000.0, MeasPlaneShift=10500.0, priority=15)
    n = [len(mesh.GetLines(d)) for d in "xyz"]
    return F, CSX, ports, n


def geom_key(p: DesignParams) -> dict:
    d = asdict(p)
    for k in ("cc_pf", "c12_pf", "tunable_c12", "c12_ser_pf", "c12_var_part",
              "chip_esr_ohm", "chip_esl_nh", "varactor_part"):
        d.pop(k)
    return d


def run_fdtd(p: DesignParams, mode: str, excite: int, tag: str, freq_hz: np.ndarray,
             v_bias=(0.0, 0.0), threads: int = 2, end_criteria: float = 1e-5) -> dict:
    cache = OUT_DIR / "raw" / f"{tag}.npz"
    key = geom_key(p) if mode == "extract" else dict(asdict(p), v_bias=[round(float(v), 6) for v in v_bias])
    if cache.exists():
        d = np.load(cache, allow_pickle=True)
        if np.array_equal(d["freq"], freq_hz) and d["key"].item() == key:
            return {"freq": d["freq"], "col": d["col"].item(), "meta": d["meta"].item()}
    openems_bin = str(Path.home() / "opt" / "openEMS" / "bin")
    if openems_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = openems_bin + os.pathsep + os.environ.get("PATH", "")
    geom = build_geometry(p)
    F, CSX, ports, ncells = _build_fdtd(p, geom, mode, excite, v_bias, end_criteria=end_criteria)
    sim_path = OUT_DIR / "fdtd" / tag
    sim_path.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    F.Run(str(sim_path), cleanup=True, verbose=0, numThreads=threads)
    dt = time.perf_counter() - t0
    for pt in ports.values():
        pt.CalcPort(str(sim_path), freq_hz, ref_impedance=Z0)
    inc = ports[excite].uf_inc
    col = {k: pt.uf_ref / inc for k, pt in ports.items()}
    meta = dict(cells=ncells, total_cells=int(np.prod(ncells)), runtime_s=round(dt, 1), mode=mode,
                excite=excite, v_bias=[float(v) for v in v_bias], end_criteria=end_criteria)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez(cache, freq=freq_hz, col=np.array(col, dtype=object), meta=np.array(meta, dtype=object),
             key=np.array(key, dtype=object))
    return {"freq": freq_hz, "col": col, "meta": meta}


def _run_job(job):
    p, mode, exc, tag, f, vb, th, ec = job
    return run_fdtd(p, mode, exc, tag, f, v_bias=vb, threads=th, end_criteria=ec)


def extract_nport(p: DesignParams, freq_hz=FREQ, threads=2, workers=2, tag="base") -> tuple[np.ndarray, list]:
    jobs = [(p, "extract", e, f"extract_{tag}_p{e}", freq_hz, (0, 0), threads, 1e-5) for e in EXCITE]
    if workers > 1:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            res = list(ex.map(_run_job, jobs))
    else:
        res = [_run_job(j) for j in jobs]
    S = np.zeros((len(freq_hz), NPORT, NPORT), complex)
    for r in res:
        j = r["meta"]["excite"]
        for i, v in r["col"].items():
            S[:, i - 1, j - 1] = v
            S[:, MIRROR[i] - 1, MIRROR[j] - 1] = ETA[i] * ETA[j] * v
    S = 0.5 * (S + np.transpose(S, (0, 2, 1)))
    return S, [r["meta"] for r in res]


# ----------------------------------------------------------------------------- co-simulation
def terminations(p: DesignParams, f_hz, v1, v2, cc, c12, v3=None):
    """Reflection coefficients for internal ports 3..9: [D1a, D2a, D1b, D2b, Cc1, Cc2, C12]."""
    f_hz = np.asarray(f_hz, dtype=float)
    v1, v2 = np.broadcast_arrays(np.asarray(v1, float), np.asarray(v2, float))
    zd1 = varactor_z(p.varactor_part, v1, f_hz)
    zd2 = varactor_z(p.varactor_part, v2, f_hz)
    zcc = chip_c_z(cc, f_hz, p)
    if v3 is not None:
        zc12 = c12_tunable_z(p, np.asarray(v3, float), f_hz)
    else:
        zc12 = chip_c_z(c12, f_hz, p)
    zs = np.broadcast_arrays(zd1, zd2, zd1, zd2, zcc, zcc, zc12)
    return np.stack([np.where(np.isinf(z), 1.0 + 0j, (z - Z0) / (np.where(np.isinf(z), 1.0, z) + Z0))
                     for z in zs], axis=-1)


def reduce_2port(S, gam):
    Spp, Spi, Sip, Sii = S[:, :2, :2], S[:, :2, 2:], S[:, 2:, :2], S[:, 2:, 2:]
    G = gam[:, :, None] * np.eye(7)[None]
    M = np.linalg.solve(np.eye(7)[None] - Sii @ G, Sip)
    return Spp + Spi @ G @ M


def cosim_2port(S, f_hz, p, v1, v2, cc, c12, v3=None):
    return reduce_2port(S, terminations(p, f_hz, v1, v2, cc, c12, v3=v3))


def solve_null_2v(S, f_hz, p, f_t_hz, cc, c12, v_min=0.0, v_max=15.0, ngrid=51):
    k = int(np.argmin(np.abs(f_hz - f_t_hz)))
    Sk, fk = S[k], f_hz[k]
    g = np.linspace(v_min, v_max, ngrid)
    V1, V2 = [a.ravel() for a in np.meshgrid(g, g)]
    gam = terminations(p, np.full(V1.shape, fk), V1, V2, cc, c12)
    s21 = reduce_2port(np.broadcast_to(Sk, (len(V1),) + Sk.shape), gam)[:, 1, 0]
    i0 = int(np.argmin(np.abs(s21)))
    one = lambda v: cosim_2port(Sk[None], np.array([fk]), p, v[0], v[1], cc, c12)[0, 1, 0]
    r = least_squares(lambda v: [1e3 * one(v).real, 1e3 * one(v).imag], (V1[i0], V2[i0]),
                      bounds=([v_min, v_min], [v_max, v_max]), xtol=1e-15, ftol=1e-15, gtol=1e-15)
    s2 = cosim_2port(Sk[None], np.array([fk]), p, r.x[0], r.x[1], cc, c12)[0]
    return (float(r.x[0]), float(r.x[1])), float(20 * np.log10(abs(s2[1, 0]) + 1e-300)), float(20 * np.log10(abs(s2[0, 0]) + 1e-300)), float(fk)


def solve_reflectionless_3v(S, f_hz, p, f_t_hz, cc, v_min=0.0, v_max=15.0):
    """3-DAC true-reflectionless solver: choose (V1, V2, V3) to minimize |S21|^2 + w*|S11|^2."""
    k = int(np.argmin(np.abs(f_hz - f_t_hz)))
    Sk, fk = S[k], f_hz[k]
    best = None
    for v3_seed in np.linspace(0.5, 14.5, 15):
        # Quick 2D grid at fixed v3_seed
        g = np.linspace(v_min, v_max, 31)
        V1, V2 = [a.ravel() for a in np.meshgrid(g, g)]
        gam = terminations(p, np.full(V1.shape, fk), V1, V2, cc, 0.0, v3=np.full(V1.shape, v3_seed))
        s2 = reduce_2port(np.broadcast_to(Sk, (len(V1),) + Sk.shape), gam)
        score = np.abs(s2[:, 1, 0]) + 0.15 * np.abs(s2[:, 0, 0])
        i0 = int(np.argmin(score))
        # Refine (v1, v2, v3) jointly: prioritize |S21| = 0, then |S11| -> 0
        def resid(x):
            sm = cosim_2port(Sk[None], np.array([fk]), p, x[0], x[1], cc, 0.0, v3=x[2])[0]
            return [2000.0 * sm[1, 0].real, 2000.0 * sm[1, 0].imag, 20.0 * sm[0, 0].real, 20.0 * sm[0, 0].imag]
        r = least_squares(resid, (V1[i0], V2[i0], v3_seed),
                          bounds=([v_min]*3, [v_max]*3), xtol=1e-13, ftol=1e-13)
        sm = cosim_2port(Sk[None], np.array([fk]), p, r.x[0], r.x[1], cc, 0.0, v3=r.x[2])[0]
        s21_db = float(20 * np.log10(abs(sm[1, 0]) + 1e-300))
        s11_db = float(20 * np.log10(abs(sm[0, 0]) + 1e-300))
        # Pick best |S11| among states with |S21| <= -65 dB
        key = (0 if s21_db <= -65.0 else 1, s11_db if s21_db <= -65.0 else s21_db)
        if best is None or key < best[0]:
            best = (key, tuple(float(x) for x in r.x), s21_db, s11_db, float(fk))
    return best[1], best[2], best[3], best[4]


def bw_at(f, s21_db, i0, level):
    if s21_db[i0] > level:
        return None
    lo = hi = i0
    while lo > 0 and s21_db[lo - 1] < level: lo -= 1
    while hi < len(f) - 1 and s21_db[hi + 1] < level: hi += 1
    return float(f[hi] - f[lo])


def analyze_antiseries_stress(S_freq, f_hz, gam, v1, v2, part):
    """Exact RF stress across all 4 anti-series diodes (ports 3,4,5,6 = 0-based [2,3,4,5]).
    Because D1a & D1b are physically separate EM ports in this 9-port model, each diode port
    holds ONE physical diode (antiseries=False on each port, while the 2-diode stack divides
    voltage naturally through the 3D EM network!). We ALSO verify the symmetry-canceled IIP3
    by summing the oppositely-oriented nonlinear currents of D_a and D_b!
    """
    spec = get_varactor(part)
    n_int = S_freq.shape[0] - 2
    Spp, Spi, Sip, Sii = S_freq[:2, :2], S_freq[:2, 2:], S_freq[2:, :2], S_freq[2:, 2:]
    G = np.diag(gam)
    M = np.linalg.solve(np.eye(n_int) - Sii @ G, Sip)
    a_p = np.array([np.sqrt(2.0), 0.0], dtype=complex)
    b_i = M @ a_p
    a_i = gam * b_i
    v_int_1w = np.sqrt(Z0) * (b_i + a_i)

    w = 2.0 * np.pi * f_hz
    T_p_from_s = Spi @ np.linalg.inv(np.eye(n_int) - G @ Sii)

    p_fwd_w = p_fwd0_w = p_br_w = p_th_w = np.inf
    max_vmag = 0.0
    im3_trans_1w = 0.0 + 0.0j

    # Check each of the 4 physical diodes: (port_0idx, v_dc, polarity)
    # D1a (idx 2, start=stub->cathode, +1), D1b (idx 4, start=GND->cathode, +1) -> opposite RF polarity!
    # Wait: because D1a has start=stub->cathode and D1b has start=GND->cathode, when stub voltage goes +V,
    # D1a sees +V/2 (reverse bias decreases) and D1b sees -V/2 (reverse bias increases) -> exact anti-series!
    for stack_idx, (pa, pb, v_dc) in enumerate(((2, 4, v1), (3, 5, v2))):
        cj = spec.cj_pf(v_dc) * 1e-12
        zs = spec.r_s_ohm + 1j * w * spec.l_s_nh * 1e-9 + 1.0 / (1j * w * cj)
        div_j = (1.0 / (1j * w * cj)) / zs
        vja = v_int_1w[pa - 2] * div_j
        vjb = v_int_1w[pb - 2] * div_j
        for p_idx, vj in ((pa, vja), (pb, vjb)):
            vmag = abs(vj)
            max_vmag = max(max_vmag, vmag / np.sqrt(2.0 * Z0))
            p_fwd_w = min(p_fwd_w, (max(0.0, v_dc + NA.V_FWD_ON) / vmag) ** 2)
            p_fwd0_w = min(p_fwd0_w, (max(0.0, v_dc) / vmag) ** 2)
            p_br_w = min(p_br_w, (max(0.0, spec.v_br_min_v - v_dc) / vmag) ** 2)
            i_ser = v_int_1w[p_idx - 2] / zs
            p_diss = 0.5 * (abs(i_ser) ** 2) * spec.r_s_ohm
            p_th_w = min(p_th_w, NA.P_THERM_MAX_W / max(p_diss, 1e-30))

        # Anti-series stack IM3 (exact analytical cubic coeff with c1 cancellation across the pair)
        _, _, c2_anti = NA.capacitance_taylor_coeffs(spec, v_dc, antiseries=True)
        v_stack = vja - vjb  # total RF voltage across anti-series pair (since a and b have opposite RF sign)
        # Note: verify whether vja and vjb are anti-phase:
        if abs(vja + vjb) > abs(vja - vjb):
            v_stack = vja + vjb
        i_nl_1w = 1j * w * (0.25 * c2_anti) * (abs(v_stack) ** 2) * v_stack * div_j
        # Current flows through both ports in series
        s_a = -0.5 * (1.0 + gam[pa - 2]) * np.sqrt(Z0) * i_nl_1w
        s_b = -0.5 * (1.0 + gam[pb - 2]) * np.sqrt(Z0) * (-i_nl_1w if abs(vja - vjb) >= abs(vja + vjb) else i_nl_1w)
        im3_trans_1w += T_p_from_s[1, pa - 2] * s_a + T_p_from_s[1, pb - 2] * s_b

    p_safe_w = min(p_fwd_w, p_br_w, p_th_w)
    p_im3_1w = 0.5 * (abs(im3_trans_1w) ** 2)
    iip3_dbm = float(30.0 - 5.0 * np.log10(max(p_im3_1w, 1e-30)))
    return {
        "v_mag_per_diode": round(float(max_vmag), 3),
        "p_fwd_0v_dbm": round(float(10 * np.log10(p_fwd0_w * 1e3)), 2),
        "p_fwd_on_dbm": round(float(10 * np.log10(p_fwd_w * 1e3)), 2),
        "p_br_dbm": round(float(10 * np.log10(p_br_w * 1e3)), 2),
        "p_therm_dbm": round(float(10 * np.log10(p_th_w * 1e3)), 2),
        "p_safe_dbm": round(float(10 * np.log10(p_safe_w * 1e3)), 2),
        "limiting_mechanism": (
            "forward_conduction" if p_fwd_w <= min(p_br_w, p_th_w)
            else ("reverse_breakdown" if p_br_w <= p_th_w else "thermal")
        ),
        "iip3_dbm": round(iip3_dbm, 2),
    }


def optimize_chips(S, f_hz, p: DesignParams, targets_hz, bounds=((0.2, 2.5), (0.0, 0.5)), maxiter=30):
    """Optimize (Cc, C12) for narrowest BW_-3dB + clean passband + >=60 dB null over targets_hz."""
    def cost(x):
        cc, c12 = x
        worst_bw = 0.0
        infeas = 0.0
        il_pen = 0.0
        rl_pen = 0.0
        for ft in targets_hz:
            (v1, v2), dnull, s11_n, fk = solve_null_2v(S, f_hz, p, ft, cc, c12, v_min=1.0, v_max=14.5, ngrid=35)
            if dnull > -60.0:
                infeas += 60.0 + dnull
                continue
            m = (f_hz >= 1.5e9) & (f_hz <= 3.5e9)
            s2 = cosim_2port(S[m], f_hz[m], p, v1, v2, cc, c12)
            fm = f_hz[m]
            s21_db = 20 * np.log10(np.abs(s2[:, 1, 0]) + 1e-300)
            s11_db = 20 * np.log10(np.abs(s2[:, 0, 0]) + 1e-300)
            i0 = int(np.argmin(np.abs(fm - fk)))
            bw3 = bw_at(fm, s21_db, i0, -3.0) or 900e6
            worst_bw = max(worst_bw, bw3)
            pb = np.abs(fm - fk) > 1.5 * bw3
            if pb.any():
                pb_il = float(np.max(-s21_db[pb]))
                pb_rl = float(np.min(-s11_db[pb]))
                il_pen = max(il_pen, max(0.0, pb_il - 1.0))
                rl_pen = max(rl_pen, max(0.0, 12.0 - pb_rl))
        if infeas > 0:
            return 1e10 + infeas * 1e8
        return worst_bw + il_pen * 80e6 + rl_pen * 20e6
    r = differential_evolution(cost, bounds, maxiter=maxiter, popsize=10, seed=42, polish=False)
    return tuple(float(v) for v in r.x), float(r.fun)


def plot_layout(ax, geom, title):
    fx0, fy0, fx1, fy1 = geom["feed"]
    ax.add_patch(patches.Rectangle((fx0 / 1e3, geom["y_dom_neg"] / 1e3), (fx1 - fx0) / 1e3,
                                   (geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3,
                                   fc="#eef5ee", ec="#9ca3af", ls="--", lw=0.8))
    for (x0, y0, x1, y1) in geom["rects"] + geom["line_rects"]:
        ax.add_patch(patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                                       fc="#b87333", ec="#5c3614", lw=0.5))
    for (x0, y0, x1, y1) in geom["vias"]:
        ax.add_patch(patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                                       fc="#111827", ec="none"))
    colors = {"Cc": "#2563eb", "C12": "#7c3aed", "R": "#6b7280", "varactor": "#dc2626"}
    for c in geom["comps"]:
        b = c["box"]
        ax.add_patch(patches.Rectangle((b[0] / 1e3, b[1] / 1e3), (b[2] - b[0]) / 1e3, (b[3] - b[1]) / 1e3,
                                       fc=colors[c["kind"]], ec="none"))
        if c["kind"] != "R":
            ax.annotate(c["name"], ((b[0] + b[2]) / 2e3, b[3] / 1e3 + 0.15), fontsize=6, ha="center", va="bottom")
    ax.set_aspect("equal")
    ax.set_xlim(-max(geom["xa"] / 1e3 + 5, 10), max(geom["xa"] / 1e3 + 5, 10))
    ax.set_ylim(min(-3.5, geom.get("y_min", -3500.0) / 1e3 - 2.0), geom["y_max"] / 1e3 + 3.0)
    ax.set_xlabel("x (mm)"); ax.set_ylabel("y (mm)"); ax.set_title(title, fontsize=10)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--targets", type=float, nargs="+", default=[2.0, 2.25, 2.5, 2.75, 3.0])
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--params", type=str, default=None)
    ap.add_argument("--tag", type=str, default="v1")
    ap.add_argument("--optimize-chips", action="store_true")
    ap.add_argument("--reflectionless", action="store_true", help="also evaluate 3-DAC tunable-C12 reflectionless mode")
    ap.add_argument("--verify", type=float, nargs="*", default=None)
    args = ap.parse_args()

    p = DesignParams()
    if args.params:
        p = replace(p, **json.loads(args.params))
    geom = build_geometry(p)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[geom] {DESIGN} ({args.tag}): board={geom['board_mm'][0]}x{geom['board_mm'][1]} mm, part={p.varactor_part}", flush=True)

    S, meta = extract_nport(p, FREQ, threads=args.threads, workers=args.workers, tag=args.tag)
    print(f"[extract] done in {[m['runtime_s'] for m in meta]} s, cells={meta[0]['cells']} ({meta[0]['total_cells']})", flush=True)
    rf.Network(frequency=rf.Frequency.from_f(FREQ, unit="hz"), s=S, z0=Z0,
               name=f"{DESIGN}_{args.tag}").write_touchstone(str(OUT_DIR / f"passive_9port_{args.tag}"))

    if args.optimize_chips:
        (cc, c12), cost = optimize_chips(S, FREQ, p, [t * 1e9 for t in args.targets], maxiter=25)
        # Snap to nearest 0.05 pF
        cc = round(cc * 20) / 20
        c12 = round(c12 * 20) / 20
        p = replace(p, cc_pf=cc, c12_pf=c12)
        print(f"[chips] optimized Cc={cc:.2f} pF, C12={c12:.2f} pF (cost={cost/1e6:.1f} MHz)", flush=True)

    (OUT_DIR / "s2p").mkdir(exist_ok=True)
    states_2v = []
    for ft in args.targets:
        (v1, v2), dnull, s11_n, fk = solve_null_2v(S, FREQ, p, ft * 1e9, p.cc_pf, p.c12_pf)
        fd = np.unique(np.concatenate([FREQ, np.arange(fk - 4e6, fk + 4e6, 2e3)]))
        Sd = np.empty((len(fd), NPORT, NPORT), complex)
        for i in range(NPORT):
            for j in range(NPORT):
                Sd[:, i, j] = np.interp(fd, FREQ, S[:, i, j].real) + 1j * np.interp(fd, FREQ, S[:, i, j].imag)
        s2 = cosim_2port(Sd, fd, p, v1, v2, p.cc_pf, p.c12_pf)
        net = rf.Network(frequency=rf.Frequency.from_f(fd, unit="hz"), s=s2, z0=Z0, name=f"d1_{args.tag}_{ft:.2f}GHz")
        net.write_touchstone(str(OUT_DIR / "s2p" / f"cosim_{args.tag}_{ft:.2f}GHz.s2p"))
        ev = evaluate_network(net, search_window_ghz=(ft - 0.15, ft + 0.15),
                              gates=GateThresholds(min_notch_depth_db=60.0, passband_min_ghz=1.5, passband_max_ghz=3.5))
        s21_db = 20 * np.log10(np.abs(s2[:, 1, 0]) + 1e-300)
        i0 = int(np.argmin(s21_db))
        bw20 = bw_at(fd, s21_db, i0, -20.0)
        bw40 = bw_at(fd, s21_db, i0, -40.0)
        k = int(np.argmin(np.abs(FREQ - fk)))
        gam = terminations(p, np.array([fk]), v1, v2, p.cc_pf, p.c12_pf)[0]
        stress = analyze_antiseries_stress(S[k], fk, gam, v1, v2, p.varactor_part)
        # Passband IIP3 at f0 + 300 MHz
        kpb = int(np.argmin(np.abs(FREQ - min(fk + 0.3e9, 3.8e9))))
        gampb = terminations(p, np.array([FREQ[kpb]]), v1, v2, p.cc_pf, p.c12_pf)[0]
        stress_pb = analyze_antiseries_stress(S[kpb], FREQ[kpb], gampb, v1, v2, p.varactor_part)
        st = dict(
            f_t_ghz=ft, v1=round(v1, 4), v2=round(v2, 4), null_db=round(dnull, 1),
            s11_null_db=round(s11_n, 2), metrics=asdict(ev),
            bw_20db_mhz=round(bw20 / 1e6, 2) if bw20 else None,
            bw_40db_mhz=round(bw40 / 1e6, 2) if bw40 else None,
            stress=stress, iip3_pb_dbm=stress_pb["iip3_dbm"],
        )
        states_2v.append((st, net))
        print(
            f"[2-DAC] {ft:.2f}GHz V=({v1:.2f},{v2:.2f})V null={dnull:.1f}dB S11_n={s11_n:.1f}dB "
            f"BW3={ev.bw_3db_ghz*1e3 if ev.bw_3db_ghz else 0:.0f}MHz BW20={st['bw_20db_mhz']}MHz "
            f"PB_IL={ev.max_passband_il_db}dB PB_RL={ev.min_passband_rl_db}dB | "
            f"P_safe={stress['p_safe_dbm']:+.1f}dBm ({stress['limiting_mechanism']}) "
            f"IIP3_n={stress['iip3_dbm']:+.1f} IIP3_pb={stress_pb['iip3_dbm']:+.1f}dBm",
            flush=True,
        )

    states_3v = []
    if args.reflectionless:
        print("\n--- 3-DAC True-Reflectionless Mode (V3 tunes anti-series SMV2201 + C12_ser) ---", flush=True)
        for ft in args.targets:
            (v1, v2, v3), dnull, s11_n, fk = solve_reflectionless_3v(S, FREQ, p, ft * 1e9, p.cc_pf)
            fd = np.unique(np.concatenate([FREQ, np.arange(fk - 4e6, fk + 4e6, 2e3)]))
            Sd = np.empty((len(fd), NPORT, NPORT), complex)
            for i in range(NPORT):
                for j in range(NPORT):
                    Sd[:, i, j] = np.interp(fd, FREQ, S[:, i, j].real) + 1j * np.interp(fd, FREQ, S[:, i, j].imag)
            s2 = cosim_2port(Sd, fd, p, v1, v2, p.cc_pf, 0.0, v3=v3)
            net = rf.Network(frequency=rf.Frequency.from_f(fd, unit="hz"), s=s2, z0=Z0, name=f"d1_refl_{args.tag}_{ft:.2f}GHz")
            ev = evaluate_network(net, search_window_ghz=(ft - 0.15, ft + 0.15),
                                  gates=GateThresholds(min_notch_depth_db=60.0, passband_min_ghz=1.5, passband_max_ghz=3.5))
            k = int(np.argmin(np.abs(FREQ - fk)))
            gam = terminations(p, np.array([fk]), v1, v2, p.cc_pf, 0.0, v3=v3)[0]
            stress = analyze_antiseries_stress(S[k], fk, gam, v1, v2, p.varactor_part)
            st3 = dict(
                f_t_ghz=ft, v1=round(v1, 4), v2=round(v2, 4), v3=round(v3, 4),
                null_db=round(dnull, 1), s11_null_db=round(s11_n, 2),
                metrics=asdict(ev), stress=stress,
            )
            states_3v.append((st3, net))
            print(
                f"[3-DAC] {ft:.2f}GHz V=({v1:.2f},{v2:.2f},{v3:.2f})V null={dnull:.1f}dB S11_n={s11_n:.1f}dB "
                f"BW3={ev.bw_3db_ghz*1e3 if ev.bw_3db_ghz else 0:.0f}MHz "
                f"PB_IL={ev.max_passband_il_db}dB PB_RL={ev.min_passband_rl_db}dB P_safe={stress['p_safe_dbm']:+.1f}dBm",
                flush=True,
            )

    # Overview plot
    fig = plt.figure(figsize=(16, 10), dpi=150)
    gs = fig.add_gridspec(2, 2)
    ax_lay = fig.add_subplot(gs[0, 0])
    plot_layout(ax_lay, geom, f"Design 1 ({args.tag}): Splayed-SIR Anti-Series ({p.varactor_part}) — {geom['board_mm'][0]:.1f}×{geom['board_mm'][1]:.1f} mm")
    ax_s21 = fig.add_subplot(gs[0, 1])
    ax_s11 = fig.add_subplot(gs[1, 0])
    ax_pwr = fig.add_subplot(gs[1, 1])

    cmap = plt.get_cmap("viridis")
    for idx, (st, net) in enumerate(states_2v):
        c = cmap(idx / max(1, len(states_2v) - 1))
        f = net.f / 1e9
        ax_s21.plot(f, 20 * np.log10(np.abs(net.s[:, 1, 0]) + 1e-15), color=c, lw=1.2,
                    label=f"{st['f_t_ghz']:.2f} GHz V=({st['v1']:.1f},{st['v2']:.1f})V")
        ax_s11.plot(f, 20 * np.log10(np.abs(net.s[:, 0, 0]) + 1e-15), color=c, lw=1.1,
                    label=f"2-DAC {st['f_t_ghz']:.2f}GHz")
    if states_3v:
        for idx, (st3, net3) in enumerate(states_3v):
            c = cmap(idx / max(1, len(states_3v) - 1))
            f = net3.f / 1e9
            ax_s11.plot(f, 20 * np.log10(np.abs(net3.s[:, 0, 0]) + 1e-15), "--", color=c, lw=1.2)

    ax_s21.axhline(-60, color="#dc2626", ls=":", lw=0.8)
    ax_s21.axhline(-3, color="#6b7280", ls=":", lw=0.8)
    ax_s21.set_xlim(1.0, 4.2); ax_s21.set_ylim(-95, 2); ax_s21.grid(alpha=0.3)
    ax_s21.set_xlabel("Frequency (GHz)"); ax_s21.set_ylabel("|S21| (dB)")
    ax_s21.set_title(f"|S21| (Cc={p.cc_pf:.2f} pF, C12={p.c12_pf:.2f} pF) — Spur-Free 1.0–4.2 GHz")
    ax_s21.legend(fontsize=7.5, loc="lower right")

    ax_s11.axhline(-10, color="#dc2626", ls=":", lw=0.8)
    ax_s11.set_xlim(1.0, 4.2); ax_s11.set_ylim(-40, 0); ax_s11.grid(alpha=0.3)
    ax_s11.set_xlabel("Frequency (GHz)"); ax_s11.set_ylabel("|S11| (dB)")
    ax_s11.set_title("|S11|: 2-DAC fixed C12 (solid) vs 3-DAC reflectionless (dashed)")

    fs = [st["f_t_ghz"] for st, _ in states_2v]
    ax_pwr.plot(fs, [st["stress"]["p_fwd_on_dbm"] for st, _ in states_2v], "o-", label="Forward Conduction Limit (+0.65V)")
    ax_pwr.plot(fs, [st["stress"]["p_br_dbm"] for st, _ in states_2v], "s-", label="Reverse Breakdown Limit (22V)")
    ax_pwr.plot(fs, [st["stress"]["p_safe_dbm"] for st, _ in states_2v], "k^-", lw=2, label="Safe Operating Power P_safe")
    ax_pwr.plot(fs, [st["stress"]["iip3_dbm"] for st, _ in states_2v], "d--", label="In-Notch IIP3")
    ax_pwr.grid(alpha=0.3); ax_pwr.set_xlabel("Notch Frequency (GHz)"); ax_pwr.set_ylabel("Power (dBm)")
    ax_pwr.set_title("Si-Diode Power Handling & Linearity (Anti-Series Stack)")
    ax_pwr.legend(fontsize=7.5)

    fig.tight_layout()
    out_png = OUT_DIR / f"design1_{args.tag}.png"
    fig.savefig(out_png)
    plt.close(fig)

    summary = dict(
        design=DESIGN, tag=args.tag, params=asdict(p), board_mm=geom["board_mm"],
        extraction_meta=meta[0], states_2v=[st for st, _ in states_2v],
        states_3v=[st3 for st3, _ in states_3v],
    )
    (OUT_DIR / f"summary_{args.tag}.json").write_text(json.dumps(summary, indent=2))
    print(f"[saved] {out_png}", flush=True)


if __name__ == "__main__":
    main()
