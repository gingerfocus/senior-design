"""Six-part absorptive notch on 59-mil Isola FR408: 2 varactors, 2 capacitors, 2 bias resistors, everything else printed.

Right half of the board (the left half is its mirror image):

              GND vias
             ┌───┐
             │   │  grounded stub (the inductor)
     gap     │   │
   ─┤ ├──────┤   │                  GND
   finger    └─D─┘        Rb→Vbias   Cs
             ══╧════════════╧═════════╧══   floating island, edge-coupled to the line
   ═══════════════════════════════════════  unbroken 50-ohm line

Why it needs so few parts (background: docs/six-part-notch.md):
  * The resonator is the loop ground - stub - varactor - island - Cs - ground. The LINE COUPLES TO THE ISLAND, not to the
    stub. The island voltage is set by the fixed capacitor Cs, so the coupled power follows the resonator current and the
    notch width stays almost constant while the varactor tunes. A stub coupled directly widens roughly as f^2 to f^4,
    which other designs correct with extra chip inductors.
  * The same Cs dilutes the varactor loss, blocks DC and closes the RF loop.
  * The coupling that cancels the through signal is a printed gap between the two stubs.
  * The null is set by the two bias voltages, so it needs no trimming part.

Loss model is the one of designs/hybrid-tuned-notch (rough copper, FR408 loss, chip ESR, varactor Rs), so the numbers of
both designs compare directly.

Workflow (cached in sim/out/six-part-notch/):
  EXTRACT  varactors and Cs become 50-ohm lumped ports -> 6-port S-matrix, 3 runs thanks to mirror symmetry
  CO-SIM   terminate the ports with component models; bias voltages from the closed-form null condition
  VERIFY   pure full-wave runs with lumped RLC parts, then space-mapped bias correction
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import itertools
import json
import os
import shutil
import sys
import time
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[2]
if str(SIM_ROOT) not in sys.path:
    sys.path.insert(0, str(SIM_ROOT))

import numpy as np
import skrf as rf
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.optimize import least_squares

from constraints import (
    CT_TABLE_PF,
    CT_TABLE_V,
    FEED_W50_UM,
    SUBSTRATE_ER,
    SUBSTRATE_H_UM,
    SUBSTRATE_MATERIAL,
    SUBSTRATE_TAND,
    TARGET_F_CENTER_GHZ,
    check_board_size,
    get_varactor,
)
from evaluate import GateThresholds, evaluate_network
from nonlinear_analysis import analyze_port_rf_stress

DESIGN = "six-part-notch"
OUT_DIR = SIM_ROOT / "out" / DESIGN
Z0 = 50.0
W50 = FEED_W50_UM
FREQ = np.round(np.arange(1.0e9, 6.0e9 + 1, 2.0e6), 1)
FG = np.round(np.arange(1.5e9, 3.5e9 + 1, 4e6), 1)  # co-sim grid: the passband window
# Effective strip conductivity: Rs x1.3 for foil roughness and x1.3 for the ground-plane share of the
# loss (the FDTD ground is a lossless PEC boundary): 5.8e7 / (1.3*1.3)^2.
SIGMA_EFF = 2.0e7
V_LO, V_HI = 1.0, 14.5  # solver limits inside the project's 0-15 V range
COMPS = ("D", "Cs")     # component ports of one resonator, in port order
P12 = 3 + 2 * len(COMPS)  # number of the optional centre-gap port


@dataclass(frozen=True)
class DesignParams:
    # --- copper (mm); EM-optimized (explore.py, then the printed-gap stage) ---
    g_mm: float = 0.35       # line-to-island gap
    xa_mm: float = 1.3       # inner end of the island from the board centre
    lc_mm: float = 12.5      # island length along the line
    w1_mm: float = 0.7       # island width
    dd_mm: float = 0.3       # varactor and stub position from the island's inner end
    wa_mm: float = 1.1       # stub, lower part: width and length
    a1_mm: float = 3.2
    wb_mm: float = 1.4       # stub, upper part: width and length; its far end is grounded
    a2_mm: float = 3.1
    wl_mm: float = 1.84      # width of the through line beside the islands (3.24 = plain 50-ohm line); cut from the far edge
    bend: int = 1            # 0: upper part continues straight up, 1: it turns outward, parallel to the line
    g12_mm: float = 0.4      # printed gap between the two centre fingers
    th_mm: float = 4.4       # finger T-head height
    c12_on: int = 0          # where the printed coupling sits: 0 between the stub tops, 1 between the islands' inner ends
    c12_ff: float = -1.0     # design aid: >= 0 puts a port across a 0.4 mm gap and adds this much ideal C there (explore.py)
    # --- parts ---
    varactor_part: str = "SMV2202-040LF"
    cs_pf: float = 1.1
    # --- mesh: results on 360 um / 6 layers (checked against 250 um / 8); explore.py searches on 720 um / 4 ---
    res_um: float = 360.0
    nz: int = 6
    sigma: float = SIGMA_EFF


GEOM_FIELDS = ("g_mm", "xa_mm", "lc_mm", "w1_mm", "dd_mm", "wa_mm", "a1_mm", "wb_mm", "a2_mm", "wl_mm", "bend", "g12_mm", "th_mm", "c12_on",
               "res_um", "nz", "sigma")

# ------------------------------------------------------------------------------- component models
L_CHIP = 0.2e-9
R_BIAS, C_RBIAS = 100e3, 0.04e-12  # 0402 thick-film resistor with its end-to-end capacitance


def cap_esr(c_f, f):
    """0402 high-Q C0G ESR: 0.16 ohm at 2.5 GHz (Johanson S-series chart), higher below 1 pF."""
    return 0.16 * max(1.0, 1e-12 / c_f) ** 0.3 * np.sqrt(np.asarray(f) / 2.5e9)


def y_cap(c_pf, f):
    w, c = 2 * np.pi * f, c_pf * 1e-12
    return 1 / (cap_esr(c, f) + 1j * w * L_CHIP + 1 / (1j * w * c))


CJ_MODEL = "spice"  # "table": Cj(V) from the datasheet's typical C_T table (Table 3) instead of the SPICE fit


@lru_cache(maxsize=None)
def _cj_table(part):
    """Typical Cj(V) of the datasheet table, monotone interpolation of log(C_T - Cp)."""
    s = get_varactor(part)
    return PchipInterpolator(CT_TABLE_V, np.log(np.array(CT_TABLE_PF[part]) - s.c_p_pf))


def cj_pf(part, v, scale=1.0, model=None):
    s = get_varactor(part)
    if (model or CJ_MODEL) == "table":
        return scale * np.exp(_cj_table(part)(np.asarray(v, float)))
    return scale * s.c_j0_pf / (1 + np.asarray(v) / s.v_j_v) ** s.m


def y_varactor(part, v, f, scale=1.0):
    """Skyworks SPICE model (Rs + jwLs + 1/jwCj(V)) || jwCp; scale multiplies Cj for tolerance studies."""
    s = get_varactor(part)
    w = 2 * np.pi * f
    cj = cj_pf(part, v, scale) * 1e-12
    return 1 / (s.r_s_ohm + 1j * w * s.l_s_nh * 1e-9 + 1 / (1j * w * cj)) + 1j * w * s.c_p_pf * 1e-12


# ------------------------------------------------------------------------------- geometry (um)
def _s(v, grid=10.0):
    return round(v / grid) * grid


def _via_row(x0, x1, y0, y1, along):
    """0.5 mm square plated vias on 0.8 mm pitch, centred in the box."""
    lo, hi = (x0, x1) if along == "x" else (y0, y1)
    n = max(1, int((hi - lo - 200 + 300) // 800))
    start = _s((lo + hi) / 2 - (n * 800 - 300) / 2, 100)  # stay on the 0.1 mm grid: no mesh slivers
    out = []
    for i in range(n):
        a = start + 800 * i
        out.append((a, y0, a + 500, y1) if along == "x" else (x0, a, x1, a + 500))
    return out


def _resonator(p: DesignParams):
    """Right-hand resonator: copper, vias and component boxes."""
    k = 1e3
    xa, lc, w1 = p.xa_mm * k, p.lc_mm * k, p.w1_mm * k
    wa, a1, wb, a2 = p.wa_mm * k, p.a1_mm * k, p.wb_mm * k, p.a2_mm * k
    g, pad, gnd = 500.0, 600.0, 1000.0                     # 0402 gap, pad, ground pad
    y0 = W50 / 2 + p.g_mm * k
    y1 = y0 + w1                                           # top of the island
    ys = y1 + g                                            # bottom of the stub
    xd = xa + p.dd_mm * k                                  # inner edge of varactor and stub
    xe = xa + lc                                           # outer end of the island
    R, V, C = [(xa, y0, xe, y1)], [], []
    R.append((xd, ys, xd + wa, ys + a1))
    if p.bend:
        R.append((xd + wa, ys + a1 - wb, xd + wa + a2, ys + a1))
        V += _via_row(xd + wa + a2 - 700, xd + wa + a2 - 200, ys + a1 - wb, ys + a1, "y")
        y_top, x_out = ys + a1, xd + wa + a2
        if wb > a1:
            raise ValueError("bent arm taller than the stub")
    else:
        R.append((xd, ys + a1, xd + wb, ys + a1 + a2))
        V += _via_row(xd, xd + wb, ys + a1 + a2 - 700, ys + a1 + a2 - 200, "x")
        y_top, x_out = ys + a1 + a2, xd + max(wa, wb)
    hg = p.g12_mm * k / 2
    if p.c12_on:                                           # coupling between the islands' inner ends
        yf = y1 - 300
        if p.c12_ff >= 0:
            hg = 200.0
        if xa < hg + 300 and p.c12_ff < 0:
            raise ValueError("islands too close for the centre fingers")
        if hg < xa:
            R.append((hg, yf, xa, y1))                     # finger toward the mirror twin
        if p.c12_ff < 0 and p.th_mm * k > 300:
            if xd < hg + 300 + 200:
                raise ValueError("T-head too close to the varactor")
            R.append((hg, yf, hg + 300, yf + p.th_mm * k))  # T-head at the centre gap, rising away from the line
    elif p.c12_ff >= 0:                                    # port in place of the T-heads
        if xd < 200:
            raise ValueError("no room for the centre-gap port")
        hg = 200.0
        if hg < xd:
            R.append((hg, ys, xd, ys + 300))
    elif hg + 300 < xd:
        R.append((hg, ys, xd, ys + 300))                   # finger toward the mirror twin
        R.append((hg, ys, hg + 300, ys + p.th_mm * k))     # T-head at the centre gap
    elif hg < xd:
        R.append((hg, ys, xd, ys + p.th_mm * k))
    elif abs(hg - xd) > 1:
        raise ValueError("centre gap wider than the stub spacing")

    def comp(name, kind, axis, box, start, stop):
        C.append(dict(name=name, kind=kind, axis=axis, box=box, start=start, stop=stop))

    comp("D", "varactor", "y", (xd, y1, xd + pad, ys), y1, ys)
    comp("Cs", "C", "y", (xe - pad, y1, xe, ys), y1, ys)
    R.append((xe - pad - 200, ys, xe + 200, ys + gnd))
    V.append((xe - pad, ys + 200, xe, ys + 700))
    xr = xe - 2 * pad - 1000                               # bias resistor, 1 mm inward of Cs
    comp("Rb", "R", "y", (xr, y1, xr + pad, ys), y1, ys)
    R.append((xr, ys, xr + pad, ys + pad))                 # DC pad
    # --- clearances ---
    if xr < xd + pad + 300:
        raise ValueError("island too short for the three parts")
    if p.bend:
        if ys + a1 - wb < ys + gnd + 400 and x_out > xr - 400:
            raise ValueError("stub arm too close to the bias pad or the Cs ground pad")
        if xd + wa > xr - 400:
            raise ValueError("stub too wide for the bias pad")
    elif xd + wa > xr - 400 or (a1 < gnd + 400 and xd + wb > xr - 400):
        raise ValueError("stub too wide for the bias pad")
    return R, V, C


def build_geometry(p: DesignParams) -> dict:
    R, V, C = _resonator(p)
    rects, vias, comps = [], [], []

    def put(b, s):
        xs = sorted((_s(s * b[0]), _s(s * b[2])))
        return (xs[0], _s(min(b[1], b[3])), xs[1], _s(max(b[1], b[3])))

    for side, s in (("L", -1.0), ("R", 1.0)):
        rects += [put(r, s) for r in R]
        vias += [put(v, s) for v in V]
        comps += [dict(c, box=put(c["box"], s), start=_s(c["start"]), stop=_s(c["stop"]), side=side,
                       port=port_number(side, c["name"])) for c in C]
    if p.c12_ff >= 0:
        d = next(c for c in C if c["name"] == "D")
        ys = d["start"] - 300 if p.c12_on else d["stop"]
        comps.append(dict(name="C12", kind="gap", axis="x", box=(-200.0, _s(ys), 200.0, _s(ys + 300)), start=-200.0, stop=200.0,
                          side="", port=P12))
    x_struct = max(r[2] for r in rects)
    x_is, y_cut = max(r[2] for r in R[:1]), _s(W50 / 2 - p.wl_mm * 1e3)
    line = [(-x_struct - 1000, -W50 / 2, x_struct + 1000, W50 / 2)]
    if p.wl_mm * 1e3 < W50 - 1:
        line = [(-x_is, y_cut, x_is, W50 / 2), (x_is, -W50 / 2, x_struct + 1000, W50 / 2), (-x_struct - 1000, -W50 / 2, -x_is, W50 / 2)]
    line = [tuple(_s(v) for v in b) for b in line]
    y_top = max(r[3] for r in rects)
    x_port = _s(x_struct + 16500)
    g = dict(line=line, rects=rects, vias=vias, comps=comps, x_struct=_s(x_struct + 1000), x_port=x_port, y_top=y_top,
             y_lo=-12000.0, y_hi=_s(y_top + 12000),
             core_mm=(round(2 * x_struct / 1e3, 1), round((y_top + W50 / 2) / 1e3, 1)),
             board_mm=(round(2 * x_port / 1e3, 1), round((y_top + 4000 + 6000) / 1e3, 1)))
    check_board_size(*g["board_mm"])
    return g


def port_number(side, name):
    return None if name not in COMPS else 3 + (side == "R") * len(COMPS) + COMPS.index(name)


MIRROR = {1: 2, 2: 1, P12: P12, **{port_number(a, c): port_number(b, c) for a, b in ("LR", "RL") for c in COMPS}}
SIGN = {P12: -1}  # a port across the symmetry plane flips its polarity in the mirror


def n_ports(p):
    return P12 - (p.c12_ff < 0)


def excitations(p):
    """Ports to drive; the mirrored half of the S-matrix comes for free."""
    return (1, *(port_number("L", c) for c in COMPS), *((P12,) if p.c12_ff >= 0 else ()))


# ------------------------------------------------------------------------------- FDTD
def _mesh_lines(p, geom):
    y_cut = geom["line"][0][1]
    ys = {-W50 / 2, y_cut, (2 * y_cut + W50 / 2) / 3, (y_cut + W50) / 3, W50 / 2, geom["y_lo"], geom["y_hi"]}
    xs = set()
    for b in geom["rects"] + geom["vias"] + [c["box"] for c in geom["comps"]]:
        xs.update((abs(b[0]), abs(b[2])))
        ys.update((b[1], b[3]))
    ys.update((W50 / 2 + p.g_mm * 1e3 / 2,))
    xs.update((geom["x_struct"], geom["x_port"]))

    def thin(v):  # merge lines closer than 45 um; they only shorten the time step
        out = []
        for q in sorted(v):
            if not out or q - out[-1] > 45:
                out.append(q)
        return out

    xs = thin(xs)
    return sorted({v for q in xs for v in (q, -q)}), thin(ys)


def build_fdtd(p: DesignParams, geom, mode, excite, bias=None, end_criteria=1e-5, want_grid=False):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    from openEMS.physical_constants import EPS0

    h = SUBSTRATE_H_UM
    F = openEMS(NrTS=600000, EndCriteria=end_criteria)
    F.SetGaussExcite(3.5e9, 3.0e9)  # 0.5-6.5 GHz, no DC energy
    F.SetBoundaryCond(["PML_8", "PML_8", "PML_8", "PML_8", "PEC", "PML_8"])
    X = ContinuousStructure()
    F.SetCSX(X)
    m = X.GetGrid()
    m.SetDeltaUnit(1e-6)
    xs, ys = _mesh_lines(p, geom)
    m.AddLine("x", xs)
    m.AddLine("y", ys)
    for d in "xy":
        m.SmoothMeshLines(d, p.res_um, ratio=1.35)
    xl = np.asarray(m.GetLines("x"))
    half = xl[xl >= 0]
    m.SetLines("x", np.unique(np.round(np.r_[-half, half], 2)))  # exact mirror symmetry
    m.AddLine("z", np.linspace(0, h, p.nz + 1))
    m.AddLine("z", [12000.0])
    m.SmoothMeshLines("z", p.res_um, ratio=1.35)
    gx, gy = m.GetLines("x"), m.GetLines("y")
    if want_grid:
        return F, X, tuple(np.asarray(m.GetLines(d)) for d in "xyz")
    sub = X.AddMaterial("FR408", epsilon=SUBSTRATE_ER,
                        kappa=2 * np.pi * TARGET_F_CENTER_GHZ * 1e9 * EPS0 * SUBSTRATE_ER * SUBSTRATE_TAND)
    sub.AddBox([gx[0], gy[0], 0], [gx[-1], gy[-1], h], priority=1)
    pec = X.AddMetal("feed_pec")  # feeds run into the PML, where a conducting sheet is unstable
    cu = X.AddConductingSheet("copper", conductivity=p.sigma, thickness=35e-6) if p.sigma > 0 else pec
    for r in geom["rects"]:
        cu.AddBox([r[0], r[1], h], [r[2], r[3], h], priority=20)
    xst, xp = geom["x_struct"], geom["x_port"]
    for r in geom["line"]:
        cu.AddBox([r[0], r[1], h], [r[2], r[3], h], priority=20)
    for s in (-1, 1):
        pec.AddBox([s * xst, -W50 / 2, h], [s * xp, W50 / 2, h], priority=20)
    via = X.AddMetal("vias")
    for r in geom["vias"]:
        via.AddBox([r[0], r[1], 0], [r[2], r[3], h], priority=25)

    ports = {}
    for c in geom["comps"]:
        b = c["box"]
        a0, a1 = [b[0], b[1], h], [b[2], b[3], h]
        if c["kind"] == "R":
            X.AddLumpedElement(f"Rb{c['side']}", ny="y", caps=True, R=R_BIAS, C=C_RBIAS, LEtype=0).AddBox(a0, a1, priority=30)
        elif mode == "extract":
            ax = "xyz".index(c["axis"])
            a0[ax], a1[ax] = c["start"], c["stop"]
            ports[c["port"]] = F.AddLumpedPort(c["port"], Z0, a0, a1, c["axis"],
                                               excite=1 if excite == c["port"] else 0, priority=30)
            for i, (pos, _) in enumerate(port_lines(c, gx, gy)):
                q0, q1 = list(a0), list(a1)
                q0[1 - ax] = q1[1 - ax] = pos
                X.AddProbe(f"ue_{c['port']}_{i}", p_type=0, weight=-1).AddBox(q0, q1)
        else:
            _add_lumped(X, c, p, bias, h)
    for n, s in ((1, -1), (2, 1)):
        ports[n] = F.AddMSLPort(n, pec, [s * xp, -W50 / 2, h], [s * (xp - 14000), W50 / 2, 0], "x", "z",
                                excite=-1 if excite == n else 0, FeedShift=6500.0, MeasPlaneShift=11000.0, priority=15)
    return F, ports, [len(m.GetLines(d)) for d in "xyz"]


def port_lines(c, gx, gy):
    """Mesh lines across a part's footprint and their share of the port resistor (dual-cell width)."""
    ax = 0 if c["axis"] == "x" else 1
    across = gy if ax == 0 else gx
    i, j = (int(np.argmin(np.abs(across - c["box"][q]))) for q in (1 - ax, 3 - ax))
    w = np.array([0.5 * (across[k + 1] - across[k - 1]) for k in range(i, j + 1)])
    return list(zip(across[i:j + 1], w / w.sum()))


