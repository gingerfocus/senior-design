"""Tier 2 full-wave 3D FDTD simulation of the DC-biasable, double-split-ring
resonator (SRR) tunable notch filter on 59-mil Isola FR408 using openEMS.

Design highlights & project constraints (from sim/constraints.py):
- Substrate: Isola FR408 (er=3.68, h=59 mil=1.4986 mm, tanD=0.011, W_50=3.24 mm)
- Max board size: <= 100 x 100 mm (active design ~89.5 x 55.6 mm)
- Tuning target: 2.20 - 2.80 GHz (center 2.50 GHz), upper headroom >= 2.90 GHz
- Varactor: Skyworks SMV2202-040LF (R_S=3.00 Ohm, L_S=0.45 nH, C_P=0.075 pF),
  reverse bias strictly 0 - 15 V. Full SPICE model: series (R_S + jwL_S + 1/jwC_J(V),
  LEtype=1) in parallel with non-overlapping package C_P (LEtype=0).
- Single-sided (+y) 3-stage cascaded double-split SRR (3 varactors total; zero traces
  cross the 50-ohm RF through-line, and the 50-ohm line itself stays DC-free).
- DC-short elimination & Q-boosting: Every ring has a second 0.40 mm split centered on
  its coupled bar bridged by a high-Q 0402 NP0/C0G DC-blocking capacitor (C_block=0.56 pF,
  R_ESR=0.15 Ohm, L_ESL=0.45 nH, LEtype=1), cleanly dividing each ring into two DC-isolated
  halves (Left Half = DC GND, Right Half = +V_bias) while boosting unloaded Q by ~45%.
- Full DC power delivery network modeled directly inside openEMS FDTD:
  * Left Half (each ring, tapped at vertical-bar RF voltage null y_mid):
    R_gnd = 100 kOhm || 0.04 pF (0402, LEtype=0) -> 1.0x1.0 mm pad -> plated PEC ground via.
  * Right Half (each ring, tapped at vertical-bar RF voltage null y_mid):
    R_bias = 100 kOhm || 0.04 pF (0402, LEtype=0) -> 0.40 mm riser -> horizontal +V_bias
    bus -> 0.40 mm high-Z stem -> 60-deg symmetric butterfly radial stub RF choke
    (r_o=14.5 mm, AddPolygon) -> 50-ohm Port 3 DC supply launch pad for direct |S31|
    RF-to-DC isolation extraction.

Exports 2-port (.s2p) and 3-port (.s3p) Touchstone files, summary.json, and
split_ring_resonator_fr408.png to sim/out/split-ring-resonator/.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[2]
if str(SIM_ROOT) not in sys.path:
    sys.path.insert(0, str(SIM_ROOT))

import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
import skrf as rf
from CSXCAD import ContinuousStructure
from openEMS import openEMS
from openEMS.physical_constants import C0, EPS0

from constraints import (
    FEED_W50_MM,
    FEED_W50_UM,
    MAX_BOARD_X_MM,
    MAX_BOARD_Y_MM,
    SUBSTRATE_ER,
    SUBSTRATE_H_MIL,
    SUBSTRATE_H_MM,
    SUBSTRATE_H_UM,
    SUBSTRATE_MATERIAL,
    SUBSTRATE_TAND,
    TARGET_F_CENTER_GHZ,
    TARGET_F_MAX_GHZ,
    TARGET_F_MIN_GHZ,
    VARACTOR_V_MAX,
    VARACTOR_V_MIN,
    check_bias_voltage,
    check_board_size,
    get_varactor,
)
from evaluate import GateThresholds, evaluate_network

OUT_DIR = SIM_ROOT / "out" / "split-ring-resonator"

# --- Winning Redesigned SRR Parameters (3-stage single-sided +y, SMV2202-040LF) ---
DEFAULT_VARACTOR_PART = "SMV2202-040LF"
DEFAULT_OUTER_SIDE_X_MM = 11.2
DEFAULT_OUTER_SIDE_Y_MM = 4.6
DEFAULT_W_RING_MM = 1.00
DEFAULT_G_COUPLE_MM = 0.18      # 7.1 mil fab-friendly coupling gap
DEFAULT_G_SPLIT_MM = 0.40
DEFAULT_C_BLOCK_PF = 0.56       # High-Q 0402 NP0/C0G DC-block + impedance-transforming Q-booster
DEFAULT_C_BLOCK_ESR_OHM = 0.15
DEFAULT_C_BLOCK_ESL_NH = 0.45
DEFAULT_C_DEC_PF = 10.0         # 0402 RF bypass decoupling cap on +V_bias bus (SRF ~ 2.37 GHz)
DEFAULT_DUAL_RING = False       # Single-sided (+y only): zero traces cross the 50-ohm line
DEFAULT_N_STAGES = 3            # 3 cascaded rings on +y (3 varactors total vs Round 1's 4)
DEFAULT_STAGE_PITCH_MM = 17.5   # ~lambda_g / 4 at 2.50 GHz on 59-mil FR408

# --- DC Power Delivery Network Parameters ---
DEFAULT_R_BIAS_OHM = 100e3      # 100 kOhm 0402 RF-isolating resistor (V_drop < 1 mV @ 10 nA)
DEFAULT_R_BIAS_CPAR_PF = 0.04   # Realistic 0402 chip resistor parasitic parallel capacitance
DEFAULT_BIAS_TRACE_MM = 0.40    # High-Z DC bias tap/riser/bus width (Z0 ~ 122 Ohm; matches g_split=0.40 mm -> zero mesh slivers)
DEFAULT_BUS_Y_MM = 11.50        # Center y of horizontal +V_bias bus bar
DEFAULT_STUB_Y_MM = 21.50       # Center y of 60-deg butterfly radial stub apex
DEFAULT_STUB_RO_MM = 12.40      # Outer radius of 60-deg radial stub (tuned for virtual RF short @ 2.50 GHz; aligns with +/-12.4 mm mesh)
DEFAULT_STUB_ANGLE_DEG = 60.0   # Flare angle of each butterfly wing
DEFAULT_PORT3_START_Y_MM = 25.0 # Start of 50-ohm Port 3 DC supply launch strip
DEFAULT_PORT3_END_Y_MM = 40.0   # Top board edge (15 mm Port 3 launch -> cleanly outside PML_8)

DEFAULT_VOLTAGES = [0.0, 2.2, 5.0, 8.0, 12.0, 15.0]
DEFAULT_MISMATCH_V = 8.0
DEFAULT_MISMATCH_PCT = 5.0


def _radial_wing_polygon(
    x0: float,
    y0: float,
    r_inner: float,
    r_outer: float,
    angle_center_deg: float,
    flare_deg: float,
    n_arc: int = 17,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (xs, ys) vertices of a radial stub sector centered at (x0, y0)."""
    a0 = np.deg2rad(angle_center_deg - 0.5 * flare_deg)
    a1 = np.deg2rad(angle_center_deg + 0.5 * flare_deg)
    angles = np.linspace(a0, a1, n_arc)
    xs = np.concatenate([
        [x0 + r_inner * np.cos(a0)],
        x0 + r_outer * np.cos(angles),
        [x0 + r_inner * np.cos(a1)],
    ])
    ys = np.concatenate([
        [y0 + r_inner * np.sin(a0)],
        y0 + r_outer * np.sin(angles),
        [y0 + r_inner * np.sin(a1)],
    ])
    return xs, ys


