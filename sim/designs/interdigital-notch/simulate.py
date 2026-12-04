"""Full-wave 3D FDTD simulation of the varactor-tunable interdigital notch filter
with RF-isolated DC bias power delivery network on 59-mil Isola FR408 using openEMS.

Enforces project constraints from sim/constraints.py:
- Substrate: Isola FR408 (er=3.68, h=59 mil=1.4986 mm, tanD=0.011, W_50=3.24 mm)
- Max board size: <= 100 x 100 mm
- Tuning range: 2.20 - 2.80 GHz (center 2.50 GHz)
- Varactor: Skyworks SMV2201-040LF .. SMV2205-040LF, 0 - 15 V reverse bias only
- Full SPICE varactor model: series (R_S + jwL_S + 1/(jwC_J(V)), LEtype=1) in
  parallel with non-overlapping package C_P = 0.075 pF (LEtype=0)
- Realistic 0402 component landing pads (0.55 x 0.50 mm outward-extended pads,
  0.45 mm gap, 0.25 mm clearance to adjacent fingers) for varactor and C_block
- Realistic 0402 DC-blocking capacitors: 10 pF, 0.15 Ohm ESR, 0.45 nH ESL (SRF = 2.37 GHz)
- Complete RF-isolated DC power delivery network modeled directly in 3D FDTD:
    * Left Half (Port 1 side, varactor anode): 0 V DC via a 100 kOhm 0402 chip
      resistor to a grounded PEC via (eliminates out-of-band stub resonances while
      dropping < 2 mV at < 20 nA reverse varactor leakage). Port 1 SMA is at 0 V DC.
    * Right Half (Port 2 side, varactor cathode): +V_bias (0-15 V) via a quarter-wave
      high-Z microstrip line (W_bias = 0.35 mm, L_qw = 18.50 mm) + radial stub RF choke
      (R_rad = 12.40 mm, 80 deg) + DC bias pad monitored by 50-ohm lumped Port 3 to
      directly measure RF-to-DC isolation |S31| / |S32|.
    * Port 2 50-ohm feed: series 10 pF (0.15 Ohm, 0.45 nH) 0402 DC-blocking capacitor
      placed past the right bias tap so Port 2 SMA is also at 0 V DC.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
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

OUT_DIR = SIM_ROOT / "out" / "interdigital-notch"

# --- Default Tuned Design Parameters (all explicit in mm / pF / Ohm / nH / deg) ---
DEFAULT_VARACTOR_PART = "SMV2202-040LF"
DEFAULT_N_STRIPS = 7
DEFAULT_L_BODY_MM = 3.85
DEFAULT_W_PAD_MM = 0.75
DEFAULT_W_F_MM = 0.25
DEFAULT_G_F_MM = 0.25
DEFAULT_G_TIP_MM = 0.25
DEFAULT_G_VAR_MM = 0.45
DEFAULT_G_DC_MM = 0.45
DEFAULT_PAD_0402_W_MM = 0.50
DEFAULT_PAD_0402_L_MM = 0.55

# Realistic 0402 DC-blocking capacitor (SRF = 2.37 GHz, right inside 2.2-2.8 GHz)
DEFAULT_C_BLOCK_PF = 10.0
DEFAULT_C_BLOCK_ESR_OHM = 0.15
DEFAULT_C_BLOCK_ESL_NH = 0.45

# Right (+V_bias) RF-Isolated DC Bias Network + Radial Stub RF Choke
DEFAULT_W_BIAS_MM = 0.35             # ~133 Ohm high-Z line (er_eff ~ 2.56, lambda_g/4 ~ 18.75 mm)
DEFAULT_L_QW_MM = 18.50              # quarter-wave high-Z microstrip line to radial stub apex
DEFAULT_R_RAD_MM = 12.40             # FDTD-tuned radial stub radius (centers isolation null at 2.50 GHz)
DEFAULT_RAD_ANGLE_DEG = 80.0         # radial stub sector angle (60-90 deg)
DEFAULT_X_TAP_OFFSET_MM = 2.50       # horizontal offset from resonator edge to bias tap
DEFAULT_L_DC_TRACE_MM = 4.00         # DC feed trace from radial stub apex to DC bias pad
DEFAULT_DC_PAD_MM = 1.20             # square DC bias pad (Port 3)
DEFAULT_P2_DCBLOCK_OFFSET_MM = 4.50  # distance past right bias tap to Port 2 series 10 pF cap

# Left (0 V DC GND Return) 100 kOhm 0402 resistor to grounded via
DEFAULT_R_GND_OHM = 100_000.0
DEFAULT_GND_STUB_MM = 0.50
DEFAULT_GND_VIA_PAD_MM = 0.80

DEFAULT_VOLTAGES = [0.0, 2.5, 5.0, 6.5, 8.5, 12.0, 15.0]
DEFAULT_PORT2_VERIFY_V = 8.5


@dataclass(frozen=True)
class DesignParams:
    varactor_part: str = DEFAULT_VARACTOR_PART
    n_strips: int = DEFAULT_N_STRIPS
    l_body_mm: float = DEFAULT_L_BODY_MM
    w_pad_mm: float = DEFAULT_W_PAD_MM
    w_f_mm: float = DEFAULT_W_F_MM
    g_f_mm: float = DEFAULT_G_F_MM
    g_tip_mm: float = DEFAULT_G_TIP_MM
    g_var_mm: float = DEFAULT_G_VAR_MM
    g_dc_mm: float = DEFAULT_G_DC_MM
    pad_0402_w_mm: float = DEFAULT_PAD_0402_W_MM
    pad_0402_l_mm: float = DEFAULT_PAD_0402_L_MM
    c_block_pf: float = DEFAULT_C_BLOCK_PF
    c_block_esr_ohm: float = DEFAULT_C_BLOCK_ESR_OHM
    c_block_esl_nh: float = DEFAULT_C_BLOCK_ESL_NH
    w_bias_mm: float = DEFAULT_W_BIAS_MM
    l_qw_mm: float = DEFAULT_L_QW_MM
    r_rad_mm: float = DEFAULT_R_RAD_MM
    rad_angle_deg: float = DEFAULT_RAD_ANGLE_DEG
    x_tap_offset_mm: float = DEFAULT_X_TAP_OFFSET_MM
    l_dc_trace_mm: float = DEFAULT_L_DC_TRACE_MM
    dc_pad_mm: float = DEFAULT_DC_PAD_MM
    p2_dcblock_offset_mm: float = DEFAULT_P2_DCBLOCK_OFFSET_MM
    r_gnd_ohm: float = DEFAULT_R_GND_OHM
    gnd_stub_mm: float = DEFAULT_GND_STUB_MM
    gnd_via_pad_mm: float = DEFAULT_GND_VIA_PAD_MM


def radial_stub_polygon(
    x_apex: float,
    y_apex: float,
    r_rad: float,
    angle_deg: float,
    direction: float,
    w_throat: float,
    n_arc: int = 25,
) -> np.ndarray:
    """Return (2, N) polygon coordinates (in um) for CSXCAD AddPolygon.

    Fans horizontally in +x (direction > 0) or -x (direction < 0) away from the
    resonator, with finite throat width w_throat at the apex for clean Yee-mesh attachment.
    """
    half_rad = np.deg2rad(angle_deg / 2.0)
    angles = np.linspace(-half_rad, half_rad, n_arc)
    sign = 1.0 if direction > 0 else -1.0
    xs = [x_apex] + [x_apex + sign * r_rad * np.cos(a) for a in angles] + [x_apex]
    ys = (
        [y_apex - w_throat / 2.0]
        + [y_apex + r_rad * np.sin(a) for a in angles]
        + [y_apex + w_throat / 2.0]
    )
    return np.array([xs, ys], dtype=float)


def build_geometry(params: DesignParams) -> dict:
    """Build complete 2D copper geometry (resonator + 0402 pads + bias network + DC GND return
    + Port 2 DC block) in micrometers, enforcing <= 100 x 100 mm board size."""
    if params.n_strips < 5 or params.n_strips % 2 == 0:
        raise ValueError(f"n_strips must be an odd integer >= 5, got {params.n_strips}")
    if params.pad_0402_w_mm < 0.45:
        raise ValueError(f"0402 pad width must be >= 0.45 mm, got {params.pad_0402_w_mm}")
    if params.g_f_mm < 0.25:
        raise ValueError(f"Inter-finger clearance must be >= 0.25 mm, got {params.g_f_mm}")

    l_body = params.l_body_mm * 1000.0
    w_pad = params.w_pad_mm * 1000.0
    w_f = params.w_f_mm * 1000.0
    g_f = params.g_f_mm * 1000.0
    g_tip = params.g_tip_mm * 1000.0
    g_var = params.g_var_mm * 1000.0
    g_dc = params.g_dc_mm * 1000.0
    pad_0402_w = params.pad_0402_w_mm * 1000.0
    pad_0402_l = params.pad_0402_l_mm * 1000.0
    pad_0402_ext = max(0.0, pad_0402_w - w_f)
    w_feed = FEED_W50_UM

    h_body = params.n_strips * w_f + (params.n_strips - 1) * g_f
    if h_body < w_feed:
        raise ValueError(f"Body height h_body={h_body/1e3:.3f} mm must be >= W_50={FEED_W50_MM:.2f} mm")

    x_left = -l_body / 2.0
    x_right = l_body / 2.0
    x_inner_l = x_left + w_pad
    x_inner_r = x_right - w_pad
    y_bot = -h_body / 2.0
    y_top = h_body / 2.0

    inner_span = x_inner_r - x_inner_l
    if inner_span < g_dc + 2.0 * pad_0402_l + 150.0:
        raise ValueError(
            f"Inner span {inner_span/1e3:.2f} mm too narrow for 0402 C_block pads ({(g_dc + 2*pad_0402_l)/1e3:.2f} mm)"
        )
    if inner_span < g_var + pad_0402_l + 150.0:
        raise ValueError(
            f"Inner span {inner_span/1e3:.2f} mm too narrow for 0402 varactor left pad"
        )

    body_rects: list[tuple[float, float, float, float]] = [
        # Left end pad and right end pad (right pad extends outward in +y for 0402 varactor)
        (x_left, y_bot, x_inner_l, y_top),
        (x_inner_r, y_bot, x_right, y_top + pad_0402_ext),
        # Bottom inductive bridge (k=0) split at x=0 for C_block
        (x_inner_l, y_bot, -g_dc / 2.0, y_bot + w_f),
        (g_dc / 2.0, y_bot, x_inner_r, y_bot + w_f),
        # Outward-extended 0402 C_block landing pads (0.50 mm tall, extending in -y away from k=1)
        (-g_dc / 2.0 - pad_0402_l, y_bot - pad_0402_ext, -g_dc / 2.0, y_bot + w_f),
        (g_dc / 2.0, y_bot - pad_0402_ext, g_dc / 2.0 + pad_0402_l, y_bot + w_f),
    ]

    # Interior alternating fingers (k = 1 .. n_strips - 2)
    for k in range(1, params.n_strips - 1):
        y0 = y_bot + k * (w_f + g_f)
        y1 = y0 + w_f
        if k % 2 == 1:
            body_rects.append((x_inner_l + g_tip, y0, x_inner_r, y1))
        else:
            body_rects.append((x_inner_l, y0, x_inner_r - g_tip, y1))

    # Top finger (k = n_strips - 1) with outward-extended 0402 varactor pad at right gap
    y0_top = y_bot + (params.n_strips - 1) * (w_f + g_f)
    y1_top = y0_top + w_f
    y1_top_pad = y0_top + pad_0402_w  # == y_top + pad_0402_ext
    body_rects.append((x_inner_l, y0_top, x_inner_r - g_var, y1_top))
    body_rects.append((x_inner_r - g_var - pad_0402_l, y0_top, x_inner_r - g_var, y1_top_pad))

    # Lumped element boxes inside resonator:
    # Split top-right 0402 gap cleanly along existing y1_top line so every Yee cell >= 125 um
    # and var_series_box / var_cp_box are separated by a full empty cell (zero shared Ex edges).
    dc_block_box = (-g_dc / 2.0, y_bot - pad_0402_ext, g_dc / 2.0, y_bot + w_f)
    y_vs1 = y0_top + 0.5 * w_f
    y_vp0 = y1_top
    var_series_box = (x_inner_r - g_var, y0_top, x_inner_r, y_vs1)
    var_cp_box = (x_inner_r - g_var, y_vp0, x_inner_r, y1_top_pad)

    # --- Right (+V_bias) RF-Isolated DC Bias Network (+y edge, radial stub fanning +x) ---
    w_bias = params.w_bias_mm * 1000.0
    l_qw = params.l_qw_mm * 1000.0
    r_rad = params.r_rad_mm * 1000.0
    l_dc = params.l_dc_trace_mm * 1000.0
    dc_pad = params.dc_pad_mm * 1000.0
    x_tap_off = params.x_tap_offset_mm * 1000.0

    x_tap_l = x_left - x_tap_off
    x_tap_r = x_right + x_tap_off
    y_apex = w_feed / 2.0 + l_qw
    y_dcpad0 = y_apex + l_dc
    y_dcpad1 = y_dcpad0 + dc_pad

    # --- Left (0 V DC GND Return): 100 kOhm 0402 resistor -> grounded PEC via ---
    y_gnd_r0 = w_feed / 2.0 + params.gnd_stub_mm * 1000.0
    y_gnd_r1 = y_gnd_r0 + g_dc  # 0.45 mm 0402 resistor gap
    y_gnd_pad1 = y_gnd_r1 + params.gnd_via_pad_mm * 1000.0
    gnd_pad_w = params.gnd_via_pad_mm * 1000.0
    r_gnd_box = (x_tap_l - pad_0402_w / 2.0, y_gnd_r0, x_tap_l + pad_0402_w / 2.0, y_gnd_r1)
    gnd_via_box = (
        x_tap_l - pad_0402_w / 2.0,
        y_gnd_r1 + 200.0,
        x_tap_l + pad_0402_w / 2.0,
        y_gnd_pad1 - 200.0,
    )

    # --- Port 2 Series 10 pF 0402 DC-Blocking Cap on Right 50-ohm Feed ---
    x_p2dc = x_tap_r + params.p2_dcblock_offset_mm * 1000.0
    g_p2dc = g_dc
    p2_dcblock_box = (
        x_p2dc - g_p2dc / 2.0,
        -pad_0402_w / 2.0,
        x_p2dc + g_p2dc / 2.0,
        pad_0402_w / 2.0,
    )

    # --- Feed & Port Boundaries (compact board, cleanly outside PML_8 and radial stub) ---
    x_stub_max = x_tap_r + r_rad
    x_msl_end_r = x_stub_max + 1000.0  # uniform 50-ohm right section starts 1 mm past radial stub tip
    x_port_r = x_stub_max + 16000.0    # 16 mm uniform MSL for PML_8 + FeedShift + MeasPlane
    x_msl_end_l = x_tap_l - 3000.0     # 3 mm past left 100 kOhm DC return tap
    x_port_l = x_msl_end_l - 16000.0   # 16 mm uniform MSL for Port 1 PML_8 + FeedShift + MeasPlane

    feed_rects = [
        (x_msl_end_l, -w_feed / 2.0, x_left, w_feed / 2.0),
        (x_right, -w_feed / 2.0, x_p2dc - g_p2dc / 2.0, w_feed / 2.0),
        (x_p2dc + g_p2dc / 2.0, -w_feed / 2.0, x_msl_end_r, w_feed / 2.0),
    ]

    bias_rects = [
        # Right +V_bias vertical quarter-wave + DC trace + DC bias pad
        (x_tap_r - w_bias / 2.0, w_feed / 2.0, x_tap_r + w_bias / 2.0, y_dcpad0),
        (x_tap_r - dc_pad / 2.0, y_dcpad0, x_tap_r + dc_pad / 2.0, y_dcpad1),
        # Left 100 kOhm DC GND return launch stub + via pad
        (x_tap_l - pad_0402_w / 2.0, w_feed / 2.0, x_tap_l + pad_0402_w / 2.0, y_gnd_r0),
        (x_tap_l - gnd_pad_w / 2.0, y_gnd_r1, x_tap_l + gnd_pad_w / 2.0, y_gnd_pad1),
    ]
    poly_rad_r = radial_stub_polygon(x_tap_r, y_apex, r_rad, params.rad_angle_deg, +1.0, w_bias)

    # Port 3 (50-ohm lumped port from z=0 to z=h_sub under right DC bias pad)
    via_inset = 250.0
    port3_box = (x_tap_r - w_bias / 2.0, y_dcpad0 + via_inset, x_tap_r + w_bias / 2.0, y_dcpad1 - via_inset)

    # Domain / board boundaries (enforcing <= 100 x 100 mm project limit)
    stub_half_y = r_rad * np.sin(np.deg2rad(params.rad_angle_deg / 2.0))
    y_dom_pos = y_apex + max(stub_half_y, l_dc + dc_pad) + 7500.0
    y_dom_neg = -12000.0
    z_air = 12000.0

    board_x_mm = round(float(x_port_r - x_port_l) / 1000.0, 2)
    board_y_mm = round(float(y_dom_pos - y_dom_neg) / 1000.0, 2)
    check_board_size(board_x_mm, board_y_mm)

    return {
        "l_body": l_body,
        "h_body": h_body,
        "h_body_with_pads": h_body + 2.0 * pad_0402_ext,
        "w_pad": w_pad,
        "w_f": w_f,
        "g_f": g_f,
        "g_tip": g_tip,
        "g_var": g_var,
        "g_dc": g_dc,
        "pad_0402_w": pad_0402_w,
        "pad_0402_l": pad_0402_l,
        "pad_0402_ext": pad_0402_ext,
        "x_left": x_left,
        "x_right": x_right,
        "x_inner_l": x_inner_l,
        "x_inner_r": x_inner_r,
        "y_bot": y_bot,
        "y_top": y_top,
        "y0_top": y0_top,
        "y1_top": y1_top,
        "y1_top_pad": y1_top_pad,
        "y_vs1": y_vs1,
        "y_vp0": y_vp0,
        "w_bias": w_bias,
        "l_qw": l_qw,
        "r_rad": r_rad,
        "rad_angle_deg": params.rad_angle_deg,
        "x_tap_l": x_tap_l,
        "x_tap_r": x_tap_r,
        "y_apex": y_apex,
        "y_dcpad0": y_dcpad0,
        "y_dcpad1": y_dcpad1,
        "y_gnd_r0": y_gnd_r0,
        "y_gnd_r1": y_gnd_r1,
        "y_gnd_pad1": y_gnd_pad1,
        "gnd_pad_w": gnd_pad_w,
        "x_p2dc": x_p2dc,
        "g_p2dc": g_p2dc,
        "x_stub_max": x_stub_max,
        "x_msl_end_l": x_msl_end_l,
        "x_msl_end_r": x_msl_end_r,
        "x_port_l": x_port_l,
        "x_port_r": x_port_r,
        "y_dom_neg": y_dom_neg,
        "y_dom_pos": y_dom_pos,
        "z_air": z_air,
        "board_x_mm": board_x_mm,
        "board_y_mm": board_y_mm,
        "body_rects": body_rects,
        "feed_rects": feed_rects,
        "bias_rects": bias_rects,
        "poly_rad_r": poly_rad_r,
        "dc_block_box": dc_block_box,
        "var_series_box": var_series_box,
        "var_cp_box": var_cp_box,
        "p2_dcblock_box": p2_dcblock_box,
        "r_gnd_box": r_gnd_box,
        "gnd_via_box": gnd_via_box,
        "port3_box": port3_box,
    }


def _build_fdtd_and_ports(
    params: DesignParams,
    geom: dict,
    v_bias: float,
    excite_port: int = 1,
    f_max_ghz: float = 5.0,
    end_criteria: float = 1e-5,
    nr_ts: int = 100000,
):
    """Assemble openEMS FDTD + CSXCAD geometry, mesh, lumped SPICE models, and 3 ports."""
    check_bias_voltage(v_bias)
    var_spec = get_varactor(params.varactor_part)
    c_j_pf = var_spec.cj_pf(v_bias)
    c_p_pf = var_spec.c_p_pf
    l_s_nh = var_spec.l_s_nh
    r_s_ohm = var_spec.r_s_ohm

    unit = 1e-6
    h_sub = SUBSTRATE_H_UM
    epr = SUBSTRATE_ER
    tand = SUBSTRATE_TAND
    w_feed = FEED_W50_UM

    f_max = f_max_ghz * 1e9
    res_coarse = min(C0 / (f_max * np.sqrt(epr)) / unit / 20.0, 720.0)
    kappa_sub = 2.0 * np.pi * (TARGET_F_CENTER_GHZ * 1e9) * EPS0 * epr * tand

    FDTD = openEMS(NrTS=nr_ts, EndCriteria=end_criteria)
    FDTD.SetGaussExcite(2.75e9, 2.25e9)  # 0.5 - 5.0 GHz zero-DC Gaussian pulse
    FDTD.SetBoundaryCond(["PML_8", "PML_8", "PML_8", "PML_8", "PEC", "PML_8"])

    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(unit)

    # --- X mesh: exact lumped, gap, bias trace, via, and port edges with zero slivers ---
    x_crit = [
        geom["x_port_l"],
        geom["x_msl_end_l"],
        geom["x_tap_l"] - geom["gnd_pad_w"] / 2.0,
        geom["x_tap_l"] - geom["pad_0402_w"] / 2.0,
        geom["x_tap_l"] + geom["pad_0402_w"] / 2.0,
        geom["x_tap_l"] + geom["gnd_pad_w"] / 2.0,
        geom["x_left"],
        geom["x_inner_l"],
        geom["x_inner_l"] + geom["g_tip"],
        -geom["g_dc"] / 2.0,
        0.0,
        geom["g_dc"] / 2.0,
        geom["x_inner_r"] - geom["g_var"],
        geom["x_inner_r"] - geom["g_tip"],
        geom["x_inner_r"],
        geom["x_right"],
        geom["x_tap_r"] - params.dc_pad_mm * 500.0,
        geom["x_tap_r"] - geom["w_bias"] / 2.0,
        geom["x_tap_r"] + geom["w_bias"] / 2.0,
        geom["x_tap_r"] + params.dc_pad_mm * 500.0,
        geom["x_p2dc"] - geom["g_p2dc"] / 2.0,
        geom["x_p2dc"] + geom["g_p2dc"] / 2.0,
        geom["x_stub_max"],
        geom["x_msl_end_r"],
        geom["x_port_r"],
    ]
    x_opt = [
        -geom["g_dc"] / 2.0 - geom["pad_0402_l"],
        geom["g_dc"] / 2.0 + geom["pad_0402_l"],
        geom["x_inner_r"] - geom["g_var"] - geom["pad_0402_l"],
    ]
    x_clean = sorted(set(round(v, 2) for v in x_crit))
    for xo in x_opt:
        if min(abs(xo - xc) for xc in x_clean) >= 120.0:
            x_clean.append(round(xo, 2))
    mesh.AddLine("x", sorted(set(x_clean)))
    mesh.SmoothMeshLines("x", res_coarse, ratio=1.35)

    # --- Y mesh: exact finger/gap edges, 0402 split, 100k resistor/via, radial stub apex, Port 3 ---
    y_crit = [
        geom["y_dom_neg"],
        geom["y_bot"] - geom["pad_0402_ext"],
        -geom["pad_0402_w"] / 2.0,
        geom["pad_0402_w"] / 2.0,
        geom["y_vs1"],
        geom["y_vp0"],
        geom["y1_top_pad"],
        geom["y_gnd_r0"],
        geom["y_gnd_r1"],
        geom["gnd_via_box"][1],
        geom["gnd_via_box"][3],
        geom["y_gnd_pad1"],
        geom["y_apex"] - geom["w_bias"] / 2.0,
        geom["y_apex"] + geom["w_bias"] / 2.0,
        geom["y_dcpad0"],
        geom["port3_box"][1],
        geom["port3_box"][3],
        geom["y_dcpad1"],
        geom["y_dom_pos"],
    ]
    for k in range(params.n_strips):
        y0 = geom["y_bot"] + k * (geom["w_f"] + geom["g_f"])
        y_crit.extend([y0, y0 + geom["w_f"]])
    y_clean = sorted(set(round(v, 2) for v in y_crit))
    for yf in (-w_feed / 2.0, w_feed / 2.0):
        if min(abs(yf - yc) for yc in y_clean) > 40.0:
            y_clean.append(round(yf, 2))
    mesh.AddLine("y", sorted(set(y_clean)))
    mesh.SmoothMeshLines("y", res_coarse, ratio=1.35)

    # --- Z mesh ---
    mesh.AddLine("z", np.linspace(0.0, h_sub, 5))
    mesh.AddLine("z", geom["z_air"])
    mesh.SmoothMeshLines("z", res_coarse, ratio=1.35)

    # --- Substrate (Isola FR408, 59 mil) ---
    substrate = CSX.AddMaterial("Isola_FR408", epsilon=epr, kappa=kappa_sub)
    substrate.AddBox(
        [mesh.GetLine("x", 0), mesh.GetLine("y", 0), 0.0],
        [mesh.GetLine("x", -1), mesh.GetLine("y", -1), h_sub],
        priority=1,
    )

    # --- Top Copper (PEC sheet) ---
    metal = CSX.AddMetal("PEC")
    for x0, y0, x1, y1 in geom["body_rects"] + geom["feed_rects"] + geom["bias_rects"]:
        metal.AddBox([x0, y0, h_sub], [x1, y1, h_sub], priority=20)
    metal.AddPolygon(geom["poly_rad_r"], "z", h_sub, priority=20)

    # --- Left DC GND Return: 100 kOhm 0402 resistor + grounded PEC via ---
    r_gnd = CSX.AddLumpedElement("R_dc_gnd_100k", ny="y", caps=True, R=params.r_gnd_ohm, LEtype=0)
    rgb = geom["r_gnd_box"]
    r_gnd.AddBox([rgb[0], rgb[1], h_sub], [rgb[2], rgb[3], h_sub], priority=30)

    gnd_via = CSX.AddMetal("DC_GND_Via")
    gv = geom["gnd_via_box"]
    gnd_via.AddBox([gv[0], gv[1], 0.0], [gv[2], gv[3], h_sub], priority=25)

    # --- Resonator Bottom C_block (10 pF, 0.15 Ohm ESR, 0.45 nH ESL, series LEtype=1) ---
    c_block = CSX.AddLumpedElement(
        "C_block",
        ny="x",
        caps=True,
        C=params.c_block_pf * 1e-12,
        R=params.c_block_esr_ohm,
        L=params.c_block_esl_nh * 1e-9,
        LEtype=1,
    )
    dcb = geom["dc_block_box"]
    c_block.AddBox([dcb[0], dcb[1], h_sub], [dcb[2], dcb[3], h_sub], priority=30)

    # --- Port 2 Series 10 pF 0402 DC-Blocking Cap on Right 50-ohm Feed ---
    c_p2 = CSX.AddLumpedElement(
        "C_port2_dcblock",
        ny="x",
        caps=True,
        C=params.c_block_pf * 1e-12,
        R=params.c_block_esr_ohm,
        L=params.c_block_esl_nh * 1e-9,
        LEtype=1,
    )
    p2b = geom["p2_dcblock_box"]
    c_p2.AddBox([p2b[0], p2b[1], h_sub], [p2b[2], p2b[3], h_sub], priority=30)

    # --- Full SPICE Varactor Model across Top-Right Gap ---
    var_series = CSX.AddLumpedElement(
        "Varactor_Series",
        ny="x",
        caps=True,
        R=r_s_ohm,
        L=l_s_nh * 1e-9,
        C=c_j_pf * 1e-12,
        LEtype=1,
    )
    vsb = geom["var_series_box"]
    var_series.AddBox([vsb[0], vsb[1], h_sub], [vsb[2], vsb[3], h_sub], priority=30)

    var_cp = CSX.AddLumpedElement(
        "Varactor_Cp",
        ny="x",
        caps=True,
        C=c_p_pf * 1e-12,
        LEtype=0,
    )
    vpb = geom["var_cp_box"]
    var_cp.AddBox([vpb[0], vpb[1], h_sub], [vpb[2], vpb[3], h_sub], priority=30)

    # --- Ports: Port 1 (MSL left), Port 2 (MSL right), Port 3 (50-ohm lumped at DC bias pad) ---
    port1 = FDTD.AddMSLPort(
        1,
        metal,
        [geom["x_port_l"], -w_feed / 2.0, h_sub],
        [geom["x_msl_end_l"], w_feed / 2.0, 0.0],
        "x",
        "z",
        excite=(-1 if excite_port == 1 else 0),
        FeedShift=7500.0,
        MeasPlaneShift=13000.0,
        priority=15,
    )
    port2 = FDTD.AddMSLPort(
        2,
        metal,
        [geom["x_port_r"], -w_feed / 2.0, h_sub],
        [geom["x_msl_end_r"], w_feed / 2.0, 0.0],
        "x",
        "z",
        excite=(-1 if excite_port == 2 else 0),
        FeedShift=7500.0,
        MeasPlaneShift=13000.0,
        priority=15,
    )
    p3b = geom["port3_box"]
    port3 = FDTD.AddLumpedPort(
        3,
        50.0,
        [p3b[0], p3b[1], 0.0],
        [p3b[2], p3b[3], h_sub],
        "z",
        excite=0,
        priority=15,
    )

    return FDTD, CSX, mesh, (port1, port2, port3), var_spec


def run_single(
    params: DesignParams,
    v_bias: float,
    excite_port: int = 1,
    end_criteria: float = 1e-5,
    nr_ts: int = 100000,
    num_threads: int = 2,
    postprocess_only: bool = False,
) -> dict:
    """Run one 3D FDTD simulation (Port 1 or Port 2 excitation) and return extracted S-data."""
    openems_bin = str(Path.home() / "opt" / "openEMS" / "bin")
    if openems_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = openems_bin + os.pathsep + os.environ.get("PATH", "")

    geom = build_geometry(params)
    FDTD, CSX, mesh, (port1, port2, port3), var_spec = _build_fdtd_and_ports(
        params=params,
        geom=geom,
        v_bias=v_bias,
        excite_port=excite_port,
        end_criteria=end_criteria,
        nr_ts=nr_ts,
    )

    part_short = params.varactor_part.split("-")[0].lower()
    v_slug = f"{v_bias:04.1f}".replace(".", "p")
    p_suffix = "" if excite_port == 1 else f"_p{excite_port}"
    tag = f"fr408_59mil_{part_short}_v{v_slug}{p_suffix}"

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sim_path = OUT_DIR / f"openems_{tag}"
    sim_path.mkdir(parents=True, exist_ok=True)

    nx, ny, nz = len(mesh.GetLines("x")), len(mesh.GetLines("y")), len(mesh.GetLines("z"))
    t0 = time.perf_counter()
    if not postprocess_only:
        FDTD.Run(str(sim_path), cleanup=True, verbose=0, numThreads=num_threads)
    elapsed_s = time.perf_counter() - t0

    freq_hz = np.linspace(1.0e9, 4.5e9, 701)  # 5 MHz spacing
    port1.CalcPort(str(sim_path), freq_hz, ref_impedance=50.0)
    port2.CalcPort(str(sim_path), freq_hz, ref_impedance=50.0)
    port3.CalcPort(str(sim_path), freq_hz, ref_impedance=50.0)

    if excite_port == 1:
        col = {
            "s11": port1.uf_ref / port1.uf_inc,
            "s21": port2.uf_ref / port1.uf_inc,
            "s31": port3.uf_ref / port1.uf_inc,
        }
    else:
        col = {
            "s12": port1.uf_ref / port2.uf_inc,
            "s22": port2.uf_ref / port2.uf_inc,
            "s32": port3.uf_ref / port2.uf_inc,
        }

    return {
        "tag": tag,
        "v_bias": v_bias,
        "excite_port": excite_port,
        "freq_hz": freq_hz,
        "col": col,
        "mesh_cells": [nx, ny, nz],
        "total_cells": nx * ny * nz,
        "runtime_s": round(elapsed_s, 1),
        "c_j_pf": round(var_spec.cj_pf(v_bias), 4),
        "c_p_pf": var_spec.c_p_pf,
        "c_t_pf": round(var_spec.ct_pf(v_bias), 4),
        "l_s_nh": var_spec.l_s_nh,
        "r_s_ohm": var_spec.r_s_ohm,
        "board_mm": [geom["board_x_mm"], geom["board_y_mm"]],
    }


def _run_worker(job: tuple) -> dict:
    params, v_bias, excite_port, end_criteria, nr_ts, num_threads, postprocess_only = job
    return run_single(
        params=params,
        v_bias=v_bias,
        excite_port=excite_port,
        end_criteria=end_criteria,
        nr_ts=nr_ts,
        num_threads=num_threads,
        postprocess_only=postprocess_only,
    )


def build_networks_and_metrics(
    run_p1: dict,
    run_p2: dict | None = None,
) -> tuple[rf.Network, rf.Network, dict]:
    """Export 2-port (.s2p) and 3-port (.s3p) Touchstone files and compute RF + isolation metrics."""
    freq_hz = run_p1["freq_hz"]
    s11 = run_p1["col"]["s11"]
    s21 = run_p1["col"]["s21"]
    s31 = run_p1["col"]["s31"]

    if run_p2 is not None:
        s12 = run_p2["col"]["s12"]
        s22 = run_p2["col"]["s22"]
        s32 = run_p2["col"]["s32"]
    else:
        s12 = s21
        s22 = s11
        s32 = s31

    s2 = np.zeros((len(freq_hz), 2, 2), dtype=complex)
    s2[:, 0, 0] = s11
    s2[:, 1, 0] = s21
    s2[:, 0, 1] = s12
    s2[:, 1, 1] = s22
    ntwk2 = rf.Network(frequency=rf.Frequency.from_f(freq_hz, unit="hz"), s=s2, z0=50.0)
    ntwk2.name = run_p1["tag"]

    s3 = np.zeros((len(freq_hz), 3, 3), dtype=complex)
    s3[:, 0, 0] = s11
    s3[:, 1, 0] = s21
    s3[:, 2, 0] = s31
    s3[:, 0, 1] = s12
    s3[:, 1, 1] = s22
    s3[:, 2, 1] = s32
    s3[:, 0, 2] = s31
    s3[:, 1, 2] = s32
    ntwk3 = rf.Network(frequency=rf.Frequency.from_f(freq_hz, unit="hz"), s=s3, z0=50.0)
    ntwk3.name = run_p1["tag"]

    s2p_dir = OUT_DIR / "s2p"
    s3p_dir = OUT_DIR / "s3p"
    s2p_dir.mkdir(parents=True, exist_ok=True)
    s3p_dir.mkdir(parents=True, exist_ok=True)
    ntwk2.write_touchstone(filename=f"{run_p1['tag']}.s2p", dir=str(s2p_dir))
    ntwk3.write_touchstone(filename=f"{run_p1['tag']}.s3p", dir=str(s3p_dir))

    # Evaluate notch & passband metrics across 1.6 - 3.6 GHz (+/-1 GHz operating band around 2.5 GHz)
    gates = GateThresholds(passband_min_ghz=1.6, passband_max_ghz=3.6)
    m = evaluate_network(ntwk2, search_window_ghz=(1.1, 3.8), gates=gates)

    inband = (freq_hz >= TARGET_F_MIN_GHZ * 1e9) & (freq_hz <= TARGET_F_MAX_GHZ * 1e9)
    s31_db = 20.0 * np.log10(np.maximum(np.abs(s31), 1e-12))
    max_s31_inband_db = float(np.max(s31_db[inband]))
    min_s31_inband_db = float(np.min(s31_db[inband]))
    f_at_max_s31_ghz = float(freq_hz[inband][np.argmax(s31_db[inband])] / 1e9)

    info = {
        "tag": run_p1["tag"],
        "s2p_path": str(s2p_dir / f"{run_p1['tag']}.s2p"),
        "s3p_path": str(s3p_dir / f"{run_p1['tag']}.s3p"),
        "v_bias_v": run_p1["v_bias"],
        "c_j_pf": run_p1["c_j_pf"],
        "c_p_pf": run_p1["c_p_pf"],
        "c_t_pf": run_p1["c_t_pf"],
        "l_s_nh": run_p1["l_s_nh"],
        "r_s_ohm": run_p1["r_s_ohm"],
        "mesh_cells": run_p1["mesh_cells"],
        "total_cells": run_p1["total_cells"],
        "runtime_s": run_p1["runtime_s"],
        "max_s31_inband_db": round(max_s31_inband_db, 2),
        "min_s31_inband_db": round(min_s31_inband_db, 2),
        "freq_at_max_s31_ghz": round(f_at_max_s31_ghz, 3),
        "passes_rf_dc_isolation": max_s31_inband_db <= -20.0,
        **asdict(m),
    }

    if run_p2 is not None:
        s32_db = 20.0 * np.log10(np.maximum(np.abs(s32), 1e-12))
        s11_db = 20.0 * np.log10(np.maximum(np.abs(s11), 1e-12))
        s22_db = 20.0 * np.log10(np.maximum(np.abs(s22), 1e-12))
        s21_db = 20.0 * np.log10(np.maximum(np.abs(s21), 1e-12))
        s12_db = 20.0 * np.log10(np.maximum(np.abs(s12), 1e-12))
        idx_f0 = int(np.argmin(np.abs(freq_hz - m.f0_ghz * 1e9)))
        info["port2_verification"] = {
            "max_s32_inband_db": round(float(np.max(s32_db[inband])), 2),
            "min_s32_inband_db": round(float(np.min(s32_db[inband])), 2),
            "passes_s32_isolation": float(np.max(s32_db[inband])) <= -20.0,
            "s11_at_f0_db": round(float(s11_db[idx_f0]), 2),
            "s22_at_f0_db": round(float(s22_db[idx_f0]), 2),
            "max_abs_s22_minus_s11_inband_db": round(float(np.max(np.abs(s22_db[inband] - s11_db[inband]))), 2),
            "max_abs_s12_minus_s21_inband_db": round(float(np.max(np.abs(s12_db[inband] - s21_db[inband]))), 2),
            "runtime_p2_s": run_p2["runtime_s"],
        }

    return ntwk2, ntwk3, info


def make_overview_plot(
    params: DesignParams,
    geom: dict,
    sweeps: list[tuple[float, rf.Network, rf.Network, dict]],
    out_png: Path,
) -> None:
    """Create 2x2 overview figure:
    (1) Full-board 2D copper layout with radial stub DC bias choke, 100 kOhm DC GND return, Port 2 DC block
    (2) Zoomed 2D interdigital resonator layout showing 0402 varactor & C_block pads
    (3) |S21| across 0-15 V and |S31| / |S32| RF-to-DC bias isolation
    (4) Tuning curve f0(V_bias), Notch Depth & Bias Isolation vs V_bias
    """
    var_spec = get_varactor(params.varactor_part)
    fig, axes = plt.subplots(2, 2, figsize=(15.5, 10.6), dpi=150)
    ax_board, ax_s21 = axes[0, 0], axes[0, 1]
    ax_zoom, ax_tune = axes[1, 0], axes[1, 1]

    # --- Panel 1 (top-left): Full Board Copper Layout (mm) ---
    ax_board.add_patch(
        patches.Rectangle(
            (geom["x_port_l"] / 1e3, geom["y_dom_neg"] / 1e3),
            (geom["x_port_r"] - geom["x_port_l"]) / 1e3,
            (geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3,
            fc="#eef5ee",
            ec="#4b5563",
            lw=1.0,
            ls="--",
            label=f"Isola FR408 ({geom['board_x_mm']:.1f}×{geom['board_y_mm']:.1f} mm)",
        )
    )
    copper_all = [
        (geom["x_port_l"], -FEED_W50_UM / 2.0, geom["x_msl_end_l"], FEED_W50_UM / 2.0),
        (geom["x_msl_end_r"], -FEED_W50_UM / 2.0, geom["x_port_r"], FEED_W50_UM / 2.0),
    ] + geom["feed_rects"] + geom["bias_rects"] + geom["body_rects"]
    for idx, (x0, y0, x1, y1) in enumerate(copper_all):
        ax_board.add_patch(
            patches.Rectangle(
                (x0 / 1e3, y0 / 1e3),
                (x1 - x0) / 1e3,
                (y1 - y0) / 1e3,
                fc="#b87333",
                ec="#5c3614",
                lw=0.45,
                label="Copper (50 Ω feeds + resonator + λ/4 bias + radial stub)" if idx == 0 else None,
            )
        )
    ax_board.add_patch(
        patches.Polygon(
            (geom["poly_rad_r"] / 1e3).T,
            closed=True,
            fc="#b87333",
            ec="#5c3614",
            lw=0.7,
        )
    )
    # Highlight lumped components & ports on full board
    p2b = geom["p2_dcblock_box"]
    ax_board.add_patch(
        patches.Rectangle(
            (p2b[0] / 1e3, p2b[1] / 1e3),
            (p2b[2] - p2b[0]) / 1e3,
            (p2b[3] - p2b[1]) / 1e3,
            fc="#2563eb",
            ec="#1e3a8a",
            lw=1.0,
            label=f"Port 2 DC Block ({params.c_block_pf:.0f} pF 0402)",
        )
    )
    rgb = geom["r_gnd_box"]
    ax_board.add_patch(
        patches.Rectangle(
            (rgb[0] / 1e3, rgb[1] / 1e3),
            (rgb[2] - rgb[0]) / 1e3,
            (rgb[3] - rgb[1]) / 1e3,
            fc="#9333ea",
            ec="#581c87",
            lw=1.0,
            label=f"DC GND Return ({params.r_gnd_ohm/1e3:.0f} kΩ 0402 + GND Via)",
        )
    )
    gv = geom["gnd_via_box"]
    ax_board.add_patch(
        patches.Rectangle(
            (gv[0] / 1e3, gv[1] / 1e3),
            (gv[2] - gv[0]) / 1e3,
            (gv[3] - gv[1]) / 1e3,
            fc="#16a34a",
            ec="#14532d",
            lw=1.0,
        )
    )
    p3b = geom["port3_box"]
    ax_board.add_patch(
        patches.Rectangle(
            (p3b[0] / 1e3, p3b[1] / 1e3),
            (p3b[2] - p3b[0]) / 1e3,
            (p3b[3] - p3b[1]) / 1e3,
            fc="#dc2626",
            ec="#7f1d1d",
            lw=1.0,
            label="+V_bias Feed / Port 3 (50 Ω probe)",
        )
    )
    ax_board.text(geom["x_port_l"] / 1e3 + 1.2, -5.5, "Port 1\n(0 V DC)", fontsize=8.2, fontweight="bold", color="#111827")
    ax_board.text(geom["x_port_r"] / 1e3 - 8.5, -5.5, "Port 2\n(0 V DC)", fontsize=8.2, fontweight="bold", color="#111827")
    ax_board.text(geom["x_tap_l"] / 1e3 - 12.0, 5.2, "100 kΩ + Via\n(0 V DC GND)", fontsize=7.6, color="#581c87")
    ax_board.text(geom["x_tap_r"] / 1e3 + 2.2, geom["y_apex"] / 1e3 + 8.8, "Radial Stub Choke\n(R=12.4 mm, 80°)", fontsize=7.6, color="#991b1b")
    ax_board.text(geom["x_tap_r"] / 1e3 - 11.5, geom["y_dcpad1"] / 1e3 + 1.2, "+V_bias (0–15 V)\nPort 3 (50 Ω)", fontsize=7.6, color="#991b1b")

    ax_board.set_xlim(geom["x_port_l"] / 1e3 - 2.0, geom["x_port_r"] / 1e3 + 2.0)
    ax_board.set_ylim(geom["y_dom_neg"] / 1e3 - 2.0, geom["y_dom_pos"] / 1e3 + 2.0)
    ax_board.set_aspect("equal")
    ax_board.set_xlabel("x (mm)")
    ax_board.set_ylabel("y (mm)")
    ax_board.set_title(
        f"Full Board Layout ({geom['board_x_mm']:.1f}×{geom['board_y_mm']:.1f} mm ≤ 100×100 mm)\n"
        f"λ/4 Bias Line (W={params.w_bias_mm:.2f}, L={params.l_qw_mm:.1f} mm) + "
        f"Radial Stub (R={params.r_rad_mm:.1f} mm, {params.rad_angle_deg:.0f}°)"
    )
    ax_board.grid(True, alpha=0.25)
    ax_board.legend(fontsize=7.1, loc="lower center", ncol=2, framealpha=0.92)

    # --- Panel 2 (bottom-left): Zoomed Interdigital Resonator & 0402 Landing Pads ---
    stub_vis = 2.4
    ax_zoom.add_patch(
        patches.Rectangle(
            (geom["x_left"] / 1e3 - stub_vis, -FEED_W50_MM / 2.0),
            stub_vis,
            FEED_W50_MM,
            fc="#b87333",
            ec="#5c3614",
            lw=0.7,
        )
    )
    ax_zoom.add_patch(
        patches.Rectangle(
            (geom["x_right"] / 1e3, -FEED_W50_MM / 2.0),
            stub_vis,
            FEED_W50_MM,
            fc="#b87333",
            ec="#5c3614",
            lw=0.7,
        )
    )
    for x0, y0, x1, y1 in geom["body_rects"]:
        ax_zoom.add_patch(
            patches.Rectangle(
                (x0 / 1e3, y0 / 1e3),
                (x1 - x0) / 1e3,
                (y1 - y0) / 1e3,
                fc="#b87333",
                ec="#5c3614",
                lw=0.7,
            )
        )
    dcb = geom["dc_block_box"]
    ax_zoom.add_patch(
        patches.Rectangle(
            (dcb[0] / 1e3, dcb[1] / 1e3),
            (dcb[2] - dcb[0]) / 1e3,
            (dcb[3] - dcb[1]) / 1e3,
            fc="#2563eb",
            ec="#1e3a8a",
            lw=1.3,
            label=f"C_block 0402 ({params.c_block_pf:.0f} pF, {params.c_block_esr_ohm} Ω, {params.c_block_esl_nh} nH)",
        )
    )
    vsb = geom["var_series_box"]
    ax_zoom.add_patch(
        patches.Rectangle(
            (vsb[0] / 1e3, vsb[1] / 1e3),
            (vsb[2] - vsb[0]) / 1e3,
            (vsb[3] - vsb[1]) / 1e3,
            fc="#dc2626",
            ec="#7f1d1d",
            lw=1.1,
            label=f"{params.varactor_part} Series (Rs={var_spec.r_s_ohm} Ω, Ls={var_spec.l_s_nh} nH, Cj)",
        )
    )
    vpb = geom["var_cp_box"]
    ax_zoom.add_patch(
        patches.Rectangle(
            (vpb[0] / 1e3, vpb[1] / 1e3),
            (vpb[2] - vpb[0]) / 1e3,
            (vpb[3] - vpb[1]) / 1e3,
            fc="#f59e0b",
            ec="#92400e",
            lw=1.1,
            label=f"Package Cp ({var_spec.c_p_pf} pF, parallel)",
        )
    )
    ax_zoom.set_xlim(geom["x_left"] / 1e3 - stub_vis, geom["x_right"] / 1e3 + stub_vis)
    ax_zoom.set_ylim(-2.9, 3.2)
    ax_zoom.set_aspect("equal")
    ax_zoom.set_xlabel("x (mm)")
    ax_zoom.set_ylabel("y (mm)")
    ax_zoom.set_title(
        f"Zoomed Resonator ({params.n_strips} Strips, Body {params.l_body_mm:.2f}×{geom['h_body']/1e3:.2f} mm, W50={FEED_W50_MM:.2f} mm)\n"
        f"0402 Pads: {params.pad_0402_l_mm:.2f}×{params.pad_0402_w_mm:.2f} mm | "
        f"g_var={params.g_var_mm:.2f}, g_dc={params.g_dc_mm:.2f}, w_f=g_f={params.w_f_mm:.2f} mm"
    )
    ax_zoom.grid(True, alpha=0.25)
    ax_zoom.legend(fontsize=7.3, loc="upper left", framealpha=0.92)

    # --- Panel 3 (top-right): |S21| across 0-15 V + RF-to-DC Isolation |S31| / |S32| ---
    cmap = plt.cm.viridis(np.linspace(0.05, 0.92, len(sweeps)))
    for color, (vb, ntwk2, ntwk3, info) in zip(cmap, sweeps):
        f_ghz = ntwk2.f / 1e9
        s21_db = 20.0 * np.log10(np.maximum(np.abs(ntwk2.s[:, 1, 0]), 1e-12))
        ax_s21.plot(
            f_ghz,
            s21_db,
            color=color,
            lw=1.9,
            label=f"V={vb:4.1f} V: f0={info['f0_ghz']:.2f} GHz ({info['notch_depth_db']:.1f} dB)",
        )

    f_ghz = sweeps[0][2].f / 1e9
    s31_stack = np.array(
        [20.0 * np.log10(np.maximum(np.abs(n3.s[:, 2, 0]), 1e-12)) for _, _, n3, _ in sweeps]
    )
    s31_worst = np.max(s31_stack, axis=0)
    ax_s21.plot(f_ghz, s31_worst, color="#111827", ls="--", lw=1.7, label="Worst |S31| (Port 1→DC iso)")

    for vb, _, ntwk3, info in sweeps:
        if "port2_verification" in info:
            s32_db = 20.0 * np.log10(np.maximum(np.abs(ntwk3.s[:, 2, 1]), 1e-12))
            ax_s21.plot(
                f_ghz,
                s32_db,
                color="#dc2626",
                ls=":",
                lw=1.9,
                label=f"|S32| @ {vb:g} V (Port 2→DC iso)",
            )
            break

    ax_s21.axvspan(
        TARGET_F_MIN_GHZ,
        TARGET_F_MAX_GHZ,
        color="green",
        alpha=0.09,
        label=f"Target {TARGET_F_MIN_GHZ:.1f}–{TARGET_F_MAX_GHZ:.1f} GHz",
    )
    ax_s21.axvline(TARGET_F_CENTER_GHZ, color="green", ls=":", lw=1.0, alpha=0.7)
    ax_s21.axhline(-20.0, color="#6b7280", ls="-.", lw=1.0, alpha=0.8)
    ax_s21.set_xlim(1.0, 4.5)
    ax_s21.set_ylim(-52, 2)
    ax_s21.set_xlabel("Frequency (GHz)")
    ax_s21.set_ylabel("Magnitude (dB)")
    ax_s21.set_title(
        f"|S21| Tuning Sweep (0–15 V) & RF-to-DC Isolation |S31| / |S32|\n"
        f"{SUBSTRATE_MATERIAL} (εr={SUBSTRATE_ER}, h={SUBSTRATE_H_MIL:.0f} mil) | "
        f"{params.varactor_part} (Rs={var_spec.r_s_ohm:.2f} Ω, Ls={var_spec.l_s_nh} nH, Cp={var_spec.c_p_pf} pF)"
    )
    ax_s21.grid(True, alpha=0.3)
    ax_s21.legend(fontsize=7.0, loc="lower right", ncol=1, framealpha=0.92)

    # --- Panel 4 (bottom-right): f0(V_bias), Notch Depth & Bias Isolation ---
    vbs = [s[0] for s in sweeps]
    f0s = [s[3]["f0_ghz"] for s in sweeps]
    depths = [s[3]["notch_depth_db"] for s in sweeps]
    isos = [-s[3]["max_s31_inband_db"] for s in sweeps]

    l1 = ax_tune.plot(vbs, f0s, "o-", color="#dc2626", lw=2.2, markersize=6, label="Notch center f0 (GHz)")
    ax_tune.axhspan(TARGET_F_MIN_GHZ, TARGET_F_MAX_GHZ, color="green", alpha=0.10, label="Target 2.20–2.80 GHz")
    ax_tune.axhline(TARGET_F_CENTER_GHZ, color="green", ls="--", lw=1.0, alpha=0.7)
    ax_tune.set_xlabel("Reverse Bias Voltage V_bias (V)")
    ax_tune.set_ylabel("Notch Center f0 (GHz)", color="#dc2626")
    ax_tune.tick_params(axis="y", labelcolor="#dc2626")
    ax_tune.set_xlim(-0.5, VARACTOR_V_MAX + 0.5)
    ax_tune.set_ylim(min(1.2, min(f0s) - 0.15), max(3.2, max(f0s) + 0.2))
    ax_tune.grid(True, alpha=0.3)

    ax_r = ax_tune.twinx()
    l2 = ax_r.plot(vbs, depths, "s--", color="#2563eb", lw=1.8, markersize=5, label="Notch depth |S21(f0)| (dB)")
    l3 = ax_r.plot(vbs, isos, "^:", color="#111827", lw=1.5, markersize=5, label="Min RF→DC isolation -|S31| (2.2–2.8 GHz)")
    ax_r.axhline(20.0, color="#6b7280", ls="-.", lw=0.9, alpha=0.7)
    ax_r.set_ylabel("Depth & RF→DC Isolation (dB)", color="#2563eb")
    ax_r.tick_params(axis="y", labelcolor="#2563eb")
    ax_r.set_ylim(0.0, max(40.0, max(max(depths), max(isos)) + 5.0))

    lines = l1 + l2 + l3
    ax_tune.legend(lines, [l.get_label() for l in lines], fontsize=7.5, loc="lower right", framealpha=0.92)
    ax_tune.set_title("Tuning Curve f0(V_bias), Notch Depth & Bias Isolation (0–15 V)")

    plt.tight_layout()
    fig.savefig(out_png)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="3D FDTD simulation of tunable interdigital notch filter with radial-stub DC bias network."
    )
    parser.add_argument("--varactor", type=str, default=DEFAULT_VARACTOR_PART)
    parser.add_argument("--n-strips", type=int, default=DEFAULT_N_STRIPS)
    parser.add_argument("--l-body-mm", type=float, default=DEFAULT_L_BODY_MM)
    parser.add_argument("--w-pad-mm", type=float, default=DEFAULT_W_PAD_MM)
    parser.add_argument("--w-f-mm", type=float, default=DEFAULT_W_F_MM)
    parser.add_argument("--g-f-mm", type=float, default=DEFAULT_G_F_MM)
    parser.add_argument("--g-var-mm", type=float, default=DEFAULT_G_VAR_MM)
    parser.add_argument("--g-dc-mm", type=float, default=DEFAULT_G_DC_MM)
    parser.add_argument("--c-block-pf", type=float, default=DEFAULT_C_BLOCK_PF)
    parser.add_argument("--w-bias-mm", type=float, default=DEFAULT_W_BIAS_MM)
    parser.add_argument("--l-qw-mm", type=float, default=DEFAULT_L_QW_MM)
    parser.add_argument("--r-rad-mm", type=float, default=DEFAULT_R_RAD_MM)
    parser.add_argument("--rad-angle-deg", type=float, default=DEFAULT_RAD_ANGLE_DEG)
    parser.add_argument("--r-gnd-ohm", type=float, default=DEFAULT_R_GND_OHM)
    parser.add_argument("--voltages", type=float, nargs="+", default=DEFAULT_VOLTAGES)
    parser.add_argument("--port2-verify-v", type=float, default=DEFAULT_PORT2_VERIFY_V)
    parser.add_argument("--no-port2-verify", action="store_true")
    parser.add_argument("--end-criteria", type=float, default=1e-5)
    parser.add_argument("--nr-ts", type=int, default=100000)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--postprocess-only", action="store_true")
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args()

    for vb in args.voltages:
        check_bias_voltage(vb)
    if not args.no_port2_verify:
        check_bias_voltage(args.port2_verify_v)

    params = DesignParams(
        varactor_part=args.varactor,
        n_strips=args.n_strips,
        l_body_mm=args.l_body_mm,
        w_pad_mm=args.w_pad_mm,
        w_f_mm=args.w_f_mm,
        g_f_mm=args.g_f_mm,
        g_var_mm=args.g_var_mm,
        g_dc_mm=args.g_dc_mm,
        c_block_pf=args.c_block_pf,
        w_bias_mm=args.w_bias_mm,
        l_qw_mm=args.l_qw_mm,
        r_rad_mm=args.r_rad_mm,
        rad_angle_deg=args.rad_angle_deg,
        r_gnd_ohm=args.r_gnd_ohm,
    )
    geom = build_geometry(params)
    var_spec = get_varactor(params.varactor_part)

    print(
        f"=== Interdigital Notch + Radial-Stub DC Bias ({params.varactor_part}) ===\n"
        f"Substrate: {SUBSTRATE_MATERIAL} (er={SUBSTRATE_ER}, h={SUBSTRATE_H_MIL:.0f} mil, W50={FEED_W50_MM:.2f} mm)\n"
        f"Resonator: {params.n_strips} strips, L={params.l_body_mm:.2f} x H={geom['h_body']/1e3:.2f} mm "
        f"(+{2*geom['pad_0402_ext']/1e3:.2f} mm 0402 pads), g_var={params.g_var_mm:.2f}, g_dc={params.g_dc_mm:.2f} mm\n"
        f"Bias Net : Right λ/4 (W={params.w_bias_mm:.2f}, L={params.l_qw_mm:.2f} mm) + "
        f"Radial Stub (R={params.r_rad_mm:.2f} mm, {params.rad_angle_deg:.0f} deg) | "
        f"Left {params.r_gnd_ohm/1e3:.0f} kOhm + GND Via | Port2 {params.c_block_pf:.0f} pF DC Block\n"
        f"Board    : {geom['board_x_mm']:.2f} x {geom['board_y_mm']:.2f} mm (<= {MAX_BOARD_X_MM:.0f}x{MAX_BOARD_Y_MM:.0f} mm)\n"
        f"Voltages : {args.voltages} V (Port 2 verify @ {None if args.no_port2_verify else args.port2_verify_v} V)\n",
        flush=True,
    )

    jobs: list[tuple] = [
        (params, vb, 1, args.end_criteria, args.nr_ts, args.threads, args.postprocess_only)
        for vb in args.voltages
    ]
    if not args.no_port2_verify:
        verify_v = min(args.voltages, key=lambda v: abs(v - args.port2_verify_v))
        jobs.append(
            (params, verify_v, 2, args.end_criteria, args.nr_ts, args.threads, args.postprocess_only)
        )

    results_p1: dict[float, dict] = {}
    results_p2: dict[float, dict] = {}

    if args.workers <= 1:
        raw_results = [_run_worker(j) for j in jobs]
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as ex:
            raw_results = list(ex.map(_run_worker, jobs))

    for res in raw_results:
        if res["excite_port"] == 1:
            results_p1[res["v_bias"]] = res
        else:
            results_p2[res["v_bias"]] = res

    sweeps = []
    for vb in sorted(args.voltages):
        r1 = results_p1[vb]
        r2 = results_p2.get(vb)
        ntwk2, ntwk3, info = build_networks_and_metrics(r1, r2)
        sweeps.append((vb, ntwk2, ntwk3, info))
        p2_str = ""
        if "port2_verification" in info:
            pv = info["port2_verification"]
            p2_str = (
                f" | P2-check: max|S32|={pv['max_s32_inband_db']:.2f}dB, "
                f"S11/S22@f0={pv['s11_at_f0_db']:.2f}/{pv['s22_at_f0_db']:.2f}dB, "
                f"max|S22-S11|={pv['max_abs_s22_minus_s11_inband_db']:.2f}dB"
            )
        print(
            f"  V={vb:4.1f} V (Cj={info['c_j_pf']:.3f}pF): f0={info['f0_ghz']:.3f} GHz | "
            f"depth={info['notch_depth_db']:5.1f} dB | FBW3={str(info['fbw_3db_pct']):>5s}% | "
            f"IL={info['max_passband_il_db']} dB | RL={info['min_passband_rl_db']} dB | "
            f"max|S31|(2.2-2.8G)={info['max_s31_inband_db']:6.2f} dB ({info['runtime_s']}s){p2_str}",
            flush=True,
        )

    out_png = OUT_DIR / "interdigital_notch_fr408.png"
    if not args.no_plot:
        make_overview_plot(params, geom, sweeps, out_png)

    f0s = [s[3]["f0_ghz"] for s in sweeps]
    max_s31_all = max(s[3]["max_s31_inband_db"] for s in sweeps)
    p2_summary = next(
        (
            {"v_bias_v": s[0], **s[3]["port2_verification"]}
            for s in sweeps
            if "port2_verification" in s[3]
        ),
        None,
    )

    summary = {
        "design_name": "interdigital-notch",
        "solver": f"openEMS v0.37 (3D FDTD, PML_8, EndCriteria={args.end_criteria:g})",
        "substrate": {
            "material": SUBSTRATE_MATERIAL,
            "er": SUBSTRATE_ER,
            "tand": SUBSTRATE_TAND,
            "h_mil": SUBSTRATE_H_MIL,
            "h_mm": round(SUBSTRATE_H_MM, 4),
            "feed_w50_mm": FEED_W50_MM,
        },
        "board_size_mm": {
            "length_x_mm": float(geom["board_x_mm"]),
            "width_y_mm": float(geom["board_y_mm"]),
            "max_allowed_mm": [MAX_BOARD_X_MM, MAX_BOARD_Y_MM],
            "passes_board_limit": bool(
                geom["board_x_mm"] <= MAX_BOARD_X_MM and geom["board_y_mm"] <= MAX_BOARD_Y_MM
            ),
        },
        "varactor": {
            **asdict(var_spec),
            "v_bias_limits_v": [VARACTOR_V_MIN, VARACTOR_V_MAX],
            "spice_model": "series (R_S + jwL_S + 1/(jwC_J(V)), LEtype=1) || non-overlapping C_P (LEtype=0)",
        },
        "resonator_geometry_mm": {
            "n_strips": params.n_strips,
            "l_body_mm": params.l_body_mm,
            "h_body_mm": round(geom["h_body"] / 1000.0, 3),
            "h_body_with_0402_pads_mm": round(geom["h_body_with_pads"] / 1000.0, 3),
            "w_pad_mm": params.w_pad_mm,
            "w_f_mm": params.w_f_mm,
            "g_f_mm": params.g_f_mm,
            "g_tip_mm": params.g_tip_mm,
            "g_var_mm": params.g_var_mm,
            "g_dc_mm": params.g_dc_mm,
            "pad_0402_w_mm": params.pad_0402_w_mm,
            "pad_0402_l_mm": params.pad_0402_l_mm,
            "adjacent_finger_clearance_mm": params.g_f_mm,
            "c_block_pf": params.c_block_pf,
            "c_block_esr_ohm": params.c_block_esr_ohm,
            "c_block_esl_nh": params.c_block_esl_nh,
            "c_block_srf_ghz": round(
                1.0 / (2.0 * np.pi * np.sqrt(params.c_block_pf * 1e-12 * params.c_block_esl_nh * 1e-9)) / 1e9,
                3,
            ),
        },
        "dc_bias_network": {
            "right_vbias_choke": {
                "topology": "Quarter-wave high-Z microstrip line + radial stub RF choke + DC bias pad (Port 3)",
                "w_bias_mm": params.w_bias_mm,
                "z_bias_est_ohm": 132.7,
                "l_qw_mm": params.l_qw_mm,
                "r_rad_mm": params.r_rad_mm,
                "rad_angle_deg": params.rad_angle_deg,
                "x_tap_offset_from_body_mm": params.x_tap_offset_mm,
                "l_dc_trace_mm": params.l_dc_trace_mm,
                "dc_pad_mm": params.dc_pad_mm,
            },
            "left_dc_gnd_return": {
                "topology": "100 kOhm 0402 chip resistor from left 50-ohm line to grounded PEC via",
                "r_gnd_ohm": params.r_gnd_ohm,
                "x_tap_offset_from_body_mm": params.x_tap_offset_mm,
                "launch_stub_mm": params.gnd_stub_mm,
                "resistor_gap_mm": params.g_dc_mm,
                "via_pad_mm": params.gnd_via_pad_mm,
                "max_dc_drop_at_20na_mv": round(params.r_gnd_ohm * 20e-9 * 1e3, 3),
            },
            "port2_series_dcblock": {
                "x_offset_past_right_tap_mm": params.p2_dcblock_offset_mm,
                "gap_mm": params.g_dc_mm,
                "c_pf": params.c_block_pf,
                "esr_ohm": params.c_block_esr_ohm,
                "esl_nh": params.c_block_esl_nh,
            },
            "dc_power_path": {
                "port1_sma_dc_v": "0 V DC (grounded through Left 100 kOhm 0402 resistor + via)",
                "left_resonator_half_dc_v": "0 V DC (varactor anode; DC-isolated from right half by bottom 10 pF C_block and open fingers)",
                "right_resonator_half_dc_v": "+V_bias (0-15 V DC; varactor cathode; fed via Right quarter-wave line + radial stub RF choke + DC bias pad)",
                "port2_sma_dc_v": "0 V DC (DC-isolated from +V_bias by on-board series 10 pF 0402 DC-blocking capacitor past the right bias tap)",
                "varactor_reverse_bias": "V_cathode - V_anode = +V_bias in [0, 15] V",
            },
        },
        "rf_to_dc_isolation": {
            "band_ghz": [TARGET_F_MIN_GHZ, TARGET_F_MAX_GHZ],
            "target_max_db": -20.0,
            "worst_s31_across_all_voltages_db": round(max_s31_all, 2),
            "passes_s31_target": max_s31_all <= -20.0,
            "port2_excitation_verification": p2_summary,
        },
        "tuning_coverage": {
            "target_min_ghz": TARGET_F_MIN_GHZ,
            "target_center_ghz": TARGET_F_CENTER_GHZ,
            "target_max_ghz": TARGET_F_MAX_GHZ,
            "achieved_min_ghz": min(f0s),
            "achieved_max_ghz": max(f0s),
            "covers_target_band": (min(f0s) <= TARGET_F_MIN_GHZ) and (max(f0s) >= TARGET_F_MAX_GHZ),
            "headroom_above_2p8_ghz": round(max(f0s) - TARGET_F_MAX_GHZ, 3),
        },
        "passband_eval_window_ghz": [1.6, 3.6],
        "sweeps": [s[3] for s in sweeps],
        "plot": str(out_png),
    }

    if not args.no_plot:
        def _json_default(obj):
            if isinstance(obj, np.bool_):
                return bool(obj)
            if isinstance(obj, np.floating):
                return float(obj)
            if isinstance(obj, np.integer):
                return int(obj)
            raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

        (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2, default=_json_default) + "\n")
        print(f"\nSaved summary -> {OUT_DIR / 'summary.json'} and plot -> {out_png}", flush=True)


if __name__ == "__main__":
    main()
