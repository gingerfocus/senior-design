"""Shared S-parameter metric extraction and decision-gate evaluator.

Works on any 2-port skrf.Network or Touchstone (.s2p) file from Tier 1 (scikit-rf),
Tier 2 (openEMS / Palace), HFSS, or VNA measurements.

Implements the decision gates in docs/hfss-configurations.md:
- Fundamental notch center f0 = argmin |S21| within a search window
- Notch depth (dB)
- Absolute -3 dB and -10 dB notch bandwidths and fractional bandwidth (%)
- Worst passband insertion loss and return loss outside +/-1.5 * BW_3dB guard band
- Bank-level 2-8 GHz coverage and neighbor overlap checks
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import skrf as rf


@dataclass
class GateThresholds:
    min_notch_depth_db: float = 20.0
    max_fbw_3db_pct: float = 10.0
    max_passband_il_db: float = 1.0
    min_passband_rl_db: float = 10.0
    guard_bw_multiplier: float = 1.5
    passband_min_ghz: float = 2.0
    passband_max_ghz: float = 8.0


@dataclass
class NotchMetrics:
    f0_ghz: float
    s21_min_db: float
    notch_depth_db: float
    bw_3db_ghz: float | None
    fbw_3db_pct: float | None
    bw_10db_ghz: float | None
    fbw_10db_pct: float | None
    max_passband_il_db: float | None
    min_passband_rl_db: float | None
    passes_depth: bool
    passes_fbw: bool
    passes_il: bool
    passes_rl: bool
    passes_all: bool


def _crossing_bandwidth(
    freq_ghz: np.ndarray,
    s21_db: np.ndarray,
    idx_min: int,
    level_db: float,
) -> float | None:
    """Return bandwidth (GHz) between interpolated crossings of s21_db == level_db
    surrounding idx_min, or None if the notch does not cross level_db on both sides."""
    if s21_db[idx_min] > level_db:
        return None

    # Search left for first point >= level_db
    f_low = None
    for i in range(idx_min, 0, -1):
        if s21_db[i - 1] >= level_db and s21_db[i] < level_db:
            t = (level_db - s21_db[i]) / (s21_db[i - 1] - s21_db[i])
            f_low = float(freq_ghz[i] + t * (freq_ghz[i - 1] - freq_ghz[i]))
            break

    # Search right for first point >= level_db
    f_high = None
    for i in range(idx_min, len(freq_ghz) - 1):
        if s21_db[i + 1] >= level_db and s21_db[i] < level_db:
            t = (level_db - s21_db[i]) / (s21_db[i + 1] - s21_db[i])
            f_high = float(freq_ghz[i] + t * (freq_ghz[i + 1] - freq_ghz[i]))
            break

    if f_low is None or f_high is None:
        return None
    return max(0.0, f_high - f_low)


def evaluate_network(
    ntwk: rf.Network,
    search_window_ghz: tuple[float, float] | None = None,
    gates: GateThresholds | None = None,
) -> NotchMetrics:
    """Extract notch and passband metrics from a 2-port Network."""
    gates = gates or GateThresholds()
    freq_ghz = ntwk.f / 1e9
    s21_db = 20.0 * np.log10(np.maximum(np.abs(ntwk.s[:, 1, 0]), 1e-12))
    s11_db = 20.0 * np.log10(np.maximum(np.abs(ntwk.s[:, 0, 0]), 1e-12))

    if search_window_ghz is not None:
        f_lo, f_hi = search_window_ghz
        mask = (freq_ghz >= f_lo) & (freq_ghz <= f_hi)
        if not np.any(mask):
            raise ValueError(f"No frequency points in search window {search_window_ghz} GHz")
        window_indices = np.where(mask)[0]
        idx_min = int(window_indices[np.argmin(s21_db[window_indices])])
    else:
        idx_min = int(np.argmin(s21_db))

    f0_ghz = float(freq_ghz[idx_min])
    s21_min_db = float(s21_db[idx_min])
    notch_depth_db = -s21_min_db

    bw_3db = _crossing_bandwidth(freq_ghz, s21_db, idx_min, -3.0)
    fbw_3db = (100.0 * bw_3db / f0_ghz) if (bw_3db is not None and f0_ghz > 0) else None

    bw_10db = _crossing_bandwidth(freq_ghz, s21_db, idx_min, -10.0)
    fbw_10db = (100.0 * bw_10db / f0_ghz) if (bw_10db is not None and f0_ghz > 0) else None

    # Passband outside guard region within [passband_min_ghz, passband_max_ghz]
    in_band = (freq_ghz >= gates.passband_min_ghz) & (freq_ghz <= gates.passband_max_ghz)
    if bw_3db is not None:
        half_guard = gates.guard_bw_multiplier * bw_3db
        outside_guard = in_band & (np.abs(freq_ghz - f0_ghz) > half_guard)
    else:
        outside_guard = np.zeros_like(in_band, dtype=bool)

    if np.any(outside_guard):
        max_passband_il_db = float(np.max(-s21_db[outside_guard]))
        min_passband_rl_db = float(np.min(-s11_db[outside_guard]))
    else:
        max_passband_il_db = None
        min_passband_rl_db = None

    passes_depth = notch_depth_db >= gates.min_notch_depth_db
    passes_fbw = (fbw_3db is not None) and (fbw_3db <= gates.max_fbw_3db_pct)
    passes_il = (max_passband_il_db is not None) and (max_passband_il_db <= gates.max_passband_il_db)
    passes_rl = (min_passband_rl_db is not None) and (min_passband_rl_db >= gates.min_passband_rl_db)

    return NotchMetrics(
        f0_ghz=round(f0_ghz, 4),
        s21_min_db=round(s21_min_db, 2),
        notch_depth_db=round(notch_depth_db, 2),
        bw_3db_ghz=round(bw_3db, 4) if bw_3db is not None else None,
        fbw_3db_pct=round(fbw_3db, 2) if fbw_3db is not None else None,
        bw_10db_ghz=round(bw_10db, 4) if bw_10db is not None else None,
        fbw_10db_pct=round(fbw_10db, 2) if fbw_10db is not None else None,
        max_passband_il_db=round(max_passband_il_db, 2) if max_passband_il_db is not None else None,
        min_passband_rl_db=round(min_passband_rl_db, 2) if min_passband_rl_db is not None else None,
        passes_depth=passes_depth,
        passes_fbw=passes_fbw,
        passes_il=passes_il,
        passes_rl=passes_rl,
        passes_all=passes_depth and passes_fbw and passes_il and passes_rl,
    )


def evaluate_touchstone(
    path: str | Path,
    search_window_ghz: tuple[float, float] | None = None,
    gates: GateThresholds | None = None,
) -> NotchMetrics:
    ntwk = rf.Network(str(path))
    return evaluate_network(ntwk, search_window_ghz=search_window_ghz, gates=gates)


def summarize_bank_coverage(
    bank_intervals: list[dict],
    target_min_ghz: float = 2.0,
    target_max_ghz: float = 8.0,
) -> dict:
    """Check whether per-bank [f_min, f_max] intervals cover [2.0, 8.0] GHz with overlap."""
    ordered = sorted(bank_intervals, key=lambda b: b["bank"])
    overlaps = []
    gaps = []
    for a, b in zip(ordered, ordered[1:]):
        if a["f_max_ghz"] is None or b["f_min_ghz"] is None:
            overlaps.append({"between": [a["bank"], b["bank"]], "overlap_ghz": None})
            continue
        ov = round(a["f_max_ghz"] - b["f_min_ghz"], 4)
        overlaps.append({"between": [a["bank"], b["bank"]], "overlap_ghz": ov})
        if ov < 0:
            gaps.append([round(a["f_max_ghz"], 4), round(b["f_min_ghz"], 4)])

    valid_mins = [b["f_min_ghz"] for b in ordered if b["f_min_ghz"] is not None]
    valid_maxs = [b["f_max_ghz"] for b in ordered if b["f_max_ghz"] is not None]
    low_ok = bool(valid_mins and min(valid_mins) <= target_min_ghz)
    high_ok = bool(valid_maxs and max(valid_maxs) >= target_max_ghz)

    return {
        "target_span_ghz": [target_min_ghz, target_max_ghz],
        "covered_min_ghz": round(min(valid_mins), 4) if valid_mins else None,
        "covered_max_ghz": round(max(valid_maxs), 4) if valid_maxs else None,
        "covers_full_2_to_8_ghz": low_ok and high_ok and len(gaps) == 0,
        "neighbor_overlaps": overlaps,
        "uncovered_gaps_ghz": gaps,
    }


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate a 2-port Touchstone (.s2p) notch filter.")
    parser.add_argument("s2p", type=Path, help="Path to .s2p file")
    parser.add_argument("--fmin", type=float, default=None, help="Search window min (GHz)")
    parser.add_argument("--fmax", type=float, default=None, help="Search window max (GHz)")
    args = parser.parse_args(list(argv) if argv is not None else None)
    win = (args.fmin, args.fmax) if (args.fmin is not None and args.fmax is not None) else None
    metrics = evaluate_touchstone(args.s2p, search_window_ghz=win)
    print(json.dumps(asdict(metrics), indent=2))


if __name__ == "__main__":
    main()