def _add_lumped(X, c, p, bias, h):
    """Series R-L-C (LEtype=1); the varactor also gets its package capacitance on the other half of the footprint."""
    b, f0 = c["box"], bias["f_hz"]
    mid = 0.5 * (b[0] + b[2])

    def el(suffix, x0, x1, **kw):
        X.AddLumpedElement(f"{c['name']}{c['side']}{suffix}", ny="y", caps=True, **kw).AddBox(
            [x0, b[1], h], [x1, b[3], h], priority=30)

    if c["kind"] == "C":
        cv = p.cs_pf * 1e-12
        el("", b[0], b[2], R=float(cap_esr(cv, f0)), L=L_CHIP, C=cv, LEtype=1)
    else:
        s = get_varactor(p.varactor_part)
        v = bias["v"][int(c["side"] == "R")]
        # mirror the two halves as well, so the board stays symmetric
        lo, hi = ((b[0], mid), (mid, b[2])) if c["side"] == "R" else ((mid, b[2]), (b[0], mid))
        el("_s", *lo, R=s.r_s_ohm, L=s.l_s_nh * 1e-9, C=float(cj_pf(p.varactor_part, v, model=bias.get("cj", "spice"))) * 1e-12, LEtype=1)
        el("_p", *hi, C=s.c_p_pf * 1e-12, LEtype=0)


