"""Varactor-tuned ABSORPTIVE-PAIR notch filter on 59-mil Isola FR408 (openEMS 3D FDTD + co-sim).

Topology (Jachowski, "Compact, frequency-agile, absorptive bandstop filters", IMS 2005,
doi:10.1109/MWSYM.2005.1516645; Jachowski & Rauscher, "Frequency-agile bandstop filter with
tunable attenuation", IMS 2009, doi:10.1109/MWSYM.2009.5165780):

                         ●  shared ground via (magnetic k12)
                   ┌─────┴─────┐ bridge
                   │stub1│stub2│      two wide shorted stubs, gap bridged by C12 (electric k12)
        tab1 ┌─────┤R1 ═C12═ R2├─────┐ tab2   thin inductive tabs (frequency-compensated Qe)
             │     Cs1        Cs2    │
             │     D1▲        ▲D2    │        SMV220x varactors to ground, bias via 100 kΩ
        Port1──Cc1─A──────────────B─Cc2──Port2       50 Ω line, A→B ≈ 90–100°

Two lossy varactor-tuned resonators are coupled to the through line at points ~90° apart
and to each other (mixed magnetic + electric coupling). The direct line path and the
resonator-pair path cancel, so |S21| → 0 at f0 for ANY resonator Qu: the null depth is set
by the two bias voltages (V1, V2), not by Qu. The −3 dB width cannot go below ≈ 2·f0/Qu
(Lee et al., IMS 2014, doi:10.1109/MWSYM.2014.6848573); with SMV220x varactors on FR408
Qu ≈ 25–45, so the width is varactor-Q limited (see docs/absorptive-notch-research.md).

Workflow (cached in sim/out/absorptive-pair-notch/):
  1. EXTRACT: openEMS solves the passive copper with a 50 Ω lumped port in place of EVERY
     chip component (D1, D2, Cc1, Cc2, Cs1, Cs2, C12) -> 9-port S-matrix. The layout and
     mesh are exactly mirror-symmetric, so 5 FDTD runs give all 9 columns.
  2. CO-SIM: chip capacitors (C + ESR + ESL) and the Skyworks SPICE varactor model terminate
     the internal ports. Chip values are optimized and (V1, V2) solved for an exact null.
  3. VERIFY: pure full-wave openEMS runs with every component as a lumped RLC element
     (varactor = series Rs+Ls+Cj(V), LEtype=1, plus parallel Cp) at the solved voltages.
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
    TARGET_F_MAX_GHZ,
    TARGET_F_MIN_GHZ,
    VARACTOR_V_MAX,
    VARACTOR_V_MIN,
    check_board_size,
    get_varactor,
)
from evaluate import GateThresholds, evaluate_network

DESIGN = "absorptive-pair-notch"
OUT_DIR = SIM_ROOT / "out" / DESIGN
Z0 = 50.0
GRID_UM = 10.0

# EM port numbering. 1/2 = MSL ports; internal ports replace chip components.
PORTS = {"D1": 3, "D2": 4, "Cc1": 5, "Cc2": 6, "Cs1": 7, "Cs2": 8, "C12": 9}
MIRROR = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5, 7: 8, 8: 7, 9: 9}
ETA = {k: (-1.0 if k == 9 else 1.0) for k in MIRROR}  # C12 port reverses under the x-mirror
EXCITE = (1, 3, 5, 7, 9)
NPORT = 9


@dataclass(frozen=True)
class DesignParams:
    varactor_part: str = "SMV2201-040LF"  # widest Cj swing: bias margin at both band edges with Cs = 10 pF
    xa_mm: float = 10.0          # coupling points A/B at x = -/+xa on the line top edge
    w_t_mm: float = 0.30         # inductive tab width
    y_s0_mm: float = 6.0         # bottom (open end) of the resonator stubs
    w_r_mm: float = 3.00         # stub width
    l_r_mm: float = 9.0          # stub length (open end -> bridge)
    w_b_mm: float = 2.40         # bridge width (top, shared via)
    y_tap_mm: float = 5.0        # tab joins the stub this far above its open end (tapped coupling)
    g12_mm: float = 2.00         # gap between the two stubs (C12 0402 lands across it)
    via_mm: float = 1.40         # shared ground via (square)
    # chip components (co-sim optimizes these; verify uses them)
    cc_pf: float = 0.6           # 0402 C0G; nulls hold for Cc +/-10 %
    cs_pf: float = 10.0          # 0402 C0G DC block (varactor almost directly on the stub)
    c12_pf: float = 0.15         # 0402 C0G across the stub gap; nulls hold for 0.13-0.16 pF
    chip_esr_ohm: float = 0.10
    chip_esl_nh: float = 0.20
    # footprint details
    g_chip_mm: float = 0.45
    w_chip_mm: float = 0.50
    xpad_mm: float = 0.60
    gpad_mm: float = 1.00
    gvia_mm: float = 0.50
    r_bias_ohm: float = 100e3
    l_feed_mm: float = 16.0
    flip: bool = False           # True: shorted ends + shared via next to the line (short tap tabs)


def _s(v: float) -> float:
    return round(v / GRID_UM) * GRID_UM


def _box(x0, y0, x1, y1):
    return (_s(min(x0, x1)), _s(min(y0, y1)), _s(max(x0, x1)), _s(max(y0, y1)))


def build_geometry(p: DesignParams) -> dict:
    """Copper rects, vias and component boxes in um; exactly mirror-symmetric about x = 0."""
    if p.flip:
        return _build_flipped(p, [], [], [])
    W = FEED_W50_UM
    k = 1e3
    xa, wt, ys0, wr, lr, wb = p.xa_mm * k, p.w_t_mm * k, p.y_s0_mm * k, p.w_r_mm * k, p.l_r_mm * k, p.w_b_mm * k
    g12, g, wc, xp, gp, gv = p.g12_mm * k, p.g_chip_mm * k, p.w_chip_mm * k, p.xpad_mm * k, p.gpad_mm * k, p.gvia_mm * k
    y0 = _s(W / 2 + g)
    if xa < g12 / 2 + wr + 1500:
        raise ValueError("xa too small: tab would overlap the stubs")
    if ys0 - 2 * g - xp - gp < W / 2 + 900:
        raise ValueError("y_s0 too low for the Cs/varactor chain")

    rects, vias, comps = [], [], []
    ytop = ys0 + lr
    rects.append(_box(-g12 / 2 - wr, ytop, g12 / 2 + wr, ytop + wb))                  # bridge
    vias.append(_box(-p.via_mm * k / 2, ytop + wb / 2 - p.via_mm * k / 2, p.via_mm * k / 2, ytop + wb / 2 + p.via_mm * k / 2))
    comps.append(dict(name="C12", kind="C", dir="x", box=_box(-g12 / 2, ys0, g12 / 2, ys0 + wc),
                      start=-g12 / 2, stop=g12 / 2))
    for i, s in ((1, -1.0), (2, 1.0)):
        rects.append(_box(s * g12 / 2, ys0, s * (g12 / 2 + wr), ytop))                  # stub
        # tab: pad at the line, vertical leg, horizontal leg into the stub's outer edge
        rects.append(_box(s * xa - xp / 2, y0, s * xa + xp / 2, y0 + xp))
        yt = ys0 + p.y_tap_mm * k
        if yt + wt > ytop:
            raise ValueError("tap above the top of the stub")
        rects.append(_box(s * xa - wt / 2, y0, s * xa + wt / 2, yt + wt))
        rects.append(_box(s * xa, yt, s * (g12 / 2 + wr), yt + wt))
        comps.append(dict(name=f"Cc{i}", kind="C", dir="y", box=_box(s * xa - wc / 2, W / 2, s * xa + wc / 2, y0),
                          start=W / 2, stop=y0))
        # Cs / varactor chain hanging below the stub's open end
        xc = s * (g12 / 2 + wr / 2)
        yx1 = ys0 - g; yx0 = yx1 - xp; yg1 = yx0 - g; yg0 = yg1 - gp
        comps.append(dict(name=f"Cs{i}", kind="C", dir="y", box=_box(xc - wc / 2, yx1, xc + wc / 2, ys0),
                          start=ys0, stop=yx1))
        rects.append(_box(xc - xp / 2, yx0, xc + xp / 2, yx1))                          # cathode / bias pad
        comps.append(dict(name=f"D{i}", kind="varactor", dir="y", box=_box(xc - wc / 2, yg1, xc + wc / 2, yx0),
                          start=yg1, stop=yx0,                                          # anode(GND) -> cathode
                          series_box=_box(xc - wc / 2, yg1, xc, yx0),
                          cp_box=_box(xc + 100, yg1, xc + wc / 2, yx0)))
        rects.append(_box(xc - gp / 2, yg0, xc + gp / 2, yg1))                          # anode ground pad
        vias.append(_box(xc - gv / 2, yg0 + gp / 2 - gv / 2, xc + gv / 2, yg0 + gp / 2 + gv / 2))
        # 100 k bias resistor from the cathode pad outward to a DC pad
        xr0 = xc + s * xp / 2
        comps.append(dict(name=f"Rb{i}", kind="R", dir="x", box=_box(xr0, yx0 + 50, xr0 + s * g, yx1 - 50)))
        rects.append(_box(xr0 + s * g, yx0, xr0 + s * (g + xp), yx1))

    return _finish_geometry(p, rects, vias, comps, ytop, wb)


def _build_flipped(p: DesignParams, rects, vias, comps) -> dict:
    """Flipped pair: shorted ends + shared-via bridge next to the line, open ends (C12, Cs, varactor) on top.
    The tap sits y_tap below the open end, i.e. (l_r - y_tap) above the short, so the feed tab stays short."""
    W = FEED_W50_UM
    k = 1e3
    xa, wt, ys0, wr, lr, wb = p.xa_mm * k, p.w_t_mm * k, p.y_s0_mm * k, p.w_r_mm * k, p.l_r_mm * k, p.w_b_mm * k
    g12, g, wc, xp, gp, gv = p.g12_mm * k, p.g_chip_mm * k, p.w_chip_mm * k, p.xpad_mm * k, p.gpad_mm * k, p.gvia_mm * k
    y0 = _s(W / 2 + g)
    if xa < g12 / 2 + wr + 1000:
        raise ValueError("xa too small: tab would overlap the stubs")
    if ys0 - wb < W / 2 + 1000:
        raise ValueError("y_s0 too low: bridge closer than 1 mm to the line")
    ytop = ys0 + lr
    rects.append(_box(-g12 / 2 - wr, ys0 - wb, g12 / 2 + wr, ys0))                     # bridge (short end)
    vias.append(_box(-p.via_mm * k / 2, ys0 - wb / 2 - p.via_mm * k / 2, p.via_mm * k / 2, ys0 - wb / 2 + p.via_mm * k / 2))
    comps.append(dict(name="C12", kind="C", dir="x", box=_box(-g12 / 2, ytop - wc, g12 / 2, ytop),
                      start=-g12 / 2, stop=g12 / 2))
    yt = ytop - p.y_tap_mm * k
    if yt < ys0 or yt + wt > ytop:
        raise ValueError("tap outside the stub")
    for i, s in ((1, -1.0), (2, 1.0)):
        rects.append(_box(s * g12 / 2, ys0, s * (g12 / 2 + wr), ytop))                  # stub
        rects.append(_box(s * xa - xp / 2, y0, s * xa + xp / 2, y0 + xp))                # Cc landing pad
        rects.append(_box(s * xa - wt / 2, y0, s * xa + wt / 2, yt + wt))                # vertical tab
        rects.append(_box(s * xa, yt, s * (g12 / 2 + wr), yt + wt))                      # horizontal tab
        comps.append(dict(name=f"Cc{i}", kind="C", dir="y", box=_box(s * xa - wc / 2, W / 2, s * xa + wc / 2, y0),
                          start=W / 2, stop=y0))
        xc = s * (g12 / 2 + wr / 2)
        yx0 = ytop + g; yx1 = yx0 + xp; yg0 = yx1 + g; yg1 = yg0 + gp
        comps.append(dict(name=f"Cs{i}", kind="C", dir="y", box=_box(xc - wc / 2, ytop, xc + wc / 2, yx0),
                          start=ytop, stop=yx0))
        rects.append(_box(xc - xp / 2, yx0, xc + xp / 2, yx1))                          # cathode / bias pad
        comps.append(dict(name=f"D{i}", kind="varactor", dir="y", box=_box(xc - wc / 2, yx1, xc + wc / 2, yg0),
                          start=yg0, stop=yx1,                                          # anode(GND) -> cathode
                          series_box=_box(xc - wc / 2, yx1, xc, yg0),
                          cp_box=_box(xc + 100, yx1, xc + wc / 2, yg0)))
        rects.append(_box(xc - gp / 2, yg0, xc + gp / 2, yg1))                          # anode ground pad
        vias.append(_box(xc - gv / 2, yg0 + gp / 2 - gv / 2, xc + gv / 2, yg0 + gp / 2 + gv / 2))
        xr0 = xc + s * xp / 2
        comps.append(dict(name=f"Rb{i}", kind="R", dir="x", box=_box(xr0, yx0 + 50, xr0 + s * g, yx1 - 50)))
        rects.append(_box(xr0 + s * g, yx0, xr0 + s * (g + xp), yx1))
    return _finish_geometry(p, rects, vias, comps, ytop, wb)


def _finish_geometry(p, rects, vias, comps, ytop, wb) -> dict:
    W = FEED_W50_UM
    k = 1e3
    x_struct = max(max(abs(r[0]), abs(r[2])) for r in rects + vias)
    x_port = _s(x_struct + p.l_feed_mm * k)
    line = _box(-x_port, -W / 2, x_port, W / 2)
    y_top = max(r[3] for r in rects)
    geom = dict(rects=rects, vias=vias, comps=comps, line_rects=[line], feed=line, x_port=x_port,
                y_dom_neg=-12000.0, y_dom_pos=_s(y_top + 12000.0), z_air=12000.0, xa=p.xa_mm * k, ytop=ytop, wb=wb,
                y_max=y_top)
    geom["board_mm"] = (round(2 * x_port / 1e3, 2), round((geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3, 2))
    check_board_size(*geom["board_mm"])
    return geom


# ----------------------------------------------------------------------------- component models
def chip_c_z(c_pf, f_hz, p: DesignParams):
    w = 2 * np.pi * np.asarray(f_hz)
    if c_pf <= 0:  # unpopulated footprint = open circuit
        return np.full(w.shape, np.inf + 0j)
    return p.chip_esr_ohm + 1j * w * p.chip_esl_nh * 1e-9 + 1 / (1j * w * c_pf * 1e-12)


def varactor_z(part: str, v, f_hz):
    """Skyworks SPICE model: (Rs + jwLs + 1/jwCj(V)) || jwCp (v may be an array)."""
    s = get_varactor(part)
    v = np.asarray(v, float)
    if np.any(v < VARACTOR_V_MIN) or np.any(v > VARACTOR_V_MAX):
        raise ValueError("bias outside 0-15 V")
    cj = s.c_j0_pf / (1.0 + v / s.v_j_v) ** s.m
    w = 2 * np.pi * np.asarray(f_hz)
    zs = s.r_s_ohm + 1j * w * s.l_s_nh * 1e-9 + 1 / (1j * w * cj * 1e-12)
    return 1 / (1 / zs + 1j * w * s.c_p_pf * 1e-12)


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
    F.SetGaussExcite(2.75e9, 2.25e9)  # 0.5-5 GHz, zero DC energy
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
    mesh.SetLines("x", np.unique(np.round(np.concatenate([-half, half]), 2)))  # exact mirror symmetry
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
    cvals = {"Cc": p.cc_pf, "Cs": p.cs_pf, "C12": p.c12_pf}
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
        elif c["kind"] == "C":
            cv = cvals["C12" if c["name"] == "C12" else c["name"][:2]]
            el = CSX.AddLumpedElement(c["name"], ny=d, caps=True, C=cv * 1e-12, R=p.chip_esr_ohm,
                                      L=p.chip_esl_nh * 1e-9, LEtype=1)
            el.AddBox([b[0], b[1], h], [b[2], b[3], h], priority=30)
        else:  # varactor, full SPICE model
            v = v_bias[int(c["name"][1]) - 1]
            sb, cb = c["series_box"], c["cp_box"]
            es = CSX.AddLumpedElement(c["name"] + "_series", ny=d, caps=True, R=spec.r_s_ohm,
                                      L=spec.l_s_nh * 1e-9, C=spec.cj_pf(v) * 1e-12, LEtype=1)
            es.AddBox([sb[0], sb[1], h], [sb[2], sb[3], h], priority=30)
            ep = CSX.AddLumpedElement(c["name"] + "_Cp", ny=d, caps=True, C=spec.c_p_pf * 1e-12, LEtype=0)
            ep.AddBox([cb[0], cb[1], h], [cb[2], cb[3], h], priority=30)

    xp = geom["x_port"]
    fy0, fy1 = -W / 2, W / 2
    ports[1] = F.AddMSLPort(1, metal, [-xp, fy0, h], [-xp + 14000.0, fy1, 0.0], "x", "z",
                            excite=(-1 if excite == 1 else 0), FeedShift=6500.0, MeasPlaneShift=11000.0, priority=15)
    ports[2] = F.AddMSLPort(2, metal, [xp, fy0, h], [xp - 14000.0, fy1, 0.0], "x", "z",
                            excite=(-1 if excite == 2 else 0), FeedShift=6500.0, MeasPlaneShift=11000.0, priority=15)
    n = [len(mesh.GetLines(d)) for d in "xyz"]
    return F, CSX, ports, n


def geom_key(p: DesignParams) -> dict:
    """Fields that change the EM extraction (component values and bias do not)."""
    d = asdict(p)
    for k in ("cc_pf", "cs_pf", "c12_pf", "chip_esr_ohm", "chip_esl_nh", "varactor_part"):
        d.pop(k)
    if not d["flip"]:  # keep caches made before the flip option existed valid
        d.pop("flip")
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


def extract_nport(p: DesignParams, freq_hz, threads=2, workers=2, tag="g") -> tuple[np.ndarray, list]:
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
    S = 0.5 * (S + np.transpose(S, (0, 2, 1)))  # enforce reciprocity
    return S, [r["meta"] for r in res]


# ----------------------------------------------------------------------------- co-simulation
def terminations(p: DesignParams, f_hz, v1, v2, cc, cs, c12):
    """Reflection coefficients of the 7 internal-port loads, shape (..., 7) in port order 3..9."""
    f_hz = np.asarray(f_hz)
    v1, v2 = np.broadcast_arrays(np.asarray(v1, float), np.asarray(v2, float))
    zs = [varactor_z(p.varactor_part, v1, f_hz), varactor_z(p.varactor_part, v2, f_hz),
          chip_c_z(cc, f_hz, p), chip_c_z(cc, f_hz, p), chip_c_z(cs, f_hz, p), chip_c_z(cs, f_hz, p),
          chip_c_z(c12, f_hz, p)]
    zs = np.broadcast_arrays(*zs)
    return np.stack([np.where(np.isinf(z), 1.0 + 0j, (z - Z0) / (np.where(np.isinf(z), 1.0, z) + Z0))
                     for z in zs], axis=-1)


def reduce_2port(S, gam):
    """S: (N, 9, 9), gam: (N, 7) -> (N, 2, 2) with internal ports terminated."""
    Spp, Spi, Sip, Sii = S[:, :2, :2], S[:, :2, 2:], S[:, 2:, :2], S[:, 2:, 2:]
    G = gam[:, :, None] * np.eye(7)[None]
    M = np.linalg.solve(np.eye(7)[None] - Sii @ G, Sip)
    return Spp + Spi @ G @ M


def cosim_2port(S, f_hz, p, v1, v2, cc, cs, c12):
    return reduce_2port(S, terminations(p, f_hz, v1, v2, cc, cs, c12))


def solve_null(S, f_hz, p, f_t_hz, cc, cs, c12, ngrid=61):
    k = int(np.argmin(np.abs(f_hz - f_t_hz)))
    Sk, fk = S[k], f_hz[k]
    g = np.linspace(VARACTOR_V_MIN, VARACTOR_V_MAX, ngrid)
    V1, V2 = [a.ravel() for a in np.meshgrid(g, g)]
    gam = terminations(p, np.full(V1.shape, fk), V1, V2, cc, cs, c12)
    s21 = reduce_2port(np.broadcast_to(Sk, (len(V1),) + Sk.shape), gam)[:, 1, 0]
    i0 = int(np.argmin(np.abs(s21)))
    one = lambda v: cosim_2port(Sk[None], np.array([fk]), p, v[0], v[1], cc, cs, c12)[0, 1, 0]
    r = least_squares(lambda v: [1e3 * one(v).real, 1e3 * one(v).imag], (V1[i0], V2[i0]),
                      bounds=([VARACTOR_V_MIN] * 2, [VARACTOR_V_MAX] * 2), xtol=1e-15, ftol=1e-15, gtol=1e-15)
    return (float(r.x[0]), float(r.x[1])), float(20 * np.log10(abs(one(r.x)) + 1e-300)), float(fk)


def bw_at(f, s21_db, i0, level):
    if s21_db[i0] > level:
        return None
    lo = hi = i0
    while lo > 0 and s21_db[lo - 1] < level: lo -= 1
    while hi < len(f) - 1 and s21_db[hi + 1] < level: hi += 1
    return float(f[hi] - f[lo])


def quick_metrics(S, f_hz, p, f_t_hz, chips, null_req=-60.0):
    (v1, v2), dnull, fk = solve_null(S, f_hz, p, f_t_hz, *chips)
    if dnull > null_req:
        return None, (v1, v2), dnull
    m = (f_hz > fk - 0.45e9) & (f_hz < fk + 0.45e9)
    s2 = cosim_2port(S[m], f_hz[m], p, v1, v2, *chips)
    d = 20 * np.log10(np.abs(s2[:, 1, 0]) + 1e-300)
    i0 = int(np.argmin(np.abs(f_hz[m] - fk)))
    return dict(bw3=bw_at(f_hz[m], d, i0, -3), bw10=bw_at(f_hz[m], d, i0, -10), s11_null=float(
        20 * np.log10(abs(s2[i0, 0, 0]) + 1e-300))), (v1, v2), dnull


def optimize_chips(S, f_hz, p, targets_hz, bounds=((0.2, 6.0), (0.3, 6.0), (0.0, 0.6)), maxiter=40, seed=1,
                   il_max_db=None):
    """Choose Cc, Cs, C12 minimizing the worst −3 dB width with a ≥60 dB null at every target.
    With `il_max_db`, passband loss above it (spurious pair modes) costs 50 MHz per dB."""
    def cost(x):
        worst, infeas, il_pen = 0.0, 0.0, 0.0
        for ft in targets_hz:
            m, v, dn = quick_metrics(S, f_hz, p, ft, x)
            if m is None:
                infeas += 60 + dn
                continue
            worst = max(worst, m["bw3"] if m["bw3"] else 900e6)
            if il_max_db is not None and m["bw3"]:
                il_pen = max(il_pen, passband_il(S, f_hz, p, v, x, ft, m["bw3"]) - il_max_db)
        return 1e10 + infeas * 1e8 if infeas > 0 else worst + il_pen * 50e6
    r = differential_evolution(cost, bounds, maxiter=maxiter, popsize=10, seed=seed, tol=1e-7, polish=False)
    return tuple(float(v) for v in r.x), float(r.fun)


def passband_il(S, f_hz, p, v, chips, f0, bw3, band=(1.5e9, 3.5e9), guard=1.5):
    """Worst |S21| loss in `band` outside f0 ± guard·BW3 (coarse 4 MHz grid)."""
    m = (f_hz >= band[0]) & (f_hz <= band[1]) & (np.abs(f_hz - f0) > guard * bw3)
    m &= (np.arange(len(f_hz)) % 8 == 0)
    if not m.any():  # notch so wide it covers the whole band; its BW3 already carries the penalty
        return 0.0
    s21 = cosim_2port(S[m], f_hz[m], p, v[0], v[1], *chips)[:, 1, 0]
    return float(-20 * np.log10(np.abs(s21).min()))


def optimize_chips_robust(S, f_hz, p, targets_hz, cc_tol=0.15, il_max_db=1.0, maxiter=30, seed=1,
                          bounds=((0.1, 1.0), (0.5, 10.0), (0.0, 1.0))):
    """Like optimize_chips, but on SNAPPED standard values, requiring the null to survive Cc·(1−cc_tol)
    (over-coupling margin for part tolerance) and penalizing passband loss > il_max_db."""
    def cost(x):
        chips = tuple(snap_chip_pf(c) for c in x)
        if chips[0] <= 0 or chips[1] <= 0:
            return 1e12
        worst, infeas, il_pen = 0.0, 0.0, 0.0
        for ft in targets_hz:
            m, v, dn = quick_metrics(S, f_hz, p, ft, chips)
            if m is None or not m["bw3"]:
                infeas += 60 + dn
                continue
            _, _, dn_tol = quick_metrics(S, f_hz, p, ft, (chips[0] * (1 - cc_tol),) + chips[1:])
            infeas += max(0.0, 60 + dn_tol)
            worst = max(worst, m["bw3"])
            il_pen = max(il_pen, passband_il(S, f_hz, p, v, chips, ft, m["bw3"]) - il_max_db)
        if infeas > 0:
            return 1e10 + infeas * 1e8
        return worst + max(0.0, il_pen) * 50e6
    r = differential_evolution(cost, bounds, maxiter=maxiter, popsize=10, seed=seed, tol=1e-7, polish=False)
    return tuple(snap_chip_pf(c) for c in r.x), float(r.fun)


E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5,
       8.2, 9.1]


def snap_chip_pf(c: float) -> float:
    """Nearest purchasable 0402 C0G value: 0.1 pF steps below 1 pF (e.g. Murata GJM15), E24 above."""
    if c < 0.05:
        return 0.0
    if c < 0.95:
        return round(round(c * 10) / 10, 2)
    return min(E24 + [10 * e for e in E24], key=lambda e: abs(e - c))


def notch_metrics(ntwk: rf.Network, f_t_ghz: float) -> dict:
    m = evaluate_network(ntwk, search_window_ghz=(f_t_ghz - 0.15, f_t_ghz + 0.15),
                         gates=GateThresholds(min_notch_depth_db=60.0, passband_min_ghz=1.5, passband_max_ghz=3.5))
    d = asdict(m)
    f = ntwk.f
    s21 = 20 * np.log10(np.abs(ntwk.s[:, 1, 0]) + 1e-300)
    i0 = int(np.argmin(s21))
    for lvl in (20, 40, 60):
        b = bw_at(f, s21, i0, -lvl)
        d[f"bw_{lvl}db_mhz"] = round(b / 1e6, 4) if b is not None else None
    return d


# ----------------------------------------------------------------------------- plotting
def plot_layout(ax, geom, title="Copper layout (top)"):
    fx0, fy0, fx1, fy1 = geom["feed"]
    ax.add_patch(patches.Rectangle((fx0 / 1e3, geom["y_dom_neg"] / 1e3), (fx1 - fx0) / 1e3,
                                   (geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3, fc="#eef5ee", ec="#9ca3af",
                                   ls="--", lw=0.8))
    for (x0, y0, x1, y1) in geom["rects"] + geom["line_rects"]:
        ax.add_patch(patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                                       fc="#b87333", ec="#5c3614", lw=0.5))
    for (x0, y0, x1, y1) in geom["vias"]:
        ax.add_patch(patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3, fc="#111827", ec="none"))
    colors = {"C": "#2563eb", "R": "#6b7280", "varactor": "#dc2626"}
    for c in geom["comps"]:
        b = c["box"]
        ax.add_patch(patches.Rectangle((b[0] / 1e3, b[1] / 1e3), (b[2] - b[0]) / 1e3, (b[3] - b[1]) / 1e3,
                                       fc=colors[c["kind"]], ec="none"))
        if c["kind"] != "R":
            ax.annotate(c["name"], ((b[0] + b[2]) / 2e3, b[1] / 1e3), fontsize=6, ha="center", va="top")
    ax.set_aspect("equal")
    ax.set_xlim(fx0 / 1e3, fx1 / 1e3)
    ax.set_ylim(geom["y_dom_neg"] / 1e3, geom["y_dom_pos"] / 1e3)
    ax.set_xlabel("x (mm)"); ax.set_ylabel("y (mm)"); ax.set_title(title, fontsize=10)


def make_plot(p, geom, states, out_png, wide=None):
    fig = plt.figure(figsize=(17, 10.5), dpi=140)
    gs = fig.add_gridspec(2, 3, height_ratios=[1, 1.1])
    ax_lay = fig.add_subplot(gs[0, :2])
    plot_layout(ax_lay, geom, f"{SUBSTRATE_MATERIAL} 59 mil absorptive-pair notch — board "
                              f"{geom['board_mm'][0]:.1f}×{geom['board_mm'][1]:.1f} mm  "
                              f"(blue: 0402 C, red: {p.varactor_part}, black: vias)")
    zx = geom["xa"] / 1e3 + 4
    ax_lay.set_xlim(-zx - 4, zx + 4)
    ax_lay.set_ylim(-3, geom["y_max"] / 1e3 + 2)
    ax_tab = fig.add_subplot(gs[0, 2]); ax_tab.axis("off")
    ax_wide = fig.add_subplot(gs[1, 0]); ax_zoom = fig.add_subplot(gs[1, 1]); ax_s11 = fig.add_subplot(gs[1, 2])
    cmap = plt.get_cmap("viridis")
    rows = []
    for k, st in enumerate(states):
        c = cmap(k / max(1, len(states) - 1))
        n = st["cosim_net"]
        f = n.f / 1e9
        s21 = 20 * np.log10(np.abs(n.s[:, 1, 0]) + 1e-15)
        ax_wide.plot(f, s21, color=c, lw=1.1, label=f"{st['f_t_ghz']:.2f} GHz  V=({st['v1']:.2f}, {st['v2']:.2f}) V")
        ax_zoom.plot((f - st["f_t_ghz"]) * 1e3, s21, color=c, lw=1.1)
        ax_s11.plot(f, 20 * np.log10(np.abs(n.s[:, 0, 0]) + 1e-15), color=c, lw=1.0)
        if st.get("verify_net") is not None:
            vn = st["verify_net"]; fv = vn.f / 1e9
            sv = 20 * np.log10(np.abs(vn.s[:, 1, 0]) + 1e-15)
            ax_wide.plot(fv, sv, "--", color=c, lw=1.0)
            ax_zoom.plot((fv - st["f_t_ghz"]) * 1e3, sv, "--", color=c, lw=1.0)
        m = st["cosim"]; mv = st.get("verify") or {}
        bw = lambda x: f"{x * 1e3:.0f}" if x else "—"
        rows.append([f"{st['f_t_ghz']:.2f}", f"{st['v1']:.2f} / {st['v2']:.2f}",
                     f"{min(m['notch_depth_db'], 99):.0f}" + (f" / {mv['notch_depth_db']:.0f}" if mv else ""),
                     bw(m["bw_3db_ghz"]), bw(m["bw_10db_ghz"]),
                     f"{m['bw_20db_mhz']:.1f}" if m["bw_20db_mhz"] else "—",
                     f"{m['max_passband_il_db']:.2f}" if m["max_passband_il_db"] is not None else "—"])
    for ax in (ax_wide, ax_zoom):
        ax.axhline(-60, color="#dc2626", ls=":", lw=0.8); ax.axhline(-3, color="#6b7280", ls=":", lw=0.8)
        ax.set_ylim(-100, 2); ax.grid(alpha=0.3); ax.set_ylabel("|S21| (dB)")
    ax_wide.set_xlim(1.5, 3.5); ax_wide.set_xlabel("Frequency (GHz)")
    ax_wide.set_title("|S21|: EM/circuit co-sim (solid) vs pure full-wave (dashed)", fontsize=10)
    ax_wide.legend(fontsize=7, loc="lower left")
    ax_zoom.set_xlim(-250, 250); ax_zoom.set_xlabel("f − f_target (MHz)"); ax_zoom.set_title("Notch zoom", fontsize=10)
    ax_s11.set_xlim(1.5, 3.5); ax_s11.set_ylim(-40, 0); ax_s11.grid(alpha=0.3)
    ax_s11.set_xlabel("Frequency (GHz)"); ax_s11.set_ylabel("|S11| (dB)"); ax_s11.set_title("|S11| (co-sim)", fontsize=10)
    tb = ax_tab.table(cellText=rows, colLabels=["f_t\nGHz", "V1 / V2\n(V)", "depth dB\nco-sim/FW", "BW−3dB\nMHz",
                                                 "BW−10dB\nMHz", "BW−20dB\nMHz", "PB IL\ndB"],
                      loc="center", cellLoc="center")
    tb.auto_set_font_size(False); tb.set_fontsize(8); tb.scale(1.0, 1.7)
    ax_tab.set_title(f"Two-voltage tuning table\nCc={p.cc_pf:.2f} pF  Cs={p.cs_pf:.2f} pF  C12={p.c12_pf:.2f} pF",
                     fontsize=10)
    fig.tight_layout()
    fig.savefig(out_png)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
FREQ = np.round(np.arange(1.0e9, 4.0e9 + 1, 0.5e6), 1)


def space_map_correction(S, p, chips, f_t, v_target, v_used, f_fw, s21_fw, half_window=40e6):
    """Find the co-sim bias V' whose S21 best matches a full-wave run made at v_used. The co-sim/full-wave model
    offset is V' - v_used, so the full-wave bias that reproduces the co-sim null at v_target is
    V_new = v_target - (V' - v_used). Residuals are weighted toward the null region."""
    m = np.abs(f_fw - f_t) <= half_window
    f, y = f_fw[m], s21_fw[m]
    Sw = np.empty((len(f), NPORT, NPORT), complex)
    for i in range(NPORT):
        for j in range(NPORT):
            Sw[:, i, j] = np.interp(f, FREQ, S[:, i, j].real) + 1j * np.interp(f, FREQ, S[:, i, j].imag)
    w = 1.0 / (np.abs(y) + 0.02)

    def resid(v):
        d = (cosim_2port(Sw, f, p, v[0], v[1], *chips)[:, 1, 0] - y) * w
        return np.concatenate([d.real, d.imag])
    lo, hi = VARACTOR_V_MIN, VARACTOR_V_MAX
    fit = least_squares(resid, np.clip(v_used, lo + 1e-6, hi - 1e-6), bounds=([lo, lo], [hi, hi]), x_scale=0.1)
    v_new = np.clip(np.asarray(v_target) + np.asarray(v_used) - fit.x, lo, hi)
    return float(v_new[0]), float(v_new[1])


def deepest_cached_fullwave(p: DesignParams, f_t_ghz: float, window_hz: float = 5e6):
    """Among all cached pure full-wave runs of this design for target f_t (any trim iteration), return the one with the
    deepest |S21| within +/-window of the target: (v_bias, freq, s11, s21, meta)."""
    best = None
    for fn in sorted((OUT_DIR / "raw").glob(f"verify_{f_t_ghz:.2f}GHz*.npz")):
        d = np.load(fn, allow_pickle=True)
        meta = d["meta"].item(); v = meta["v_bias"]
        if d["key"].item() != dict(asdict(p), v_bias=[round(float(x), 6) for x in v]):
            continue
        f = d["freq"]; col = d["col"].item()
        m = np.abs(f - f_t_ghz * 1e9) <= window_hz
        depth = np.abs(col[2][m]).min()
        if best is None or depth < best[0]:
            best = (depth, (float(v[0]), float(v[1])), f, col[1], col[2], meta)
    return best[1:]


def newton_correction(S, p, chips, f_t, v_target, v_base, s21_base, max_step=0.3):
    """One Newton step that drives the full-wave S21(f_t) to zero: the residual is the full-wave S21 at v_base and the
    2x2 real Jacobian dS21/dV comes from the co-sim model (accurate in slope even where it is offset in value)."""
    Sw = np.empty((1, NPORT, NPORT), complex)
    for i in range(NPORT):
        for j in range(NPORT):
            Sw[0, i, j] = np.interp(f_t, FREQ, S[:, i, j].real) + 1j * np.interp(f_t, FREQ, S[:, i, j].imag)
    fa = np.array([f_t])
    cs = lambda v: cosim_2port(Sw, fa, p, v[0], v[1], *chips)[0, 1, 0]
    h = 1e-4
    v0 = np.asarray(v_target, float)
    s0 = cs(v0)
    J = [(cs(v0 + h * e) - s0) / h for e in np.eye(2)]
    A = np.array([[J[0].real, J[1].real], [J[0].imag, J[1].imag]])
    dv = np.linalg.solve(A, -np.array([s21_base.real, s21_base.imag]))
    dv = np.clip(dv, -max_step, max_step)
    v_new = np.clip(np.asarray(v_base) + dv, VARACTOR_V_MIN, VARACTOR_V_MAX)
    return float(v_new[0]), float(v_new[1])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--targets", type=float, nargs="+", default=[2.2, 2.35, 2.5, 2.65, 2.8], help="GHz")
    ap.add_argument("--verify", type=float, nargs="*", default=None,
                    help="target GHz to verify with pure full-wave runs (no value = all targets)")
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--workers", type=int, default=2, help="concurrent FDTD runs")
    ap.add_argument("--params", type=str, default=None, help="JSON dict overriding DesignParams fields")
    ap.add_argument("--optimize-chips", action="store_true", help="re-optimize Cc/Cs/C12 on the EM data")
    ap.add_argument("--space-map-iters", type=int, default=2,
                    help="refinement iterations that use space mapping before switching to local Newton steps")
    ap.add_argument("--refine", type=int, default=5,
                    help="full-wave bias-correction iterations after --verify (what the bias loop does on hardware)")
    ap.add_argument("--geometry-only", action="store_true")
    args = ap.parse_args()

    p = DesignParams()
    if args.params:
        p = replace(p, **json.loads(args.params))
    geom = build_geometry(p)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if args.geometry_only:
        fig, ax = plt.subplots(figsize=(12, 6)); plot_layout(ax, geom); fig.savefig(OUT_DIR / "layout.png"); return

    S, meta = extract_nport(p, FREQ, args.threads, args.workers, tag="final")
    rf.Network(frequency=rf.Frequency.from_f(FREQ, unit="hz"), s=S, z0=Z0,
               name="absorptive_pair_passive_9port").write_touchstone(str(OUT_DIR / "passive_9port"))
    if args.optimize_chips:
        tg = [t * 1e9 for t in args.targets]
        (cc, cs, c12), cost = optimize_chips_robust(S, FREQ, p, tg)
        p = replace(p, cc_pf=cc, cs_pf=cs, c12_pf=c12)
        print(f"[chips] standard values Cc={cc} Cs={cs} C12={c12} pF (robust cost {cost / 1e6:.1f} MHz)", flush=True)
    chips = (p.cc_pf, p.cs_pf, p.c12_pf)

    (OUT_DIR / "s2p").mkdir(exist_ok=True)
    states = []
    for ft in args.targets:
        (v1, v2), d_null, fk = solve_null(S, FREQ, p, ft * 1e9, *chips)
        fd = np.unique(np.concatenate([FREQ, np.arange(fk - 3e6, fk + 3e6, 1e3)]))
        Sd = np.empty((len(fd), NPORT, NPORT), complex)
        for i in range(NPORT):
            for j in range(NPORT):
                Sd[:, i, j] = np.interp(fd, FREQ, S[:, i, j].real) + 1j * np.interp(fd, FREQ, S[:, i, j].imag)
        net = rf.Network(frequency=rf.Frequency.from_f(fd, unit="hz"), s=cosim_2port(Sd, fd, p, v1, v2, *chips),
                         z0=Z0, name=f"cosim_{ft:.2f}GHz")
        net.write_touchstone(str(OUT_DIR / "s2p" / f"cosim_{ft:.2f}GHz.s2p"))
        st = dict(f_t_ghz=ft, v1=v1, v2=v2, null_db_at_target=d_null, cosim_net=net, cosim=notch_metrics(net, ft))
        print(f"[co-sim] {ft:.2f} GHz: V1={v1:.4f} V2={v2:.4f} null={d_null:.1f} dB "
              f"BW3={st['cosim']['bw_3db_ghz']} BW10={st['cosim']['bw_10db_ghz']} GHz "
              f"BW20={st['cosim']['bw_20db_mhz']} MHz PB-IL={st['cosim']['max_passband_il_db']} dB", flush=True)
        states.append(st)

    if args.verify is not None:
        todo = [st for st in states if not args.verify or any(abs(st["f_t_ghz"] - v) < 1e-6 for v in args.verify)]
        for st in todo:
            st["refine"] = []
        vb = {id(st): (st["v1"], st["v2"]) for st in todo}
        for it in range(args.refine + 1):
            # iteration 0 uses the co-sim voltages; later iterations correct them from the previous full-wave run
            fgrid = {id(st): FREQ if it == 0 else np.unique(np.concatenate(
                [FREQ, np.round(np.arange(st["f_t_ghz"] * 1e9 - 4e6, st["f_t_ghz"] * 1e9 + 4e6, 1e4), 1)]))
                for st in todo}
            tag = "" if it == 0 else f"_r{it}"
            jobs = [(p, "verify", 1, f"verify_{st['f_t_ghz']:.2f}GHz{tag}", fgrid[id(st)], vb[id(st)], args.threads, 1e-6)
                    for st in todo]
            with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, args.workers)) as ex:
                res = list(ex.map(_run_job, jobs))
            for st, r in zip(todo, res):
                fv = r["freq"]; s11, s21 = r["col"][1], r["col"][2]
                s2 = np.zeros((len(fv), 2, 2), complex)
                s2[:, 0, 0] = s2[:, 1, 1] = s11; s2[:, 1, 0] = s2[:, 0, 1] = s21  # mirror-symmetric layout
                vn = rf.Network(frequency=rf.Frequency.from_f(fv, unit="hz"), s=s2, z0=Z0,
                                name=f"fullwave_{st['f_t_ghz']:.2f}GHz")
                vn.write_touchstone(str(OUT_DIR / "s2p" / f"fullwave_{st['f_t_ghz']:.2f}GHz.s2p"))
                st["verify_net"] = vn; st["verify"] = notch_metrics(vn, st["f_t_ghz"]); st["verify_meta"] = r["meta"]
                v_used = vb[id(st)]
                ft_hz = st["f_t_ghz"] * 1e9
                s21_ft = complex(np.interp(ft_hz, fv, s21.real) + 1j * np.interp(ft_hz, fv, s21.imag))
                st["refine"].append(dict(iteration=it, v1=v_used[0], v2=v_used[1], depth_db=st["verify"]["notch_depth_db"],
                                         f0_ghz=st["verify"]["f0_ghz"], s21_at_target_db=20 * np.log10(abs(s21_ft))))
                if "_best" not in st or abs(s21_ft) < st["_best"][0]:
                    st["_best"] = (abs(s21_ft), v_used, s21_ft, vn, st["verify"], r["meta"])
                print(f"[full-wave it{it}] {st['f_t_ghz']:.2f} GHz V=({v_used[0]:.4f}, {v_used[1]:.4f}): "
                      f"depth={st['verify']['notch_depth_db']} dB at {st['verify']['f0_ghz']} GHz, "
                      f"|S21(f_t)|={20 * np.log10(abs(s21_ft)):.1f} dB BW3={st['verify']['bw_3db_ghz']} GHz", flush=True)
                if it < args.refine:
                    if it < args.space_map_iters:
                        vb[id(st)] = space_map_correction(S, p, chips, ft_hz, (st["v1"], st["v2"]), v_used, fv, s21)
                    else:  # local Newton step on the full-wave null from the best run so far
                        _, vbest, sbest, *_ = st["_best"]
                        vb[id(st)] = newton_correction(S, p, chips, ft_hz, (st["v1"], st["v2"]), vbest, sbest)
        for st in todo:  # report the deepest full-wave null within +/-5 MHz of the target over every cached trim run
            st.pop("_best", None)
            vbest, fv, s11, s21, meta = deepest_cached_fullwave(p, st["f_t_ghz"])
            s2 = np.zeros((len(fv), 2, 2), complex)
            s2[:, 0, 0] = s2[:, 1, 1] = s11; s2[:, 1, 0] = s2[:, 0, 1] = s21
            vn = rf.Network(frequency=rf.Frequency.from_f(fv, unit="hz"), s=s2, z0=Z0, name=f"fullwave_{st['f_t_ghz']:.2f}GHz")
            met = notch_metrics(vn, st["f_t_ghz"])
            met["null_offset_mhz"] = round((met["f0_ghz"] - st["f_t_ghz"]) * 1e3, 3)
            st["verify_net"], st["verify"], st["verify_meta"] = vn, met, meta
            st["v1_fullwave"], st["v2_fullwave"] = vbest
            vn.write_touchstone(str(OUT_DIR / "s2p" / f"fullwave_{st['f_t_ghz']:.2f}GHz.s2p"))
            print(f"[full-wave best] {st['f_t_ghz']:.2f} GHz V=({vbest[0]:.4f}, {vbest[1]:.4f}): depth={met['notch_depth_db']} dB "
                  f"at {met['f0_ghz']} GHz ({met['null_offset_mhz']:+.2f} MHz) BW3={met['bw_3db_ghz']} "
                  f"BW10={met['bw_10db_ghz']} GHz BW20={met['bw_20db_mhz']} MHz", flush=True)

    make_plot(p, geom, states, OUT_DIR / "absorptive_pair_notch_fr408.png")
    summary = dict(
        design=DESIGN, solver="openEMS v0.37 3D FDTD (PML_8) + EM/circuit co-simulation",
        substrate=dict(material=SUBSTRATE_MATERIAL, er=SUBSTRATE_ER, tand=SUBSTRATE_TAND, h_um=SUBSTRATE_H_UM),
        params=asdict(p), board_mm=geom["board_mm"], extraction_runs=meta,
        target_band_ghz=[TARGET_F_MIN_GHZ, TARGET_F_MAX_GHZ],
        states=[{k: v for k, v in st.items() if not k.endswith("_net")} for st in states],
    )
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
    print(f"wrote {OUT_DIR / 'summary.json'}")


if __name__ == "__main__":
    main()
