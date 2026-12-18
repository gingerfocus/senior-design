"""EM-in-the-loop geometry search for the six-part notch (4 FDTD runs per candidate, CMA-ES over the copper).

Stage 1 (default): the stub-to-stub coupling is a port, so for each copper candidate the co-simulation finds the best Cs
(stock value) and the best coupling capacitance C12 at no extra FDTD cost. Stage 2 (--printed): the coupling is the real
printed gap, its length is a search variable, and the search starts from the best stage-1 candidate. Run on a multi-core
VM, not a laptop; openEMS is limited by memory bandwidth, so use about 5 workers on 8 cores.

    export PATH="$HOME/opt/openEMS/bin:$PATH"
    uv run python designs/six-part-notch/explore.py --coarse --gens 30 --pop 12 --workers 5
    uv run python designs/six-part-notch/explore.py --printed --best --sigma 0.05 --gens 15 --pop 12 --workers 5
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import time
from dataclasses import replace

import numpy as np
import simulate as s

BOUNDS = dict(g_mm=(0.15, 0.6), xa_mm=(0.4, 4.0), lc_mm=(5.5, 15.0), w1_mm=(0.6, 2.0), dd_mm=(0.0, 4.0), wa_mm=(0.8, 5.0),
              a1_mm=(1.0, 8.0), wb_mm=(0.8, 5.0), a2_mm=(1.0, 8.0), wl_mm=(1.04, 3.24))
GAP_BOUNDS = dict(g12_mm=(0.2, 1.0), th_mm=(0.3, 6.0))
STEP = dict(g_mm=0.05, g12_mm=0.2, wl_mm=0.2)
C12_MAX = 450.0  # fF, about what a printed gap of this size can supply


def decode(x):
    d = {}
    for (k, (lo, hi)), u in zip(BOUNDS.items(), x):
        st = STEP.get(k, 0.1)
        d[k] = round(lo + round(float(np.clip(u, 0, 1)) * (hi - lo) / st) * st, 2)
    return d


def encode(d):
    return np.array([(d.get(k, hi) - lo) / (hi - lo) for k, (lo, hi) in BOUNDS.items()])


def _opt(p):
    """Best (Cs, C12) for one copper: coarse grid, then a descent over stock Cs and continuous C12."""
    cs = s.Cosim(s.extract(p, 1)[0], p)  # cache hits
    if p.c12_ff < 0:
        J, rows, c = s.optimize_cs(cs)
        return J, c, -1.0, rows
    seen = {}

    def f(c, g, fine=True):
        g = float(np.clip(round(g, 1), 0, C12_MAX))
        if (c, g, fine) not in seen:
            seen[c, g, fine] = s.part_cost(cs.with_parts(cs_pf=c, c12_ff=g), s.DESIGN_F[::3] if fine else s.DESIGN_F[::9], 25)[0]
        return seen[c, g, fine]

    grid = sorted((f(c, g, False), c, g) for c in s.STOCK_PF[::2] for g in (0, 30, 60, 90, 120, 155, 190, 230, 270, 320, 380, 440))
    best = min((f(c, g), c, g) for _, c, g in grid[:5])
    step = 20.0
    while step > 1:
        _, c, g = best
        i = s.STOCK_PF.index(c)
        new = min((f(x, y), x, y) for x in s.STOCK_PF[max(0, i - 1):i + 2] for y in (g - step, g, g + step) if 0 <= y <= C12_MAX)
        if new[0] < best[0] - 1e-6:
            best = new
        else:
            step /= 2
    _, c, g = best
    J, rows = s.part_cost(cs.with_parts(cs_pf=c, c12_ff=g), nv=49)
    return J, c, g, rows


class CMA:
    """Minimal (mu/mu_w, lambda)-CMA-ES on the unit box."""

    def __init__(self, x0, sigma, pop, rng):
        n = len(x0)
        self.m, self.s, self.lam, self.rng = np.array(x0, float), sigma, pop, rng
        mu = pop // 2
        w = np.log(mu + 0.5) - np.log(np.arange(1, mu + 1))
        self.w = w / w.sum()
        me = 1 / (self.w ** 2).sum()
        self.cs = (me + 2) / (n + me + 5)
        self.ds = 1 + self.cs + 2 * max(0, np.sqrt((me - 1) / (n + 1)) - 1)
        self.cc = (4 + me / n) / (n + 4 + 2 * me / n)
        self.c1 = 2 / ((n + 1.3) ** 2 + me)
        self.cmu = min(1 - self.c1, 2 * (me - 2 + 1 / me) / ((n + 2) ** 2 + me))
        self.me, self.C, self.ps, self.pc, self.n = me, np.eye(n), np.zeros(n), np.zeros(n), n
        self.chi = np.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n * n))

    def ask(self):
        d, B = np.linalg.eigh(self.C)
        return np.clip(self.m + self.s * B @ (np.sqrt(np.maximum(d, 1e-12)) * self.rng.normal(size=self.n)), 0, 1)

    def tell(self, X, J):
        Y = (np.array(X)[np.argsort(J)[:len(self.w)]] - self.m) / self.s
        y = self.w @ Y
        self.m = np.clip(self.m + self.s * y, 0, 1)
        d, B = np.linalg.eigh(self.C)
        self.ps = (1 - self.cs) * self.ps + np.sqrt(self.cs * (2 - self.cs) * self.me) * B @ ((B.T @ y) / np.sqrt(np.maximum(d, 1e-12)))
        self.pc = (1 - self.cc) * self.pc + np.sqrt(self.cc * (2 - self.cc) * self.me) * y
        self.C = ((1 - self.c1 - self.cmu) * self.C + self.c1 * np.outer(self.pc, self.pc)
                  + self.cmu * (Y.T * self.w) @ Y)
        self.s = float(np.clip(self.s * np.exp(self.cs / self.ds * (np.linalg.norm(self.ps) / self.chi - 1)), 0.01, 0.3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gens", type=int, default=30)
    ap.add_argument("--pop", type=int, default=12)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--sigma", type=float, default=0.15)
    ap.add_argument("--bend", type=int, default=0)
    ap.add_argument("--varactor", default="SMV2202-040LF")
    ap.add_argument("--start", type=json.loads, default={}, help="JSON dict of starting dimensions")
    ap.add_argument("--best", action="store_true", help="start from the best logged candidate")
    ap.add_argument("--printed", action="store_true", help="stage 2: printed centre gap instead of a port")
    ap.add_argument("--coarse", action="store_true", help="faster mesh for the first part of a search (8 PML cells must stay clear of the 6.5 mm feed shift)")
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    base = s.DesignParams(varactor_part=a.varactor, bend=a.bend, c12_ff=-1.0 if a.printed else 0.0,
                          **(dict(res_um=780.0, nz=3) if a.coarse else dict(res_um=720.0, nz=4)))
    log = s.OUT_DIR / "explore.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    start = dict(a.start)
    if a.best and log.exists():
        old = [q for q in map(json.loads, log.read_text().splitlines()) if q["bend"] == a.bend and q["varactor"] == a.varactor]
        new = [q for q in old if (q["c12_ff"] < 0) == a.printed]
        q = min(new or old, key=lambda q: q["J"])
        start = q["geom"] | start
        if a.printed and not new:
            start.setdefault("th_mm", float(np.clip(q["c12_ff"] / 50, 0.3, 6)))  # a 0.2 mm gap gives roughly 50 fF/mm
            start.setdefault("g12_mm", 0.2)
    if a.printed:
        BOUNDS.update(GAP_BOUNDS)
    es = CMA(encode({k: start.get(k, getattr(base, k)) for k in BOUNDS}), a.sigma, a.pop, rng)
    top = None
    with concurrent.futures.ProcessPoolExecutor(a.workers) as ex:
        for gen in range(a.gens):
            t0, cand, tries = time.time(), [], 0
            while len(cand) < a.pop:
                x = es.ask() if cand or gen else es.m
                d = decode(x)
                tries += 1
                p = replace(base, **d)
                try:
                    s.build_geometry(p)
                except ValueError:
                    if tries > 20000:
                        raise SystemExit("no feasible candidates")
                    if not cand and not gen:
                        es.m = np.clip(es.m + 0.05 * rng.normal(size=es.n), 0, 1)
                    continue
                cand.append((encode(d), p, d))
            list(ex.map(s._job, [((p, "extract", e), {}) for _, p, _ in cand for e in s.excitations(p)]))
            t1 = time.time()
            res = list(ex.map(_opt, [p for _, p, _ in cand]))
            es.tell([c[0] for c in cand], [r[0] for r in res])
            with log.open("a") as fh:
                for (_, p, d), (J, cs, c12, rows) in zip(cand, res):
                    if top is None or J < top[0]:
                        top = (J, d, f"{cs} pF" + (f", C12={c12:.0f} fF" if c12 >= 0 else ""), rows)
                    fh.write(json.dumps(dict(J=J, bend=a.bend, varactor=a.varactor, coarse=a.coarse, geom=d, cs_pf=cs, c12_ff=c12,
                                             rows=rows), default=float) + "\n")
            print(f"gen {gen} em {t1 - t0:.0f}s opt {time.time() - t1:.0f}s sigma {es.s:.3f} median {np.median([r[0] for r in res]):.0f} "
                  f"best J={top[0]:.0f} Cs={top[2]} {top[1]}\n   {s.row_text(top[3])}", flush=True)


if __name__ == "__main__":
    main()