def _port_waves(p, geom, ports, mode, excite, sp):
    """One column of the S-matrix.

    The microstrip ports use openEMS's voltage/current split. For a chip port, U is the voltage averaged with the weights
    of its distributed 50-ohm resistor and the incident wave is half the Thevenin source voltage. That pair is exactly
    reciprocal on the FDTD grid (the centre-line voltage openEMS reports is not: 1-3 % error, enough to change Qu)
    and it leaves the capacitance of the cells under the part inside the N-port."""
    from openEMS.ports import UI_data
    for q in ports.values():
        q.CalcPort(sp, FREQ, ref_impedance=Z0)
    if mode != "extract":
        return np.array([ports[k].uf_ref / ports[excite].uf_inc for k in sorted(ports)])
    _, _, (gx, gy, gz) = build_fdtd(p, geom, "extract", 1, want_grid=True)
    U = {}
    for c in geom["comps"]:
        if c["port"]:
            lines = port_lines(c, gx, gy)
            u = UI_data([f"ue_{c['port']}_{i}" for i in range(len(lines))], sp, FREQ).ui_f_val
            U[c["port"]] = sum(w * x for (_, w), x in zip(lines, u))
            if c["port"] == excite:
                cell = 1j * 2 * np.pi * FREQ * cell_capacitance(c, gx, gy, gz)
                a = 0.5 * (U[excite] + Z0 * (ports[excite].if_tot + cell * U[excite]))
    if excite <= 2:
        a = ports[excite].uf_inc
    return np.array([ports[k].uf_ref / a if k <= 2 else U[k] / a - (k == excite) for k in sorted(ports)])


