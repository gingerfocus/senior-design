"""Design 3: Via-Fenced Cavity-Backed, Inductive-Septum, Distributed-Coupled, and
Random-Trace / Auxiliary-Stub Perturbation Study (openEMS 3D FDTD on 59-mil FR408).

Systematically and stochastically tests six structural modifications on top of the
splayed-SIR anti-series absorptive pair to separate genuine electromagnetic gains from
parasitic failure modes:
  - tight_cavity:      Grounded via-fence shield (< 22 mm inner span -> TE101 > 5 GHz)
  - oversized_cavity:  Oversized SIW via-fence enclosure (36 x 26 mm -> excites TE101 box mode!)
  - septum_iris:       Grounded via-wall septum between stubs to sculpt magnetic k12
  - random_traces_a:   Seeded random floating parasitic copper traces & stubs near resonators
  - opp_match_stubs:   Symmetric opposite-side (-y) matching/spur-trap stubs on the 50-ohm line
  - edge_coupled_nocc: Zero-Cc distributed 0.20 mm edge-coupled feed (tests Qe <= Qu on 59-mil FR408)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[2]
if str(SIM_ROOT) not in sys.path:
    sys.path.insert(0, str(SIM_ROOT))
sys.path.insert(0, str(SIM_ROOT / "designs" / "frontier-splayed-antiseries"))

import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
import skrf as rf

import simulate as D1  # noqa: E402
from constraints import (
    FEED_W50_UM,
    SUBSTRATE_ER,
    SUBSTRATE_H_UM,
    SUBSTRATE_TAND,
    TARGET_F_CENTER_GHZ,
    check_board_size,
    get_varactor,
)
from evaluate import GateThresholds, evaluate_network

DESIGN = "frontier-cavity-random"
OUT_DIR = SIM_ROOT / "out" / DESIGN
Z0 = 50.0


def _s(v: float) -> float:
    return D1._s(v)


def _box(x0, y0, x1, y1):
    return D1._box(x0, y0, x1, y1)


def _add_via_fence_rect(rects, vias, x0, y0, x1, y1, via_w=600.0, pitch=1800.0,
                        skip_bottom_x_intervals=()):
    """Add a mirror-symmetric grounded via-wall perimeter (EM-equivalent to <=1.5 mm pitch via fence)
    with clean apertures along the bottom wall for RF feeds."""
    # Top wall
    b_top = _box(x0 - via_w / 2, y1 - via_w / 2, x1 + via_w / 2, y1 + via_w / 2)
    rects.append(b_top); vias.append(b_top)
    # Side walls
    for s in (-1.0, 1.0):
        xw = s * x1
        b_side = _box(xw - via_w / 2, y0 - via_w / 2, xw + via_w / 2, y1 + via_w / 2)
        rects.append(b_side); vias.append(b_side)
    # Bottom wall segments outside skip intervals
    if skip_bottom_x_intervals:
        a, b = skip_bottom_x_intervals[0]
        b_mid = _box(-a, y0 - via_w / 2, a, y0 + via_w / 2)
        rects.append(b_mid); vias.append(b_mid)
        for s in (-1.0, 1.0):
            if b < x1:
                b_out = _box(s * b, y0 - via_w / 2, s * (x1 + via_w / 2), y0 + via_w / 2)
                rects.append(b_out); vias.append(b_out)
    else:
        b_bot = _box(x0 - via_w / 2, y0 - via_w / 2, x1 + via_w / 2, y0 + via_w / 2)
        rects.append(b_bot); vias.append(b_bot)


def build_variant_geometry(p: D1.DesignParams, variant: str) -> dict:
    """Construct mirror-symmetric geometry for each cavity / random-trace variant."""
    geom = D1.build_geometry(p)
    rects = list(geom["rects"])
    vias = list(geom["vias"])
    comps = list(geom["comps"])
    W = FEED_W50_UM
    xa = geom["xa"]
    y_max = geom["y_max"]

    if variant == "tight_cavity":
        # Tight grounded via-fence cage: inner width ~ 22.0 mm (< lambda_d/2 = 26 mm at 3 GHz)
        # Encloses stubs, heads, and anti-series varactors with apertures at Cc1/Cc2 (x = +/-xa)
        xcav = _s(xa + 2200.0)
        yc0 = _s(W / 2.0 + 800.0)
        yc1 = _s(y_max + 1800.0)
        _add_via_fence_rect(
            rects, vias, -xcav, yc0, xcav, yc1,
            via_w=600.0, pitch=2000.0,
            skip_bottom_x_intervals=[(xa - 1500.0, xa + 1500.0)],
        )
    elif variant == "oversized_cavity":
        # Deliberately oversized SIW via-fence box (38 x 28 mm): excites TE101 cavity mode inside 2-3.5 GHz!
        xcav = 19000.0
        yc0 = _s(W / 2.0 + 800.0)
        yc1 = _s(yc0 + 28000.0)
        _add_via_fence_rect(
            rects, vias, -xcav, yc0, xcav, yc1,
            via_w=600.0, pitch=2400.0,
            skip_bottom_x_intervals=[(xa - 1600.0, xa + 1600.0)],
        )
        rects.append(_box(-xcav, _s(y_max + 2200.0), xcav, yc1))
        rects.append(_box(-xcav, yc0, _s(-(xa + 2200.0)), yc1))
        rects.append(_box(_s(xa + 2200.0), yc0, xcav, yc1))
    elif variant == "septum_iris":
        # Grounded inductive septum via-wall partially extending up between the two stubs
        if p.side_antiseries:
            ys0 = _s(W / 2.0 + p.y_bridge_gap_mm * 1e3)
            ytop = _s(ys0 + p.l_stem_mm * 1e3)
            y_sep_bot = _s(ys0 + 2400.0)
            rects.append(_box(-350.0, y_sep_bot, 350.0, ytop))
            for yv in np.linspace(y_sep_bot + 500.0, ytop - 500.0, 3):
                vias.append(_box(-300.0, _s(yv) - 300.0, 300.0, _s(yv) + 300.0))
        else:
            yb0 = _s(W / 2.0 + p.y_bridge_gap_mm * 1e3)
            ys0 = _s(yb0 + p.w_b_mm * 1e3)
            y_sep_top = _s(ys0 + p.l_stem_mm * 1e3 * 0.72)
            rects.append(_box(-350.0, ys0, 350.0, y_sep_top))
            for yv in np.linspace(ys0 + 700.0, y_sep_top - 400.0, 3):
                vias.append(_box(-300.0, _s(yv) - 300.0, 300.0, _s(yv) + 300.0))
    elif variant == "random_traces_a":
        # Reproducible seeded random floating parasitic copper traces & coupled strips around the pair
        rng = np.random.default_rng(2026)
        # Generate 5 mirror-symmetric pairs of random floating parasitic traces (avoiding copper shorts)
        candidates = [
            # (x_center, y_center, width, length) in um — perturbed randomly by rng
            (xa + 3000.0, 4500.0, 700.0, 8500.0),
            (xa - 2400.0, y_max - 2000.0, 600.0, 5200.0),
            (xa + 4800.0, 9000.0, 900.0, 6000.0),
            (3800.0, -4200.0, 5500.0, 900.0),
            (xa + 1200.0, -3600.0, 1100.0, 4400.0),
        ]
        for (xc, yc, w, l) in candidates:
            dx = rng.uniform(-500.0, 500.0)
            dy = rng.uniform(-500.0, 500.0)
            dw = rng.uniform(0.8, 1.25)
            dl = rng.uniform(0.8, 1.25)
            wx, wy = _s(w * dw), _s(l * dl)
            cx, cy = _s(xc + dx), _s(yc + dy)
            for s in (-1.0, 1.0):
                rects.append(_box(s * cx - wx / 2, cy - wy / 2, s * cx + wx / 2, cy + wy / 2))
    elif variant == "opp_match_stubs":
        # Exploratory symmetric open-circuit impedance-matching / spur-trap shunt stubs on -y side of 50-ohm line
        # Placed at x = +/-xa (opposite Cc1/Cc2) to test reactive compensation of coupling capacitance
        w_stub = 1200.0
        l_stub = 5800.0  # short capacitive stub (~30 deg at 2.5 GHz)
        for s in (-1.0, 1.0):
            rects.append(_box(s * xa - w_stub / 2, -W / 2.0 - l_stub, s * xa + w_stub / 2, -W / 2.0))
        # Plus a central inductive-high-Z compensation notch/taper strip on -y
        rects.append(_box(-1200.0, -W / 2.0 - 3000.0, 1200.0, -W / 2.0))
    elif variant == "edge_coupled_nocc":
        # Zero-Cc distributed edge-coupled feed test (Hydrogen 4 Topology 4):
        # Remove Cc1, Cc2 chips; run a tight 0.20 mm parallel edge-coupled arm alongside the 50-ohm line!
        comps = [c for c in comps if c["kind"] != "Cc"]
        # Replace Cc landing pads with parallel edge-coupled strips 0.20 mm above the 50-ohm line (length 6 mm each)
        gap_edge = 200.0
        w_arm = 800.0
        l_arm = 5500.0
        for s in (-1.0, 1.0):
            rects.append(_box(s * (xa - 1000.0), _s(W / 2.0 + gap_edge),
                              s * (xa - 1000.0 + l_arm), _s(W / 2.0 + gap_edge + w_arm)))
    else:
        raise ValueError(f"Unknown variant: {variant}")

    x_struct = max(max(abs(r[0]), abs(r[2])) for r in rects + vias)
    x_port = _s(x_struct + p.l_feed_mm * 1e3)
    line = _box(-x_port, -W / 2.0, x_port, W / 2.0)
    y_min_metal = min(min(r[1] for r in rects), -W / 2.0)
    y_max_metal = max(r[3] for r in rects)
    geom_out = dict(
        rects=rects, vias=vias, comps=comps, line_rects=[line], feed=line,
        x_port=x_port, y_dom_neg=_s(y_min_metal - 10000.0), y_dom_pos=_s(y_max_metal + 11000.0),
        z_air=12000.0, xa=xa, y_max=y_max_metal, y_min=y_min_metal, variant=variant,
    )
    geom_out["board_mm"] = (round(2 * x_port / 1e3, 2),
                            round((geom_out["y_dom_pos"] - geom_out["y_dom_neg"]) / 1e3, 2))
    check_board_size(*geom_out["board_mm"])
    return geom_out


def _run_variant_port(job):
    p, variant, geom, ports_map, exc, threads = job
    tag = f"v3_{variant}_p{exc}"
    cache = OUT_DIR / "raw" / f"{tag}.npz"
    key = dict(D1.geom_key(p), variant=variant)
    if cache.exists():
        d = np.load(cache, allow_pickle=True)
        if np.array_equal(d["freq"], D1.FREQ) and d["key"].item() == key:
            return {"freq": d["freq"], "col": d["col"].item(), "meta": d["meta"].item()}

    openems_bin = str(Path.home() / "opt" / "openEMS" / "bin")
    if openems_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = openems_bin + os.pathsep + os.environ.get("PATH", "")

    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    from openEMS.physical_constants import C0, EPS0

    h = SUBSTRATE_H_UM
    W = FEED_W50_UM
    res = min(C0 / (5.0e9 * np.sqrt(SUBSTRATE_ER)) / 1e-6 / 20.0, 720.0)
    kappa = 2 * np.pi * TARGET_F_CENTER_GHZ * 1e9 * EPS0 * SUBSTRATE_ER * SUBSTRATE_TAND

    F = openEMS(NrTS=350000, EndCriteria=1e-5)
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
        b = c["box"]; xs.update([b[0], b[2]]); ys.update([b[1], b[3]])
    ys.update([-W / 2 + W / 6, W / 2 - W / 6, geom["y_dom_neg"], geom["y_dom_pos"]])
    xs.update([-geom["x_port"], geom["x_port"]])
    xpos = sorted({abs(round(x, 1)) for x in xs})
    mesh.AddLine("x", sorted(set(xpos + [-x for x in xpos])))
    mesh.AddLine("y", sorted(round(y, 1) for y in ys))
    mesh.SmoothMeshLines("x", res, ratio=1.38)
    mesh.SmoothMeshLines("y", res, ratio=1.38)
    xl = np.asarray(mesh.GetLines("x"))
    half = xl[xl >= 0]
    mesh.SetLines("x", np.unique(np.round(np.concatenate([-half, half]), 2)))
    mesh.AddLine("z", np.linspace(0.0, h, 5))
    mesh.AddLine("z", [geom["z_air"]])
    mesh.SmoothMeshLines("z", res, ratio=1.38)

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

    ports = {}
    for c in geom["comps"]:
        b = c["box"]
        d = c["dir"]; ax = "xyz".index(d)
        if c["kind"] == "R":
            el = CSX.AddLumpedElement(c["name"], ny=d, caps=True, R=p.r_bias_ohm, LEtype=0)
            el.AddBox([b[0], b[1], h], [b[2], b[3], h], priority=30)
            continue
        pn = ports_map[c["name"]]
        start = [b[0], b[1], h]; stop = [b[2], b[3], h]
        start[ax], stop[ax] = c["start"], c["stop"]
        ports[pn] = F.AddLumpedPort(pn, Z0, start, stop, d, excite=(1 if exc == pn else 0), priority=30)

    xp = geom["x_port"]
    fy0, fy1 = -W / 2, W / 2
    ports[1] = F.AddMSLPort(1, metal, [-xp, fy0, h], [-xp + 13500.0, fy1, 0.0], "x", "z",
                            excite=(-1 if exc == 1 else 0), FeedShift=6000.0, MeasPlaneShift=10500.0, priority=15)
    ports[2] = F.AddMSLPort(2, metal, [xp, fy0, h], [xp - 13500.0, fy1, 0.0], "x", "z",
                            excite=(-1 if exc == 2 else 0), FeedShift=6000.0, MeasPlaneShift=10500.0, priority=15)

    sim_path = OUT_DIR / "fdtd" / tag
    sim_path.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    F.Run(str(sim_path), cleanup=True, verbose=0, numThreads=threads)
    dt = time.perf_counter() - t0
    for pt in ports.values():
        pt.CalcPort(str(sim_path), D1.FREQ, ref_impedance=Z0)
    inc = ports[exc].uf_inc
    col = {k: pt.uf_ref / inc for k, pt in ports.items()}
    ncells = [len(mesh.GetLines(d)) for d in "xyz"]
    meta = dict(cells=ncells, total_cells=int(np.prod(ncells)), runtime_s=round(dt, 1), excite=exc)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez(cache, freq=D1.FREQ, col=np.array(col, dtype=object), meta=np.array(meta, dtype=object),
             key=np.array(key, dtype=object))
    return {"freq": D1.FREQ, "col": col, "meta": meta}


def extract_variant(p: D1.DesignParams, variant: str, threads=3, workers=2):
    """Extract passive N-port S-matrix for a given variant (7-port for edge_coupled_nocc, 9-port otherwise)."""
    geom = build_variant_geometry(p, variant)
    has_cc = any(c["kind"] == "Cc" for c in geom["comps"])
    if has_cc:
        ports_map = D1.PORTS
        mirror = D1.MIRROR
        eta = D1.ETA
        excite_list = D1.EXCITE
        nport = 9
    else:
        ports_map = {"D1a": 3, "D2a": 4, "D1b": 5, "D2b": 6, "C12": 7}
        mirror = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5, 7: 7}
        eta = {k: (-1.0 if k == 7 else 1.0) for k in mirror}
        excite_list = (1, 3, 5, 7)
        nport = 7

    jobs = [(p, variant, geom, ports_map, exc, threads) for exc in excite_list]
    if workers > 1:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(_run_variant_port, jobs))
    else:
        results = [_run_variant_port(j) for j in jobs]

    S = np.zeros((len(D1.FREQ), nport, nport), complex)
    for r in results:
        j = r["meta"]["excite"]
        for i, v in r["col"].items():
            S[:, i - 1, j - 1] = v
            S[:, mirror[i] - 1, mirror[j] - 1] = eta[i] * eta[j] * v
    S = 0.5 * (S + np.transpose(S, (0, 2, 1)))
    return S, geom, has_cc, [r["meta"] for r in results]


def eval_variant(p: D1.DesignParams, variant: str, targets=(2.0, 2.25, 2.5, 2.75, 3.0),
                 threads=3, workers=2) -> dict:
    S, geom, has_cc, metas = extract_variant(p, variant, threads=threads, workers=workers)
    print(f"[{variant}] extracted {S.shape[1]}-port in {[m['runtime_s'] for m in metas]}s, board={geom['board_mm']}", flush=True)

    # Optimize chips for this variant
    if has_cc:
        (cc, c12), cost = D1.optimize_chips(S, D1.FREQ, p, [t * 1e9 for t in targets], maxiter=20)
        cc, c12 = round(cc * 20) / 20, round(c12 * 20) / 20
    else:
        # 7-port (no Cc): sweep c12 only
        cc = 0.0
        best_c12 = (1e12, 0.15)
        for c12_try in np.linspace(0.0, 0.45, 19):
            pen = 0.0
            for ft in [2.2e9, 2.5e9, 2.8e9]:
                k = int(np.argmin(np.abs(D1.FREQ - ft)))
                Sk, fk = S[k], D1.FREQ[k]
                g = np.linspace(0.5, 14.5, 31)
                V1, V2 = [a.ravel() for a in np.meshgrid(g, g)]
                zd1 = D1.varactor_z(p.varactor_part, V1, fk)
                zd2 = D1.varactor_z(p.varactor_part, V2, fk)
                zc12 = D1.chip_c_z(c12_try, fk, p)
                zs = np.broadcast_arrays(zd1, zd2, zd1, zd2, zc12)
                gam = np.stack([np.where(np.isinf(z), 1.0 + 0j, (z - Z0) / (np.where(np.isinf(z), 1.0, z) + Z0)) for z in zs], axis=-1)
                Spp, Spi, Sip, Sii = Sk[:2, :2], Sk[:2, 2:], Sk[2:, :2], Sk[2:, 2:]
                G = gam[:, :, None] * np.eye(5)[None]
                M = np.linalg.solve(np.eye(5)[None] - Sii[None] @ G, np.broadcast_to(Sip, (len(V1), 5, 2)))
                s21 = (Spp[None] + Spi[None] @ G @ M)[:, 1, 0]
                dmin = float(20 * np.log10(np.abs(s21).min() + 1e-30))
                pen += max(0.0, dmin + 60.0)
            if pen < best_c12[0]:
                best_c12 = (pen, float(round(c12_try, 2)))
        c12 = best_c12[1]

    states = []
    nets = []
    for ft in targets:
        fk = ft * 1e9
        k = int(np.argmin(np.abs(D1.FREQ - fk)))
        fk = D1.FREQ[k]
        if has_cc:
            (v1, v2), dnull, s11_n, fk = D1.solve_null_2v(S, D1.FREQ, p, fk, cc, c12)
            s2 = D1.cosim_2port(S, D1.FREQ, p, v1, v2, cc, c12)
            gam_k = D1.terminations(p, np.array([fk]), v1, v2, cc, c12)[0]
            stress = D1.analyze_antiseries_stress(S[k], fk, gam_k, v1, v2, p.varactor_part)
        else:
            Sk = S[k]
            g = np.linspace(0.0, 15.0, 41)
            V1, V2 = [a.ravel() for a in np.meshgrid(g, g)]
            zd1 = D1.varactor_z(p.varactor_part, V1, fk)
            zd2 = D1.varactor_z(p.varactor_part, V2, fk)
            zc12 = D1.chip_c_z(c12, fk, p)
            zs = np.broadcast_arrays(zd1, zd2, zd1, zd2, zc12)
            gam = np.stack([np.where(np.isinf(z), 1.0 + 0j, (z - Z0) / (np.where(np.isinf(z), 1.0, z) + Z0)) for z in zs], axis=-1)
            Spp, Spi, Sip, Sii = Sk[:2, :2], Sk[:2, 2:], Sk[2:, :2], Sk[2:, 2:]
            G = gam[:, :, None] * np.eye(5)[None]
            M = np.linalg.solve(np.eye(5)[None] - Sii[None] @ G, np.broadcast_to(Sip, (len(V1), 5, 2)))
            s2_grid = Spp[None] + Spi[None] @ G @ M
            i0 = int(np.argmin(np.abs(s2_grid[:, 1, 0])))
            v1, v2 = float(V1[i0]), float(V2[i0])
            # Full sweep
            zd1f = D1.varactor_z(p.varactor_part, v1, D1.FREQ)
            zd2f = D1.varactor_z(p.varactor_part, v2, D1.FREQ)
            zc12f = D1.chip_c_z(c12, D1.FREQ, p)
            zsf = np.broadcast_arrays(zd1f, zd2f, zd1f, zd2f, zc12f)
            gamf = np.stack([np.where(np.isinf(z), 1.0 + 0j, (z - Z0) / (np.where(np.isinf(z), 1.0, z) + Z0)) for z in zsf], axis=-1)
            Spp_f, Spi_f, Sip_f, Sii_f = S[:, :2, :2], S[:, :2, 2:], S[:, 2:, :2], S[:, 2:, 2:]
            Gf = gamf[:, :, None] * np.eye(5)[None]
            Mf = np.linalg.solve(np.eye(5)[None] - Sii_f @ Gf, Sip_f)
            s2 = Spp_f + Spi_f @ Gf @ Mf
            dnull = float(20 * np.log10(abs(s2[k, 1, 0]) + 1e-30))
            s11_n = float(20 * np.log10(abs(s2[k, 0, 0]) + 1e-30))
            stress = D1.analyze_antiseries_stress(S[k], fk, gamf[k], v1, v2, p.varactor_part)

        net = rf.Network(frequency=rf.Frequency.from_f(D1.FREQ, unit="hz"), s=s2, z0=Z0, name=f"{variant}_{ft:.2f}GHz")
        ev = evaluate_network(net, search_window_ghz=(ft - 0.15, ft + 0.15),
                              gates=GateThresholds(min_notch_depth_db=60.0, passband_min_ghz=1.5, passband_max_ghz=3.5))
        s21_db = 20 * np.log10(np.abs(s2[:, 1, 0]) + 1e-300)
        i0 = int(np.argmin(np.abs(D1.FREQ - fk)))
        bw20 = D1.bw_at(D1.FREQ, s21_db, i0, -20.0)
        st = dict(
            f_t_ghz=ft, v1=round(v1, 3), v2=round(v2, 3), null_db=round(dnull, 1),
            s11_null_db=round(s11_n, 2), metrics=asdict(ev),
            bw_20db_mhz=round(bw20 / 1e6, 2) if bw20 else None,
            stress=stress,
        )
        states.append(st)
        nets.append(net)
        print(
            f"  [{variant}] {ft:.2f}GHz V=({v1:.2f},{v2:.2f})V null={dnull:.1f}dB S11_n={s11_n:.1f}dB "
            f"BW3={ev.bw_3db_ghz*1e3 if ev.bw_3db_ghz else 0:.0f}MHz PB_IL={ev.max_passband_il_db}dB "
            f"PB_RL={ev.min_passband_rl_db}dB P_safe={stress['p_safe_dbm']:+.1f}dBm",
            flush=True,
        )
    return dict(variant=variant, cc_pf=cc, c12_pf=c12, board_mm=geom["board_mm"],
                states=states, geom=geom, nets=nets)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", default=[
        "tight_cavity", "oversized_cavity", "septum_iris",
        "random_traces_a", "opp_match_stubs", "edge_coupled_nocc",
    ])
    ap.add_argument("--params", type=str, default=None)
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    p = D1.DesignParams()
    if args.params:
        p = replace(p, **json.loads(args.params))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    results = []
    for var in args.variants:
        results.append(eval_variant(p, var, threads=args.threads, workers=args.workers))

    # Plot grid: layout + |S21| for every variant
    n = len(results)
    fig, axes = plt.subplots(n, 2, figsize=(15, 3.6 * n), dpi=140)
    if n == 1:
        axes = np.array([axes])
    cmap = plt.get_cmap("viridis")
    for row, res in enumerate(results):
        ax_l, ax_s = axes[row]
        geom = res["geom"]
        D1.plot_layout(ax_l, geom, f"Mod: {res['variant']} ({geom['board_mm'][0]:.1f}×{geom['board_mm'][1]:.1f} mm, Cc={res['cc_pf']}, C12={res['c12_pf']} pF)")
        ax_l.set_xlim(-max(geom["xa"] / 1e3 + 6, 21), max(geom["xa"] / 1e3 + 6, 21))
        ax_l.set_ylim(min(-6, geom["y_min"] / 1e3 - 2), geom["y_max"] / 1e3 + 3)
        for idx, (st, net) in enumerate(zip(res["states"], res["nets"])):
            c = cmap(idx / max(1, len(res["states"]) - 1))
            f = net.f / 1e9
            ax_s.plot(f, 20 * np.log10(np.abs(net.s[:, 1, 0]) + 1e-15), color=c, lw=1.1,
                      label=f"{st['f_t_ghz']:.2f}G (depth={-st['null_db']:.0f}dB, IL={st['metrics']['max_passband_il_db']}dB)")
        ax_s.axhline(-60, color="#dc2626", ls=":", lw=0.8)
        ax_s.axhline(-3, color="#6b7280", ls=":", lw=0.8)
        ax_s.set_xlim(1.0, 4.2); ax_s.set_ylim(-90, 2); ax_s.grid(alpha=0.3)
        ax_s.set_xlabel("Frequency (GHz)"); ax_s.set_ylabel("|S21| (dB)")
        ax_s.set_title(f"|S21| Response — {res['variant']}")
        ax_s.legend(fontsize=7, loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "cavity_random_comparison.png")
    plt.close(fig)

    summary = [{k: v for k, v in r.items() if k not in ("geom", "nets")} for r in results]
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"[saved] {OUT_DIR / 'cavity_random_comparison.png'}", flush=True)


if __name__ == "__main__":
    main()
