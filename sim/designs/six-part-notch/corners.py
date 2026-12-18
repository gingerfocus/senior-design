"""Fabrication corners of the six-part notch: etch, substrate permittivity and board thickness.

Every corner is re-extracted on the 360 um mesh and the two bias voltages are re-solved every 10 MHz (datasheet C(V),
1-14.5 V). `plain_line` is not a corner: it shows what the narrowed through line is worth. Results: corners.json in the
output folder. About 25 min on 8 vCPU; cached afterwards.

    uv run python designs/six-part-notch/corners.py --workers 5
"""
import argparse
import json
import multiprocessing as mp
from dataclasses import replace

import numpy as np

import simulate as s

P0, ER, H = s.DesignParams(), s.SUBSTRATE_ER, s.SUBSTRATE_H_UM
BASE = s.OUT_DIR


def etch(d):
    """Every copper width grows by d (mm) and every gap shrinks by d; d < 0 is over-etching."""
    grow = {k: round(getattr(P0, k) + d, 3) for k in ("w1_mm", "wa_mm", "wb_mm", "wl_mm")}
    return replace(P0, **grow, **{k: round(getattr(P0, k) - d, 3) for k in ("g_mm", "g12_mm")})


CORNERS = {
    "nominal": (P0, ER, H),
    "etch_over_-0.05": (etch(-0.05), ER, H),
    "etch_under_+0.05": (etch(0.05), ER, H),
    "er_-0.1": (P0, ER - 0.1, H),
    "er_+0.1": (P0, ER + 0.1, H),
    "h_-5pct": (P0, ER, H * 0.95),
    "h_+5pct": (P0, ER, H * 1.05),
    "plain_line_3.24mm": (replace(P0, wl_mm=3.24), ER, H),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    mp.set_start_method("fork", force=True)  # the FDTD workers must inherit the substrate set below
    s.CJ_MODEL, out = "table", {}
    for name, (p, er, h) in CORNERS.items():
        s.SUBSTRATE_ER, s.SUBSTRATE_H_UM = er, h
        s.OUT_DIR = BASE if name == "nominal" else BASE / "corners" / name  # the cache key does not include the substrate
        S, _ = s.extract(p, workers=a.workers)
        cs = s.Cosim(S, p)
        hits = [(ft, s.solve_target(cs, ft)) for ft in np.round(np.arange(2.10e9, 2.8601e9, 10e6))]
        rows = [dict(f_ghz=ft / 1e9, v=[round(x, 3) for x in q["v"]], bw3_mhz=round(q["bw3"], 1),
                     passband_il_db=round(q["il"], 2), passband_rl_db=round(q["rl"], 2)) for ft, q in hits if q]
        out[name] = dict(er=er, h_um=h, rows=rows)
        band = [r for r in rows if 2.2 <= r["f_ghz"] <= 2.8]
        print(f"{name:18s} {rows[0]['f_ghz']:.2f}-{rows[-1]['f_ghz']:.2f} GHz ({len(rows)} steps)  "
              f"BW3 {min(r['bw3_mhz'] for r in band)}-{max(r['bw3_mhz'] for r in band)} MHz  "
              f"IL <= {max(r['passband_il_db'] for r in band)} dB  RL >= {min(r['passband_rl_db'] for r in band)} dB", flush=True)
    (BASE / "corners.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