def run_fdtd(p, mode, excite, bias=None, threads=1, end_criteria=1e-5):
    d = asdict(p)
    if mode != "extract" and p.c12_ff >= 0:
        raise ValueError("c12_ff is a design aid without a physical part; print the gap before a full-wave check")
    key = {k: d[k] for k in GEOM_FIELDS} if mode == "extract" else dict(d, bias=bias)
    if p.c12_ff >= 0:
        key.update(g12_mm=None, th_mm=None)
    key.pop("c12_ff", None)
    if abs(p.wl_mm * 1e3 - W50) < 1:
        key.pop("wl_mm")
    if not p.c12_on:
        key.pop("c12_on")
    key.update(mode=mode, excite=excite, ec=end_criteria, rev=1)
    h = hashlib.md5(json.dumps(key, sort_keys=True, default=float).encode()).hexdigest()[:16]
    cache = OUT_DIR / "raw" / f"{mode}_{h}.npz"
    if cache.exists():
        z = np.load(cache)
        return z["c"], json.loads(str(z["meta"]))
    os.environ["PATH"] = str(Path.home() / "opt/openEMS/bin") + os.pathsep + os.environ.get("PATH", "")
    geom = build_geometry(p)
    sp = OUT_DIR / "fdtd" / h
    sp.mkdir(parents=True, exist_ok=True)
    dn = os.open(os.devnull, os.O_WRONLY)
    keep = os.dup(1), os.dup(2)
    os.dup2(dn, 1); os.dup2(dn, 2)
    t0 = time.time()
    try:
        F, ports, cells = build_fdtd(p, geom, mode, excite, bias, end_criteria)
        F.Run(str(sp), cleanup=True, verbose=0, numThreads=threads)
        c = _port_waves(p, geom, ports, mode, excite, str(sp))
    finally:
        os.dup2(keep[0], 1); os.dup2(keep[1], 2)
        for fd in (dn, *keep):
            os.close(fd)
    meta = dict(cells=int(np.prod(cells)), runtime_s=round(time.time() - t0, 1), excite=excite, end_criteria=end_criteria)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez(cache, c=c, meta=json.dumps(meta))
    shutil.rmtree(sp, ignore_errors=True)
    return c, meta


def _job(a):
    return run_fdtd(*a[0], **a[1])


def run_many(jobs, workers):
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_job, jobs))


def extract(p, workers=3, threads=1, end_criteria=1e-5):
    """Full 6-port S-matrix of the copper; returns (S, metas)."""
    ex, n = excitations(p), n_ports(p)
    jobs = [((p, "extract", e), dict(threads=threads, end_criteria=end_criteria)) for e in ex]
    res = run_many(jobs, workers) if workers > 1 else [_job(j) for j in jobs]
    S = np.zeros((len(FREQ), n, n), complex)
    for e, (c, _) in zip(ex, res):
        for i in range(1, n + 1):
            S[:, i - 1, e - 1] = c[i - 1]
            S[:, MIRROR[i] - 1, MIRROR[e] - 1] = c[i - 1] * SIGN.get(i, 1) * SIGN.get(e, 1)
    metas = [m for _, m in res]
    metas[0]["reciprocity_error"] = float(np.abs(S - S.transpose(0, 2, 1)).max())
    return 0.5 * (S + S.transpose(0, 2, 1)), metas


# ------------------------------------------------------------------------------- co-simulation
def cell_capacitance(c, gx, gy, gz):
    """Capacitance (F) of the mesh cells under a part, which stay in parallel with whatever is placed there."""
    k = int(np.argmin(np.abs(gz - SUBSTRATE_H_UM)))
    area_z = 0.5 * ((gz[k] - gz[k - 1]) * SUBSTRATE_ER + (gz[k + 1] - gz[k]))
    ax = 0 if c["axis"] == "x" else 1
    across = gy if ax == 0 else gx
    i, j = (int(np.argmin(np.abs(across - c["box"][q]))) for q in (1 - ax, 3 - ax))
    width = 0.5 * (across[j] + across[j + 1] - across[i] - across[i - 1])
    return 8.854e-12 * area_z * width / abs(c["stop"] - c["start"]) * 1e-6


def varactor_cell_correction(p):
    """Extra C (F, negative) at each varactor port: in the full-wave model half of the footprint holds an explicit parallel
    capacitor (the package Cp), and openEMS lets that replace the cell capacitance there."""
    geom = build_geometry(p)
    _, _, g = build_fdtd(p, geom, "extract", 1, want_grid=True)
    return -0.5 * cell_capacitance(next(c for c in geom["comps"] if c["name"] == "D"), *g)


def s2y(S):
    I = np.eye(S.shape[-1])
    return np.linalg.solve(I + S, I - S) / Z0


