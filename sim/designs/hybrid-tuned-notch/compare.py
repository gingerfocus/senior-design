"""Like-for-like comparison of the hybrid-tuned notch with the two best earlier designs.

The earlier designs were simulated with lossless (PEC) copper and 0.10-ohm chips. This script re-extracts them with the
hybrid design's loss model (2.0e7 S/m, 35 um conducting sheet; 0.16-ohm chip ESR) without touching their files, then
compares all four at co-simulation level. Run simulate.py for --stages 1 and 2 first.

    PATH="$HOME/opt/openEMS/bin:$PATH" uv run python designs/hybrid-tuned-notch/compare.py --workers 8
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SIM_ROOT))

import numpy as np
import skrf as rf

OUT = SIM_ROOT / "out" / "hybrid-tuned-notch"
TARGETS = np.round(np.arange(2.2e9, 2.81e9, 0.1e9))
ESR = 0.16


def load(design):
    path = SIM_ROOT / "designs" / design / "simulate.py"
    spec = importlib.util.spec_from_file_location("old_" + design.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    mod.OUT_DIR = OUT / "baseline" / design  # never overwrite the published PEC caches
    return mod


class TopCopper:
    """Stands in for the old scripts' PEC property: lossy sheet over the circuit, PEC on the feeds that enter the PML."""

    def __init__(self, csx, pec, x_lossy):
        self.pec, self.x = pec, x_lossy
        self.cu = csx.AddConductingSheet("copper", conductivity=2.0e7, thickness=35e-6)

    def AddBox(self, start, stop, priority=0, **kw):
        a, b = np.minimum(start, stop).astype(float), np.maximum(start, stop).astype(float)
        if a[2] != b[2]:
            return self.pec.AddBox(a, b, priority=priority, **kw)
        for prop, lo, hi in ((self.cu, -self.x, self.x), (self.pec, -np.inf, -self.x), (self.pec, self.x, np.inf)):
            x0, x1 = max(a[0], lo), min(b[0], hi)
            if x1 > x0:
                prop.AddBox([x0, a[1], a[2]], [x1, b[1], b[2]], priority=priority, **kw)


def patch_copper(x_lossy):
    import CSXCAD
    base = getattr(CSXCAD.ContinuousStructure, "_plain", CSXCAD.ContinuousStructure)

    class LossyStructure(base):
        _plain = base

        def AddMetal(self, name, **kw):
            m = super().AddMetal(name, **kw)
            return TopCopper(self, m, x_lossy) if name == "PEC" else m

    CSXCAD.ContinuousStructure = LossyStructure


def x_extent(geom):
    return max(max(abs(r[0]), abs(r[2])) for r in geom["rects"] + geom["vias"])


def metrics(f, s2, ft):
    d21, d11 = (20 * np.log10(np.abs(s2[:, i, 0]) + 1e-15) for i in (1, 0))
    k = int(np.argmin(np.where(np.abs(f - ft) < 30e6, d21, 0)))

    def bw(level):
        a = b = k
        if d21[k] > level:
            return None
        while a > 0 and d21[a] < level:
            a -= 1
        while b < len(f) - 1 and d21[b] < level:
            b += 1
        x = lambda p, q: f[p] + (level - d21[p]) / (d21[q] - d21[p]) * (f[q] - f[p])
        return round(float(x(b, b - 1) - x(a, a + 1)) / 1e6, 2)

    m = (f >= 1.5e9) & (f <= 3.5e9) & (np.abs(f - ft) > 1.5e6 * bw(-3.0))
    return dict(ft_ghz=ft / 1e9, bw3_mhz=bw(-3.0), bw20_mhz=bw(-20.0), bw40_mhz=bw(-40.0),
                worst_il_db=round(float(-d21[m].min()), 2), worst_rl_db=round(float(-d11[m].max()), 1))


def old_pair(workers):
    A = load("absorptive-pair-notch")
    p = replace(A.DesignParams(), chip_esr_ohm=ESR)
    patch_copper(x_extent(A.build_geometry(p)))
    S, _ = A.extract_nport(p, A.FREQ, threads=1, workers=workers, tag="lossy")
    for ft in TARGETS:
        (v1, v2), _, _ = A.solve_null(S, A.FREQ, p, ft, p.cc_pf, p.cs_pf, p.c12_pf)
        yield A.FREQ, A.cosim_2port(S, A.FREQ, p, v1, v2, p.cc_pf, p.cs_pf, p.c12_pf), ft


