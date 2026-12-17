"""EM-in-the-loop geometry search for the hybrid-tuned notch (real footprints, 10 FDTD runs per candidate).

Evolution strategy over the copper dimensions; for each candidate the chip values are re-optimized by
co-simulation on that candidate's N-port data. Run on a multi-core VM, not a laptop.

    PATH="$HOME/opt/openEMS/bin:$PATH" uv run python designs/hybrid-tuned-notch/explore.py --gens 8 --workers 8
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import time

import numpy as np
import simulate as s

BOUNDS = dict(g_mm=(0.4, 1.0), xa_mm=(3.8, 8.0), l1_mm=(4.0, 10.0), w1_mm=(1.2, 3.0), l2_mm=(1.0, 3.0),
              w2_mm=(1.8, 2.8), g12_mm=(0.2, 2.4))
STEP = dict(g12_mm=0.2)


def decode(x):
    d = {}
    for (k, (lo, hi)), u in zip(BOUNDS.items(), x):
        st = STEP.get(k, 0.1)
        d[k] = round(round((lo + float(np.clip(u, 0, 1)) * (hi - lo)) / st) * st, 2)
    return d


def encode(d):
    return np.array([(d[k] - lo) / (hi - lo) for k, (lo, hi) in BOUNDS.items()])


def _opt(a):
    S, p, seed = a
    return s.optimize_parts(s.Cosim(S, p), seed=seed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gens", type=int, default=8)
    ap.add_argument("--pop", type=int, default=8)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--sigma", type=float, default=0.16)
    ap.add_argument("--varactor", default="SMV2202-040LF")
    ap.add_argument("--start", type=json.loads, default={}, help="JSON dict of starting dimensions")
    ap.add_argument("--resume", type=int, default=0, help="re-score the best N logged geometries first (cached EM data)")
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    base = s.DesignParams(varactor_part=a.varactor)
    mu = encode({k: a.start.get(k, getattr(base, k)) for k in BOUNDS})
    sg, hist = a.sigma, []
    log = s.OUT_DIR / "explore.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    if a.resume and log.exists():
        old = sorted((json.loads(q) for q in log.read_text().splitlines()), key=lambda q: q["J"])
        geoms = list({json.dumps(q["geom"], sort_keys=True): q["geom"] for q in old}.values())[:a.resume]
        ps = [s.DesignParams(varactor_part=a.varactor, **g) for g in geoms]
        with concurrent.futures.ProcessPoolExecutor(a.workers) as ex:
            for g, (J, parts, rows) in zip(geoms, ex.map(_opt, [(s.extract(p, 1)[0], p, 1) for p in ps])):
                hist.append((J, encode(g), g, parts, rows))
        hist.sort(key=lambda h: h[0])
        for h in hist[:3]:
            print(f"resume J={h[0]:.0f} {h[2]} {h[3]}\n   {s.row_text(h[4])}", flush=True)
        w = np.array([5, 4, 3, 2, 1.0])[:len(hist)]
        mu = (w[:, None] * np.array([h[1] for h in hist[:5]])).sum(0) / w.sum()
    for gen in range(a.gens):
        t0, cand = time.time(), []
        while len(cand) < a.pop:
            x = np.clip(mu + (sg * rng.normal(size=len(mu)) if cand or gen else 0), 0, 1)
            d = decode(x)
            try:
                s.build_geometry(s.DesignParams(**d))
            except ValueError:
                continue
            cand.append((encode(d), s.DesignParams(varactor_part=a.varactor, **d), d))
        jobs = [((p, "extract", e), {}) for _, p, _ in cand for e in s.excitation_ports(p)]
        s.run_many(jobs, a.workers)
        t1 = time.time()
        Ss = [s.extract(p, 1)[0] for _, p, _ in cand]  # cache hits
        with concurrent.futures.ProcessPoolExecutor(a.workers) as ex:
            res = list(ex.map(_opt, [(S, p, 1) for S, (_, p, _) in zip(Ss, cand)]))
        with log.open("a") as fh:
            for (x, p, d), (J, parts, rows) in zip(cand, res):
                hist.append((J, x, d, parts, rows))
                fh.write(json.dumps(dict(J=J, geom=d, varactor=a.varactor, parts=parts, rows=rows), default=float) + "\n")
        hist.sort(key=lambda h: h[0])
        w = np.array([5, 4, 3, 2, 1.0])[:len(hist)]
        mu = (w[:, None] * np.array([h[1] for h in hist[:5]])).sum(0) / w.sum()
        sg = max(0.04, 0.88 * sg)
        h = hist[0]
        print(f"gen {gen} em {t1 - t0:.0f}s opt {time.time() - t1:.0f}s J={h[0]:.0f} {h[2]} {h[3]}\n   {s.row_text(h[4])}", flush=True)


if __name__ == "__main__":
    main()