class Cosim:
    """Passive 6-port + component models. Varactors stay explicit so biases solve in closed form."""

    D_PORTS = [port_number(s, "D") - 1 for s in "LR"]
    C_PORTS = [port_number(s, "Cs") - 1 for s in "LR"]

    def __init__(self, S, p: DesignParams):
        self.p, self.spline, self.dc = p, CubicSpline(FREQ, S), varactor_cell_correction(p)
        self.raw, self.cache = {}, {}

    def with_parts(self, **parts):
        """Same copper, different components (no re-extraction)."""
        o = object.__new__(Cosim)
        o.__dict__.update(self.__dict__, p=replace(self.p, **parts), cache={})
        return o

    def reduced(self, f, cs_pair=None):
        """(len(f), 4, 4) admittance: line ports 1-2 and the two varactor ports, with both Cs terminated."""
        key = (f.tobytes(), cs_pair)
        probe = bool(self.p.c12_ff >= 0)
        if key in self.cache:
            return self.cache[key]
        if key[0] not in self.raw:
            if len(self.raw) > 40:
                self.raw.clear()
            self.raw[key[0]] = s2y(self.spline(f))
        Y, keep, rest = self.raw[key[0]], [0, 1] + self.D_PORTS, self.C_PORTS + [P12 - 1] * probe
        yl = [y_cap(c, f) for c in (cs_pair or (self.p.cs_pf,) * 2)]
        if probe:  # a printed gap: half of its field is in the laminate
            yl.append(2j * np.pi * f * self.p.c12_ff * 1e-15 * (1 - 0.6j * SUBSTRATE_TAND))
        Yr = Y[:, rest][:, :, rest] + np.stack(yl, -1)[:, :, None] * np.eye(len(yl))
        out = Y[:, keep][:, :, keep] - Y[:, keep][:, :, rest] @ np.linalg.solve(Yr, Y[:, rest][:, :, keep])
        out[:, [2, 3], [2, 3]] += 2j * np.pi * f[:, None] * self.dc
        if len(self.cache) > 200:
            self.cache.clear()
        self.cache[key] = out
        return out

    def sparams(self, v, f, Y=None, scale=(1.0, 1.0)):
        Y = self.reduced(f) if Y is None else Y
        yd = np.stack([y_varactor(self.p.varactor_part, x, f, s) for x, s in zip(v, scale)], -1)
        D = Y[:, 2:, 2:] + yd[:, :, None] * np.eye(2)
        Y2 = Y[:, :2, :2] - Y[:, :2, 2:] @ np.linalg.solve(D, Y[:, 2:, :2])
        I = np.eye(2)
        return np.linalg.solve(I + Z0 * Y2, I - Z0 * Y2)

    # --- closed-form null ---------------------------------------------------------------------
    @staticmethod
    def _needed(Y, u1):
        """Load the right varactor must present for S21 = 0 when the left node sees u1 (S21 = 0 is bilinear in the loads)."""
        e = lambda i, j: Y[..., i, j].reshape(Y.shape[:-2] + (1,) * (np.ndim(u1) - Y.ndim + 2))
        c = e(2, 3)
        return ((e(1, 0) * c * c + e(1, 3) * e(3, 0) * u1 - c * (e(1, 2) * e(3, 0) + e(1, 3) * e(2, 0)))
                / (e(1, 0) * u1 - e(1, 2) * e(2, 0)) - e(3, 3))

    def null_map(self, fts, vlo, vhi, nv=33, Y=None, scale=(1.0, 1.0)):
        """Vectorized over frequency: [(k, V1, V2)] null bias pairs at fts[k], good to ~10 mV."""
        Y = (self.reduced(FG) if Y is None else Y)[np.searchsorted(FG, fts)]
        vg = np.linspace(vlo, vhi, nv)
        y1, y2 = (y_varactor(self.p.varactor_part, vg[None, :], fts[:, None], s) for s in scale)
        r = self._needed(Y, Y[:, 2, 2][:, None] + y1)
        P, R, Q, T = r[:, :-1, None], np.diff(r, axis=1)[:, :, None], y2[:, None, :-1], np.diff(y2, axis=1)[:, None, :]
        cr = lambda a, b: a.real * b.imag - a.imag * b.real
        with np.errstate(all="ignore"):
            t, u = cr(Q - P, T) / cr(R, T), cr(Q - P, R) / cr(R, T)
        k, i, j = np.where((t >= 0) & (t <= 1) & (u >= 0) & (u <= 1))
        h = vg[1] - vg[0]
        return list(zip(k, vg[i] + t[k, i, j] * h, vg[j] + u[k, i, j] * h))

    def margin(self, fts, vlo, vhi, nv=33, Y=None):
        """Can S21 be nulled at fts at all? With D_i the admittance at varactor port i, S21 = 0 reads
        (D1 - p)(D2 - p) = K, p = ab/y, K = (m - a^2/y)(m - b^2/y), where a, b couple the port to the two line ends, y = Y21
        and m is the resonator-to-resonator coupling. Two reactances solve it only if Re sqrt(K) >= G = Re(D - p).
        Returns that ratio and how far (pF) the tuning capacitance lies outside the bias window."""
        Y = (self.reduced(FG) if Y is None else Y)[np.searchsorted(FG, fts)]
        y, a, b = Y[:, 1, 0], Y[:, 2, 0], Y[:, 3, 0]
        K = (Y[:, 2, 3] - a * a / y) * (Y[:, 2, 3] - b * b / y)
        D = y_varactor(self.p.varactor_part, np.linspace(vlo, vhi, nv)[None, :], fts[:, None]) + (Y[:, 2, 2] - a * b / y)[:, None]
        k = np.abs(D.imag).argmin(1)
        D = D[np.arange(len(k)), k]
        off = np.where((k == 0) | (k == nv - 1), np.abs(D.imag) / (2 * np.pi * fts) * 1e12, 0.0)
        return np.abs(np.sqrt(K).real) / np.maximum(D.real, 1e-6), off

    def nulls(self, ft, nv=97):
        """Every bias pair (V_left, V_right) in range that gives S21(ft) = 0, polished by Newton steps."""
        part, Y = self.p.varactor_part, self.reduced(np.array([ft]))[0]
        vg = np.linspace(V_LO, V_HI, nv)
        y = y_varactor(part, vg, ft)
        r = self._needed(Y, Y[2, 2] + y)
        P, R, Q, T = r[:-1, None], np.diff(r)[:, None], y[None, :-1], np.diff(y)[None, :]
        cr = lambda a, b: a.real * b.imag - a.imag * b.real
        with np.errstate(all="ignore"):
            t, u = cr(Q - P, T) / cr(R, T), cr(Q - P, R) / cr(R, T)
        out, h = [], vg[1] - vg[0]
        for i, j in zip(*np.where((t >= 0) & (t <= 1) & (u >= 0) & (u <= 1))):
            x = np.array([vg[i] + t[i, j] * h, vg[j] + u[i, j] * h])

            def g(x):
                e = self._needed(Y, np.array([Y[2, 2] + y_varactor(part, x[0], ft)]))[0] - y_varactor(part, x[1], ft)
                return np.array([e.real, e.imag]) * 1e3
            for _ in range(15):
                e = g(x)
                dx = np.linalg.solve(np.array([(g(x + d) - e) / 1e-5 for d in np.eye(2) * 1e-5]).T, -e)
                x = x + np.clip(dx, -0.3, 0.3)
                if abs(dx).max() < 1e-12:
                    break
            if V_LO - 0.02 <= x.min() and x.max() <= V_HI + 0.02:
                out.append((float(x[0]), float(x[1])))
        return out


def width(f, db, i0, level):
    if db[i0] > level:
        return None
    lo = hi = i0
    while lo > 0 and db[lo - 1] < level:
        lo -= 1
    while hi < len(f) - 1 and db[hi + 1] < level:
        hi += 1
    if lo == 0 or hi == len(f) - 1:
        return None
    x = lambda a, b: f[a] + (level - db[a]) / (db[b] - db[a]) * (f[b] - f[a])
    return float(x(hi, hi + 1) - x(lo, lo - 1))


def quick(cs: Cosim, v, ft, Y=None, scale=(1.0, 1.0)):
    S = cs.sparams(v, FG, Y, scale)
    db = 20 * np.log10(np.abs(S[:, 1, 0]) + 1e-15)
    bw = width(FG, db, int(np.argmin(np.abs(FG - ft))), -3.0)
    if bw is None or bw > 600e6:
        return None
    m = np.abs(FG - ft) > 1.5 * bw
    return dict(v=tuple(v), bw3=bw / 1e6, il=float(-db[m].min()), rl=float(-20 * np.log10(np.abs(S[m, 0, 0]).max())))


def rank(q):
    """Narrowest matched, low-loss solution. (V1, V2) and (V2, V1) are mirror twins: take V1 <= V2 so a table is smooth."""
    return (q["bw3"] + 60 * max(0, 10.5 - q["rl"]) + 200 * max(0, q["il"] - 0.9) + (0.5 if q["v"][0] > q["v"][1] else 0))