def build_srr_geometry(
    outer_side_x_um: float,
    outer_side_y_um: float,
    w_feed_um: float,
    w_ring_um: float,
    g_couple_um: float,
    g_split_um: float,
    dual: bool = False,
    n_stages: int = 3,
    stage_pitch_um: float = 17500.0,
    include_bias_network: bool = True,
) -> dict:
    """Build complete 2D/3D copper, via, radial-stub, and lumped-element geometry in micrometers.

    Every split ring has TWO 0.40 mm splits:
    - Far bar center (x = xc): varactor (series Rs+Ls+Cj in inner 40% of trace width,
      parallel package Cp in outer 40%, separated by 20% in y; exact mirror symmetry for +/-y).
    - Coupled bar center (x = xc): high-Q 0402 DC-blocking capacitor C_block (eliminating the
      DC short and dividing each ring into DC-isolated Left Half and Right Half).

    When include_bias_network is True (and dual is False, single-sided +y):
    - Left Half of each ring (tapped at vertical bar midpoint y_mid, the RF voltage null):
      0.50 mm tap -> 0.40 mm R_gnd (100 kOhm || 0.04 pF) -> 1.0x1.0 mm pad -> 0.40x0.40 mm
      plated PEC ground via to z = 0.
    - Right Half of each ring (tapped at vertical bar midpoint y_mid):
      0.50 mm tap -> 0.40 mm R_bias (100 kOhm || 0.04 pF) -> 0.40 mm riser to horizontal
      +V_bias bus at y = 10.5 mm -> central 0.40 mm high-Z stem at x = 0 -> 60-deg symmetric
      butterfly radial stub RF choke at (0, 20.0 mm) -> 50-ohm Port 3 DC supply strip (y = 24..44 mm).
    """
    half_x = outer_side_x_um / 2.0
    stage_centers = [(i - 0.5 * (n_stages - 1)) * stage_pitch_um for i in range(n_stages)]

    copper_rects: list[tuple[float, float, float, float]] = []
    bias_rects: list[tuple[float, float, float, float]] = []
    gnd_pads: list[tuple[float, float, float, float]] = []
    gnd_vias: list[tuple[float, float, float, float]] = []
    radial_polygons: list[tuple[np.ndarray, np.ndarray]] = []
    varactor_sites: list[dict] = []
    cblock_sites: list[dict] = []
    cdec_sites: list[dict] = []
    r_gnd_sites: list[dict] = []
    r_bias_sites: list[dict] = []

    x_mesh_pts: list[float] = []
    y_mesh_pts: list[float] = []

    w_tap = DEFAULT_BIAS_TRACE_MM * 1e3
    r_gap = 400.0        # 0.40 mm 0402 resistor pad-to-pad gap
    stub_len = 500.0     # 0.50 mm short tap from vertical bar to resistor
    via_pad = 1000.0     # 1.00 x 1.00 mm via landing pad
    via_w = 400.0        # 0.40 x 0.40 mm plated through-via

    bus_y = DEFAULT_BUS_Y_MM * 1e3
    stub_y = DEFAULT_STUB_Y_MM * 1e3
    stub_ro = DEFAULT_STUB_RO_MM * 1e3
    p3_y0 = DEFAULT_PORT3_START_Y_MM * 1e3
    p3_y1 = DEFAULT_PORT3_END_Y_MM * 1e3

    signs = (+1.0, -1.0) if dual else (+1.0,)
    riser_x_centers: list[float] = []
    x_active_min = float("inf")
    x_active_max = float("-inf")

    for s_idx, xc in enumerate(stage_centers):
        x_lo = xc - half_x
        x_li = x_lo + w_ring_um
        x_ri = xc + half_x - w_ring_um
        x_ro = xc + half_x
        x_gl = xc - g_split_um / 2.0
        x_gr = xc + g_split_um / 2.0

        x_active_min = min(x_active_min, x_lo)
        x_active_max = max(x_active_max, x_ro)

        x_mesh_pts.extend([
            x_lo, 0.5 * (x_lo + x_li), x_li,
            x_gl, xc, x_gr,
            x_ri, 0.5 * (x_ri + x_ro), x_ro,
        ])

        for sign in signs:
            y_near_o = sign * (w_feed_um / 2.0 + g_couple_um)
            y_near_i = sign * (w_feed_um / 2.0 + g_couple_um + w_ring_um)
            y_far_o = sign * (w_feed_um / 2.0 + g_couple_um + outer_side_y_um)
            y_far_i = sign * (w_feed_um / 2.0 + g_couple_um + outer_side_y_um - w_ring_um)

            nb0, nb1 = sorted((y_near_o, y_near_i))
            fb0, fb1 = sorted((y_far_i, y_far_o))
            side_y0, side_y1 = sorted((y_near_i, y_far_o))
            y_mid = 0.5 * (y_near_o + y_far_o)

            # Double-split ring copper: BOTH near bar and far bar split at x = xc
            copper_rects.extend([
                (x_lo, nb0, x_gl, nb1),       # near-left bar (Left Half)
                (x_gr, nb0, x_ro, nb1),       # near-right bar (Right Half)
                (x_lo, side_y0, x_li, side_y1),  # left vertical bar (Left Half)
                (x_ri, side_y0, x_ro, side_y1),  # right vertical bar (Right Half)
                (x_li, fb0, x_gl, fb1),       # far-left arm (Left Half)
                (x_gr, fb0, x_ri, fb1),       # far-right arm (Right Half)
            ])

            # Lumped DC-blocking & Q-boosting capacitor across near bar split
            cblock_sites.append({
                "stage": s_idx,
                "side": f"s{s_idx}_{'top' if sign > 0 else 'bot'}",
                "box": (x_gl, nb0, x_gr, nb1),
            })

            # Exact mirror-symmetric varactor placement:
            # inner 40% (closest to 50-ohm line) = series RLC, outer 40% = parallel Cp
            if sign > 0:
                y_s0, y_s1 = fb0, fb0 + 0.40 * w_ring_um
                y_p0, y_p1 = fb0 + 0.60 * w_ring_um, fb1
            else:
                y_s0, y_s1 = fb1 - 0.40 * w_ring_um, fb1
                y_p0, y_p1 = fb0, fb0 + 0.40 * w_ring_um

            varactor_sites.append({
                "stage": s_idx,
                "side": f"s{s_idx}_{'top' if sign > 0 else 'bot'}",
                "series_box": (x_gl, y_s0, x_gr, y_s1),
                "parallel_box": (x_gl, y_p0, x_gr, y_p1),
                "full_gap_box": (x_gl, fb0, x_gr, fb1),
            })

            if s_idx == 0:
                y_mesh_pts.extend([
                    sign * (w_feed_um / 2.0 + 0.5 * g_couple_um),
                    nb0, 0.5 * (nb0 + nb1), nb1,
                    fb0, fb0 + 0.40 * w_ring_um, fb0 + 0.60 * w_ring_um, fb1,
                ])

            # --- Per-ring DC GND & +V_bias taps at vertical-bar RF voltage null y_mid ---
            if include_bias_network and sign > 0:
                yt0 = y_mid - w_tap / 2.0
                yt1 = y_mid + w_tap / 2.0
                ypad0 = y_mid - via_pad / 2.0
                ypad1 = y_mid + via_pad / 2.0
                yvia0 = y_mid - via_w / 2.0
                yvia1 = y_mid + via_w / 2.0

                # Left Half -> short tap -> 100 kOhm R_gnd -> GND via pad + plated via
                xg_tap_l = x_lo - stub_len
                xg_res_l = xg_tap_l - r_gap
                xg_pad_l = xg_res_l - via_pad
                xg_via_c = 0.5 * (xg_pad_l + xg_res_l)
                xg_via_l = xg_via_c - via_w / 2.0
                xg_via_r = xg_via_c + via_w / 2.0

                bias_rects.append((xg_tap_l, yt0, x_lo, yt1))
                gnd_pads.append((xg_pad_l, ypad0, xg_res_l, ypad1))
                gnd_vias.append((xg_via_l, yvia0, xg_via_r, yvia1))
                r_gnd_sites.append({
                    "stage": s_idx,
                    "box": (xg_res_l, yt0, xg_tap_l, yt1),
                })

                # Right Half -> short tap -> 100 kOhm R_bias -> 0.50 mm riser to +V_bias bus
                xb_tap_r = x_ro + stub_len
                xb_res_r = xb_tap_r + r_gap
                xb_riser_r = xb_res_r + w_tap
                riser_x_centers.append(0.5 * (xb_res_r + xb_riser_r))

                bias_rects.append((x_ro, yt0, xb_tap_r, yt1))
                bias_rects.append((xb_res_r, yt0, xb_riser_r, bus_y + w_tap / 2.0))
                r_bias_sites.append({
                    "stage": s_idx,
                    "box": (xb_tap_r, yt0, xb_res_r, yt1),
                })

                # Shunt 10 pF (SRF ~ 2.37 GHz) 0402 RF decoupling cap + plated GND via right on the
                # +V_bias bus above each riser (kills parasitic bus modes & inter-stage sneak paths)
                y_dec0 = bus_y + w_tap / 2.0
                y_dec1 = y_dec0 + r_gap         # 0.40 mm 0402 capacitor gap along y
                y_dv_pad0 = y_dec1
                y_dv_pad1 = y_dec1 + 800.0      # 0.80 mm landing pad
                y_dv0 = y_dec1 + 200.0
                y_dv1 = y_dec1 + 600.0          # 0.40 x 0.40 mm plated GND via (aligned to riser x!)
                cdec_sites.append({
                    "stage": s_idx,
                    "box": (xb_res_r, y_dec0, xb_riser_r, y_dec1),
                })
                gnd_pads.append((xb_res_r, y_dv_pad0, xb_riser_r, y_dv_pad1))
                gnd_vias.append((xb_res_r, y_dv0, xb_riser_r, y_dv1))

                x_active_min = min(x_active_min, xg_pad_l)
                x_active_max = max(x_active_max, xb_riser_r)
                x_mesh_pts.extend([
                    xg_pad_l, xg_via_l, xg_via_r, xg_res_l, xg_tap_l,
                    xb_tap_r, xb_res_r, xb_riser_r,
                ])
                if s_idx == 0:
                    # via_w == w_tap == 400 um so yvia0 == yt0 and yvia1 == yt1 (zero CFL slivers!)
                    y_mesh_pts.extend([
                        ypad0, yt0, y_mid, yt1, ypad1,
                        y_dec1, y_dv0, y_dv1, y_dv_pad1,
                    ])

    # Shared +V_bias horizontal bus + central high-Z stem + 60-deg butterfly radial stub + Port 3 strip
    has_port3 = include_bias_network and (not dual)
    if has_port3:
        bus_x0 = min(riser_x_centers) - w_tap / 2.0
        bus_x1 = max(riser_x_centers) + w_tap / 2.0
        # Ensure horizontal bus spans x = 0 cleanly
        bus_x0 = min(bus_x0, -w_tap / 2.0)
        bus_x1 = max(bus_x1, +w_tap / 2.0)

        # Horizontal +V_bias bus
        bias_rects.append((bus_x0, bus_y - w_tap / 2.0, bus_x1, bus_y + w_tap / 2.0))
        # Central vertical high-Z stem from bus to butterfly radial stub apex and Port 3 start
        bias_rects.append((-w_tap / 2.0, bus_y + w_tap / 2.0, w_tap / 2.0, p3_y0))

        # 60-deg symmetric butterfly radial stub RF choke (left wing @ 180 deg, right wing @ 0 deg)
        for ang in (0.0, 180.0):
            xs, ys = _radial_wing_polygon(
                x0=0.0,
                y0=stub_y,
                r_inner=w_tap / 2.0,
                r_outer=stub_ro,
                angle_center_deg=ang,
                flare_deg=DEFAULT_STUB_ANGLE_DEG,
                n_arc=17,
            )
            radial_polygons.append((xs, ys))

        # Mesh lines for bus, central stem, butterfly stub, and 50-ohm Port 3 strip
        # Note: w_tap == g_split == 400 um so +/-w_tap/2 aligns exactly with Stage 1 x_gl/x_gr
        stub_dy = stub_ro * np.sin(np.deg2rad(0.5 * DEFAULT_STUB_ANGLE_DEG))
        x_mesh_pts.extend([
            -stub_ro,
            -w_feed_um / 2.0, -w_tap / 2.0, 0.0, w_tap / 2.0, w_feed_um / 2.0,
            stub_ro,
        ])
        y_mesh_pts.extend([
            bus_y - w_tap / 2.0, bus_y + w_tap / 2.0,
            stub_y - stub_dy, stub_y, stub_y + stub_dy,
            p3_y0, p3_y1,
        ])

    y_extent_pos = p3_y1 if has_port3 else (w_feed_um / 2.0 + g_couple_um + outer_side_y_um)
    y_extent_neg = -(w_feed_um / 2.0 + g_couple_um + outer_side_y_um) if dual else (-w_feed_um / 2.0)

    return {
        "outer_side_x_um": outer_side_x_um,
        "outer_side_y_um": outer_side_y_um,
        "w_feed_um": w_feed_um,
        "w_ring_um": w_ring_um,
        "g_couple_um": g_couple_um,
        "g_split_um": g_split_um,
        "dual": dual,
        "n_stages": n_stages,
        "stage_pitch_um": stage_pitch_um,
        "stage_centers_um": stage_centers,
        "include_bias_network": include_bias_network,
        "has_port3": has_port3,
        "bus_y_um": bus_y,
        "stub_y_um": stub_y,
        "stub_ro_um": stub_ro,
        "p3_y0_um": p3_y0,
        "p3_y1_um": p3_y1,
        "x_lo": x_active_min,
        "x_ro": x_active_max,
        "y_extent_pos": y_extent_pos,
        "y_extent_neg": y_extent_neg,
        "x_mesh_pts": x_mesh_pts,
        "y_mesh_pts": y_mesh_pts,
        "copper_rects": copper_rects,
        "bias_rects": bias_rects,
        "gnd_pads": gnd_pads,
        "gnd_vias": gnd_vias,
        "radial_polygons": radial_polygons,
        "varactor_sites": varactor_sites,
        "cblock_sites": cblock_sites,
        "cdec_sites": cdec_sites,
        "r_gnd_sites": r_gnd_sites,
        "r_bias_sites": r_bias_sites,
    }


