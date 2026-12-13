"""EM-in-the-loop geometry exploration for the absorptive-pair notch.

Each geometry: 9-port openEMS extraction (5 FDTD runs) -> chip values (Cc, Cs, C12)
optimized in co-simulation for the narrowest worst-case -3 dB width with a >= 60 dB null
at 2.2 / 2.5 / 2.8 GHz. Results are appended to sim/out/absorptive-pair-notch/explore.jsonl.

  PATH=$HOME/opt/openEMS/bin:$PATH uv run python designs/absorptive-pair-notch/explore.py \
      '{"g12_mm": 2.0}' '{"g12_mm": 4.0, "w_r_mm": 2.0}'
"""

import json
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import simulate as S  # noqa: E402

TARGETS = [2.2e9, 2.5e9, 2.8e9]


def evaluate(overrides: dict, threads=4, workers=2, base=None) -> dict:
    p = replace(base or S.DesignParams(), **overrides)
    S.build_geometry(p)  # validate before spending FDTD time
    tag = "x_" + "_".join(f"{k}{v}" for k, v in sorted(overrides.items())) if overrides else "x_base"
    t0 = time.time()
    Sm, meta = S.extract_nport(p, S.FREQ, threads=threads, workers=workers, tag=tag)
    chips, worst = S.optimize_chips(Sm, S.FREQ, p, TARGETS, maxiter=30, il_max_db=1.5)
    rows = []
    for ft in [2.2e9, 2.35e9, 2.5e9, 2.65e9, 2.8e9]:
        m, v, d = S.quick_metrics(Sm, S.FREQ, p, ft, chips)
        il = S.passband_il(Sm, S.FREQ, p, v, chips, ft, m["bw3"]) if m and m["bw3"] else None
        rows.append(dict(f_ghz=ft / 1e9, v=[round(x, 3) for x in v], null_db=round(d, 1),
                         pb_il_db=il and round(il, 2),
                         bw3_mhz=m and m["bw3"] and round(m["bw3"] / 1e6, 1),
                         bw10_mhz=m and m["bw10"] and round(m["bw10"] / 1e6, 1),
                         s11_null_db=m and round(m["s11_null"], 1)))
    rec = dict(overrides=overrides, chips=[round(c, 3) for c in chips], worst_bw3_mhz=round(worst / 1e6, 1),
               states=rows, minutes=round((time.time() - t0) / 60, 1))
    with open(S.OUT_DIR / "explore.jsonl", "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)
    return rec


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        evaluate(json.loads(arg))