def solve_target(cs: Cosim, ft):
    c = [q for q in (quick(cs, v, ft) for v in cs.nulls(ft)) if q]
    return min(c, key=rank) if c else None


def fine_grid(ft):
    return np.unique(np.round(np.concatenate([FREQ, np.arange(ft - 30e6, ft + 30e6 + 1, 1e5),
                                              np.arange(ft - 1e6, ft + 1e6 + 1, 2e3)]), 1))


GATES = GateThresholds(passband_min_ghz=1.5, passband_max_ghz=3.5)


def metrics(f, s11, s21, ft):
    s = np.zeros((len(f), 2, 2), complex)
    s[:, 0, 0] = s[:, 1, 1] = s11
    s[:, 1, 0] = s[:, 0, 1] = s21
    n = rf.Network(frequency=rf.Frequency.from_f(f, unit="hz"), s=s, z0=Z0)
    d = asdict(evaluate_network(n, search_window_ghz=(ft / 1e9 - 0.1, ft / 1e9 + 0.1), gates=GATES))
    db = 20 * np.log10(np.abs(s21) + 1e-15)
    k = int(np.argmin(np.where(np.abs(f - ft) < 100e6, db, 0)))
    for lv in (20, 30, 40, 60):
        w = width(f, db, k, -lv)
        d[f"bw_{lv}db_mhz"] = round(w / 1e6, 3) if w else None
    d["s11_at_null_db"] = round(float(20 * np.log10(np.abs(s11[k]) + 1e-9)), 1)
    for a, b in ((3.5, 5.0), (5.0, 6.0)):
        m = (f > a * 1e9) & (f <= b * 1e9)
        d[f"il_db_{a:.1f}_{b:.1f}ghz".replace(".", "p")] = round(float(-db[m].min()), 2)
    return d


# ------------------------------------------------------------------------------- full-wave trim
def space_map(cs: Cosim, v_target, v_used, f, s11, s21, ft, half=90e6):
    """Bias V' at which the co-sim reproduces a full-wave run made at v_used; returns the corrected full-wave bias."""
    m = np.abs(f - ft) <= half
    fm, w = f[m], 1 / (np.abs(s21[m]) + 0.03)

    def res(v):
        S = cs.sparams(v, fm)
        e = np.r_[(S[:, 1, 0] - s21[m]) * w, (S[:, 0, 0] - s11[m])]
        return np.r_[e.real, e.imag]

    r = least_squares(res, np.clip(v_used, 0.3, 14.7), bounds=([0.2] * 2, [14.8] * 2), x_scale=0.1)
    return tuple(float(x) for x in np.clip(np.array(v_target) + np.array(v_used) - r.x, 0.2, 14.8)), r.x


def verify(cs: Cosim, states, iters, workers, threads=1):
    """Pure full-wave (lumped RLC parts, no co-sim) runs of every state with space-mapped bias corrections."""
    for st in states:
        st["fw_v"], st["fw"] = tuple(st["v"]), []
    for it in range(iters + 1):
        jobs = [((cs.p, "verify", 1), dict(bias=dict(v=[round(x, 6) for x in s["fw_v"]], f_hz=s["ft"],
                                                                   **({"cj": CJ_MODEL} if CJ_MODEL != "spice" else {})),
                                           threads=threads, end_criteria=1e-6)) for s in states]
        for s, (c, meta) in zip(states, run_many(jobs, workers)):
            f = fine_grid(s["ft"])
            s11, s21 = (CubicSpline(FREQ, c[i])(f) for i in (0, 1))
            m = metrics(f, s11, s21, s["ft"])
            s["fw"].append(dict(iteration=it, v=s["fw_v"], meta=meta, f=f, s11=s11, s21=s21, metrics=m))
            print(f"  [full-wave it{it}] {s['ft'] / 1e9:.2f} GHz V={np.round(s['fw_v'], 3)} f0={m['f0_ghz']} "
                  f"depth={m['notch_depth_db']} BW3={m['bw_3db_ghz']} BW20={m['bw_20db_mhz']} BW40={m['bw_40db_mhz']} "
                  f"IL={m['max_passband_il_db']} RL={m['min_passband_rl_db']} ({meta['runtime_s']:.0f} s)", flush=True)
            if it < iters:
                s["fw_v"], s["fit_v"] = space_map(cs, s["v"], s["fw_v"], f, s11, s21, s["ft"])
    # drive port 2 at the final bias: the tuned board is not symmetric, so S22 needs its own run
    jobs = [((p, "verify", 2), kw) for (p, _, _), kw in jobs]
    for s, (c, _) in zip(states, run_many(jobs, workers)):
        b = s["fw"][-1]
        s12, b["s22"] = (CubicSpline(FREQ, c[i])(b["f"]) for i in (0, 1))
        b["metrics"]["min_passband_rl_port2_db"] = metrics(b["f"], b["s22"], s12, s["ft"])["min_passband_rl_db"]
        b["reciprocity_error"] = round(float(np.abs(s12 - b["s21"]).max()), 5)
        print(f"  [full-wave port 2] {s['ft'] / 1e9:.2f} GHz RL={b['metrics']['min_passband_rl_port2_db']} "
              f"|S12-S21| max={b['reciprocity_error']}", flush=True)
    return states


# ------------------------------------------------------------------------------- part selection
STOCK_PF = tuple(round(0.05 * k, 2) for k in range(4, 20)) + (1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0)
DESIGN_F = np.round(np.arange(2.172e9, 2.8281e9, 24e6))  # dense: a 100 MHz grid can hide coverage holes
V_DESIGN = (1.0, 14.0)  # the band must fit inside this window; 1 V either side absorbs part tolerances


def part_cost(cs: Cosim, targets=DESIGN_F, nv=33):
    """Widest -3 dB width over tuning plus penalties for uncovered targets, passband loss and mismatch."""
    rows = [None] * len(targets)
    ratio, off = cs.margin(targets, *V_DESIGN)
    for k, v1, v2 in cs.null_map(targets, *V_DESIGN, nv):
        q = quick(cs, (v1, v2), targets[k])
        if q and (rows[k] is None or rank(q) < rank(rows[k])):
            rows[k] = q
    miss = np.array([q is None for q in rows])
    lack = np.maximum(0, 1 - ratio) + 2 * off  # smooth, so a search can walk toward coverage
    J = float((40 + 600 * np.tanh(1.5 * lack[miss])).sum() + 60 * np.maximum(0, 1.04 - ratio[~miss]).sum())
    ok = [q for q in rows if q]
    if not ok:
        return 300.0 + J, rows
    bw = np.array([q["bw3"] for q in ok])
    return (J + bw.max() + 0.5 * bw.mean() + 400 * max(0, max(q["il"] for q in ok) - 0.85)
            + 150 * max(0, 11.0 - min(q["rl"] for q in ok))), rows


def optimize_cs(cs: Cosim, stock=STOCK_PF):
    """Best stock value for the two equal capacitors on this copper."""
    J = {c: part_cost(cs.with_parts(cs_pf=c), nv=25)[0] for c in stock}
    best = min(J, key=J.get)
    return (*part_cost(cs.with_parts(cs_pf=best), nv=65), best)


def row_text(rows):
    return " ".join("-" if q is None else f"{q['bw3']:.0f}/{q['il']:.2f}/{q['rl']:.0f}" for q in rows)