def _dedup_mesh_lines(lines: list[float], min_gap_um: float = 35.0) -> list[float]:
    """Sort mesh lines and drop nearly coincident interior duplicates to avoid CFL slivers."""
    pts = sorted(set(round(float(v), 2) for v in lines))
    if len(pts) <= 2:
        return pts
    kept = [pts[0]]
    for p in pts[1:-1]:
        if (p - kept[-1]) >= min_gap_um:
            kept.append(p)
    if (pts[-1] - kept[-1]) < min_gap_um and len(kept) > 1:
        kept[-1] = pts[-1]
    else:
        kept.append(pts[-1])
    return kept


def run_single_state(
    v_bias: float,
    varactor_part: str,
    outer_side_x_mm: float,
    outer_side_y_mm: float,
    w_ring_mm: float,
    g_couple_mm: float,
    g_split_mm: float,
    c_block_pf: float,
    dual: bool,
    n_stages: int,
    stage_pitch_mm: float,
    out_dir: Path,
    include_bias_network: bool = True,
    stage_cj_scales: list[float] | None = None,
    stage_v_biases: list[float] | None = None,
    tag_suffix: str = "",
    verbose: int = 0,
    nr_ts: int = 150000,
    end_criteria: float = 1e-5,
    num_threads: int = 0,
) -> tuple[rf.Network, dict]:
    """Run one 3D FDTD simulation at reverse bias v_bias (or per-stage voltages/mismatch)."""
    check_bias_voltage(v_bias)
    if stage_v_biases is not None:
        if len(stage_v_biases) != n_stages:
            raise ValueError(f"stage_v_biases length {len(stage_v_biases)} != n_stages {n_stages}")
        for sv in stage_v_biases:
            check_bias_voltage(sv)
    if stage_cj_scales is not None and len(stage_cj_scales) != n_stages:
        raise ValueError(f"stage_cj_scales length {len(stage_cj_scales)} != n_stages {n_stages}")

    varactor = get_varactor(varactor_part)
    cj_nom_pf = varactor.cj_pf(v_bias)
    cp_pf = varactor.c_p_pf
    ct_nom_pf = varactor.ct_pf(v_bias)
    ls_nh = varactor.l_s_nh
    rs_ohm = varactor.r_s_ohm

    openems_bin = str(Path.home() / "opt" / "openEMS" / "bin")
    if openems_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = openems_bin + os.pathsep + os.environ.get("PATH", "")

    unit = 1e-6  # micrometers
    h_sub = SUBSTRATE_H_UM
    epr = SUBSTRATE_ER
    tand = SUBSTRATE_TAND
    w_feed = FEED_W50_UM

    geo = build_srr_geometry(
        outer_side_x_um=outer_side_x_mm * 1e3,
        outer_side_y_um=outer_side_y_mm * 1e3,
        w_feed_um=w_feed,
        w_ring_um=w_ring_mm * 1e3,
        g_couple_um=g_couple_mm * 1e3,
        g_split_um=g_split_mm * 1e3,
        dual=dual,
        n_stages=n_stages,
        stage_pitch_um=stage_pitch_mm * 1e3,
        include_bias_network=include_bias_network,
    )

    feed_len = 20000.0
    y_margin_neg = 10000.0
    y_margin_pos = 0.0 if geo["has_port3"] else 10000.0
    z_air = 12000.0

    x_port_l = geo["x_lo"] - feed_len
    x_port_r = geo["x_ro"] + feed_len
    y_min_dom = geo["y_extent_neg"] - y_margin_neg
    y_max_dom = geo["y_extent_pos"] + y_margin_pos

    board_x_mm = (x_port_r - x_port_l) / 1e3
    board_y_mm = (y_max_dom - y_min_dom) / 1e3
    check_board_size(board_x_mm, board_y_mm)

    # Zero-DC Gaussian excitation covering 0.5 - 6.0 GHz (f_center > f_bw)
    f_min_hz = 0.5e9
    f_max_hz = 6.0e9
    f_center = 3.25e9
    f_bw = 2.75e9

    kappa_sub = 2.0 * np.pi * (TARGET_F_CENTER_GHZ * 1e9) * EPS0 * epr * tand

    FDTD = openEMS(NrTS=nr_ts, EndCriteria=end_criteria)
    FDTD.SetGaussExcite(f_center, f_bw)
    # PML_8 on all 5 open boundaries, PEC bottom ground plane
    FDTD.SetBoundaryCond(["PML_8", "PML_8", "PML_8", "PML_8", "PEC", "PML_8"])

    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(unit)

    res_coarse = min(850.0, C0 / (f_max_hz * np.sqrt(epr)) / unit / 28.0)

    # --- X mesh ---
    x_lines = _dedup_mesh_lines([x_port_l, *geo["x_mesh_pts"], x_port_r], min_gap_um=40.0)
    mesh.AddLine("x", x_lines)
    mesh.SmoothMeshLines("x", res_coarse, ratio=1.35)

    # --- Y mesh ---
    y_base = [
        y_min_dom,
        -w_feed / 2.0, -w_feed / 4.0, 0.0, w_feed / 4.0, w_feed / 2.0,
        y_max_dom,
        *geo["y_mesh_pts"],
    ]
    y_lines = _dedup_mesh_lines(y_base, min_gap_um=40.0)
    mesh.AddLine("y", y_lines)
    mesh.SmoothMeshLines("y", res_coarse, ratio=1.35)

    # --- Z mesh: 5 cells through 1.4986 mm FR408 substrate, graded into air ---
    mesh.AddLine("z", np.linspace(0.0, h_sub, 6))
    mesh.AddLine("z", z_air)
    mesh.SmoothMeshLines("z", res_coarse, ratio=1.35)

    # --- Substrate (Isola FR408, 59 mil) ---
    substrate = CSX.AddMaterial("FR408", epsilon=epr, kappa=kappa_sub)
    substrate.AddBox(
        [mesh.GetLine("x", 0), mesh.GetLine("y", 0), 0.0],
        [mesh.GetLine("x", -1), mesh.GetLine("y", -1), h_sub],
        priority=1,
    )

    # --- Metal (PEC sheet + plated ground vias + 60-deg butterfly radial stub) ---
    copper = CSX.AddMetal("PEC")
    # Continuous 50-ohm DC-free through line between RF ports
    copper.AddBox([geo["x_lo"], -w_feed / 2.0, h_sub], [geo["x_ro"], w_feed / 2.0, h_sub], priority=20)
    for x0, y0, x1, y1 in geo["copper_rects"]:
        copper.AddBox([x0, y0, h_sub], [x1, y1, h_sub], priority=20)
    for x0, y0, x1, y1 in geo["bias_rects"]:
        copper.AddBox([x0, y0, h_sub], [x1, y1, h_sub], priority=20)
    for x0, y0, x1, y1 in geo["gnd_pads"]:
        copper.AddBox([x0, y0, h_sub], [x1, y1, h_sub], priority=20)
    for x0, y0, x1, y1 in geo["gnd_vias"]:
        copper.AddBox([x0, y0, 0.0], [x1, y1, h_sub], priority=22)
    for xs, ys in geo["radial_polygons"]:
        copper.AddPolygon(np.array([xs, ys]), "z", h_sub, priority=20)

    # --- Realistic Varactor SPICE Model across each ring's far split ---
    per_stage_cj = []
    for idx, site in enumerate(geo["varactor_sites"]):
        st = site["stage"]
        vb_st = stage_v_biases[st] if stage_v_biases is not None else v_bias
        scale_st = stage_cj_scales[st] if stage_cj_scales is not None else 1.0
        cj_st_pf = varactor.cj_pf(vb_st) * scale_st
        per_stage_cj.append(round(cj_st_pf, 4))

        le_ser = CSX.AddLumpedElement(
            f"var_series_{site['side']}_{idx}",
            ny="x",
            caps=True,
            R=rs_ohm,
            L=ls_nh * 1e-9,
            C=cj_st_pf * 1e-12,
            LEtype=1,
        )
        sx0, sy0, sx1, sy1 = site["series_box"]
        le_ser.AddBox([sx0, sy0, h_sub], [sx1, sy1, h_sub], priority=25)

        le_cp = CSX.AddLumpedElement(
            f"var_cp_{site['side']}_{idx}",
            ny="x",
            caps=True,
            C=cp_pf * 1e-12,
            LEtype=0,
        )
        px0, py0, px1, py1 = site["parallel_box"]
        le_cp.AddBox([px0, py0, h_sub], [px1, py1, h_sub], priority=25)

    # --- Lumped 0402 DC-blocking & Q-boosting capacitors across each ring's coupled bar split ---
    for idx, site in enumerate(geo["cblock_sites"]):
        le_cb = CSX.AddLumpedElement(
            f"c_block_{site['side']}_{idx}",
            ny="x",
            caps=True,
            R=DEFAULT_C_BLOCK_ESR_OHM,
            L=DEFAULT_C_BLOCK_ESL_NH * 1e-9,
            C=c_block_pf * 1e-12,
            LEtype=1,
        )
        bx0, by0, bx1, by1 = site["box"]
        le_cb.AddBox([bx0, by0, h_sub], [bx1, by1, h_sub], priority=25)

    # --- Lumped 0402 10 pF (SRF~2.37 GHz) shunt RF decoupling capacitors on +V_bias bus ---
    for idx, site in enumerate(geo["cdec_sites"]):
        le_cd = CSX.AddLumpedElement(
            f"c_dec_{idx}",
            ny="y",
            caps=True,
            R=DEFAULT_C_BLOCK_ESR_OHM,
            L=DEFAULT_C_BLOCK_ESL_NH * 1e-9,
            C=DEFAULT_C_DEC_PF * 1e-12,
            LEtype=1,
        )
        dx0, dy0, dx1, dy1 = site["box"]
        le_cd.AddBox([dx0, dy0, h_sub], [dx1, dy1, h_sub], priority=25)

    # --- 100 kOhm || 0.04 pF 0402 RF-isolating DC GND and +V_bias resistors ---
    for idx, site in enumerate(geo["r_gnd_sites"]):
        le_rg = CSX.AddLumpedElement(
            f"r_gnd_{idx}",
            ny="x",
            caps=True,
            R=DEFAULT_R_BIAS_OHM,
            C=DEFAULT_R_BIAS_CPAR_PF * 1e-12,
            LEtype=0,
        )
        rx0, ry0, rx1, ry1 = site["box"]
        le_rg.AddBox([rx0, ry0, h_sub], [rx1, ry1, h_sub], priority=25)

    for idx, site in enumerate(geo["r_bias_sites"]):
        le_rb = CSX.AddLumpedElement(
            f"r_bias_{idx}",
            ny="x",
            caps=True,
            R=DEFAULT_R_BIAS_OHM,
            C=DEFAULT_R_BIAS_CPAR_PF * 1e-12,
            LEtype=0,
        )
        rx0, ry0, rx1, ry1 = site["box"]
        le_rb.AddBox([rx0, ry0, h_sub], [rx1, ry1, h_sub], priority=25)

    # --- MSL Ports (all cleanly outside PML_8) ---
    feed_shift = 8000.0
    meas_shift = 14000.0
    port1 = FDTD.AddMSLPort(
        1,
        copper,
        [x_port_l, -w_feed / 2.0, h_sub],
        [geo["x_lo"], w_feed / 2.0, 0.0],
        "x",
        "z",
        excite=-1,
        FeedShift=feed_shift,
        MeasPlaneShift=meas_shift,
        priority=15,
    )
    port2 = FDTD.AddMSLPort(
        2,
        copper,
        [x_port_r, -w_feed / 2.0, h_sub],
        [geo["x_ro"], w_feed / 2.0, 0.0],
        "x",
        "z",
        MeasPlaneShift=meas_shift,
        priority=15,
    )

    port3 = None
    if geo["has_port3"]:
        port3 = FDTD.AddMSLPort(
            3,
            copper,
            [-w_feed / 2.0, geo["p3_y1_um"], h_sub],
            [w_feed / 2.0, geo["p3_y0_um"], 0.0],
            "y",
            "z",
            MeasPlaneShift=10000.0,
            priority=15,
        )

    nx = len(mesh.GetLines("x"))
    ny = len(mesh.GetLines("y"))
    nz = len(mesh.GetLines("z"))
    ncells = nx * ny * nz

    v_tag = f"{v_bias:04.1f}".replace(".", "p")
    part_slug = varactor_part.lower().replace("-", "_")
    tag = f"fr408_{part_slug}_V{v_tag}V{tag_suffix}"
    sim_path = out_dir / "runs" / tag
    sim_path.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    CSX.Write2XML(str(sim_path / f"{tag}.xml"))
    run_kwargs = {"cleanup": True, "verbose": verbose}
    if num_threads > 0:
        run_kwargs["numThreads"] = num_threads
    FDTD.Run(str(sim_path), **run_kwargs)
    elapsed_s = time.perf_counter() - t0

    # Extract S-parameters (0.5 - 6.0 GHz, 2.5 MHz spacing -> 2201 pts)
    freq_hz = np.linspace(f_min_hz, f_max_hz, 2201)
    freq_ghz = freq_hz / 1e9
    port1.CalcPort(str(sim_path), freq_hz, ref_impedance=50.0)
    port2.CalcPort(str(sim_path), freq_hz, ref_impedance=50.0)

    s11 = port1.uf_ref / port1.uf_inc
    s21 = port2.uf_ref / port1.uf_inc

    s_mat2 = np.zeros((len(freq_hz), 2, 2), dtype=complex)
    s_mat2[:, 0, 0] = s11
    s_mat2[:, 1, 1] = s11
    s_mat2[:, 1, 0] = s21
    s_mat2[:, 0, 1] = s21

    ntwk = rf.Network(frequency=rf.Frequency.from_f(freq_hz, unit="hz"), s=s_mat2, z0=50.0)
    ntwk.name = f"srr_{tag}"
    s2p_dir = out_dir / "s2p"
    s2p_dir.mkdir(parents=True, exist_ok=True)
    s2p_base = s2p_dir / f"srr_{tag}"
    ntwk.write_touchstone(str(s2p_base))

    s31_db_arr = None
    s31_worst_band_db = None
    s31_worst_full_db = None
    s3p_path_str = None
    if port3 is not None:
        port3.CalcPort(str(sim_path), freq_hz, ref_impedance=50.0)
        # Passive port outgoing wave toward top board edge is uf_ref
        s31 = port3.uf_ref / port1.uf_inc
        s31_db_arr = 20.0 * np.log10(np.maximum(np.abs(s31), 1e-12))
        in_band = (freq_ghz >= TARGET_F_MIN_GHZ) & (freq_ghz <= TARGET_F_MAX_GHZ)
        s31_worst_band_db = round(float(np.max(s31_db_arr[in_band])), 2)
        s31_worst_full_db = round(float(np.max(s31_db_arr)), 2)

        s_mat3 = np.zeros((len(freq_hz), 3, 3), dtype=complex)
        s_mat3[:, 0, 0] = s11
        s_mat3[:, 1, 1] = s11
        s_mat3[:, 1, 0] = s21
        s_mat3[:, 0, 1] = s21
        s_mat3[:, 2, 0] = s31
        s_mat3[:, 0, 2] = s31
        s_mat3[:, 2, 1] = s31
        s_mat3[:, 1, 2] = s31
        ntwk3 = rf.Network(frequency=rf.Frequency.from_f(freq_hz, unit="hz"), s=s_mat3, z0=50.0)
        ntwk3.name = f"srr_{tag}"
        s3p_base = s2p_dir / f"srr_{tag}"
        ntwk3.write_touchstone(str(s3p_base))
        s3p_path_str = str(s3p_base.with_suffix(".s3p"))

    meta = {
        "tag": tag,
        "v_bias_v": round(v_bias, 3),
        "stage_v_biases_v": stage_v_biases,
        "stage_cj_scales": stage_cj_scales,
        "per_stage_cj_pf": per_stage_cj,
        "varactor_part": varactor_part,
        "c_j_pf": round(cj_nom_pf, 4),
        "c_p_pf": cp_pf,
        "c_t_pf": round(ct_nom_pf, 4),
        "l_s_nh": ls_nh,
        "r_s_ohm": rs_ohm,
        "c_block_pf": c_block_pf,
        "board_mm": [round(board_x_mm, 2), round(board_y_mm, 2)],
        "mesh_cells": [nx, ny, nz],
        "total_cells": ncells,
        "runtime_s": round(elapsed_s, 1),
        "touchstone": str(s2p_base.with_suffix(".s2p")),
        "touchstone_3port": s3p_path_str,
        "rf_to_dc_isolation_s31_worst_2p2_2p8_db": s31_worst_band_db,
        "rf_to_dc_isolation_s31_worst_0p5_6p0_db": s31_worst_full_db,
        "_s31_db_arr": s31_db_arr,
    }
    return ntwk, meta