def old_dual(workers):
    D = load("frontier-dual-stage")
    # "stag_champ_v2" copper with the Cc/C12 that verify_champion.py uses
    bp = replace(D.D1.DesignParams(), side_antiseries=True, varactor_part="SMV2203-040LF", xa_mm=9.0, y_bridge_gap_mm=2.2,
                 w_head_mm=2.8, l_stem_mm=8.2, w_b_mm=2.2, via_mm=1.4, g12_mm=2.0, y_tap_mm=4.6, w_tap_mm=0.50,
                 cc_pf=1.4, c12_pf=0.05, l_feed_mm=14.0, chip_esr_ohm=ESR)
    dp = D.DualParams(mode="staggered", x_off_mm=18.0, via_shield=True, base=bp)
    patch_copper(x_extent(D.build_geometry(dp)))
    S, _ = D.extract_16port(dp, D.FREQ, threads=1, workers=workers, tag="lossy")
    for ft in TARGETS:
        v, _, _ = D.solve_synchronous_2nd_order(S, D.FREQ, bp, ft, bp.cc_pf, bp.c12_pf)
        yield D.FREQ, D.cosim_16(S, D.FREQ, bp, v, bp.cc_pf, bp.c12_pf), ft


def hybrid(variant):
    for ft in TARGETS:
        n = rf.Network(str(OUT / variant / "s2p" / f"cosim_{ft / 1e9:.2f}GHz.s2p"))
        yield n.f, n.s, ft


def plot(curves, rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2 = "#191919", "#666666"
    color = dict(zip(rows, ("#257de0", "#f47230", "#00b894", "#f2a600")))
    plt.rcParams.update({"font.family": "sans-serif", "text.color": ink, "axes.titlesize": 10, "axes.titlelocation": "left"})
    fig = plt.figure(figsize=(13, 8.2), dpi=130, layout="constrained")
    gs = fig.add_gridspec(2, 3, height_ratios=(1.15, 1))
    ax = fig.add_subplot(gs[0, :])
    for k, (f, s2) in curves.items():
        ax.plot(f / 1e9, 20 * np.log10(np.abs(s2[:, 1, 0]) + 1e-9), color=color[k], lw=2, label=k)
    ax.axhline(-3, color=ink2, lw=1.2, ls=(0, (6, 4)))
    ax.text(1.02, -5.6, "-3 dB", fontsize=8, color=ink2)
    ax.set(xlim=(1.0, 4.0), ylim=(-60, 1), xlabel="Frequency (GHz)", ylabel="|S21| (dB)",
           title="Transmission with the notch at 2.5 GHz (co-simulation, same copper and chip losses for all)")
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    axes = [ax]
    for i, (key, title, log) in enumerate((("bw3_mhz", "Width at -3 dB (MHz): smaller is better", True),
                                           ("bw40_mhz", "Width at -40 dB (MHz): larger is better", True),
                                           ("worst_il_db", "Worst passband loss, 1.5-3.5 GHz (dB): smaller is better", False))):
        a = fig.add_subplot(gs[1, i])
        for k, r in rows.items():
            a.plot([q["ft_ghz"] for q in r], [q[key] for q in r], color=color[k], lw=2, marker="o", ms=5, mec="white", mew=1)
        if log:
            a.set_yscale("log")
            ticks = (100, 200, 400, 600) if key == "bw3_mhz" else (1, 2, 5, 10, 20, 40)
            a.set_yticks(ticks, [str(t) for t in ticks])
            a.minorticks_off()
        else:
            a.set_ylim(0, None)
        a.set(xlabel="Notch frequency (GHz)", title=title)
        axes.append(a)
    for a in axes:
        a.grid(True, color="#e7e7e7", lw=0.6)
        a.set_axisbelow(True)
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            a.spines[s].set_color("#c2c2c2")
        a.tick_params(colors=ink2, labelsize=8)
        a.xaxis.label.set_color(ink2)
        a.yaxis.label.set_color(ink2)
    fig.savefig(OUT / "comparison.png")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    sources = {"Hybrid, one stage (new)": lambda: hybrid("single-stage"), "Hybrid, two stages (new)": lambda: hybrid("two-stage"),
               "Absorptive pair (old)": lambda: old_pair(a.workers), "Dual stage champion (old)": lambda: old_dual(a.workers)}
    rows, curves = {}, {}
    for name, src in sources.items():
        rows[name] = []
        for f, s2, ft in src():
            rows[name].append(metrics(f, s2, ft))
            if ft == 2.5e9:
                curves[name] = (f, s2)
        print(name, *rows[name], sep="\n   ", flush=True)
    (OUT / "comparison.json").write_text(json.dumps(rows, indent=2))
    plot(curves, rows)


if __name__ == "__main__":
    main()