# ------------------------------------------------------------------------------- robustness
def power_handling(cs: Cosim, v, ft):
    """Incident-power limit at the notch and IIP3 at the notch and 300 MHz above it (repo's shared nonlinear model)."""
    out = {}
    for tag, f0 in (("notch", ft), ("passband", ft + 3e8)):
        f = np.array([f0])
        y = np.zeros(P12 - 3, complex)
        for i, k in enumerate(cs.D_PORTS):
            y[k - 2] = y_varactor(cs.p.varactor_part, v[i], f0) + 2j * np.pi * f0 * cs.dc
        for k in cs.C_PORTS:
            y[k - 2] = y_cap(cs.p.cs_pf, f)[0]
        r = analyze_port_rf_stress(cs.spline(f)[0], f0, (1 - Z0 * y) / (1 + Z0 * y), cs.D_PORTS, list(v), cs.p.varactor_part)
        out[f"iip3_{tag}_dbm"] = r["in_notch_iip3_dbm"]
        out[f"p_limit_{tag}_dbm"], out[f"limit_{tag}"] = r["p_safe_dbm"], r["limiting_mechanism"]
    return out


def depth_vs_bias_error(cs: Cosim, v, ft, dv):
    """Worst |S21(ft)| in dB when both biases are off by +/- dv (DAC step, drift or noise)."""
    f = np.array([ft])
    return max(float(20 * np.log10(abs(cs.sparams(np.array(v) + dv * np.array(s), f)[0, 1, 0]) + 1e-15))
               for s in itertools.product((-1, 1), repeat=2))


def tolerance_yield(cs: Cosim, targets, n=200, seed=0, tol_pf=0.05, tol_cj=0.10, tol_match=0.02):
    """Monte-Carlo on the parts with both biases re-solved for each board (that is what calibration does).

    Cs: +/-tol_pf each. Varactor Cj: +/-tol_cj common to the board, +/-tol_match between the two diodes. A board counts as
    nulled when an exact null exists inside V_LO..V_HI."""
    rng = np.random.default_rng(seed)
    hit, widths = np.zeros(len(targets)), [[] for _ in targets]
    for _ in range(n):
        pair = tuple(cs.p.cs_pf + tol_pf * rng.uniform(-1, 1, 2))
        scale = 1 + tol_cj * rng.uniform(-1, 1) + tol_match * rng.uniform(-1, 1, 2)
        Y = cs.with_parts().reduced(FG, pair)
        best = {}
        for k, v1, v2 in cs.null_map(targets, V_LO, V_HI, 65, Y, scale):
            q = quick(cs, (v1, v2), targets[k], Y, scale)
            if q and (k not in best or rank(q) < rank(best[k])):
                best[k] = q
        for k, q in best.items():
            hit[k] += 1
            widths[k].append(q["bw3"])
    return [dict(f_ghz=round(ft / 1e9, 3), pct_nulled=round(100 * h / n, 1),
                 bw3_mhz_p95=round(float(np.percentile(w, 95)), 1) if w else None) for ft, h, w in zip(targets, hit, widths)]


# ------------------------------------------------------------------------------- output
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
RAMP = ("#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e")
PART_COLOR = dict(C="#257de0", varactor="#f47230", R="#6a4ce2")


def plot_layout(ax, geom, labels=True):
    from matplotlib.patches import Rectangle
    k = 1e-3
    xw = geom["x_struct"] * k + 2
    box = lambda r, c: ax.add_patch(Rectangle((r[0] * k, r[1] * k), (r[2] - r[0]) * k, (r[3] - r[1]) * k, fc=c, ec="none"))
    for r in geom["line"] + [(s * geom["x_struct"], -W50 / 2, s * xw / k, W50 / 2) for s in (-1, 1)]:
        box(r, "#e3b48a")
    for r in geom["rects"]:
        box(r, "#e3b48a")
    for r in geom["vias"]:
        box(r, "#8c8c8c")
    for c in geom["comps"]:
        b = c["box"]
        box(b, PART_COLOR[c["kind"]])
        if labels:
            s = -1 if c["side"] == "L" else 1
            ax.text(b[2 if s > 0 else 0] * k + 0.15 * s, (b[1] + b[3]) / 2 * k, c["name"], fontsize=7, color=INK,
                    ha="left" if s > 0 else "right", va="center")
    ax.set(xlim=(-xw, xw), ylim=(-W50 / 2 * k - 0.8, geom["y_top"] * k + 0.8), aspect="equal", xlabel="x (mm)", ylabel="y (mm)")


def style(ax):
    ax.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.xaxis.label.set_color(INK2)
    ax.yaxis.label.set_color(INK2)