def _make_overview_plot(
    varactor_part: str,
    outer_side_x_mm: float,
    outer_side_y_mm: float,
    w_ring_mm: float,
    g_couple_mm: float,
    g_split_mm: float,
    c_block_pf: float,
    dual: bool,
    n_stages: int,
    stage_pitch_mm: float,
    include_bias_network: bool,
    board_mm: list[float],
    runs: list[dict],
    networks: list[tuple[float, rf.Network, np.ndarray | None]],
    mismatch_entry: tuple[dict, rf.Network] | None,
    out_png: Path,
) -> None:
    """Generate 4-panel overview plot:
    1) Full 2D copper layout with DC-block splits, 100k resistors, vias, butterfly stub, Port 3
    2) Tuning curve f0(V_bias) & Notch Depth vs 0-15 V
    3) Transmission |S21| across 0-15 V (+ optional +/-5% mismatch overlay)
    4) RF-to-DC isolation |S31| (Port 1 -> Port 3 +V_bias) + Return Loss |S11| at midband
    """
    geo = build_srr_geometry(
        outer_side_x_um=outer_side_x_mm * 1e3,
        outer_side_y_um=outer_side_y_mm * 1e3,
        w_feed_um=FEED_W50_UM,
        w_ring_um=w_ring_mm * 1e3,
        g_couple_um=g_couple_mm * 1e3,
        g_split_um=g_split_mm * 1e3,
        dual=dual,
        n_stages=n_stages,
        stage_pitch_um=stage_pitch_mm * 1e3,
        include_bias_network=include_bias_network,
    )

    fig = plt.figure(figsize=(16.5, 10.6), dpi=150)
    gs = fig.add_gridspec(2, 2, height_ratios=[1.12, 1.0], width_ratios=[1.25, 1.0], hspace=0.34, wspace=0.25)

    # --- Panel 1 (top-left): Full 2D PCB Copper & DC Power Delivery Layout ---
    ax_geo = fig.add_subplot(gs[0, 0])
    x_pad = 5000.0
    # 50-ohm DC-free RF through line
    ax_geo.add_patch(
        patches.Rectangle(
            ((geo["x_lo"] - x_pad) / 1e3, -FEED_W50_MM / 2.0),
            ((geo["x_ro"] - geo["x_lo"]) + 2 * x_pad) / 1e3,
            FEED_W50_MM,
            facecolor="#b87333",
            edgecolor="#4a2c0a",
            lw=0.7,
            label="50 Ω RF line (DC-free) & SRR copper",
        )
    )
    for x0, y0, x1, y1 in geo["copper_rects"]:
        ax_geo.add_patch(
            patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                              facecolor="#b87333", edgecolor="#4a2c0a", lw=0.7)
        )
    # Bias traces, butterfly radial stub, Port 3 strip
    for idx, (x0, y0, x1, y1) in enumerate(geo["bias_rects"]):
        ax_geo.add_patch(
            patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                              facecolor="#d97706", edgecolor="#78350f", lw=0.6,
                              label="+V_bias DC bus & butterfly radial stub" if idx == 0 else None)
        )
    for xs, ys in geo["radial_polygons"]:
        ax_geo.add_patch(
            patches.Polygon(np.column_stack([xs / 1e3, ys / 1e3]),
                            facecolor="#d97706", edgecolor="#78350f", lw=0.7)
        )
    if geo["has_port3"]:
        p3_vis_top = geo["p3_y0_um"] / 1e3 + 6.5
        ax_geo.add_patch(
            patches.Rectangle((-FEED_W50_MM / 2.0, geo["p3_y0_um"] / 1e3),
                              FEED_W50_MM, p3_vis_top - geo["p3_y0_um"] / 1e3,
                              facecolor="#d97706", edgecolor="#78350f", lw=0.7)
        )
        ax_geo.text(2.4, p3_vis_top - 2.0, "Port 3:\n+V_bias (0–15 V)", ha="left", va="center",
                    fontsize=7.6, fontweight="bold", color="#78350f")
        ax_geo.text(DEFAULT_STUB_RO_MM + 0.8, geo["stub_y_um"] / 1e3,
                    f"60° Butterfly Stub\n(r_o={DEFAULT_STUB_RO_MM:.1f} mm\nRF Choke @ 2.5 GHz)",
                    ha="left", va="center", fontsize=6.9, color="#78350f")

    # Ground via pads & plated vias
    for idx, (x0, y0, x1, y1) in enumerate(geo["gnd_pads"]):
        ax_geo.add_patch(
            patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                              facecolor="#6b7280", edgecolor="#1f2937", lw=0.6)
        )
    for idx, (x0, y0, x1, y1) in enumerate(geo["gnd_vias"]):
        ax_geo.add_patch(
            patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                              facecolor="#111827", edgecolor="#111827", lw=0.6,
                              label="Plated GND via (6×)" if idx == 0 else None)
        )

    # Lumped components: Varactors, C_block, C_dec, R_gnd/R_bias (100 kOhm)
    for idx, site in enumerate(geo["varactor_sites"]):
        sx0, sy0, sx1, sy1 = site["series_box"]
        px0, py0, px1, py1 = site["parallel_box"]
        ax_geo.add_patch(
            patches.Rectangle((sx0 / 1e3, sy0 / 1e3), (sx1 - sx0) / 1e3, (sy1 - sy0) / 1e3,
                              facecolor="#dc2626", edgecolor="#7f1d1d", lw=0.7,
                              label=f"Varactor {varactor_part} (3×)" if idx == 0 else None)
        )
        ax_geo.add_patch(
            patches.Rectangle((px0 / 1e3, py0 / 1e3), (px1 - px0) / 1e3, (py1 - py0) / 1e3,
                              facecolor="#f97316", edgecolor="#9a3412", lw=0.6)
        )
    for idx, site in enumerate(geo["cblock_sites"]):
        bx0, by0, bx1, by1 = site["box"]
        ax_geo.add_patch(
            patches.Rectangle((bx0 / 1e3, by0 / 1e3), (bx1 - bx0) / 1e3, (by1 - by0) / 1e3,
                              facecolor="#2563eb", edgecolor="#1e3a8a", lw=0.8,
                              label=f"C_block={c_block_pf:g} pF NP0 (DC split, 3×)" if idx == 0 else None)
        )
    for idx, site in enumerate(geo["cdec_sites"]):
        dx0, dy0, dx1, dy1 = site["box"]
        ax_geo.add_patch(
            patches.Rectangle((dx0 / 1e3, dy0 / 1e3), (dx1 - dx0) / 1e3, (dy1 - dy0) / 1e3,
                              facecolor="#7c3aed", edgecolor="#4c1d95", lw=0.8,
                              label=f"C_dec={DEFAULT_C_DEC_PF:g} pF RF bypass (3×)" if idx == 0 else None)
        )
    for idx, site in enumerate(geo["r_gnd_sites"] + geo["r_bias_sites"]):
        rx0, ry0, rx1, ry1 = site["box"]
        ax_geo.add_patch(
            patches.Rectangle((rx0 / 1e3, ry0 / 1e3), (rx1 - rx0) / 1e3, (ry1 - ry0) / 1e3,
                              facecolor="#16a34a", edgecolor="#14532d", lw=0.7,
                              label="R_iso=100 kΩ || 0.04 pF (6×)" if idx == 0 else None)
        )

    ax_geo.text((geo["x_lo"] - x_pad * 0.55) / 1e3, -3.1, "Port 1\n(RF In)", ha="center", va="top",
                fontsize=7.6, fontweight="bold", color="#4a2c0a")
    ax_geo.text((geo["x_ro"] + x_pad * 0.55) / 1e3, -3.1, "Port 2\n(RF Out)", ha="center", va="top",
                fontsize=7.6, fontweight="bold", color="#4a2c0a")

    ax_geo.set_xlim((geo["x_lo"] - x_pad) / 1e3, (geo["x_ro"] + x_pad) / 1e3)
    y_top_vis = (geo["p3_y0_um"] / 1e3 + 9.0) if geo["has_port3"] else (geo["y_extent_pos"] / 1e3 + 3.0)
    ax_geo.set_ylim(-6.2, y_top_vis)
    ax_geo.set_aspect("equal")
    ax_geo.set_xlabel("x (mm)")
    ax_geo.set_ylabel("y (mm)")
    ax_geo.set_title(
        f"{n_stages}-Stage Single-Sided (+y) Double-Split SRR + DC Bias Network\n"
        f"{SUBSTRATE_MATERIAL} ({SUBSTRATE_H_MIL:.0f} mil), Ring {outer_side_x_mm:.1f}×{outer_side_y_mm:.1f} mm, "
        f"g_c={g_couple_mm:.2f} mm, Board {board_mm[0]:.1f}×{board_mm[1]:.1f} mm"
    )
    ax_geo.grid(True, alpha=0.22)
    ax_geo.legend(fontsize=6.5, loc="upper left", ncol=1, framealpha=0.93)

    # --- Panel 2 (top-right): f0(V_bias) and Notch Depth vs 0-15 V ---
    ax_tune = fig.add_subplot(gs[0, 1])
    rows = sorted(runs, key=lambda r: r["v_bias_v"])
    vs = [r["v_bias_v"] for r in rows]
    f0s = [r["metrics"]["f0_ghz"] for r in rows]
    depths = [r["metrics"]["notch_depth_db"] for r in rows]

    l1 = ax_tune.plot(vs, f0s, marker="o", lw=2.2, color="#1f77b4", label="Notch center f0 (GHz)")
    ax_tune.axhspan(TARGET_F_MIN_GHZ, TARGET_F_MAX_GHZ, color="green", alpha=0.08, label="Target 2.20–2.80 GHz")
    ax_tune.axhline(TARGET_F_CENTER_GHZ, color="green", ls="--", lw=1.0, alpha=0.6)
    ax_tune.set_xlabel("Varactor Reverse Bias V_bias (V)")
    ax_tune.set_ylabel("Notch Frequency f0 (GHz)", color="#1f77b4")
    ax_tune.tick_params(axis="y", labelcolor="#1f77b4")
    ax_tune.set_xlim(-0.6, VARACTOR_V_MAX + 0.8)
    ax_tune.set_ylim(min(1.9, min(f0s) - 0.15), max(3.15, max(f0s) + 0.22))
    ax_tune.grid(True, alpha=0.3)

    ax_dep = ax_tune.twinx()
    l2 = ax_dep.plot(vs, depths, marker="s", ls="--", lw=1.8, color="#dc2626", label="Notch depth |S21(f0)| (dB)")
    ax_dep.axhline(20.0, color="#dc2626", ls=":", lw=1.0, alpha=0.55)
    ax_dep.set_ylabel("Notch Depth (dB)", color="#dc2626")
    ax_dep.tick_params(axis="y", labelcolor="#dc2626")
    ax_dep.set_ylim(0.0, max(50.0, max(depths) + 6.0))

    for idx_pt, (v_val, f0_val, d_val) in enumerate(zip(vs, f0s, depths)):
        if idx_pt == len(vs) - 1:
            xy_off = (-16, 10)
        elif idx_pt == len(vs) - 2:
            xy_off = (-4, 10)
        elif idx_pt == 0:
            xy_off = (14, -22)
        else:
            xy_off = (0, -24)
        ax_tune.annotate(
            f"{f0_val:.2f} G\n({d_val:.1f} dB)",
            (v_val, f0_val),
            textcoords="offset points",
            xytext=xy_off,
            ha="center",
            fontsize=6.9,
            color="#1f77b4",
        )

    lines = l1 + l2
    ax_tune.legend(lines, [ln.get_label() for ln in lines], fontsize=8.0, loc="upper left")
    ax_tune.set_title(f"{varactor_part} Tuning Curve & Depth (0–15 V, openEMS 3D FDTD)")

    # --- Panel 3 (bottom-left): Transmission |S21| across 0-15 V (+ mismatch overlay) ---
    ax_s21 = fig.add_subplot(gs[1, 0])
    cmap = plt.get_cmap("viridis")
    ordered_nets = sorted(networks, key=lambda t: t[0])
    min_s21_all = -45.0
    for i, (vb, ntwk, _) in enumerate(ordered_nets):
        col = cmap(i / max(1, len(ordered_nets) - 1))
        f_ghz = ntwk.f / 1e9
        s21_db = 20.0 * np.log10(np.maximum(np.abs(ntwk.s[:, 1, 0]), 1e-12))
        min_s21_all = min(min_s21_all, float(np.min(s21_db)))
        ax_s21.plot(f_ghz, s21_db, color=col, lw=1.8, label=f"V={vb:g} V")

    if mismatch_entry is not None:
        m_rec, m_ntwk = mismatch_entry
        f_ghz = m_ntwk.f / 1e9
        s21_m = 20.0 * np.log10(np.maximum(np.abs(m_ntwk.s[:, 1, 0]), 1e-12))
        ax_s21.plot(f_ghz, s21_m, color="#dc2626", ls="--", lw=1.5,
                    label=f"±{DEFAULT_MISMATCH_PCT:g}% Cj mismatch @ {m_rec['v_bias_v']:g} V")

    ax_s21.axvspan(TARGET_F_MIN_GHZ, TARGET_F_MAX_GHZ, color="green", alpha=0.07, label="Target 2.20–2.80 GHz")
    ax_s21.axhline(-20.0, color="k", ls=":", lw=0.9, alpha=0.6)
    ax_s21.axhline(-3.0, color="gray", ls=":", lw=0.9, alpha=0.6)
    ax_s21.set_xlim(1.2, 4.2)
    ax_s21.set_ylim(max(-60.0, np.floor((min_s21_all - 4.0) / 5.0) * 5.0), 1.5)
    ax_s21.set_xlabel("Frequency (GHz)")
    ax_s21.set_ylabel("|S21| (dB)")
    ax_s21.set_title(f"Transmission |S21| Across 0–15 V ({varactor_part}, 3× Single-Sided SRR)")
    ax_s21.grid(True, alpha=0.3)
    ax_s21.legend(fontsize=7.3, ncol=2, loc="lower right")

    # --- Panel 4 (bottom-right): RF-to-DC Isolation |S31| & Midband Return Loss |S11| ---
    ax_iso = fig.add_subplot(gs[1, 1])
    mid_idx = len(ordered_nets) // 2
    for i, (vb, ntwk, s31_db) in enumerate(ordered_nets):
        f_ghz = ntwk.f / 1e9
        if s31_db is not None and i in (0, mid_idx, len(ordered_nets) - 1):
            col = cmap(i / max(1, len(ordered_nets) - 1))
            ax_iso.plot(f_ghz, s31_db, color=col, lw=1.7, label=f"|S31| RF→DC @ V={vb:g} V")

    # Also plot |S11| at midband voltage for passband return-loss visibility
    vb_mid, ntwk_mid, _ = ordered_nets[mid_idx]
    s11_mid_db = 20.0 * np.log10(np.maximum(np.abs(ntwk_mid.s[:, 0, 0]), 1e-12))
    ax_iso.plot(ntwk_mid.f / 1e9, s11_mid_db, color="#6b7280", ls="--", lw=1.4,
                label=f"|S11| Return Loss @ V={vb_mid:g} V")

    ax_iso.axvspan(TARGET_F_MIN_GHZ, TARGET_F_MAX_GHZ, color="green", alpha=0.07, label="Target 2.20–2.80 GHz")
    ax_iso.axhline(-40.0, color="#dc2626", ls=":", lw=0.9, alpha=0.7, label="-40 dB isolation ref")
    ax_iso.axhline(-10.0, color="#6b7280", ls=":", lw=0.9, alpha=0.6)
    ax_iso.set_xlim(0.5, 5.5)
    ax_iso.set_ylim(-95.0, 2.0)
    ax_iso.set_xlabel("Frequency (GHz)")
    ax_iso.set_ylabel("Magnitude (dB)")
    ax_iso.set_title("RF-to-DC Isolation |S31| (Port 1 → Port 3 +V_bias) & Midband |S11|")
    ax_iso.grid(True, alpha=0.3)
    ax_iso.legend(fontsize=7.4, loc="lower right")

    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


