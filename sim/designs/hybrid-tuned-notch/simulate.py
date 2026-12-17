"""Hybrid-tuned (PIN coarse + varactor fine) mixed-coupled absorptive notch on 59-mil Isola FR408.

One stage = two L-shaped shorted stubs beside an unbroken 50-ohm line, mirror images of each other:

        GND     GND                                GND     GND
        PIN1     D                                  D     PIN1
         C1      Cs        printed gap             Cs      C1        C1/C2 + PIN : coarse bits
         └──┬────┘───────────┤ ├───────────└──┬─────┘                Cs + D     : fine varactor
   GND-PIN2-C2─ leg                            leg ─C2-PIN2-GND
            │                                  │
   via ═════╧═ LI (chip)                  LI ╧═════ via              stub: magnetic edge coupling
   ══════════╪═══════════ 50-ohm line ════════╪══════════            LI  : shunt-inductive coupling

Why it differs from designs/absorptive-pair-notch (background: docs/hybrid-tuned-notch.md):
  * Coarse/fine tuning. Two PIN-switched capacitors split 2.2-2.8 GHz into four overlapping
    sub-bands, so the varactor stores less of the resonator energy and Qu rises. The -3 dB width
    of an absorptive notch can never be less than 2*f0/Qu.
  * Mixed line coupling. Edge (magnetic) coupling widens the notch as f^2 and shunt-inductive
    coupling does not (Jachowski, ICWITS 2010). Using both flattens the width over tuning,
    removes the tap line that caused the 1.5 GHz spur, and cuts the resonator-to-resonator
    coupling that the null needs to a value a printed gap can supply.
  * Copper loss (with roughness), capacitor ESR, inductor Q, PIN on/off loss and choke loss are
    all modelled. The earlier designs in this repo use lossless (PEC) copper.

Workflow (cached in sim/out/hybrid-tuned-notch/):
  EXTRACT  every chip/diode becomes a 50-ohm lumped port -> N-port S-matrix (mirror symmetry halves
           the runs: 10 for one stage, 19 for two)
  CO-SIM   terminate the ports with component models; bias voltages from a closed-form null locus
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
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[2]
if str(SIM_ROOT) not in sys.path:
    sys.path.insert(0, str(SIM_ROOT))

import numpy as np
import skrf as rf
from scipy.interpolate import CubicSpline
from scipy.optimize import least_squares

from constraints import (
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

DESIGN = "hybrid-tuned-notch"
OUT_DIR = SIM_ROOT / "out" / DESIGN
Z0 = 50.0
W50 = FEED_W50_UM
FREQ = np.round(np.arange(1.0e9, 5.0e9 + 1, 2.0e6), 1)
PIN_STATES = list(itertools.product((1, 0), repeat=2))  # (bit1, bit2); 1 = diode ON
# Effective strip conductivity: Rs x1.3 for foil roughness and x1.3 for the ground-plane share of the
# loss (the FDTD ground is a lossless PEC boundary): 5.8e7 / (1.3*1.3)^2.
SIGMA_EFF = 2.0e7
V_LO, V_HI = 1.0, 14.5  # solver limits inside the project's 0-15 V range

# Component ports of one resonator, in port order.
COMPS = ("D", "Cs", "C1", "P1", "C2", "P2", "LI", "H1", "H2")


@dataclass(frozen=True)
class DesignParams:
    stages: int = 1
    pitch_mm: float = 40.0       # stage centre-to-centre distance (two-stage board)
    # --- copper ---
    g_mm: float = 0.4            # line-to-stub gap (also the 0402 LI footprint gap)
    xa_mm: float = 4.8           # inner edge of the leg from the stage centre
    l1_mm: float = 6.3           # stub length along the line, leg edge -> shorted end
    w1_mm: float = 1.5           # stub width
    l2_mm: float = 1.0           # leg height above the stub
    w2_mm: float = 2.1           # leg width
    xl_mm: float = 0.3           # LI position from the leg's inner edge
    g12_mm: float = 0.4          # printed gap between the two centre fingers
    wf_mm: float = 0.30          # finger width
    th_mm: float = 1.0           # finger T-head height
    yb2_mm: float = 0.6          # top of the bit-2 pad below the leg's top edge
    # --- parts ---
    varactor_part: str = "SMV2202-040LF"
    li_nh: float = 12.0          # LQW15AN class 0402 wirewound
    cs_pf: float = 1.3
    c1_pf: float = 0.5
    c2_pf: float = 0.25
    # --- mesh ---
    res_um: float = 720.0
    nz: int = 4
    sigma: float = SIGMA_EFF


# ------------------------------------------------------------------------------- component models
L_CHIP, L_PIN = 0.2e-9, 0.45e-9
R_PIN_ON = 0.85                      # SMP1340-040LF at 10 mA (datasheet typ.)
C_PIN_OFF, G_PIN_OFF = 0.19e-12, 70e-6  # at -10 V; G read from datasheet Fig. 4, scaled to 2.5 GHz
L_CHOKE, SRF_CHOKE, Q_CHOKE = 47e-9, 2.9e9, 30.0  # LQW15AN47N
Q_LI, CP_LI = 50.0, 0.065e-12
R_BIAS = 100e3


def cap_esr(c_f, f):
    """0402 high-Q C0G ESR: 0.16 ohm at 2.5 GHz (Johanson S-series chart), higher below 1 pF."""
    return 0.16 * max(1.0, 1e-12 / c_f) ** 0.3 * np.sqrt(np.asarray(f) / 2.5e9)


def y_cap(c_pf, f):
    w = 2 * np.pi * f
    c = c_pf * 1e-12
    return 1 / (cap_esr(c, f) + 1j * w * L_CHIP + 1 / (1j * w * c))


def y_ind(l_h, f, q, cp):
    w = 2 * np.pi * f
    return 1 / (w * l_h / q + 1j * w * l_h) + 1j * w * cp


def cp_choke():
    return 1 / ((2 * np.pi * SRF_CHOKE) ** 2 * L_CHOKE)


def y_pin(on, f):
    w = 2 * np.pi * f
    if on:
        return 1 / (R_PIN_ON + 1j * w * L_PIN)
    return 1 / (1j * w * L_PIN + 1 / (G_PIN_OFF * (f / 2.5e9) + 1j * w * C_PIN_OFF))


def y_varactor(part, v, f):
    """Skyworks SPICE model (Rs + jwLs + 1/jwCj(V)) || jwCp."""
    s = get_varactor(part)
    w = 2 * np.pi * f
    cj = s.c_j0_pf * 1e-12 / (1 + np.asarray(v) / s.v_j_v) ** s.m
    return 1 / (s.r_s_ohm + 1j * w * s.l_s_nh * 1e-9 + 1 / (1j * w * cj)) + 1j * w * s.c_p_pf * 1e-12


def y_component(name, p: DesignParams, state, f):
    return {
        "Cs": lambda: y_cap(p.cs_pf, f), "C1": lambda: y_cap(p.c1_pf, f), "C2": lambda: y_cap(p.c2_pf, f),
        "P1": lambda: y_pin(state[0], f), "P2": lambda: y_pin(state[1], f),
        "LI": lambda: y_ind(p.li_nh * 1e-9, f, Q_LI, CP_LI),
        "H1": lambda: y_ind(L_CHOKE, f, Q_CHOKE, cp_choke()), "H2": lambda: y_ind(L_CHOKE, f, Q_CHOKE, cp_choke()),
    }[name]()


# ------------------------------------------------------------------------------- geometry (um)
def _s(v, grid=10.0):  # every dimension is a multiple of 100 um from the line edge, so no mesh slivers
    return round(v / grid) * grid


def _resonator(p: DesignParams):
    """Right-hand resonator of a stage centred at x = 0: copper, vias and component boxes."""
    k = 1e3
    xa, l1, w1, l2, w2 = p.xa_mm * k, p.l1_mm * k, p.w1_mm * k, p.l2_mm * k, p.w2_mm * k
    g, pad, gnd = 500.0, 600.0, 1000.0                       # 0402 gap, pad, ground pad
    y0 = W50 / 2 + p.g_mm * k
    y1 = y0 + w1
    yt = y1 + l2
    R, V, C = [], [], []
    R.append((xa, y0, xa + l1, y1))                          # stub, shorted at its outer end
    R.append((xa, y1, xa + w2, yt))                          # leg carrying the loads
    for yv in (y0 + 100, y1 - 600):
        V.append((xa + l1 - 700, yv, xa + l1 - 200, yv + 500))
    hg = p.g12_mm * k / 2
    R.append((hg, yt - p.wf_mm * k, xa, yt))                 # finger toward the mirror twin
    R.append((hg, yt - p.th_mm * k, hg + 400, yt))           # T-head at the centre gap

    def comp(name, kind, axis, box, start, stop):
        C.append(dict(name=name, kind=kind, axis=axis, box=box, start=start, stop=stop))

    xl = xa + p.xl_mm * k
    comp("LI", "L", "y", (xl - 300, W50 / 2, xl + 300, y0), W50 / 2, y0)
    # two branches above the leg: bit 1 (inner) and varactor (outer)
    for nm, dev, kind, x0 in (("C1", "P1", "pin", xa), ("Cs", "D", "varactor", xa + w2 - pad)):
        ya, yb, yc = yt + g, yt + g + pad, yt + 2 * g + pad
        comp(nm, "C", "y", (x0, yt, x0 + pad, ya), yt, ya)
        R.append((x0, ya, x0 + pad, yb))
        comp(dev, kind, "y", (x0, yb, x0 + pad, yc), yb, yc)
        V.append((x0, yc + 200, x0 + pad, yc + 700))
    R.append((xa, yc, xa + w2, yc + gnd))                    # shared ground pad
    # bit-1 choke runs inward to an RF-bypassed (grounded) DC pad
    comp("H1", "choke", "x", (xa - g, ya, xa, yb), xa, xa - g)
    R.append((xa - g - pad, ya, xa - g, yb))
    V.append((xa - g - pad, ya, xa - g, yb))
    # 100 k varactor bias resistor runs outward to a DC pad
    xr = xa + w2
    comp("Rb", "R", "x", (xr, ya, xr + g, yb), xr, xr + g)
    R.append((xr + g, ya, xr + g + pad, yb))
    # bit 2 runs inward from the leg's side, its choke toward the line
    yb1 = yt - p.yb2_mm * k
    yb0 = yb1 - pad
    comp("C2", "C", "x", (xa - g, yb0, xa, yb1), xa, xa - g)
    R.append((xa - g - pad, yb0, xa - g, yb1))
    comp("P2", "pin", "x", (xa - 2 * g - pad, yb0, xa - g - pad, yb1), xa - g - pad, xa - 2 * g - pad)
    xg = xa - 2 * g - pad
    R.append((xg - gnd, yb0 - 200, xg, yb1))             # 0.3 mm clear of the finger
    V.append((xg - 700, yb0, xg - 200, yb1))
    comp("H2", "choke", "y", (xa - g - pad, yb0 - g, xa - g, yb0), yb0, yb0 - g)
    R.append((xa - g - pad, yb0 - g - pad, xa - g, yb0 - g))
    V.append((xa - g - pad, yb0 - g - pad, xa - g, yb0 - g))
    if yb0 - g - pad < W50 / 2 + 400:
        raise ValueError("bit-2 choke pad too close to the line")
    if xg - gnd < hg + 600:
        raise ValueError("bit-2 ground pad collides with the centre gap")
    return R, V, C


def build_geometry(p: DesignParams) -> dict:
    R, V, C = _resonator(p)
    centres = [0.0] if p.stages == 1 else [-p.pitch_mm * 500, p.pitch_mm * 500]
    rects, vias, comps = [], [], []

    def put(b, s, xc):
        xs = sorted((_s(xc + s * b[0]), _s(xc + s * b[2])))
        return (xs[0], _s(min(b[1], b[3])), xs[1], _s(max(b[1], b[3])))

    for st, xc in enumerate(centres):
        for side, s in (("L", -1.0), ("R", 1.0)):
            rects += [put(r, s, xc) for r in R]
            vias += [put(v, s, xc) for v in V]
            for c in C:
                f = (lambda q: _s(xc + s * q)) if c["axis"] == "x" else _s
                comps.append(dict(c, box=put(c["box"], s, xc), start=f(c["start"]), stop=f(c["stop"]),
                                  stage=st, side=side, port=port_number(p, st, side, c["name"])))
    x_struct = max(r[2] for r in rects)
    y_top = max(r[3] for r in rects)
    x_port = _s(x_struct + 16500)
    g = dict(rects=rects, vias=vias, comps=comps, x_struct=_s(x_struct + 1000), x_port=x_port, y_top=y_top,
             y_lo=-12000.0, y_hi=_s(y_top + 12000), centres=centres,
             board_mm=(round(2 * x_port / 1e3, 1), round((y_top + 4000 + 6000) / 1e3, 1)))
    check_board_size(*g["board_mm"])
    return g


def port_number(p, stage, side, name):
    if name not in COMPS:
        return None
    return 3 + (2 * stage + (side == "R")) * len(COMPS) + COMPS.index(name)


def n_ports(p):
    return 2 + 2 * p.stages * len(COMPS)


def mirror_map(p):
    """Port permutation under x -> -x (component ports are mirrored with their direction, so no sign flips)."""
    m = {1: 2, 2: 1}
    for st in range(p.stages):
        for c in COMPS:
            a = port_number(p, st, "L", c)
            b = port_number(p, p.stages - 1 - st, "R", c)
            m[a], m[b] = b, a
    return m


def excitation_ports(p):
    out, seen = [], set()
    for a, b in sorted(mirror_map(p).items()):
        if a not in seen:
            out.append(a)
            seen.update((a, b))
    return out


# ------------------------------------------------------------------------------- FDTD
def _mesh_lines(p, geom):
    xs, ys = set(), {-W50 / 2, -W50 / 6, W50 / 6, W50 / 2, geom["y_lo"], geom["y_hi"]}
    for b in geom["rects"] + geom["vias"] + [c["box"] for c in geom["comps"]]:
        xs.update((abs(b[0]), abs(b[2])))
        ys.update((b[1], b[3]))
    ys.update((W50 / 2 + p.g_mm * 1e3 / 3, W50 / 2 + p.g_mm * 2e3 / 3))
    xs.update((geom["x_struct"], geom["x_port"]))
    return sorted({v for q in xs for v in (q, -q)}), sorted(ys)


def build_fdtd(p: DesignParams, geom, mode, excite, bias=None, end_criteria=1e-5, want_grid=False):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    from openEMS.physical_constants import EPS0

    h = SUBSTRATE_H_UM
    F = openEMS(NrTS=600000, EndCriteria=end_criteria)
    F.SetGaussExcite(3.0e9, 2.5e9)  # 0.5-5.5 GHz, no DC energy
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
    cu.AddBox([-xst, -W50 / 2, h], [xst, W50 / 2, h], priority=20)
    for s in (-1, 1):
        pec.AddBox([s * xst, -W50 / 2, h], [s * xp, W50 / 2, h], priority=20)
    via = X.AddMetal("vias")
    for r in geom["vias"]:
        via.AddBox([r[0], r[1], 0], [r[2], r[3], h], priority=25)

    ports = {}
    for c in geom["comps"]:
        b, ax = c["box"], "xyz".index(c["axis"])
        a0, a1 = [b[0], b[1], h], [b[2], b[3], h]
        if c["kind"] == "R":
            X.AddLumpedElement(f"Rb{c['stage']}{c['side']}", ny=c["axis"], caps=True, R=R_BIAS, LEtype=0).AddBox(
                a0, a1, priority=30)
        elif mode == "extract":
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
    """Series R-L-C (LEtype=1) on half of the footprint plus, where the model has one, its parallel part."""
    b = c["box"]
    state = bias["state"]
    tag = f"{c['name']}_{c['stage']}{c['side']}"
    f0 = bias["f_hz"]
    w0 = 2 * np.pi * f0
    ac = 0 if c["axis"] == "y" else 1  # axis across the current flow
    mid = 0.5 * (b[ac] + b[ac + 2])
    lo, hi = list(b), list(b)
    lo[ac + 2], hi[ac] = mid, mid

    def el(suffix, box, **kw):
        X.AddLumpedElement(tag + suffix, ny=c["axis"], caps=True, **kw).AddBox(
            [box[0], box[1], h], [box[2], box[3], h], priority=30)

    if c["kind"] == "C":
        cv = {"Cs": p.cs_pf, "C1": p.c1_pf, "C2": p.c2_pf}[c["name"]] * 1e-12
        el("", b, R=float(cap_esr(cv, f0)), L=L_CHIP, C=cv, LEtype=1)
    elif c["kind"] == "varactor":
        s = get_varactor(p.varactor_part)
        v = bias["v"][2 * c["stage"] + (c["side"] == "R")]
        el("_s", lo, R=s.r_s_ohm, L=s.l_s_nh * 1e-9, C=float(s.cj_pf(v)) * 1e-12, LEtype=1)
        el("_p", hi, C=s.c_p_pf * 1e-12, LEtype=0)
    elif c["kind"] == "pin":
        if state[int(c["name"][1]) - 1]:
            el("", b, R=R_PIN_ON, L=L_PIN, LEtype=1)  # no C: a large stand-in C would ring for ~50 ns
        else:  # series equivalent of G || C at f0
            y = G_PIN_OFF * f0 / 2.5e9 + 1j * w0 * C_PIN_OFF
            z = 1 / y
            el("", b, R=float(z.real), L=L_PIN, C=float(-1 / (w0 * z.imag)), LEtype=1)
    elif c["kind"] == "choke":
        el("", b, R=w0 * L_CHOKE * Q_CHOKE, L=L_CHOKE, C=cp_choke(), LEtype=0)
    elif c["kind"] == "L":
        lh = p.li_nh * 1e-9
        el("_s", lo, R=float(w0 * lh / Q_LI), L=lh, LEtype=1)
        el("_p", hi, C=CP_LI, LEtype=0)


GEOM_FIELDS = ("stages", "pitch_mm", "g_mm", "xa_mm", "l1_mm", "w1_mm", "l2_mm", "w2_mm", "xl_mm", "g12_mm", "wf_mm",
               "th_mm", "yb2_mm", "res_um", "nz", "sigma")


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
    key = {k: d[k] for k in GEOM_FIELDS} if mode == "extract" else dict(d, bias=bias)
    if p.stages == 1:
        key.pop("pitch_mm")
    key.update(mode=mode, excite=excite, ec=end_criteria, rev=7 if mode == "extract" else 6)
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


def extract(p, workers=8, threads=1, end_criteria=1e-5):
    """Full N-port S-matrix of the copper; returns (S, metas)."""
    ex = excitation_ports(p)
    res = run_many([((p, "extract", e), dict(threads=threads, end_criteria=end_criteria)) for e in ex], workers)
    n, mm = n_ports(p), mirror_map(p)
    S = np.zeros((len(FREQ), n, n), complex)
    for e, (c, _) in zip(ex, res):
        for i in range(1, n + 1):
            S[:, i - 1, e - 1] = c[i - 1]
            S[:, mm[i] - 1, mm[e] - 1] = c[i - 1]
    asym = np.abs(S - S.transpose(0, 2, 1)).max()
    metas = [m for _, m in res]
    metas[0]["reciprocity_error"] = float(asym)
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


def cell_capacitances(p: DesignParams):
    geom = build_geometry(p)
    _, _, g = build_fdtd(p, geom, "extract", 1, want_grid=True)
    out = {}
    for c in geom["comps"]:
        if c["port"]:
            out.setdefault(c["name"], cell_capacitance(c, *g))
    return out


def cell_correction(c0: dict):
    """Extra C (F, negative) per part that makes the co-sim loads match openEMS's lumped elements: where an element has an
    explicit parallel C (chokes; half the footprint of the varactor and of LI), that C replaces the cell capacitance."""
    keep = dict(D=0.5, LI=0.5, H1=0.0, H2=0.0)
    return {n: (keep.get(n, 1.0) - 1.0) * c for n, c in c0.items()}


def s2y(S):
    I = np.eye(S.shape[-1])
    return np.linalg.solve(I + S, I - S) / Z0


class Cosim:
    """Passive N-port + component models. Varactors stay as explicit loads so biases solve quickly."""

    def __init__(self, S, p: DesignParams, f=FREQ):
        self.p, self.f = p, f
        self.spline = CubicSpline(f, S)
        self.raw = {}
        self.c0 = cell_capacitances(p)
        self.dc = cell_correction(self.c0)
        self.d_ports = [port_number(p, st, sd, "D") - 1 for st in range(p.stages) for sd in "LR"]
        self.cache = {}

    def reduced(self, state, f):
        """(len(f), 2+nD, 2+nD) admittance matrix with every part except the varactors terminated."""
        key = (state, f.tobytes(), self.p)
        if key in self.cache:
            return self.cache[key]
        p = self.p
        rk = key[1]
        if rk not in self.raw:
            self.raw[rk] = s2y(self.spline(f))
        Y = self.raw[rk]
        keep = [0, 1] + self.d_ports
        rest = [i for i in range(n_ports(p)) if i not in keep]
        names = [COMPS[(i - 2) % len(COMPS)] for i in rest]
        yl = np.stack([y_component(n, p, state, f) + 2j * np.pi * f * self.dc[n] for n in names], -1)
        Y = Y.copy()
        for i in self.d_ports:
            Y[:, i, i] += 2j * np.pi * f * self.dc["D"]
        Yr = Y[:, rest][:, :, rest] + yl[:, :, None] * np.eye(len(rest))
        out = Y[:, keep][:, :, keep] - Y[:, keep][:, :, rest] @ np.linalg.solve(Yr, Y[:, rest][:, :, keep])
        if len(self.cache) > 400:
            self.cache.clear()
        if len(self.raw) > 40:
            self.raw = {k: v for k, v in self.raw.items() if len(k) == FG.nbytes}
        self.cache[key] = out
        return out

    def with_parts(self, **parts):
        """Same copper, different components (no re-extraction)."""
        o = object.__new__(Cosim)
        o.__dict__.update(self.__dict__, p=replace(self.p, **parts), cache={})
        return o

    def sparams(self, state, v, f):
        Y = self.reduced(state, f)
        yd = np.stack([y_varactor(self.p.varactor_part, x, f) for x in v], -1)
        D = Y[:, 2:, 2:] + yd[:, :, None] * np.eye(len(v))
        Y2 = Y[:, :2, :2] - Y[:, :2, 2:] @ np.linalg.solve(D, Y[:, 2:, :2])
        I = np.eye(2)
        return np.linalg.solve(I + Z0 * Y2, I - Z0 * Y2)

    # --- closed-form null of one stage -------------------------------------------------------
    def _pair(self, state, v, stage, ft):
        """4-port admittance (line 1, line 2, the stage's two varactor nodes) at ft, other stage at bias v."""
        k = np.searchsorted(FG, ft)
        Y = self.reduced(state, FG)[k] if k < len(FG) and FG[k] == ft else self.reduced(state, np.array([ft]))[0]
        if self.p.stages == 1:
            return Y
        a = [0, 1, 2 + 2 * stage, 3 + 2 * stage]
        o = [i for i in range(2, 6) if i not in a]
        yo = [complex(y_varactor(self.p.varactor_part, v[i - 2], ft)) for i in o]
        return Y[np.ix_(a, a)] - Y[np.ix_(a, o)] @ np.linalg.solve(Y[np.ix_(o, o)] + np.diag(yo), Y[np.ix_(o, a)])

    def null_map(self, state, fts, vlo, vhi, nv=33):
        """Vectorized over frequency (one stage): ([(k, V1, V2)] null bias pairs at fts[k], gap[k]), where gap is the smallest
        distance in pF between the load a null needs and what the varactor supplies. Biases are good to ~10 mV."""
        Y = self.reduced(state, FG)[np.searchsorted(FG, fts)]
        vg = np.linspace(vlo, vhi, nv)
        y = y_varactor(self.p.varactor_part, vg[None, :], fts[:, None])
        e = lambda i, j: Y[:, i, j][:, None]
        c, u1 = e(2, 3), e(2, 2) + y
        r = ((e(1, 0) * c * c + e(1, 3) * e(3, 0) * u1 - c * (e(1, 2) * e(3, 0) + e(1, 3) * e(2, 0)))
             / (e(1, 0) * u1 - e(1, 2) * e(2, 0)) - e(3, 3))
        gap = np.abs(r[:, :, None] - y[:, None, :]).min((1, 2)) / (2 * np.pi * fts) * 1e12
        P, R, Q, T = r[:, :-1, None], np.diff(r, axis=1)[:, :, None], y[:, None, :-1], np.diff(y, axis=1)[:, None, :]
        cr = lambda a, b: a.real * b.imag - a.imag * b.real
        with np.errstate(all="ignore"):
            t, u = cr(Q - P, T) / cr(R, T), cr(Q - P, R) / cr(R, T)
        k, i, j = np.where((t >= 0) & (t <= 1) & (u >= 0) & (u <= 1))
        h = vg[1] - vg[0]
        return list(zip(k, vg[i] + t[k, i, j] * h, vg[j] + u[k, i, j] * h)), gap

    def stage_nulls(self, state, ft, stage=0, v=None, nv=97, nearest=False):
        """Every bias pair (V_left, V_right) in range that gives S21(ft) = 0.

        S21 = 0 is bilinear in the two loads: u2 = (Y21 c^2 + Y24 Y41 u1 - c(Y23 Y41 + Y24 Y31)) / (Y21 u1 - Y23 Y31).
        Sweep V1, then intersect the required-u2 curve with the varactor admittance curve."""
        Y = self._pair(state, v, stage, ft)
        c = Y[2, 3]
        part = self.p.varactor_part
        need = lambda u1: ((Y[1, 0] * c * c + Y[1, 3] * Y[3, 0] * u1 - c * (Y[1, 2] * Y[3, 0] + Y[1, 3] * Y[2, 0]))
                           / (Y[1, 0] * u1 - Y[1, 2] * Y[2, 0]) - Y[3, 3])
        vg = np.linspace(V_LO, V_HI, nv)
        y = y_varactor(part, vg, ft)
        r = need(Y[2, 2] + y)
        P, R, Q, T = r[:-1, None], np.diff(r)[:, None], y[None, :-1], np.diff(y)[None, :]
        cr = lambda a, b: a.real * b.imag - a.imag * b.real
        with np.errstate(all="ignore"):
            t, u = cr(Q - P, T) / cr(R, T), cr(Q - P, R) / cr(R, T)
        out = []
        for i, j in zip(*np.where((t >= 0) & (t <= 1) & (u >= 0) & (u <= 1))):
            h = vg[1] - vg[0]
            x = np.array([vg[i] + t[i, j] * h, vg[j] + u[i, j] * h])
            g = lambda x: (lambda e: np.array([e.real, e.imag]) * 1e3)(
                need(Y[2, 2] + y_varactor(part, x[0], ft)) - y_varactor(part, x[1], ft))
            for _ in range(15):
                e = g(x)
                J = np.array([(g(x + d) - e) / 1e-5 for d in np.eye(2) * 1e-5]).T
                dx = np.linalg.solve(J, -e)
                x = x + np.clip(dx, -0.3, 0.3)
                if abs(dx).max() < 1e-12:
                    break
            if V_LO - 0.02 <= x.min() and x.max() <= V_HI + 0.02:
                out.append((float(x[0]), float(x[1])))
        if not out and nearest:  # no exact null in range: the bias pair that comes closest
            i, j = np.unravel_index(np.argmin(np.abs(r[:, None] - y[None])), (nv, nv))
            out = [(float(vg[i]), float(vg[j]))]
        return out


def channel_biases(cs: Cosim, state, ft, channel_hz):
    """Two stages: bias sets (V1..V4) that minimize the worst |S21| over ft +/- channel/2.

    Seeds offset-tune the stages to the equal-ripple zero positions ft +/- channel/(2 sqrt 2), in either order. The search
    is on the channel itself, so it also works next to a band seam where a stage has no exact null."""
    d = max(channel_hz, 1e6) / (2 * np.sqrt(2))
    fc = np.linspace(ft - channel_hz / 2, ft + channel_hz / 2, 9)
    out, seen = [], []
    for fa, fb in ((ft - d, ft + d), (ft + d, ft - d)):
        for mid in (4.0, 9.0):
            for x, y in itertools.product(cs.stage_nulls(state, fa, 0, (mid,) * 4, 49, True), cs.stage_nulls(state, fb, 1, (mid,) * 4, 49, True)):
                v = np.clip(np.array(x + y), V_LO + 0.01, V_HI - 0.01)
                if any(np.abs(v - k).max() < 0.4 for k in seen):
                    continue
                seen.append(v)
                wt = np.ones(len(fc))
                for _ in range(6):  # iterative re-weighting turns least squares into min-max
                    def res(v):
                        s = cs.sparams(state, v, fc)[:, 1, 0] * 1e2 * wt
                        return np.r_[s.real, s.imag]
                    v = least_squares(res, v, bounds=([V_LO] * 4, [V_HI] * 4), x_scale=0.5).x
                    a = np.abs(cs.sparams(state, v, fc)[:, 1, 0])
                    wt = wt * np.sqrt(a / a.mean() + 0.05)
                    wt /= wt.mean()
                out.append((float(-20 * np.log10(a.max())), tuple(float(q) for q in v)))
    return sorted(out, reverse=True)


def best_depth(cs: Cosim, state, ft, n=41, rounds=7):
    """Deepest |S21(ft)| in dB over the whole bias square for a one-stage filter (works when no exact null exists)."""
    Y = cs._pair(state, None, 0, ft)
    part, lo, hi = cs.p.varactor_part, np.array([V_LO, V_LO]), np.array([V_HI, V_HI])
    for _ in range(rounds):
        a, b = np.linspace(lo[0], hi[0], n), np.linspace(lo[1], hi[1], n)
        u1 = (Y[2, 2] + y_varactor(part, a, ft))[:, None]
        u2 = (Y[3, 3] + y_varactor(part, b, ft))[None, :]
        c = Y[2, 3]
        D = u1 * u2 - c * c
        q = lambda i, j: Z0 * (Y[i, j] - (Y[i, 2] * (u2 * Y[2, j] - c * Y[3, j]) + Y[i, 3] * (u1 * Y[3, j] - c * Y[2, j])) / D)
        y21 = q(1, 0)
        s = np.abs(2 * y21 / ((1 + q(0, 0)) * (1 + q(1, 1)) - y21 * y21))
        i, j = np.unravel_index(np.argmin(s), s.shape)
        st = np.array([a[1] - a[0], b[1] - b[0]])
        c0 = np.array([a[i], b[j]])
        lo, hi = np.maximum(c0 - 2 * st, V_LO), np.minimum(c0 + 2 * st, V_HI)
    return float(20 * np.log10(s[i, j] + 1e-15)), (float(a[i]), float(b[j]))


FG = np.round(np.arange(1.5e9, 3.5e9 + 1, 4e6), 1)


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


def quick(cs: Cosim, state, v, ft, f=FG):
    S = cs.sparams(state, v, f)
    db = 20 * np.log10(np.abs(S[:, 1, 0]) + 1e-15)
    k = int(np.argmin(np.abs(f - ft)))
    bw = width(f, db, k, -3.0)
    if bw is None:
        return None
    m = np.abs(f - ft) > 1.5 * bw
    return dict(state=state, v=tuple(v), bw3=bw / 1e6, il=float(-db[m].min()),
                rl=float(-20 * np.log10(np.abs(S[m, 0, 0]).max())))


def solve_target(cs: Cosim, ft, channel_hz=0.0, channel_goal_db=45.0):
    """Best PIN state and biases for a notch at ft (Hz): the narrowest solution that is matched, low-loss and, with two
    stages, rejects the whole channel by channel_goal_db (or by as much as any PIN state can)."""
    best = None
    for state in PIN_STATES:
        cands = ([(0.0, v) for v in cs.stage_nulls(state, ft)] if cs.p.stages == 1
                 else channel_biases(cs, state, ft, channel_hz))
        for rej, v in cands:
            q = quick(cs, state, v, ft)
            if q is None:
                continue
            q["rank"] = (q["bw3"] + 60 * max(0, 10.5 - q["rl"]) + 200 * max(0, q["il"] - 0.9)
                         + (40 * max(0, channel_goal_db - rej) if cs.p.stages == 2 else 0)
                         # (V1, V2) and (V2, V1) are mirror twins: always take V1 <= V2 so a bias table is smooth
                         + (0.5 if cs.p.stages == 1 and v[0] > v[1] else 0))
            if best is None or q["rank"] < best["rank"]:
                best = q
    return best


def fine_grid(ft, extra=()):
    return np.unique(np.round(np.concatenate([np.arange(1.0e9, 5.0e9 + 1, 2e6), np.arange(ft - 30e6, ft + 30e6 + 1, 1e5),
                                              np.arange(ft - 1e6, ft + 1e6 + 1, 2e3), *extra]), 1))


GATES = GateThresholds(passband_min_ghz=1.5, passband_max_ghz=3.5)


def metrics(f, s11, s21, ft, channel_hz=0.0):
    s = np.zeros((len(f), 2, 2), complex)
    s[:, 0, 0] = s[:, 1, 1] = s11
    s[:, 1, 0] = s[:, 0, 1] = s21
    n = rf.Network(frequency=rf.Frequency.from_f(f, unit="hz"), s=s, z0=Z0)
    d = asdict(evaluate_network(n, search_window_ghz=(ft / 1e9 - 0.1, ft / 1e9 + 0.1), gates=GATES))
    db = 20 * np.log10(np.abs(s21) + 1e-15)
    k = int(np.argmin(np.where(np.abs(f - ft) < 100e6, db, 0)))
    for lv in (20, 30, 40, 60):
        # total width below the level between the outermost crossings of the stop band around ft
        m = np.where((np.abs(f - ft) < 150e6) & (db < -lv))[0]
        w = None
        if len(m):
            w = (f[m[-1]] - f[m[0]]) / 1e6 if db[m[0]:m[-1] + 1].max() < -lv else (width(f, db, k, -lv) or 0) / 1e6
        d[f"bw_{lv}db_mhz"] = round(float(w), 3) if w is not None else None
    d["s11_at_null_db"] = round(float(20 * np.log10(np.abs(s11[k]) + 1e-9)), 1)
    if channel_hz:
        m = np.abs(f - ft) <= channel_hz / 2 + 1
        d["channel_min_rejection_db"] = round(float(-db[m].max()), 2)
    m = (f > 3.5e9) & (f <= 5.0e9)
    d["upper_passband_il_db_3p5_5ghz"] = round(float(-db[m].min()), 2)
    return d


# ------------------------------------------------------------------------------- full-wave trim
def space_map(cs: Cosim, state, v_target, v_used, f, s11, s21, ft, half=90e6):
    """Bias V' at which the co-sim reproduces a full-wave run made at v_used; returns the corrected full-wave bias."""
    m = np.abs(f - ft) <= half
    fm = f[m]
    w = 1 / (np.abs(s21[m]) + (0.03 if cs.p.stages == 1 else 0.01))

    def res(v):
        S = cs.sparams(state, v, fm)
        e = np.r_[(S[:, 1, 0] - s21[m]) * w, (S[:, 0, 0] - s11[m])]
        return np.r_[e.real, e.imag]

    r = least_squares(res, np.clip(v_used, 0.3, 14.7), bounds=([0.2] * len(v_used), [14.8] * len(v_used)), x_scale=0.1)
    return tuple(float(x) for x in np.clip(np.array(v_target) + np.array(v_used) - r.x, 0.2, 14.8)), r.x


def verify(cs: Cosim, states, iters, workers, threads=1):
    """Pure full-wave (lumped RLC parts, no co-sim) runs of every state with space-mapped bias corrections."""
    p = cs.p
    for st in states:
        st["fw_v"], st["fw"] = tuple(st["v"]), []
    for it in range(iters + 1):
        jobs = [((p, "verify", 1), dict(bias=dict(state=list(s["state"]), v=[round(x, 6) for x in s["fw_v"]],
                                                  f_hz=s["ft"]), threads=threads, end_criteria=1e-6)) for s in states]
        for s, (c, meta) in zip(states, run_many(jobs, workers)):
            f = np.unique(np.r_[FREQ, fine_grid(s["ft"])])
            s11, s21 = (CubicSpline(FREQ, c[i])(f) for i in (0, 1))
            m = metrics(f, s11, s21, s["ft"], s.get("channel", 0.0))
            s["fw"].append(dict(iteration=it, v=s["fw_v"], meta=meta, f=f, s11=s11, s21=s21, metrics=m))
            print(f"  [full-wave it{it}] {s['ft'] / 1e9:.2f} GHz V={np.round(s['fw_v'], 3)} f0={m['f0_ghz']} "
                  f"depth={m['notch_depth_db']} BW3={m['bw_3db_ghz']} BW40={m['bw_40db_mhz']} IL={m['max_passband_il_db']} "
                  f"({meta['runtime_s']:.0f} s)", flush=True)
            if it < iters:
                s["fw_v"], s["fit_v"] = space_map(cs, s["state"], s["v"], s["fw_v"], f, s11, s21, s["ft"])
    return states


# ------------------------------------------------------------------------------- part selection
STOCK_PF = tuple(round(0.05 * k, 2) for k in range(2, 20)) + (1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3)
LI_NH = (6.8, 8.2, 10.0, 12.0, 15.0, 18.0, 22.0, 27.0, 33.0)
DESIGN_F = np.round(np.arange(2.172e9, 2.8281e9, 24e6))  # dense: a 100 MHz grid hides holes between the PIN states
V_DESIGN = (1.5, 13.5)  # the parts must cover the band inside this window; the rest of the bias range absorbs tolerances


def part_cost(cs: Cosim, targets=DESIGN_F, nv=33):
    """Widest -3 dB width over tuning plus penalties for uncovered targets, passband loss and mismatch (one stage)."""
    rows, gaps = [None] * len(targets), np.full(len(targets), np.inf)
    for state in PIN_STATES:
        hits, gap = cs.null_map(state, targets, *V_DESIGN, nv)
        gaps = np.minimum(gaps, gap)
        for k, v1, v2 in hits:
            q = quick(cs, state, (v1, v2), targets[k])
            if q and (rows[k] is None or q["bw3"] < rows[k]["bw3"]):
                rows[k] = q
    miss = np.array([q is None for q in rows])
    J = float((40 + 600 * np.tanh(2 * gaps[miss])).sum())  # smooth, so a search can walk toward coverage
    ok = [q for q in rows if q]
    if not ok:
        return 300.0 + J, rows
    bw = np.array([q["bw3"] for q in ok])
    return (J + bw.max() + 0.5 * bw.mean() + 400 * max(0, max(q["il"] for q in ok) - 0.85)
            + 40 * max(0, 11.0 - min(q["rl"] for q in ok))), rows


def optimize_parts(cs: Cosim, maxiter=30, popsize=10, seed=1, snap=True):
    """Differential evolution over Cs, C1, C2, LI on the EM data, then a descent over stock values."""
    from scipy.optimize import differential_evolution

    def mk(x):
        return dict(cs_pf=float(np.exp(x[0])), c1_pf=float(np.exp(x[1])), c2_pf=float(np.exp(x[2])),
                    li_nh=LI_NH[int(min(x[3], len(LI_NH) - 1e-9))])

    def cost(parts, nv=25):
        try:
            return part_cost(cs.with_parts(**parts), nv=nv)[0]
        except np.linalg.LinAlgError:
            return 4000.0

    r = differential_evolution(lambda x: cost(mk(x)), [(np.log(0.3), np.log(3.3)), (np.log(0.1), np.log(1.0)),
                                                      (np.log(0.1), np.log(1.0)), (0, len(LI_NH) - 1e-6)],
                               popsize=popsize, maxiter=maxiter, seed=seed, tol=1e-6, polish=False)
    parts = mk(r.x)
    if snap:
        near = lambda v: sorted(STOCK_PF, key=lambda q: abs(np.log(q / v)))[:3]
        i = LI_NH.index(parts["li_nh"])
        grid = itertools.product(near(parts["cs_pf"]), near(parts["c1_pf"]), near(parts["c2_pf"]),
                                 LI_NH[max(0, i - 1):i + 2])
        trials = [dict(cs_pf=a, c1_pf=b, c2_pf=c, li_nh=d) for a, b, c, d in grid]
        parts = min(trials, key=lambda q: cost(q, 33))
        for _ in range(6):  # coordinate descent over neighbouring stock values
            old = dict(parts)
            for k, stock in (("cs_pf", STOCK_PF), ("c1_pf", STOCK_PF), ("c2_pf", STOCK_PF), ("li_nh", LI_NH)):
                m = stock.index(parts[k])
                parts = min((dict(parts, **{k: v}) for v in stock[max(0, m - 2):m + 3]), key=lambda q: cost(q, 33))
            if parts == old:
                break
    J, rows = part_cost(cs.with_parts(**parts), nv=65)
    return J, parts, rows


def row_text(rows):
    return " ".join("-" if q is None else f"{''.join(map(str, q['state']))}:{q['bw3']:.0f}/{q['il']:.2f}/{q['rl']:.0f}"
                    for q in rows)


# ------------------------------------------------------------------------------- robustness
def power_handling(cs: Cosim, state, v, ft):
    """Incident-power limit at the notch and IIP3 at the notch and 300 MHz above it (repo's shared nonlinear model), plus
    the power at which an OFF PIN diode loses its 10 V reverse bias."""
    p, out = cs.p, {}
    names = [COMPS[(i - 2) % len(COMPS)] for i in range(2, n_ports(p))]
    for tag, f0 in (("notch", ft), ("passband", ft + 3e8)):
        f, w = np.array([f0]), 2 * np.pi * f0
        S = cs.spline(f)[0]
        y = np.array([complex(np.ravel(y_varactor(p.varactor_part, v[cs.d_ports.index(k + 2)], f) if n == "D"
                                       else y_component(n, p, state, f))[0]) + 1j * w * cs.dc[n] for k, n in enumerate(names)])
        g = (1 - Z0 * y) / (1 + Z0 * y)
        r = analyze_port_rf_stress(S, f0, g, cs.d_ports, list(v), p.varactor_part)
        out[f"iip3_{tag}_dbm"] = r["in_notch_iip3_dbm"]
        out[f"p_limit_{tag}_dbm"], out[f"limit_{tag}"] = r["p_safe_dbm"], r["limiting_mechanism"]
        b = np.linalg.solve(np.eye(len(g)) - S[2:, 2:] @ np.diag(g), S[2:, :2]) @ np.array([np.sqrt(2.0), 0])
        u = np.abs(np.sqrt(Z0) * b * (1 + g))  # peak volts per sqrt(W)
        off = [u[k] for k, n in enumerate(names) if n[0] == "P" and not state[int(n[1]) - 1]]
        if off:
            out[f"p_pin_off_{tag}_dbm"] = round(float(20 * np.log10(10.0 / max(off)) + 30), 1)
    return out


def depth_vs_bias_error(cs: Cosim, state, v, ft, dv):
    """Worst |S21(ft)| in dB when every bias is off by +/- dv (DAC step, drift or noise)."""
    f = np.array([ft])
    return max(float(20 * np.log10(abs(cs.sparams(state, np.array(v) + dv * np.array(s), f)[0, 1, 0]) + 1e-15))
               for s in itertools.product((-1, 1), repeat=len(v)))


def tolerance_yield(cs: Cosim, targets, n=60, seed=0, tol_pf=0.02):
    """Monte-Carlo on the parts with the biases re-solved for each sample (that is what calibration does).

    Chip C: +/-tol_pf uniform, LI +/-5 %, each PIN off-capacitance +/-15 %, varactor Cj0 +/-10 % common to the board with
    +/-2 % part-to-part. Cj0 spread is applied as the equivalent junction capacitance change at 5 V. One stage only."""
    rng = np.random.default_rng(seed)
    p = cs.p
    Y = s2y(cs.spline(FG))
    keep = [0, 1] + cs.d_ports
    rest = [i for i in range(n_ports(p)) if i not in keep]
    names = [COMPS[(i - 2) % len(COMPS)] for i in rest]
    nominal = {"Cs": p.cs_pf, "C1": p.c1_pf, "C2": p.c2_pf}
    spec, w = get_varactor(p.varactor_part), 2 * np.pi * FG
    depth, widths = [[] for _ in targets], [[] for _ in targets]
    for _ in range(n):
        scale = 1 + 0.10 * rng.uniform(-1, 1) + 0.02 * rng.uniform(-1, 1, 2 * p.stages)
        draw = rng.uniform(-1, 1, len(rest))
        trial = cs.with_parts()
        for state in PIN_STATES:
            cols = []
            for u, nm in zip(draw, names):
                if nm in nominal:
                    cols.append(y_cap(nominal[nm] + tol_pf * u, FG))
                elif nm == "LI":
                    cols.append(y_ind(p.li_nh * 1e-9 * (1 + 0.05 * u), FG, Q_LI, CP_LI))
                elif nm[0] == "P" and not state[int(nm[1]) - 1]:
                    cols.append(1 / (1j * w * L_PIN + 1 / (G_PIN_OFF * FG / 2.5e9 + 1j * w * C_PIN_OFF * (1 + 0.15 * u))))
                else:
                    cols.append(y_component(nm, p, state, FG))
            yl = np.stack(cols, -1) + 1j * w[:, None] * np.array([cs.dc[nm] for nm in names])
            Yr = Y[:, rest][:, :, rest] + yl[:, :, None] * np.eye(len(rest))
            red = Y[:, keep][:, :, keep] - Y[:, keep][:, :, rest] @ np.linalg.solve(Yr, Y[:, rest][:, :, keep])
            red[:, range(2, len(keep)), range(2, len(keep))] += 1j * w[:, None] * (
                (scale - 1) * float(spec.cj_pf(5.0)) * 1e-12 + cs.dc["D"])
            trial.cache[(state, FG.tobytes(), trial.p)] = red
        for k, ft in enumerate(targets):
            runs = [(*best_depth(trial, st, ft), st) for st in PIN_STATES]
            deep = [r for r in runs if r[0] < -60] or [min(runs)]
            q = [quick(trial, r[2], r[1], ft) for r in deep]
            depth[k].append(max(-120.0, min(r[0] for r in runs)))
            if any(q):
                widths[k].append(min(x["bw3"] for x in q if x))
    pct = lambda a, v: round(100 * float(np.mean(np.array(a) < v)), 1)
    return [dict(f_ghz=round(ft / 1e9, 3), pct_60db=pct(d, -60), pct_40db=pct(d, -40), worst_depth_db=round(-max(d), 1),
                 bw3_mhz_p95=round(float(np.percentile(b, 95)), 1)) for ft, d, b in zip(targets, depth, widths)]


# ------------------------------------------------------------------------------- output
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
RAMP = ("#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e")


def plot_layout(ax, geom, labels=True):
    from matplotlib.patches import Rectangle
    k = 1e-3
    xw = geom["x_struct"] * k + 2
    ax.add_patch(Rectangle((-xw, -W50 / 2 * k), 2 * xw, W50 * k, fc="#e3b48a", ec="none"))
    for r in geom["rects"]:
        ax.add_patch(Rectangle((r[0] * k, r[1] * k), (r[2] - r[0]) * k, (r[3] - r[1]) * k, fc="#e3b48a", ec="none"))
    for r in geom["vias"]:
        ax.add_patch(Rectangle((r[0] * k, r[1] * k), (r[2] - r[0]) * k, (r[3] - r[1]) * k, fc="#8c8c8c", ec="none"))
    col = dict(C="#257de0", pin="#00b894", varactor="#f47230", choke="#6a4ce2", L="#6a4ce2", R="#c2c2c2")
    for c in geom["comps"]:
        b = c["box"]
        ax.add_patch(Rectangle((b[0] * k, b[1] * k), (b[2] - b[0]) * k, (b[3] - b[1]) * k, fc=col[c["kind"]], ec="none"))
        if labels and c["side"] == "R" and c["stage"] == 0:
            dx, dy = {"D": (.6, 0), "P1": (-.65, 0), "Cs": (.7, 0), "C1": (-.65, 0), "C2": (0, .48), "P2": (0, .48),
                      "LI": (.6, 0), "H1": (-1.2, 0), "H2": (.6, 0), "Rb": (1.2, 0)}[c["name"]]
            ax.text((b[0] + b[2]) / 2 * k + dx, (b[1] + b[3]) / 2 * k + dy, c["name"], fontsize=6, color=INK,
                    ha="center", va="center")
    ax.set(xlim=(-xw, xw), ylim=(-3, geom["y_top"] * k + 0.8), aspect="equal", xlabel="x (mm)", ylabel="y (mm)")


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
    """states: dicts with ft, f, s11, s21 (solid curve) and label; layout on top, S-parameters below."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "sans-serif", "text.color": INK, "axes.titlesize": 10, "axes.titlelocation": "left"})
    fig = plt.figure(figsize=(13, 11), dpi=130, layout="constrained")
    gs = fig.add_gridspec(3, 2, height_ratios=(0.8, 1.2, 1))
    ax = fig.add_subplot(gs[0, :])
    plot_layout(ax, geom)
    style(ax)
    ax.grid(False)
    ax.set_title(f"Top copper, {p.stages}-stage, board {geom['board_mm'][0]} x {geom['board_mm'][1]} mm on 59-mil FR408   "
                 "(orange: varactor, green: PIN, blue: capacitor, violet: inductor, grey: via)")
    a1, a2, a3 = fig.add_subplot(gs[1, :]), fig.add_subplot(gs[2, 0]), fig.add_subplot(gs[2, 1])
    n = len(states)
    for i, s in enumerate(states):
        c = RAMP[int(round(i * (len(RAMP) - 1) / max(1, n - 1)))]
        d21, d11 = (20 * np.log10(np.abs(s[k]) + 1e-9) for k in ("s21", "s11"))
        a1.plot(s["f"] / 1e9, d21, color=c, lw=1.6, label=f"{s['ft'] / 1e9:.2f} GHz")
        a2.plot((s["f"] - s["ft"]) / 1e6, d21, color=c, lw=1.6)
        a3.plot(s["f"] / 1e9, d11, color=c, lw=1.4)
    src = "full-wave FDTD" if states[0]["source"] == "fullwave" else "EM / circuit co-simulation"
    a1.set(xlim=(1.0, 5.0), ylim=(-70, 1), xlabel="Frequency (GHz)", ylabel="|S21| (dB)", title=f"Transmission at each tuning state ({src})")
    a1.axhline(-3, color=INK2, lw=1, ls=(0, (6, 4)))
    a1.text(1.02, -5.5, "-3 dB", fontsize=8, color=INK2)
    a1.legend(title="Notch target", frameon=False, fontsize=8, title_fontsize=8, loc="lower right")
    a2.set(xlim=(-60, 60), ylim=(-70, 0), xlabel="Offset from notch target (MHz)", ylabel="|S21| (dB)", title="Notch shape")
    a3.set(xlim=(1.0, 5.0), ylim=(-40, 0), xlabel="Frequency (GHz)", ylabel="|S11| (dB)", title="Input match (10 dB limit dashed)")
    a3.axhline(-10, color=INK2, lw=1, ls=(0, (6, 4)))
    for a in (a1, a2, a3):
        style(a)
    fig.savefig(out)
    plt.close(fig)


def write_s2p(path, f, s11, s21):
    s = np.zeros((len(f), 2, 2), complex)
    s[:, 0, 0] = s[:, 1, 1] = s11  # one-sided excitation; the circuit is nearly but not exactly symmetric
    s[:, 1, 0] = s[:, 0, 1] = s21
    path.parent.mkdir(parents=True, exist_ok=True)
    rf.Network(frequency=rf.Frequency.from_f(f, unit="hz"), s=s, z0=Z0).write_touchstone(str(path))  # keep the .s2p: skrf cuts names at the last dot


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stages", type=int, choices=(1, 2), default=1)
    ap.add_argument("--channel", type=float, default=10.0, help="two-stage: width of the flat stop channel (MHz)")
    ap.add_argument("--targets", type=float, nargs="+", default=[2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8])
    ap.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE", help="override any DesignParams field")
    ap.add_argument("--optimize-parts", action="store_true", help="re-select Cs, C1, C2, LI on the EM data")
    ap.add_argument("--verify", type=float, nargs="*", default=None, help="pure full-wave runs (all targets if no values)")
    ap.add_argument("--refine", type=int, default=3, help="space-mapped bias corrections after the first full-wave run")
    ap.add_argument("--tolerance", type=int, default=0, metavar="N", help="Monte-Carlo samples on part tolerances")
    ap.add_argument("--bias-table", type=float, default=0, metavar="MHZ", help="write bias_table.json at this frequency step")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--geometry-only", action="store_true")
    a = ap.parse_args()
    p = DesignParams(stages=a.stages)
    for kv in a.set:
        k, v = kv.split("=")
        t = type(getattr(p, k))
        p = replace(p, **{k: t(v)})
    geom = build_geometry(p)
    out = OUT_DIR / ("single-stage" if p.stages == 1 else "two-stage")
    out.mkdir(parents=True, exist_ok=True)
    print(f"[geometry] {p.stages}-stage, board {geom['board_mm']} mm, {n_ports(p)} EM ports, {len(excitation_ports(p))} runs")
    if a.geometry_only:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(13, 4), layout="constrained")
        plot_layout(ax, geom)
        fig.savefig(out / "layout.png", dpi=130)
        return
    S, metas = extract(p, a.workers, a.threads)
    print(f"[extract] {metas[0]['cells']} cells, {sum(m['runtime_s'] for m in metas):.0f} s of FDTD, "
          f"reciprocity error {metas[0]['reciprocity_error']:.3f}")
    cs = Cosim(S, p)
    if a.optimize_parts:
        J, parts, rows = optimize_parts(cs)
        print(f"[parts] J={J:.0f} {parts}\n  {row_text(rows)}")
        cs, p = cs.with_parts(**parts), replace(p, **parts)
    ch = a.channel * 1e6 if p.stages == 2 else 0.0
    states = []
    for t in a.targets:
        ft = round(t * 1e9, 1)
        q = solve_target(cs, ft, ch)
        if q is None:
            print(f"  {t:.3f} GHz: no null inside {V_LO}-{V_HI} V")
            continue
        f = fine_grid(ft)
        s = cs.sparams(q["state"], q["v"], f)
        st = dict(ft=ft, state=q["state"], v=q["v"], channel=ch, f=f, s11=s[:, 0, 0], s21=s[:, 1, 0], source="cosim",
                  metrics=metrics(f, s[:, 0, 0], s[:, 1, 0], ft, ch),
                  power=power_handling(cs, q["state"], q["v"], ft),
                  depth_1mv_db=round(depth_vs_bias_error(cs, q["state"], q["v"], ft, 1e-3), 1),
                  depth_5mv_db=round(depth_vs_bias_error(cs, q["state"], q["v"], ft, 5e-3), 1))
        m = st["metrics"]
        print(f"  {t:.3f} GHz PIN={q['state']} V={np.round(q['v'], 3)} depth={m['notch_depth_db']:.0f} BW3={1e3 * m['bw_3db_ghz']:.0f} MHz"
              f" ({m['fbw_3db_pct']} %) BW20={m['bw_20db_mhz']} BW40={m['bw_40db_mhz']} IL={m['max_passband_il_db']} "
              f"RL={m['min_passband_rl_db']} chan={m.get('channel_min_rejection_db')} Pmax={st['power']['p_limit_notch_dbm']} dBm "
              f"gates={'PASS' if m['passes_all'] else 'FAIL'}")
        write_s2p(out / "s2p" / f"cosim_{t:.2f}GHz.s2p", f, st["s11"], st["s21"])
        states.append(st)
    table = None
    if a.bias_table:
        step = a.bias_table * 1e6
        table = []
        for ft in np.round(np.arange(2.2e9, 2.8e9 + 1, step)):
            q = solve_target(cs, ft, ch)
            table.append(dict(f_ghz=ft / 1e9, pin_bits=q["state"], v=[round(x, 3) for x in q["v"]], bw3_mhz=round(q["bw3"], 1),
                              passband_il_db=round(q["il"], 2), passband_rl_db=round(q["rl"], 1)) if q else dict(f_ghz=ft / 1e9, pin_bits=None))
        (out / "bias_table.json").write_text(json.dumps(table, indent=1))
        ok = [q for q in table if q["pin_bits"]]
        print(f"[bias table] {len(ok)}/{len(table)} targets nulled, BW3 {min(q['bw3_mhz'] for q in ok)}-{max(q['bw3_mhz'] for q in ok)} MHz")
    tol = tolerance_yield(cs, np.array([2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8]) * 1e9, a.tolerance) if a.tolerance else None
    if tol:
        print("[tolerance]", tol)
    if a.verify is not None:
        pick = [s for s in states if not a.verify or any(abs(s["ft"] / 1e9 - v) < 1e-6 for v in a.verify)]
        verify(cs, pick, a.refine, a.workers, a.threads)
        for s in pick:
            b = final_fullwave(s)
            write_s2p(out / "s2p" / f"fullwave_{s['ft'] / 1e9:.2f}GHz.s2p", b["f"], b["s11"], b["s21"])
    clean = lambda s: {k: (clean(v) if isinstance(v, dict) else v) for k, v in s.items() if k not in ("f", "s11", "s21", "fw", "fit_v", "fw_v")}
    rec = []
    for s in states:
        d = clean(s)
        if "fw" in s:
            d["fullwave"] = [clean(r) for r in s["fw"]]
            d["fullwave_final_iteration"] = final_fullwave(s)["iteration"]
        rec.append(d)
    (out / "summary.json").write_text(json.dumps(dict(
        design=DESIGN, solver="openEMS 3D FDTD N-port + co-simulation" + (" + pure full-wave verification" if a.verify is not None else ""),
        substrate=f"{SUBSTRATE_MATERIAL}, er={SUBSTRATE_ER}, tan d={SUBSTRATE_TAND}, h={SUBSTRATE_H_UM / 1e3:.3f} mm",
        params=asdict(p), board_mm=geom["board_mm"], gates=asdict(GATES), extraction=metas, tolerance=tol, states=rec), indent=2, default=float))
    fw = [dict(final_fullwave(s), ft=s["ft"], source="fullwave") for s in states if "fw" in s]
    if states:
        overview(p, geom, fw or states, out / "overview.png")
    print(f"wrote {out / 'summary.json'}")


def final_fullwave(s):
    """The last bias correction. Not the deepest run: below about -60 dB the depth is FDTD truncation noise."""
    return s["fw"][-1]


if __name__ == "__main__":
    main()