def overview(p, geom, states, out):
    """states: dicts with ft, f, s11, s21 and source; layout on top, S-parameters below."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "sans-serif", "text.color": INK, "axes.titlesize": 10, "axes.titlelocation": "left"})
    fig = plt.figure(figsize=(13, 12), dpi=130, layout="constrained")
    gs = fig.add_gridspec(3, 2, height_ratios=(1.15, 1.2, 1))
    ax = fig.add_subplot(gs[0, :])
    plot_layout(ax, geom)
    style(ax)
    ax.grid(False)
    ax.set_title(f"Top copper: {geom['core_mm'][0]} x {geom['core_mm'][1]} mm of circuit on 59-mil FR408, six parts   "
                 "(orange: varactor, blue: capacitor, violet: bias resistor, grey: via)")
    a1, a2, a3 = fig.add_subplot(gs[1, :]), fig.add_subplot(gs[2, 0]), fig.add_subplot(gs[2, 1])
    n = len(states)
    for i, s in enumerate(states):
        c = RAMP[int(round(i * (len(RAMP) - 1) / max(1, n - 1)))]
        d21, d11 = (20 * np.log10(np.abs(s[k]) + 1e-9) for k in ("s21", "s11"))
        a1.plot(s["f"] / 1e9, d21, color=c, lw=1.6, label=f"{s['ft'] / 1e9:.2f} GHz")
        a2.plot((s["f"] - s["ft"]) / 1e6, d21, color=c, lw=1.6)
        a3.plot(s["f"] / 1e9, d11, color=c, lw=1.4)
    src = "full-wave FDTD" if states[0]["source"] == "fullwave" else "EM / circuit co-simulation"
    a1.set(xlim=(1.0, 6.0), ylim=(-70, 1), xlabel="Frequency (GHz)", ylabel="|S21| (dB)", title=f"Transmission at each tuning state ({src})")
    a1.axhline(-3, color=INK2, lw=1, ls=(0, (6, 4)))
    a1.text(1.02, -5.5, "-3 dB", fontsize=8, color=INK2)
    a1.legend(title="Notch target", frameon=False, fontsize=8, title_fontsize=8, loc="lower right")
    a2.set(xlim=(-120, 120), ylim=(-70, 0), xlabel="Offset from notch target (MHz)", ylabel="|S21| (dB)", title="Notch shape")
    a3.set(xlim=(1.0, 6.0), ylim=(-40, 0), xlabel="Frequency (GHz)", ylabel="|S11| (dB)", title="Input match (10 dB limit dashed)")
    a3.axhline(-10, color=INK2, lw=1, ls=(0, (6, 4)))
    for a in (a1, a2, a3):
        style(a)
    fig.savefig(out)
    plt.close(fig)


def write_s2p(path, f, s11, s21, s22):
    s = np.zeros((len(f), 2, 2), complex)
    s[:, 0, 0], s[:, 1, 1] = s11, s22  # the two bias voltages differ, so the tuned board is not symmetric
    s[:, 1, 0] = s[:, 0, 1] = s21
    path.parent.mkdir(parents=True, exist_ok=True)
    rf.Network(frequency=rf.Frequency.from_f(f, unit="hz"), s=s, z0=Z0).write_touchstone(str(path))  # keep the .s2p: skrf cuts names at the last dot


def params_from(overrides):
    p = DesignParams()
    for kv in overrides:
        k, v = kv.split("=")
        p = replace(p, **{k: type(getattr(p, k))(v)})
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--targets", type=float, nargs="+", default=[2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8])
    ap.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE", help="override any DesignParams field")
    ap.add_argument("--optimize-cs", action="store_true", help="re-select the stock value of Cs on the EM data")
    ap.add_argument("--verify", type=float, nargs="*", default=None, help="pure full-wave runs (all targets if no values)")
    ap.add_argument("--refine", type=int, default=3, help="space-mapped bias corrections after the first full-wave run")
    ap.add_argument("--tolerance", type=int, default=0, metavar="N", help="Monte-Carlo samples on part tolerances")
    ap.add_argument("--bias-table", type=float, default=0, metavar="MHZ", help="write bias_table.json at this frequency step")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--tag", default="", help="write to out/six-part-notch/<tag>/ instead of the design folder")
    ap.add_argument("--geometry-only", action="store_true")
    ap.add_argument("--cj", choices=("spice", "table"), default="spice",
                    help="varactor C(V): Skyworks SPICE fit (project default) or the datasheet's typical C_T table")
    a = ap.parse_args()
    global CJ_MODEL
    CJ_MODEL = a.cj
    p = params_from(a.set)
    geom = build_geometry(p)
    out = OUT_DIR / a.tag
    out.mkdir(parents=True, exist_ok=True)
    print(f"[geometry] circuit {geom['core_mm']} mm, simulated board {geom['board_mm']} mm, {n_ports(p)} EM ports, {len(excitations(p))} runs")
    if a.geometry_only:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(13, 6), layout="constrained")
        plot_layout(ax, geom)
        fig.savefig(out / "layout.png", dpi=110)
        return
    S, metas = extract(p, a.workers, a.threads)
    print(f"[extract] {metas[0]['cells']} cells, {sum(m['runtime_s'] for m in metas):.0f} s of FDTD, "
          f"reciprocity error {metas[0]['reciprocity_error']:.3f}")
    cs = Cosim(S, p)
    if a.optimize_cs:
        J, rows, best = optimize_cs(cs)
        print(f"[Cs] J={J:.0f} Cs={best} pF\n  {row_text(rows)}")
        cs, p = cs.with_parts(cs_pf=best), replace(p, cs_pf=best)
    states = []
    for t in a.targets:
        ft = round(t * 1e9, 1)
        q = solve_target(cs, ft)
        if q is None:
            print(f"  {t:.3f} GHz: no null inside {V_LO}-{V_HI} V")
            continue
        f = fine_grid(ft)
        s = cs.sparams(q["v"], f)
        st = dict(ft=ft, v=q["v"], f=f, s11=s[:, 0, 0], s21=s[:, 1, 0], s22=s[:, 1, 1], source="cosim",
                  metrics=metrics(f, s[:, 0, 0], s[:, 1, 0], ft), power=power_handling(cs, q["v"], ft),
                  depth_1mv_db=round(depth_vs_bias_error(cs, q["v"], ft, 1e-3), 1),
                  depth_5mv_db=round(depth_vs_bias_error(cs, q["v"], ft, 5e-3), 1))
        m = st["metrics"]
        m["min_passband_rl_port2_db"] = metrics(f, s[:, 1, 1], s[:, 0, 1], ft)["min_passband_rl_db"]
        print(f"  {t:.3f} GHz V={np.round(q['v'], 3)} depth={m['notch_depth_db']:.0f} BW3={1e3 * m['bw_3db_ghz']:.0f} MHz"
              f" ({m['fbw_3db_pct']} %) BW20={m['bw_20db_mhz']} BW40={m['bw_40db_mhz']} IL={m['max_passband_il_db']} "
              f"RL={m['min_passband_rl_db']}/{m['min_passband_rl_port2_db']} IL3.5-5={m['il_db_3p5_5p0ghz']} Pmax={st['power']['p_limit_notch_dbm']} dBm "
              f"1mV={st['depth_1mv_db']} gates={'PASS' if m['passes_all'] else 'FAIL'}")
        write_s2p(out / "s2p" / f"cosim_{t:.2f}GHz.s2p", f, st["s11"], st["s21"], st["s22"])
        states.append(st)
    if a.bias_table:
        table = []
        for ft in np.round(np.arange(2.2e9, 2.8e9 + 1, a.bias_table * 1e6)):
            q = solve_target(cs, ft)
            table.append(dict(f_ghz=ft / 1e9, v=[round(x, 3) for x in q["v"]], bw3_mhz=round(q["bw3"], 1),
                              passband_il_db=round(q["il"], 2), passband_rl_db=round(q["rl"], 1)) if q else dict(f_ghz=ft / 1e9, v=None))
        (out / "bias_table.json").write_text(json.dumps(table, indent=1))
        ok = [q for q in table if q["v"]]
        print(f"[bias table] {len(ok)}/{len(table)} targets nulled, BW3 {min(q['bw3_mhz'] for q in ok)}-{max(q['bw3_mhz'] for q in ok)} MHz")
    tol = {}
    if a.tolerance:
        for tp in (0.02, 0.05, 0.1):
            tol[f"cs_pm_{tp}pf"] = tolerance_yield(cs, np.round(np.arange(2.2e9, 2.81e9, 0.1e9)), a.tolerance, tol_pf=tp)
            print(f"[tolerance +/-{tp} pF]", tol[f"cs_pm_{tp}pf"])
    if a.verify is not None:
        pick = [s for s in states if not a.verify or any(abs(s["ft"] / 1e9 - v) < 1e-6 for v in a.verify)]
        verify(cs, pick, a.refine, a.workers, a.threads)
        for s in pick:
            b = s["fw"][-1]  # the last correction, not the deepest run: below about -60 dB the depth is FDTD noise
            write_s2p(out / "s2p" / f"fullwave_{s['ft'] / 1e9:.2f}GHz.s2p", b["f"], b["s11"], b["s21"], b["s22"])
    clean = lambda s: {k: (clean(v) if isinstance(v, dict) else v) for k, v in s.items() if k not in ("f", "s11", "s21", "s22", "fw", "fit_v", "fw_v")}
    rec = [dict(clean(s), **({"fullwave": [clean(r) for r in s["fw"]]} if "fw" in s else {})) for s in states]
    (out / "summary.json").write_text(json.dumps(dict(
        design=DESIGN, solver="openEMS 3D FDTD N-port + co-simulation" + (" + pure full-wave verification" if a.verify is not None else ""),
        substrate=f"{SUBSTRATE_MATERIAL}, er={SUBSTRATE_ER}, tan d={SUBSTRATE_TAND}, h={SUBSTRATE_H_UM / 1e3:.3f} mm",
        params=asdict(p), core_mm=geom["core_mm"], board_mm=geom["board_mm"], gates=asdict(GATES), extraction=metas,
        tolerance=tol or None, states=rec), indent=2, default=float))
    fw = [dict(s["fw"][-1], ft=s["ft"], source="fullwave") for s in states if "fw" in s]
    if states:
        overview(p, geom, fw or states, out / "overview.png")
    print(f"wrote {out / 'summary.json'}")


if __name__ == "__main__":
    main()