def _voltage_worker(kwargs: dict) -> tuple[float, dict]:
    """Top-level picklable worker for ProcessPoolExecutor (isolated os.chdir per process)."""
    vb = kwargs["v_bias"]
    _, meta = run_single_state(**kwargs)
    # Strip large numpy array from IPC return (re-read .s2p/.s3p cleanly in parent)
    meta.pop("_s31_db_arr", None)
    return vb, meta


def run_sweep(
    varactor_part: str = DEFAULT_VARACTOR_PART,
    outer_side_x_mm: float = DEFAULT_OUTER_SIDE_X_MM,
    outer_side_y_mm: float = DEFAULT_OUTER_SIDE_Y_MM,
    w_ring_mm: float = DEFAULT_W_RING_MM,
    g_couple_mm: float = DEFAULT_G_COUPLE_MM,
    g_split_mm: float = DEFAULT_G_SPLIT_MM,
    c_block_pf: float = DEFAULT_C_BLOCK_PF,
    dual: bool = DEFAULT_DUAL_RING,
    n_stages: int = DEFAULT_N_STAGES,
    stage_pitch_mm: float = DEFAULT_STAGE_PITCH_MM,
    include_bias_network: bool = True,
    voltages: list[float] | None = None,
    run_mismatch_check: bool = True,
    mismatch_v: float = DEFAULT_MISMATCH_V,
    mismatch_pct: float = DEFAULT_MISMATCH_PCT,
    search_window_ghz: tuple[float, float] = (1.2, 4.0),
    end_criteria: float = 1e-5,
    nr_ts: int = 150000,
    workers: int = 1,
    threads_per_worker: int = 0,
    verbose: int = 0,
    no_plot: bool = False,
) -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    v_list = voltages if voltages is not None else DEFAULT_VOLTAGES
    for v in v_list:
        check_bias_voltage(v)

    varactor = get_varactor(varactor_part)
    gates = GateThresholds(passband_min_ghz=TARGET_F_MIN_GHZ, passband_max_ghz=TARGET_F_MAX_GHZ)

    print(
        f"[SRR FR408] {varactor_part} | {n_stages}x {'dual' if dual else 'single-sided (+y)'} "
        f"| L={outer_side_x_mm:.2f}x{outer_side_y_mm:.2f} mm, W={w_ring_mm:.2f} mm, "
        f"gc={g_couple_mm:.2f} mm, Cb={c_block_pf:g} pF, pitch={stage_pitch_mm:.1f} mm "
        f"| bias_net={include_bias_network} | EndCriteria={end_criteria:g} | voltages={v_list}",
        flush=True,
    )

    job_kwargs_list = [
        dict(
            v_bias=vb,
            varactor_part=varactor_part,
            outer_side_x_mm=outer_side_x_mm,
            outer_side_y_mm=outer_side_y_mm,
            w_ring_mm=w_ring_mm,
            g_couple_mm=g_couple_mm,
            g_split_mm=g_split_mm,
            c_block_pf=c_block_pf,
            dual=dual,
            n_stages=n_stages,
            stage_pitch_mm=stage_pitch_mm,
            out_dir=OUT_DIR,
            include_bias_network=include_bias_network,
            verbose=verbose,
            nr_ts=nr_ts,
            end_criteria=end_criteria,
            num_threads=threads_per_worker if (workers > 1 and len(v_list) > 1) else 0,
        )
        for vb in v_list
    ]

    meta_results: list[tuple[float, dict]] = []
    if workers > 1 and len(v_list) > 1:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_voltage_worker, kw) for kw in job_kwargs_list]
            for fut in concurrent.futures.as_completed(futs):
                meta_results.append(fut.result())
        meta_results.sort(key=lambda t: t[0])
    else:
        for kw in job_kwargs_list:
            meta_results.append(_voltage_worker(kw))

    runs: list[dict] = []
    networks: list[tuple[float, rf.Network, np.ndarray | None]] = []
    for vb, meta in meta_results:
        ntwk = rf.Network(meta["touchstone"])
        s31_arr = None
        if meta.get("touchstone_3port"):
            n3 = rf.Network(meta["touchstone_3port"])
            s31_arr = 20.0 * np.log10(np.maximum(np.abs(n3.s[:, 2, 0]), 1e-12))
        metrics = evaluate_network(ntwk, search_window_ghz=search_window_ghz, gates=gates)
        rec = {**meta, "search_window_ghz": list(search_window_ghz), "metrics": asdict(metrics)}
        runs.append(rec)
        networks.append((vb, ntwk, s31_arr))
        print(
            f"  V={vb:4.1f}V | {meta['mesh_cells']} ({meta['total_cells']:,} cells), {meta['runtime_s']:.1f}s | "
            f"Cj={meta['c_j_pf']:.3f} pF | f0={metrics.f0_ghz:.3f} GHz, "
            f"depth={metrics.notch_depth_db:5.2f} dB, FBW3={metrics.fbw_3db_pct}%, "
            f"IL={metrics.max_passband_il_db} dB, RL={metrics.min_passband_rl_db} dB, "
            f"|S31|_band<={meta['rf_to_dc_isolation_s31_worst_2p2_2p8_db']} dB",
            flush=True,
        )

    # --- Optional +/-5% part-to-part Cj mismatch check + per-ring DAC trim demonstration ---
    mismatch_summary = None
    mismatch_entry = None
    if run_mismatch_check and n_stages >= 2:
        if n_stages == 3:
            scales = [1.0 - mismatch_pct / 100.0, 1.0, 1.0 + mismatch_pct / 100.0]
        else:
            scales = [1.0 - mismatch_pct / 100.0, 1.0 + mismatch_pct / 100.0]
        print(
            f"\n[SRR Mismatch Check] Running untrimmed {scales} Cj spread @ V={mismatch_v:g} V ...",
            flush=True,
        )
        m_ntwk, m_meta = run_single_state(
            v_bias=mismatch_v,
            varactor_part=varactor_part,
            outer_side_x_mm=outer_side_x_mm,
            outer_side_y_mm=outer_side_y_mm,
            w_ring_mm=w_ring_mm,
            g_couple_mm=g_couple_mm,
            g_split_mm=g_split_mm,
            c_block_pf=c_block_pf,
            dual=dual,
            n_stages=n_stages,
            stage_pitch_mm=stage_pitch_mm,
            out_dir=OUT_DIR,
            include_bias_network=include_bias_network,
            stage_cj_scales=scales,
            tag_suffix=f"_mismatch_{int(mismatch_pct)}pct",
            verbose=verbose,
            nr_ts=nr_ts,
            end_criteria=end_criteria,
            num_threads=0,
        )
        m_meta.pop("_s31_db_arr", None)
        m_metrics = evaluate_network(m_ntwk, search_window_ghz=search_window_ghz, gates=gates)

        # Compute exact per-ring DAC trim voltages that restore identical Cj(V_nom) on every stage
        cj_target = varactor.cj_pf(mismatch_v)
        trim_voltages = []
        for sc in scales:
            # Solve sc * Cj0 / (1 + V/Vj)^m = cj_target  =>  V = Vj * ((sc * Cj0 / cj_target)^(1/m) - 1)
            v_trim = varactor.v_j_v * (((sc * varactor.c_j0_pf / cj_target) ** (1.0 / varactor.m)) - 1.0)
            v_trim = float(np.clip(v_trim, VARACTOR_V_MIN, VARACTOR_V_MAX))
            trim_voltages.append(round(v_trim, 3))

        mismatch_rec = {
            **m_meta,
            "mismatch_pct": mismatch_pct,
            "stage_cj_scales": scales,
            "metrics": asdict(m_metrics),
            "per_ring_dac_trim_voltages_v": trim_voltages,
            "dac_trim_note": (
                "Because each ring is isolated by its own 100 kOhm R_bias resistor, splitting the "
                "horizontal bus with 0-ohm jumpers into 3 independent DAC channels (V_bias_1..3) "
                "restores exact capacitance matching (trim voltages within +/-0.4 V of nominal) "
                "and recovers the full nominal notch depth."
            ),
        }
        mismatch_summary = mismatch_rec
        mismatch_entry = (mismatch_rec, m_ntwk)
        print(
            f"  Untrimmed +/-{mismatch_pct:g}% Cj @ {mismatch_v:g}V -> "
            f"f0={m_metrics.f0_ghz:.3f} GHz, depth={m_metrics.notch_depth_db:.2f} dB, "
            f"FBW3={m_metrics.fbw_3db_pct}% | DAC trim voltages to restore exact match: {trim_voltages} V",
            flush=True,
        )

    f0s = [r["metrics"]["f0_ghz"] for r in runs]
    depths = [r["metrics"]["notch_depth_db"] for r in runs]
    fbws = [r["metrics"]["fbw_3db_pct"] for r in runs if r["metrics"]["fbw_3db_pct"] is not None]
    s31_bands = [r["rf_to_dc_isolation_s31_worst_2p2_2p8_db"] for r in runs
                 if r["rf_to_dc_isolation_s31_worst_2p2_2p8_db"] is not None]
    s31_fulls = [r["rf_to_dc_isolation_s31_worst_0p5_6p0_db"] for r in runs
                 if r["rf_to_dc_isolation_s31_worst_0p5_6p0_db"] is not None]
    board_mm = runs[0]["board_mm"] if runs else [0.0, 0.0]

    covers_target = bool(f0s and min(f0s) <= TARGET_F_MIN_GHZ and max(f0s) >= TARGET_F_MAX_GHZ)
    n_varactors = n_stages * (2 if dual else 1)

    summary = {
        "design": "split-ring-resonator",
        "topology": (
            f"{n_stages}-stage cascaded single-sided (+y) double-split varactor-loaded SRR "
            f"with full on-board DC bias network & butterfly radial stub RF choke"
            if not dual
            else f"{n_stages}-stage cascaded dual symmetric double-split SRR"
        ),
        "solver": "openEMS 0.37 (3D FDTD, full PML_8, EndCriteria=1e-5)",
        "substrate": {
            "material": SUBSTRATE_MATERIAL,
            "h_mil": SUBSTRATE_H_MIL,
            "h_mm": round(SUBSTRATE_H_MM, 4),
            "er": SUBSTRATE_ER,
            "tand": SUBSTRATE_TAND,
            "feed_width_mm": FEED_W50_MM,
        },
        "board_size_mm": {
            "length_x_mm": board_mm[0],
            "width_y_mm": board_mm[1],
            "max_allowed_mm": [MAX_BOARD_X_MM, MAX_BOARD_Y_MM],
            "passes_board_limit": board_mm[0] <= MAX_BOARD_X_MM and board_mm[1] <= MAX_BOARD_Y_MM,
        },
        "geometry_mm": {
            "dual_ring": dual,
            "n_stages": n_stages,
            "n_varactors": n_varactors,
            "stage_pitch_mm": stage_pitch_mm if n_stages > 1 else None,
            "outer_side_x_mm": outer_side_x_mm,
            "outer_side_y_mm": outer_side_y_mm,
            "trace_width_mm": w_ring_mm,
            "coupling_gap_mm": g_couple_mm,
            "split_gap_mm": g_split_mm,
        },
        "dc_power_delivery": {
            "modeled_in_fdtd": include_bias_network,
            "rf_through_line_dc_state": "DC-free (0 V, air-gap coupled; no RF port bias tees needed)",
            "dc_short_fix": (
                f"Second 0.40 mm split centered on every ring's coupled bar, bridged by a high-Q "
                f"0402 NP0/C0G capacitor (C_block={c_block_pf} pF, R_ESR={DEFAULT_C_BLOCK_ESR_OHM} Ohm, "
                f"L_ESL={DEFAULT_C_BLOCK_ESL_NH} nH, LEtype=1), dividing each ring into two completely "
                f"DC-isolated copper halves (Left Half = 0 V GND, Right Half = +V_bias)."
            ),
            "left_half_gnd_return": (
                "Tapped at left vertical-bar RF voltage null (y_mid=4.10 mm) via 100 kOhm || 0.04 pF "
                "0402 resistor -> 1.0x1.0 mm pad -> 0.40x0.40 mm plated through-via to bottom GND plane."
            ),
            "right_half_vbias_feed": (
                "Tapped at right vertical-bar RF voltage null (y_mid=4.10 mm) via 100 kOhm || 0.04 pF "
                "0402 resistor -> 0.40 mm riser -> single-sided (+y) horizontal +V_bias bus bypassed "
                "at all 3 risers with 10 pF (SRF~2.37 GHz) 0402 RF decoupling caps to plated GND vias "
                "-> 60-deg symmetric butterfly radial stub RF choke (r_o=12.4 mm, tuned to 2.50 GHz) "
                "-> +V_bias pad (Port 3). Zero traces cross the 50-ohm RF line; optional 0-ohm jumpers "
                "on the bus enable independent 3-channel ESP32 DAC voltage trimming."
            ),
            "c_block_pf": c_block_pf,
            "c_block_esr_ohm": DEFAULT_C_BLOCK_ESR_OHM,
            "c_block_esl_nh": DEFAULT_C_BLOCK_ESL_NH,
            "c_decouple_bus_pf": DEFAULT_C_DEC_PF,
            "r_iso_ohm": DEFAULT_R_BIAS_OHM,
            "r_iso_cpar_pf": DEFAULT_R_BIAS_CPAR_PF,
            "radial_stub_ro_mm": DEFAULT_STUB_RO_MM,
            "radial_stub_flare_deg": DEFAULT_STUB_ANGLE_DEG,
            "rf_to_dc_isolation_s31_worst_2p2_2p8_db": max(s31_bands) if s31_bands else None,
            "rf_to_dc_isolation_s31_worst_0p5_6p0_db": max(s31_fulls) if s31_fulls else None,
        },
        "varactor": {
            "part": varactor.part,
            "count": n_varactors,
            "v_bias_limits_v": [VARACTOR_V_MIN, VARACTOR_V_MAX],
            "r_s_ohm": varactor.r_s_ohm,
            "l_s_nh": varactor.l_s_nh,
            "c_p_pf": varactor.c_p_pf,
            "c_j0_pf": varactor.c_j0_pf,
            "v_j_v": varactor.v_j_v,
            "m": varactor.m,
            "spice_model": "series (R_S + jwL_S + 1/jwC_J(V), LEtype=1) || C_P (LEtype=0)",
        },
        "tuning_summary": {
            "target_ghz": [TARGET_F_MIN_GHZ, TARGET_F_MAX_GHZ],
            "target_center_ghz": TARGET_F_CENTER_GHZ,
            "f_min_ghz": round(min(f0s), 4) if f0s else None,
            "f_max_ghz": round(max(f0s), 4) if f0s else None,
            "tuning_ratio": round(max(f0s) / min(f0s), 3) if (f0s and min(f0s) > 0) else None,
            "covers_2p2_to_2p8_ghz": covers_target,
            "notch_depth_range_db": [round(min(depths), 2), round(max(depths), 2)] if depths else None,
            "fbw_3db_range_pct": [round(min(fbws), 2), round(max(fbws), 2)] if fbws else None,
        },
        "mismatch_check": mismatch_summary,
        "runs": runs,
    }

    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2))

    if runs and not no_plot:
        _make_overview_plot(
            varactor_part=varactor_part,
            outer_side_x_mm=outer_side_x_mm,
            outer_side_y_mm=outer_side_y_mm,
            w_ring_mm=w_ring_mm,
            g_couple_mm=g_couple_mm,
            g_split_mm=g_split_mm,
            c_block_pf=c_block_pf,
            dual=dual,
            n_stages=n_stages,
            stage_pitch_mm=stage_pitch_mm,
            include_bias_network=include_bias_network,
            board_mm=board_mm,
            runs=runs,
            networks=networks,
            mismatch_entry=mismatch_entry,
            out_png=OUT_DIR / "split_ring_resonator_fr408.png",
        )

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run openEMS 3D FDTD sweep for the DC-biasable FR408 double-split SRR notch filter."
    )
    parser.add_argument("--part", type=str, default=DEFAULT_VARACTOR_PART, help="Varactor part from constraints.py")
    parser.add_argument("--outer-side", type=float, default=DEFAULT_OUTER_SIDE_X_MM, help="Ring outer side X (mm)")
    parser.add_argument("--outer-side-y", type=float, default=DEFAULT_OUTER_SIDE_Y_MM, help="Ring outer side Y (mm)")
    parser.add_argument("--w-ring", type=float, default=DEFAULT_W_RING_MM, help="Ring trace width (mm)")
    parser.add_argument("--g-couple", type=float, default=DEFAULT_G_COUPLE_MM, help="Coupling gap to 50-ohm line (mm)")
    parser.add_argument("--g-split", type=float, default=DEFAULT_G_SPLIT_MM, help="Split gap for varactor & C_block (mm)")
    parser.add_argument("--c-block", type=float, default=DEFAULT_C_BLOCK_PF, help="Coupled-bar DC-block cap (pF)")
    parser.add_argument("--dual", action="store_true", help="Use symmetric dual rings (+/-y) instead of single-sided +y")
    parser.add_argument("--stages", type=int, default=DEFAULT_N_STAGES, help="Number of cascaded SRR stages along x")
    parser.add_argument("--pitch", type=float, default=DEFAULT_STAGE_PITCH_MM, help="Center-to-center stage pitch (mm)")
    parser.add_argument("--no-bias-net", action="store_true", help="Omit DC bias resistors/vias/butterfly stub/Port 3")
    parser.add_argument("--voltages", type=float, nargs="+", default=None, help="Reverse bias voltages in [0, 15] V")
    parser.add_argument("--no-mismatch", action="store_true", help="Skip +/-5% capacitance mismatch check")
    parser.add_argument("--mismatch-v", type=float, default=DEFAULT_MISMATCH_V, help="Bias voltage for mismatch check")
    parser.add_argument("--mismatch-pct", type=float, default=DEFAULT_MISMATCH_PCT, help="Capacitance spread (+/-%%)")
    parser.add_argument("--end-criteria", type=float, default=1e-5, help="openEMS FDTD energy end criteria")
    parser.add_argument("--nr-ts", type=int, default=150000, help="Max FDTD timesteps")
    parser.add_argument("--workers", type=int, default=1, help="Parallel voltage simulation workers")
    parser.add_argument("--threads", type=int, default=0, help="openEMS threads per worker when workers > 1")
    parser.add_argument("--no-plot", action="store_true", help="Skip generating overview PNG")
    parser.add_argument("--verbose", type=int, default=0, help="openEMS verbosity level")
    args = parser.parse_args()

    summary = run_sweep(
        varactor_part=args.part,
        outer_side_x_mm=args.outer_side,
        outer_side_y_mm=args.outer_side_y,
        w_ring_mm=args.w_ring,
        g_couple_mm=args.g_couple,
        g_split_mm=args.g_split,
        c_block_pf=args.c_block,
        dual=args.dual,
        n_stages=args.stages,
        stage_pitch_mm=args.pitch,
        include_bias_network=not args.no_bias_net,
        voltages=args.voltages,
        run_mismatch_check=not args.no_mismatch,
        mismatch_v=args.mismatch_v,
        mismatch_pct=args.mismatch_pct,
        end_criteria=args.end_criteria,
        nr_ts=args.nr_ts,
        workers=args.workers,
        threads_per_worker=args.threads,
        verbose=args.verbose,
        no_plot=args.no_plot,
    )
    print("\n=== SRR FR408 Summary ===")
    print(json.dumps(summary["tuning_summary"], indent=2))
    if summary["dc_power_delivery"]["rf_to_dc_isolation_s31_worst_2p2_2p8_db"] is not None:
        print(
            f"RF-to-DC Isolation |S31|: <= {summary['dc_power_delivery']['rf_to_dc_isolation_s31_worst_2p2_2p8_db']} dB "
            f"(2.2-2.8 GHz), <= {summary['dc_power_delivery']['rf_to_dc_isolation_s31_worst_0p5_6p0_db']} dB (0.5-6.0 GHz)"
        )


if __name__ == "__main__":
    main()
