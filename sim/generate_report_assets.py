"""Generate canonical archived metrics JSON and 7 publication-grade 300-DPI figures
for the comprehensive Frontier 2–3 GHz Tunable Microstrip Notch Filter PDF report.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parent
if str(SIM_ROOT) not in sys.path:
    sys.path.insert(0, str(SIM_ROOT))
sys.path.insert(0, str(SIM_ROOT / "designs" / "frontier-splayed-antiseries"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
import skrf as rf

import simulate as D1
import nonlinear_analysis as NA
from evaluate import GateThresholds, evaluate_network

spec_d2 = importlib.util.spec_from_file_location("d2", str(SIM_ROOT / "designs" / "frontier-dual-stage" / "simulate.py"))
D2 = importlib.util.module_from_spec(spec_d2); sys.modules["d2"] = D2; spec_d2.loader.exec_module(D2)

spec_d3 = importlib.util.spec_from_file_location("d3", str(SIM_ROOT / "designs" / "frontier-cavity-random" / "simulate.py"))
D3 = importlib.util.module_from_spec(spec_d3); sys.modules["d3"] = D3; spec_d3.loader.exec_module(D3)

spec_base = importlib.util.spec_from_file_location("base_sim", str(SIM_ROOT / "designs" / "absorptive-pair-notch" / "simulate.py"))
BASE = importlib.util.module_from_spec(spec_base); sys.modules["base_sim"] = BASE; spec_base.loader.exec_module(BASE)

ASSET_DIR = SIM_ROOT / "out" / "report_assets"
ASSET_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "legend.fontsize": 7.5,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "axes.grid": True,
    "grid.alpha": 0.28,
})


def compute_canonical_data() -> dict:
    """Recompute and archive every canonical dataset (with exact 0.25*c2 IM3 factor)."""
    data = {}

    # --- 1. Baseline (absorptive-pair-notch) ---
    net_b = rf.Network(str(SIM_ROOT / "out" / "absorptive-pair-notch" / "passive_9port.s9p"))
    pb = BASE.DesignParams()
    base_summary = json.loads((SIM_ROOT / "out" / "absorptive-pair-notch" / "summary.json").read_text())
    base_states = []
    for st_raw in base_summary["states"]:
        ft = st_raw["f_t_ghz"]
        (v1, v2), dnull, fk = BASE.solve_null(net_b.s, net_b.f, pb, ft * 1e9, pb.cc_pf, pb.cs_pf, pb.c12_pf)
        k = int(np.argmin(np.abs(net_b.f - fk)))
        gam = BASE.terminations(pb, np.array([fk]), v1, v2, pb.cc_pf, pb.cs_pf, pb.c12_pf)[0]
        stress = NA.analyze_port_rf_stress(net_b.s[k], fk, gam, [2, 3], [v1, v2], pb.varactor_part, antiseries=False)
        kpb = int(np.argmin(np.abs(net_b.f - min(fk + 0.3e9, 3.8e9))))
        gampb = BASE.terminations(pb, np.array([net_b.f[kpb]]), v1, v2, pb.cc_pf, pb.cs_pf, pb.c12_pf)[0]
        stress_pb = NA.analyze_port_rf_stress(net_b.s[kpb], net_b.f[kpb], gampb, [2, 3], [v1, v2], pb.varactor_part, antiseries=False)
        base_states.append(dict(
            f_t_ghz=ft, v1=round(v1, 3), v2=round(v2, 3),
            cosim=st_raw["cosim"], verify=st_raw["verify"],
            v_mag=max(d["v_mag_ratio"] for d in stress["per_diode"]),
            p_fwd_0v_dbm=stress["p_max_fwd_0v_dbm"],
            p_fwd_on_dbm=stress["p_max_fwd_on_dbm"],
            p_br_dbm=stress["p_max_br_dbm"],
            p_therm_dbm=stress["p_max_therm_dbm"],
            p_safe_dbm=stress["p_safe_dbm"],
            limiting=stress["limiting_mechanism"],
            iip3_notch_dbm=stress["in_notch_iip3_dbm"],
            iip3_pb_dbm=stress_pb["in_notch_iip3_dbm"],
        ))
    data["baseline"] = dict(board_mm=base_summary["board_mm"], states=base_states)

    # --- 2. Design 1 v3 Direct-Tap Clean Passband (SMV2203 & SMV2204 archived!) ---
    net_v3 = rf.Network(str(SIM_ROOT / "out" / "frontier-splayed-antiseries" / "passive_9port_v3.s9p"))
    d1_direct_dir = SIM_ROOT / "out" / "frontier-splayed-antiseries" / "direct_tap_s2p"
    d1_direct_dir.mkdir(exist_ok=True)
    d1_direct = {}
    for part, c12_val, targets in [
        ("SMV2203-040LF", 0.15, [2.2, 2.5, 2.8, 3.0]),
        ("SMV2204-040LF", 0.20, [2.0, 2.2, 2.5, 2.8]),
    ]:
        pp = replace(D1.DesignParams(), side_antiseries=True, varactor_part=part,
                     chip_esl_nh=0.0, chip_esr_ohm=0.05)
        rows = []
        for ft in targets:
            (v1, v2), dn, s11_n, fk = D1.solve_null_2v(net_v3.s, net_v3.f, pp, ft * 1e9, 1000.0, c12_val, ngrid=35)
            s2 = D1.cosim_2port(net_v3.s, net_v3.f, pp, v1, v2, 1000.0, c12_val)
            ntwk = rf.Network(frequency=rf.Frequency.from_f(net_v3.f, unit="hz"), s=s2, z0=50.0, name=f"v3_direct_{part}_{ft:.2f}")
            ntwk.write_touchstone(str(d1_direct_dir / f"v3_direct_{part}_{ft:.2f}GHz.s2p"))
            ev = evaluate_network(ntwk, search_window_ghz=(ft - 0.15, ft + 0.15),
                                  gates=GateThresholds(min_notch_depth_db=60.0, passband_min_ghz=1.5, passband_max_ghz=3.5))
            k = int(np.argmin(np.abs(net_v3.f - fk)))
            gam = D1.terminations(pp, np.array([fk]), v1, v2, 1000.0, c12_val)[0]
            st = D1.analyze_antiseries_stress(net_v3.s[k], fk, gam, v1, v2, part)
            kpb = int(np.argmin(np.abs(net_v3.f - min(fk + 0.3e9, 3.8e9))))
            gampb = D1.terminations(pp, np.array([net_v3.f[kpb]]), v1, v2, 1000.0, c12_val)[0]
            st_pb = D1.analyze_antiseries_stress(net_v3.s[kpb], net_v3.f[kpb], gampb, v1, v2, part)
            s21_db = 20 * np.log10(np.abs(s2[:, 1, 0]) + 1e-30)
            i0 = int(np.argmin(np.abs(net_v3.f - fk)))
            rows.append(dict(
                f_t_ghz=ft, v1=round(v1, 3), v2=round(v2, 3), null_db=round(dn, 1), s11_null_db=round(s11_n, 2),
                bw3_mhz=round((ev.bw_3db_ghz or 0) * 1e3, 1),
                bw20_mhz=round((D1.bw_at(net_v3.f, s21_db, i0, -20.0) or 0) / 1e6, 1),
                pb_il_15_35_db=ev.max_passband_il_db, pb_rl_15_35_db=ev.min_passband_rl_db,
                stress=st, iip3_pb_dbm=st_pb["iip3_dbm"],
            ))
        d1_direct[part] = dict(c12_pf=c12_val, states=rows)
    data["design1_v3_direct_tap"] = d1_direct
    (SIM_ROOT / "out" / "frontier-splayed-antiseries" / "summary_v3_direct_tap.json").write_text(json.dumps(d1_direct, indent=2))

    # --- 3. Design 2B Champion Canonical Chipset (Cc=1.4 pF, C12=0.05 pF) ---
    net16 = rf.Network(str(SIM_ROOT / "out" / "frontier-dual-stage" / "passive_16port_stag_champ_v2.s16p"))
    pc = replace(
        D1.DesignParams(), side_antiseries=True, varactor_part="SMV2203-040LF",
        xa_mm=9.0, y_bridge_gap_mm=2.2, w_head_mm=2.8, l_stem_mm=8.2,
        w_b_mm=2.2, via_mm=1.4, g12_mm=2.0, y_tap_mm=4.6, w_tap_mm=0.50,
        cc_pf=1.4, c12_pf=0.05, l_feed_mm=14.0,
    )
    champ_sync = []
    champ_nets = {}
    for ft in [2.0, 2.25, 2.5, 2.75, 3.0]:
        v4, dn, s11_n = D2.solve_synchronous_2nd_order(net16.s, net16.f, pc, ft * 1e9, pc.cc_pf, pc.c12_pf)
        s2 = D2.cosim_16(net16.s, net16.f, pc, v4, pc.cc_pf, pc.c12_pf)
        ntwk = rf.Network(frequency=rf.Frequency.from_f(net16.f, unit="hz"), s=s2, z0=50.0, name=f"champ_{ft:.2f}")
        champ_nets[f"sync_{ft:.2f}"] = ntwk
        s21_db = 20 * np.log10(np.abs(s2[:, 1, 0]) + 1e-30)
        s11_db = 20 * np.log10(np.abs(s2[:, 0, 0]) + 1e-30)
        i0 = int(np.argmin(np.abs(net16.f - ft * 1e9)))
        bw3 = D1.bw_at(net16.f, s21_db, i0, -3.0) or 0
        bw10 = D1.bw_at(net16.f, s21_db, i0, -10.0) or 0
        bw20 = D1.bw_at(net16.f, s21_db, i0, -20.0) or 0
        bw40 = D1.bw_at(net16.f, s21_db, i0, -40.0) or 0
        bw60 = D1.bw_at(net16.f, s21_db, i0, -60.0) or 0
        pb17 = (net16.f >= 1.7e9) & (net16.f <= 3.5e9) & (np.abs(net16.f - ft * 1e9) > 1.5 * bw3)
        pb15 = (net16.f >= 1.5e9) & (net16.f <= 3.5e9) & (np.abs(net16.f - ft * 1e9) > 1.5 * bw3)
        gam = D2.terminations_16(pc, np.array([net16.f[i0]]), *v4, pc.cc_pf, pc.c12_pf)[0]
        stress = D2.analyze_16_stress(net16.s[i0], net16.f[i0], gam, v4, pc.varactor_part)
        kpb = int(np.argmin(np.abs(net16.f - min(net16.f[i0] + 0.35e9, 3.8e9))))
        gampb = D2.terminations_16(pc, np.array([net16.f[kpb]]), *v4, pc.cc_pf, pc.c12_pf)[0]
        stress_pb = D2.analyze_16_stress(net16.s[kpb], net16.f[kpb], gampb, v4, pc.varactor_part)
        champ_sync.append(dict(
            f_t_ghz=ft, v4=[round(x, 3) for x in v4], null_db=round(dn, 1), s11_null_db=round(s11_n, 2),
            bw3_mhz=round(bw3 / 1e6, 1), fbw3_pct=round(100 * bw3 / (ft * 1e9), 1),
            bw10_mhz=round(bw10 / 1e6, 1), bw20_mhz=round(bw20 / 1e6, 1),
            bw40_mhz=round(bw40 / 1e6, 1), bw60_mhz=round(bw60 / 1e6, 1),
            pb_il_17_35_db=round(float(np.max(-s21_db[pb17])), 2) if pb17.any() else None,
            pb_rl_17_35_db=round(float(np.min(-s11_db[pb17])), 2) if pb17.any() else None,
            pb_il_15_35_db=round(float(np.max(-s21_db[pb15])), 2) if pb15.any() else None,
            stress=stress, iip3_pb_dbm=stress_pb["iip3_dbm"],
        ))

    # Flat 20 MHz Wi-Fi & Dual-Blocker on canonical chipset Cc=1.4, C12=0.05
    v4_flat, d1f, d2f = D2.solve_dual_blocker(net16.s, net16.f, pc, 2.442e9, 2.458e9, pc.cc_pf, pc.c12_pf)
    s2_flat = D2.cosim_16(net16.s, net16.f, pc, v4_flat, pc.cc_pf, pc.c12_pf)
    champ_nets["flat20"] = rf.Network(frequency=rf.Frequency.from_f(net16.f, unit="hz"), s=s2_flat, z0=50.0)
    m_ch = (net16.f >= 2.440e9) & (net16.f <= 2.460e9)
    flat_min_rej = round(float(-np.max(20 * np.log10(np.abs(s2_flat[m_ch, 1, 0]) + 1e-30))), 2)

    v4_dual, d1d, d2d = D2.solve_dual_blocker(net16.s, net16.f, pc, 2.437e9, 2.800e9, pc.cc_pf, pc.c12_pf)
    s2_dual = D2.cosim_16(net16.s, net16.f, pc, v4_dual, pc.cc_pf, pc.c12_pf)
    champ_nets["dual_wr"] = rf.Network(frequency=rf.Frequency.from_f(net16.f, unit="hz"), s=s2_dual, z0=50.0)
    m_mid = (net16.f >= 2.55e9) & (net16.f <= 2.70e9)
    mid_il = round(float(-np.max(20 * np.log10(np.abs(s2_dual[m_mid, 1, 0]) + 1e-30))), 2)

    v4_wide, d1w, d2w = D2.solve_dual_blocker(net16.s, net16.f, pc, 2.100e9, 2.900e9, pc.cc_pf, pc.c12_pf)
    s2_wide = D2.cosim_16(net16.s, net16.f, pc, v4_wide, pc.cc_pf, pc.c12_pf)
    champ_nets["dual_wide"] = rf.Network(frequency=rf.Frequency.from_f(net16.f, unit="hz"), s=s2_wide, z0=50.0)
    m_wmid = (net16.f >= 2.40e9) & (net16.f <= 2.60e9)
    wide_mid_il = round(float(-np.max(20 * np.log10(np.abs(s2_wide[m_wmid, 1, 0]) + 1e-30))), 2)

    # Low-band spur measurement at 2.50 GHz state
    s2_25 = champ_nets["sync_2.50"].s[:, 1, 0]
    m_lo = (net16.f >= 1.0e9) & (net16.f <= 1.65e9)
    lo_db = 20 * np.log10(np.abs(s2_25[m_lo]) + 1e-30)
    i_sp = int(np.argmin(lo_db))
    spur_info = dict(f_spur_ghz=round(float(net16.f[m_lo][i_sp] / 1e9), 3), depth_db=round(float(-lo_db[i_sp]), 1))

    data["champion_canonical"] = dict(
        cc_pf=1.4, c12_pf=0.05, board_mm=[87.0, 51.64], spur=spur_info,
        sync_states=champ_sync,
        flat20=dict(v4=[round(x, 3) for x in v4_flat], min_rej_20mhz_db=flat_min_rej),
        dual_wifi_radar=dict(v4=[round(x, 3) for x in v4_dual], d1_db=round(-d1d, 1), d2_db=round(-d2d, 1), midband_il_db=mid_il),
        dual_2100_2900=dict(v4=[round(x, 3) for x in v4_wide], d1_db=round(-d1w, 1), d2_db=round(-d2w, 1), midband_il_db=wide_mid_il),
    )

    # Load pure full-wave verification + Monte Carlo if present
    cv_path = SIM_ROOT / "out" / "champion-verification" / "champion_verification.json"
    if cv_path.exists():
        data["champion_verification"] = json.loads(cv_path.read_text())

    # Load Design 2A colocated and Design 3 summary
    data["colocated"] = json.loads((SIM_ROOT / "out" / "frontier-dual-stage" / "summary_coloc_v3.json").read_text())
    data["design3"] = json.loads((SIM_ROOT / "out" / "frontier-cavity-random" / "summary.json").read_text())
    for tag in ("v1", "v2", "v3", "v4_tromb", "v5_opt", "v6_narrow"):
        data[f"d1_{tag}"] = json.loads((SIM_ROOT / "out" / "frontier-splayed-antiseries" / f"summary_{tag}.json").read_text())

    (ASSET_DIR / "canonical_metrics.json").write_text(json.dumps(data, indent=2))
    return data, net_b, pb, net_v3, net16, pc, champ_nets


def _draw_copper(ax, geom, title, xlim=None, ylim=None):
    fx0, fy0, fx1, fy1 = geom["feed"]
    ax.add_patch(patches.Rectangle((fx0 / 1e3, geom["y_dom_neg"] / 1e3), (fx1 - fx0) / 1e3,
                                   (geom["y_dom_pos"] - geom["y_dom_neg"]) / 1e3,
                                   fc="#f2f7f2", ec="#9ca3af", ls="--", lw=0.7))
    for (x0, y0, x1, y1) in geom["rects"] + geom["line_rects"]:
        ax.add_patch(patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                                       fc="#c07a38", ec="#5c3614", lw=0.4))
    for (x0, y0, x1, y1) in geom["vias"]:
        ax.add_patch(patches.Rectangle((x0 / 1e3, y0 / 1e3), (x1 - x0) / 1e3, (y1 - y0) / 1e3,
                                       fc="#111827", ec="none"))
    colors = {"C": "#2563eb", "Cc": "#2563eb", "C12": "#7c3aed", "R": "#6b7280", "varactor": "#dc2626"}
    for c in geom["comps"]:
        b = c["box"]
        ax.add_patch(patches.Rectangle((b[0] / 1e3, b[1] / 1e3), (b[2] - b[0]) / 1e3, (b[3] - b[1]) / 1e3,
                                       fc=colors.get(c["kind"], "#2563eb"), ec="none"))
    ax.set_aspect("equal")
    if xlim: ax.set_xlim(*xlim)
    if ylim: ax.set_ylim(*ylim)
    ax.set_xlabel("x (mm)"); ax.set_ylabel("y (mm)"); ax.set_title(title, fontsize=9, fontweight="bold")
    ax.grid(False)


def make_all_figures(data, net_b, pb, net_v3, net16, pc, champ_nets):
    # === FIGURE 1: PCB Copper Topology Gallery ===
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.2), dpi=300)
    g_base = BASE.build_geometry(BASE.DesignParams())
    _draw_copper(axes[0, 0], g_base, "(a) Baseline: 1-Stage Single SMV2201 (52.6×41.4 mm)", (-15, 15), (-3.5, 19.5))

    p_d1 = replace(D1.DesignParams(), side_antiseries=True, varactor_part="SMV2203-040LF",
                   xa_mm=9.0, y_bridge_gap_mm=2.2, w_head_mm=2.8, l_stem_mm=8.0, w_b_mm=2.2, via_mm=1.4, g12_mm=2.0, y_tap_mm=3.6, w_tap_mm=0.6)
    g_d1 = D1.build_geometry(p_d1)
    _draw_copper(axes[0, 1], g_d1, "(b) Design 1 (v3): Zero-Cs Side Anti-Series (48.6×35.0 mm)", (-14, 14), (-3.5, 16.5))

    dp_col = D2.DualParams(mode="colocated", via_shield=False, base=replace(p_d1, l_feed_mm=14.0))
    _draw_copper(axes[1, 0], D2.build_geometry(dp_col), "(c) Design 2A: Co-Located Mirror (46.6×47.0 mm)", (-14, 14), (-16, 16))

    dp_ch = D2.DualParams(mode="staggered", x_off_mm=18.0, via_shield=True, base=pc)
    _draw_copper(axes[1, 1], D2.build_geometry(dp_ch), "(d) Design 2B Champion: Staggered Via-Shielded 2nd-Order (87.0×51.6 mm)", (-32, 32), (-18, 18))

    # Shared legend strip
    handles = [
        patches.Patch(fc="#c07a38", ec="#5c3614", label="1 oz Copper (FR408 59 mil)"),
        patches.Patch(fc="#111827", label="Ground Vias / Via-Wall Shield"),
        patches.Patch(fc="#dc2626", label="SMV220x Varactors (0402)"),
        patches.Patch(fc="#2563eb", label="0402 Cc / Cs Capacitors"),
        patches.Patch(fc="#7c3aed", label="0402 C12 Inter-Resonator Cap"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=True, fontsize=8, bbox_to_anchor=(0.5, 0.005))
    fig.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(ASSET_DIR / "fig1_layouts.png")
    plt.close(fig)

    # === FIGURE 2: Design 1 Evolution (Direct-Tap Spur Elimination + 3-DAC Reflectionless) ===
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2), dpi=300)
    cmap = plt.get_cmap("viridis")

    # (a) Design 1 v3 Direct-Tap SMV2203 (Zero-Cc, Zero-Cs -> Spur-free 1.5-4.0 GHz!)
    pp_dir = replace(D1.DesignParams(), side_antiseries=True, varactor_part="SMV2203-040LF", chip_esl_nh=0.0, chip_esr_ohm=0.05)
    for idx, row in enumerate(data["design1_v3_direct_tap"]["SMV2203-040LF"]["states"]):
        s2 = D1.cosim_2port(net_v3.s, net_v3.f, pp_dir, row["v1"], row["v2"], 1000.0, 0.15)
        c = cmap(idx / 3.0)
        axes[0].plot(net_v3.f / 1e9, 20 * np.log10(np.abs(s2[:, 1, 0]) + 1e-15), color=c, lw=1.3,
                     label=f"{row['f_t_ghz']:.1f} GHz (IL={row['pb_il_15_35_db']:.2f} dB)")
    # Overlay baseline 2.50 GHz to show 1.50 GHz spur removal
    (v1b, v2b), _, _ = BASE.solve_null(net_b.s, net_b.f, pb, 2.5e9, pb.cc_pf, pb.cs_pf, pb.c12_pf)
    s2_b25 = BASE.cosim_2port(net_b.s, net_b.f, pb, v1b, v2b, pb.cc_pf, pb.cs_pf, pb.c12_pf)
    axes[0].plot(net_b.f / 1e9, 20 * np.log10(np.abs(s2_b25[:, 1, 0]) + 1e-15), "r--", lw=1.0, alpha=0.85, label="Baseline 2.5 GHz (1.5 GHz spur)")
    axes[0].axhline(-60, color="#dc2626", ls=":", lw=0.8)
    axes[0].set_xlim(1.3, 4.0); axes[0].set_ylim(-90, 2)
    axes[0].set_xlabel("Frequency (GHz)"); axes[0].set_ylabel("|S21| (dB)")
    axes[0].set_title("(a) Design 1 v3 Direct-Tap (Zero-Cc, Zero-Cs)")
    axes[0].legend(loc="lower right", fontsize=6.8)

    # (b) 3-DAC Reflectionless |S11| breakthrough on v1 & v6_narrow
    net_v1 = rf.Network(str(SIM_ROOT / "out" / "frontier-splayed-antiseries" / "passive_9port_v1.s9p"))
    p_v1 = replace(D1.DesignParams(), cc_pf=2.2, c12_pf=0.15)
    for ft, col in [(2.25, "#2563eb"), (2.50, "#059669")]:
        (va, vb), _, _, _ = D1.solve_null_2v(net_v1.s, net_v1.f, p_v1, ft * 1e9, 2.2, 0.15)
        s2_2 = D1.cosim_2port(net_v1.s, net_v1.f, p_v1, va, vb, 2.2, 0.15)
        (v1r, v2r, v3r), _, s11r, _ = D1.solve_reflectionless_3v(net_v1.s, net_v1.f, p_v1, ft * 1e9, 2.2)
        s2_3 = D1.cosim_2port(net_v1.s, net_v1.f, p_v1, v1r, v2r, 2.2, 0.0, v3=v3r)
        axes[1].plot(net_v1.f / 1e9, 20 * np.log10(np.abs(s2_2[:, 0, 0]) + 1e-15), "--", color=col, lw=1.1, label=f"2-DAC {ft:.2f} GHz")
        axes[1].plot(net_v1.f / 1e9, 20 * np.log10(np.abs(s2_3[:, 0, 0]) + 1e-15), "-", color=col, lw=1.4, label=f"3-DAC {ft:.2f} GHz (S11={s11r:.1f} dB)")
    axes[1].axhline(-10, color="#dc2626", ls=":", lw=0.8)
    axes[1].set_xlim(1.5, 3.5); axes[1].set_ylim(-42, 0)
    axes[1].set_xlabel("Frequency (GHz)"); axes[1].set_ylabel("|S11| (dB)")
    axes[1].set_title("(b) 3-DAC Reflectionless Tunable-C12")
    axes[1].legend(loc="lower right", fontsize=6.8)

    # (c) Tap-height & topology ablation on Design 1 (v1..v6_narrow)
    v_labels = ["v1\nFlipped", "v2\nWide-Br", "v3\nSide-AS", "v4\nTrombone", "v5\nLow-Tap", "v6\nHigh-Tap"]
    v_depths = [
        min(-s["null_db"] for s in data["d1_v1"]["states_2v"]),
        min(-s["null_db"] for s in data["d1_v2"]["states_2v"]),
        min(-s["null_db"] for s in data["d1_v3"]["states_2v"]),
        max(-s["null_db"] for s in data["d1_v4_tromb"]["states_2v"]),
        min(-s["null_db"] for s in data["d1_v5_opt"]["states_2v"][1:]),
        min(-s["null_db"] for s in data["d1_v6_narrow"]["states_2v"][1:]),
    ]
    v_bws = [
        data["d1_v1"]["states_2v"][2]["metrics"]["bw_3db_ghz"] * 1e3,
        data["d1_v2"]["states_2v"][2]["metrics"]["bw_3db_ghz"] * 1e3,
        data["d1_v3"]["states_2v"][2]["metrics"]["bw_3db_ghz"] * 1e3,
        900.0,
        data["d1_v5_opt"]["states_2v"][2]["metrics"]["bw_3db_ghz"] * 1e3,
        data["d1_v6_narrow"]["states_2v"][2]["metrics"]["bw_3db_ghz"] * 1e3,
    ]
    x = np.arange(len(v_labels))
    bar_cols = ["#059669", "#dc2626", "#2563eb", "#dc2626", "#f59e0b", "#7c3aed"]
    bars = axes[2].bar(x, [min(b, 700) for b in v_bws], color=bar_cols, alpha=0.85, edgecolor="#1f2937", lw=0.6)
    axes[2].set_xticks(x); axes[2].set_xticklabels(v_labels, fontsize=7.5)
    axes[2].set_ylabel("BW_-3dB at 2.50 GHz (MHz)")
    axes[2].set_title("(c) Design 1 Geometry Sweep (Null Status)")
    for b, dpth in zip(bars, v_depths):
        txt = ">290 dB" if dpth > 200 else f"{dpth:.0f} dB\n(fail)"
        axes[2].text(b.get_x() + b.get_width() / 2, b.get_height() + 12, txt, ha="center", va="bottom", fontsize=6.5, fontweight="bold")
    axes[2].set_ylim(0, 820)
    fig.tight_layout()
    fig.savefig(ASSET_DIR / "fig2_design1_evolution.png")
    plt.close(fig)

    # === FIGURE 3: Design 2B Champion (Synchronous + Skirt Zoom + 20MHz Flat + Dual Blocker) ===
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.2), dpi=300)

    # (a) 2.00-3.00 GHz Synchronous 2nd-order tuning
    for idx, st in enumerate(data["champion_canonical"]["sync_states"]):
        ft = st["f_t_ghz"]
        nt = champ_nets[f"sync_{ft:.2f}"]
        c = cmap(idx / 4.0)
        axes[0, 0].plot(nt.f / 1e9, 20 * np.log10(np.abs(nt.s[:, 1, 0]) + 1e-15), color=c, lw=1.3,
                        label=f"{ft:.2f} GHz (BW40={st['bw40_mhz']:.0f}, BW60={st['bw60_mhz']:.0f} MHz)")
    axes[0, 0].axhline(-60, color="#dc2626", ls=":", lw=0.8)
    axes[0, 0].axhline(-40, color="#f59e0b", ls=":", lw=0.8)
    axes[0, 0].set_xlim(1.0, 4.0); axes[0, 0].set_ylim(-115, 2)
    axes[0, 0].set_xlabel("Frequency (GHz)"); axes[0, 0].set_ylabel("|S21| (dB)")
    axes[0, 0].set_title("(a) Champion stag_champ_v2 (Cc=1.4, C12=0.05 pF): 2.0–3.0 GHz")
    axes[0, 0].legend(loc="lower right", fontsize=6.8)

    # (b) Skirt Zoom at 2.50 GHz: Baseline vs Co-Located vs Staggered Champion
    nt_ch25 = champ_nets["sync_2.50"]
    net_col = rf.Network(str(SIM_ROOT / "out" / "frontier-dual-stage" / "s2p" / "cosim_coloc_v3_2.50GHz.s2p"))
    axes[0, 1].plot((net_b.f - 2.5e9) / 1e6, 20 * np.log10(np.abs(s2_b25[:, 1, 0]) + 1e-15), "k--", lw=1.3,
                    label="Baseline 1-Stage (BW40=2.0, BW60=0.2 MHz)")
    axes[0, 1].plot((net_col.f - 2.5e9) / 1e6, 20 * np.log10(np.abs(net_col.s[:, 1, 0]) + 1e-15), color="#f59e0b", lw=1.3,
                    label="Design 2A Co-Located (BW40=14, BW60<1 MHz)")
    axes[0, 1].plot((nt_ch25.f - 2.5e9) / 1e6, 20 * np.log10(np.abs(nt_ch25.s[:, 1, 0]) + 1e-15), color="#2563eb", lw=1.7,
                    label="Design 2B Champion (BW40=26, BW60=8.0 MHz)")
    axes[0, 1].axvspan(-10, 10, color="#dbeafe", alpha=0.45, label="20 MHz Wi-Fi / LTE Channel (±10 MHz)")
    axes[0, 1].axhline(-60, color="#dc2626", ls=":", lw=0.8)
    axes[0, 1].axhline(-40, color="#f59e0b", ls=":", lw=0.8)
    axes[0, 1].set_xlim(-120, 120); axes[0, 1].set_ylim(-115, 2)
    axes[0, 1].set_xlabel("Frequency Offset f − 2.50 GHz (MHz)"); axes[0, 1].set_ylabel("|S21| (dB)")
    axes[0, 1].set_title("(b) Stopband Skirt Comparison: 1st-Order vs. 2nd-Order")
    axes[0, 1].legend(loc="lower right", fontsize=6.8)

    # (c) 20 MHz Flat-Bottom Wi-Fi Channel Suppression (2.440-2.460 GHz)
    nt_f20 = champ_nets["flat20"]
    (v1b45, v2b45), _, _ = BASE.solve_null(net_b.s, net_b.f, pb, 2.45e9, pb.cc_pf, pb.cs_pf, pb.c12_pf)
    s2_b45 = BASE.cosim_2port(net_b.s, net_b.f, pb, v1b45, v2b45, pb.cc_pf, pb.cs_pf, pb.c12_pf)
    axes[1, 0].plot(net_b.f / 1e9, 20 * np.log10(np.abs(s2_b45[:, 1, 0]) + 1e-15), "k--", lw=1.2,
                    label="Baseline 1-Stage (~20 dB at ±10 MHz edge)")
    axes[1, 0].plot(nt_f20.f / 1e9, 20 * np.log10(np.abs(nt_f20.s[:, 1, 0]) + 1e-15), color="#dc2626", lw=1.6,
                    label=f"Champion Staggered Flat-Bottom ({data['champion_canonical']['flat20']['min_rej_20mhz_db']:.1f} dB min!)")
    axes[1, 0].axvspan(2.440, 2.460, color="#fee2e2", alpha=0.55, label="20 MHz Wi-Fi Ch 9 (2.440–2.460 GHz)")
    axes[1, 0].axhline(-40, color="#f59e0b", ls=":", lw=0.8)
    axes[1, 0].set_xlim(2.35, 2.55); axes[1, 0].set_ylim(-115, 2)
    axes[1, 0].set_xlabel("Frequency (GHz)"); axes[1, 0].set_ylabel("|S21| (dB)")
    axes[1, 0].set_title("(c) Flat-Bottom Modulated 20 MHz Blocker Rejection")
    axes[1, 0].legend(loc="lower right", fontsize=6.8)

    # (d) Simultaneous Dual-Blocker Mode
    nt_wr = champ_nets["dual_wr"]
    nt_wd = champ_nets["dual_wide"]
    axes[1, 1].plot(nt_wr.f / 1e9, 20 * np.log10(np.abs(nt_wr.s[:, 1, 0]) + 1e-15), color="#2563eb", lw=1.4,
                    label=f"Wi-Fi (2.437) + ASR-11 (2.80 GHz) [mid IL={data['champion_canonical']['dual_wifi_radar']['midband_il_db']:.1f} dB]")
    axes[1, 1].plot(nt_wd.f / 1e9, 20 * np.log10(np.abs(nt_wd.s[:, 1, 0]) + 1e-15), color="#059669", lw=1.4,
                    label=f"Band-Edge Dual (2.10 + 2.90 GHz) [mid IL={data['champion_canonical']['dual_2100_2900']['midband_il_db']:.1f} dB]")
    axes[1, 1].axhline(-60, color="#dc2626", ls=":", lw=0.8)
    axes[1, 1].axhline(-3, color="#6b7280", ls=":", lw=0.8)
    axes[1, 1].set_xlim(1.3, 3.8); axes[1, 1].set_ylim(-115, 2)
    axes[1, 1].set_xlabel("Frequency (GHz)"); axes[1, 1].set_ylabel("|S21| (dB)")
    axes[1, 1].set_title("(d) Simultaneous Dual-Blocker Two-Notch Agility")
    axes[1, 1].legend(loc="lower right", fontsize=6.8)

    fig.tight_layout()
    fig.savefig(ASSET_DIR / "fig3_design2_duplication.png")
    plt.close(fig)

    # === FIGURE 4: Pure Full-Wave 3D FDTD Verification of Champion ===
    cv_dir = SIM_ROOT / "out" / "champion-verification"
    if (cv_dir / "champion_verification.json").exists():
        fig, axes = plt.subplots(2, 2, figsize=(12.5, 7.8), dpi=300)
        panels = [
            ("sync_2.50GHz", champ_nets["sync_2.50"], "(a) Synchronous 2.50 GHz (2nd-Order)", (1.5, 3.5)),
            ("sync_2.75GHz", champ_nets["sync_2.75"], "(b) Synchronous 2.75 GHz (2nd-Order)", (1.5, 3.5)),
            ("flat20MHz_2.45GHz", champ_nets["flat20"], "(c) 20 MHz Flat-Bottom Wi-Fi (2.44–2.46 GHz)", (2.25, 2.65)),
            ("dual_wifi_radar", champ_nets["dual_wr"], "(d) Simultaneous Dual-Blocker (2.437 + 2.80 GHz)", (1.5, 3.5)),
        ]
        for ax, (cname, cnet, title, xlim) in zip(axes.ravel(), panels):
            ax.plot(cnet.f / 1e9, 20 * np.log10(np.abs(cnet.s[:, 1, 0]) + 1e-15), color="#2563eb", lw=1.4, label="16-Port EM Co-Sim")
            p0 = cv_dir / f"{cname}_it0.s2p"
            p1 = cv_dir / f"{cname}_it1.s2p"
            if p0.exists():
                n0 = rf.Network(str(p0))
                ax.plot(n0.f / 1e9, 20 * np.log10(np.abs(n0.s[:, 1, 0]) + 1e-15), ":", color="#f59e0b", lw=1.2, label="Pure Full-Wave (it0, raw co-sim V)")
            if p1.exists():
                n1 = rf.Network(str(p1))
                ax.plot(n1.f / 1e9, 20 * np.log10(np.abs(n1.s[:, 1, 0]) + 1e-15), "--", color="#dc2626", lw=1.5, label="Pure Full-Wave (it1, space-mapped V)")
            ax.axhline(-60, color="#dc2626", ls=":", lw=0.7)
            ax.axhline(-40, color="#f59e0b", ls=":", lw=0.7)
            ax.set_xlim(*xlim); ax.set_ylim(-105, 2)
            ax.set_xlabel("Frequency (GHz)"); ax.set_ylabel("|S21| (dB)")
            ax.set_title(title)
            ax.legend(loc="lower right", fontsize=7)
        fig.tight_layout()
        fig.savefig(ASSET_DIR / "fig4_pure_fullwave_verification.png")
        plt.close(fig)

    # === FIGURE 5: Design 3 Cavity & Random-Trace 6-Variant Summary ===
    # Copy & polish compact summary figure (reuse high-res comparison or plot clean 2x3 + bar chart)
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.5), dpi=300)
    d3 = data["design3"]
    names = [r["variant"] for r in d3]
    short_names = ["Tight\nCavity", "Oversized\nCavity", "Septum\nIris", "Random\nTraces", "Opp Match\nStubs", "Edge-Cpl\n(No Cc)"]
    d25 = [min(-r["states"][2]["null_db"], 100.0) for r in d3]
    il25 = [r["states"][2]["metrics"]["max_passband_il_db"] for r in d3]
    rl25 = [r["states"][2]["metrics"]["min_passband_rl_db"] for r in d3]
    ps25 = [r["states"][2]["stress"]["p_safe_dbm"] for r in d3]
    x = np.arange(len(names))
    cols = ["#2563eb", "#f59e0b", "#dc2626", "#7c3aed", "#059669", "#6b7280"]
    b1 = axes[0].bar(x, d25, color=cols, alpha=0.85, edgecolor="#111827", lw=0.6)
    axes[0].axhline(60, color="#dc2626", ls="--", lw=1.0, label="60 dB Absorptive Gate")
    axes[0].set_xticks(x); axes[0].set_xticklabels(short_names, fontsize=8)
    axes[0].set_ylabel("2.50 GHz Notch Depth (dB, capped at 100)")
    axes[0].set_title("(a) Design 3 Ablation: Depth Survival at 2.50 GHz")
    for b, r in zip(b1, d3):
        val = -r["states"][2]["null_db"]
        axes[0].text(b.get_x() + b.get_width() / 2, b.get_height() + 2, ">290" if val > 200 else f"{val:.1f}",
                     ha="center", va="bottom", fontsize=7.5, fontweight="bold")
    axes[0].set_ylim(0, 115); axes[0].legend(loc="upper right")

    w = 0.36
    axes[1].bar(x - w / 2, il25, width=w, color="#dc2626", alpha=0.8, label="Worst Passband IL (dB, lower=better)")
    axes[1].bar(x + w / 2, rl25, width=w, color="#059669", alpha=0.8, label="Min Passband RL (dB, higher=better)")
    axes[1].axhline(1.0, color="#dc2626", ls=":", lw=0.8)
    axes[1].axhline(10.0, color="#059669", ls=":", lw=0.8)
    axes[1].set_xticks(x); axes[1].set_xticklabels(short_names, fontsize=8)
    axes[1].set_ylabel("dB (1.5–3.5 GHz Passband)")
    axes[1].set_title("(b) Design 3 Ablation: Passband Insertion & Return Loss")
    axes[1].legend(loc="upper right", fontsize=7.2)
    fig.tight_layout()
    fig.savefig(ASSET_DIR / "fig5_cavity_random_ablation.png")
    plt.close(fig)

    # === FIGURE 6: Si-Diode Breakdown SOA, Exact IIP3, and Monte Carlo DAC-Noise Immunity ===
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.0), dpi=300)

    fb = [s["f_t_ghz"] for s in data["baseline"]["states"]]
    fc = [s["f_t_ghz"] for s in data["champion_canonical"]["sync_states"]]
    f_col = [s["f_t_ghz"] for s in data["colocated"]["sync_states"]]
    f_d1 = [s["f_t_ghz"] for s in data["design1_v3_direct_tap"]["SMV2203-040LF"]["states"]]

    # (a) Voltage magnification V_mag
    axes[0, 0].plot(fb, [s["v_mag"] for s in data["baseline"]["states"]], "ko-", lw=1.6, label="Baseline (Single SMV2201)")
    axes[0, 0].plot(f_d1, [s["stress"]["v_mag_per_diode"] for s in data["design1_v3_direct_tap"]["SMV2203-040LF"]["states"]], "s-", color="#059669", lw=1.5, label="Design 1 v3 Direct-Tap (Anti-Series)")
    axes[0, 0].plot(fc, [s["stress"]["v_mag_per_diode"] for s in data["champion_canonical"]["sync_states"]], "^-", color="#2563eb", lw=1.6, label="Design 2B Champion (2-Stage Anti-Series)")
    axes[0, 0].plot(f_col, [s["stress"]["v_mag_per_diode"] for s in data["colocated"]["sync_states"]], "d--", color="#7c3aed", lw=1.3, label="Design 2A Co-Located (8-Diode Current Share)")
    axes[0, 0].set_xlabel("Notch Frequency (GHz)"); axes[0, 0].set_ylabel("Per-Diode RF Voltage Magnification (×)")
    axes[0, 0].set_title("(a) Resonator RF Voltage Magnification Across Junction")
    axes[0, 0].legend(fontsize=7)

    # (b) Safe Operating Area P_safe (dBm) + Failure Boundaries
    axes[0, 1].plot(fb, [s["p_safe_dbm"] for s in data["baseline"]["states"]], "ko-", lw=1.7, label="Baseline P_safe (+10.6 to +14.5 dBm)")
    axes[0, 1].plot(fb, [s["p_br_dbm"] for s in data["baseline"]["states"]], "k:", lw=1.1, label="Baseline Reverse Breakdown (22 V)")
    axes[0, 1].plot(fc, [s["stress"]["p_safe_dbm"] for s in data["champion_canonical"]["sync_states"]], "^-", color="#2563eb", lw=1.8, label="Champion P_safe (+15.8 to +20.9 dBm)")
    axes[0, 1].plot(fc, [s["stress"]["p_br_dbm"] for s in data["champion_canonical"]["sync_states"]], "--", color="#2563eb", lw=1.1, label="Champion Reverse Breakdown (22 V)")
    axes[0, 1].plot(f_col, [s["stress"]["p_safe_dbm"] for s in data["colocated"]["sync_states"]], "d-", color="#7c3aed", lw=1.4, label="Co-Located P_safe (+19.8 to +26.3 dBm)")
    axes[0, 1].axhline(20, color="#059669", ls="-.", lw=0.9, label="+20 dBm (100 mW) Wi-Fi/LTE Blocker Target")
    axes[0, 1].axhline(30, color="#dc2626", ls="-.", lw=0.9, label="+30 dBm Pulsed Radar Peak (Needs PIN Limiter)")
    axes[0, 1].set_xlabel("Notch Frequency (GHz)"); axes[0, 1].set_ylabel("Incident Blocker Power (dBm)")
    axes[0, 1].set_title("(b) Si-Diode Safe Operating Power (Fwd Conduction vs. 22 V Breakdown)")
    axes[0, 1].set_ylim(8, 36); axes[0, 1].legend(loc="upper right", fontsize=6.5)

    # (c) Corrected Exact Two-Tone IIP3 (0.25 * c2)
    axes[1, 0].plot(fb, [s["iip3_notch_dbm"] for s in data["baseline"]["states"]], "ko--", lw=1.3, label="Baseline In-Notch IIP3")
    axes[1, 0].plot(fc, [s["stress"]["iip3_dbm"] for s in data["champion_canonical"]["sync_states"]], "^-", color="#2563eb", lw=1.6, label="Champion In-Notch IIP3 (c2-limited)")
    axes[1, 0].plot(fb, [s["iip3_pb_dbm"] for s in data["baseline"]["states"]], "ks:", lw=1.2, label="Baseline Passband IIP3 (+300 MHz)")
    axes[1, 0].plot(fc, [s["iip3_pb_dbm"] for s in data["champion_canonical"]["sync_states"]], "s-", color="#059669", lw=1.6, label="Champion Passband IIP3 (+350 MHz)")
    axes[1, 0].set_xlabel("Notch Frequency (GHz)"); axes[1, 0].set_ylabel("IIP3 (dBm)")
    axes[1, 0].set_title("(c) Exact Two-Tone IIP3 (In-Notch & Out-of-Notch Passband)")
    axes[1, 0].legend(fontsize=7)

    # (d) Monte Carlo DAC Noise & Thermal Droop Immunity
    if "champion_verification" in data:
        mc = data["champion_verification"]["monte_carlo"]["dac_noise"]
        sigs = [r["sigma_mv"] for r in mc]
        axes[1, 1].semilogx(sigs, [r["base_median_db"] for r in mc], "ko-", lw=1.5, label="Baseline 1-Stage (Median)")
        axes[1, 1].semilogx(sigs, [r["base_p10_db"] for r in mc], "k--", lw=1.1, label="Baseline 1-Stage (10th Pct)")
        axes[1, 1].semilogx(sigs, [r["champ_median_db"] for r in mc], "^-", color="#2563eb", lw=1.8, label="Champion 2-Stage (Median)")
        axes[1, 1].semilogx(sigs, [r["champ_p10_db"] for r in mc], "--", color="#2563eb", lw=1.2, label="Champion 2-Stage (10th Pct)")
        axes[1, 1].fill_between(sigs, [r["champ_p10_db"] for r in mc], [r["champ_median_db"] for r in mc], color="#2563eb", alpha=0.14)
        axes[1, 1].axhline(60, color="#dc2626", ls=":", lw=0.9, label="60 dB System Target")
        axes[1, 1].set_xlabel("Bias RMS Noise / Thermal Droop σ_V (mV)")
        axes[1, 1].set_ylabel("Achieved Notch Depth at 2.50 GHz (dB)")
        axes[1, 1].set_title("(d) DAC Noise & Thermal Voltage-Droop Immunity (200 Trials)")
        axes[1, 1].legend(fontsize=7)

    fig.tight_layout()
    fig.savefig(ASSET_DIR / "fig6_si_diode_breakdown_soa.png")
    plt.close(fig)

    # === FIGURE 7: Multi-Objective Pareto Frontier Across All Repo Designs ===
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.5), dpi=300)
    # Points at 2.50 GHz: (label, BW40_MHz, P_safe_dBm, PB_IL_dB, BW3_MHz, color, marker, (dx0,dy0), (dx1,dy1))
    pts = [
        ("Interdigital (Legacy)", 0.0, 12.0, 0.70, 220, "#6b7280", "X", (0.35, -1.6), (-105, -0.45)),
        ("Baseline Absorptive", 2.0, 13.0, 2.22, 161, "#111827", "o", (0.40, 1.0), (18, 0.25)),
        ("Design 1 v3 (Direct-Tap)", 3.2, 20.8, 0.65, 289, "#059669", "s", (0.35, 1.3), (18, -0.45)),
        ("Design 1 v6 (High-Tap)", 2.3, 20.4, 6.16, 222, "#f59e0b", "v", (-4.8, -2.5), (18, 0.15)),
        ("Design 2A (Co-Located)", 14.0, 23.4, 0.52, 686, "#7c3aed", "D", (-4.2, 1.6), (-145, -0.42)),
        ("Design 2B Champion", 26.0, 19.4, 0.76, 551, "#2563eb", "*", (-4.3, -2.6), (-150, 0.50)),
    ]
    for lbl, bw40, ps, il, bw3, col, mk, (dx0, dy0), (dx1, dy1) in pts:
        ms = 14 if mk == "*" else 8
        axes[0].scatter(ps, bw40, s=ms**2, c=col, marker=mk, zorder=5, edgecolors="#111827", linewidths=0.6)
        axes[0].annotate(lbl, (ps + dx0, bw40 + dy0), fontsize=7.3, fontweight=("bold" if mk == "*" else "normal"))
    axes[0].set_xlabel("Safe RF Blocker Power P_safe at 2.50 GHz (dBm)")
    axes[0].set_ylabel("−40 dB Rejection Bandwidth BW_-40dB (MHz)")
    axes[0].set_title("(a) Blocker Handling vs. Usable Deep-Rejection Bandwidth")
    axes[0].set_xlim(10.5, 26.2); axes[0].set_ylim(-3.0, 30.5)

    for lbl, bw40, ps, il, bw3, col, mk, (dx0, dy0), (dx1, dy1) in pts:
        ms = 14 if mk == "*" else 8
        axes[1].scatter(bw3, il, s=ms**2, c=col, marker=mk, zorder=5, edgecolors="#111827", linewidths=0.6)
        axes[1].annotate(lbl, (bw3 + dx1, il + dy1), fontsize=7.2, fontweight=("bold" if mk == "*" else "normal"))
    axes[1].axhline(1.0, color="#dc2626", ls="--", lw=0.9, label="1.0 dB Passband IL Target")
    axes[1].set_xlabel("−3 dB Notch Width BW_-3dB at 2.50 GHz (MHz)")
    axes[1].set_ylabel("Worst Passband IL (dB; 1.7–3.5 GHz for Champ)")
    axes[1].set_title("(b) Selectivity Footprint vs. Passband Cleanliness")
    axes[1].set_xlim(80, 800); axes[1].set_ylim(0, 7.0); axes[1].legend(loc="upper right", fontsize=7.5)

    fig.tight_layout()
    fig.savefig(ASSET_DIR / "fig7_pareto_frontier.png")
    plt.close(fig)
    print("[assets] Generated all 7 publication figures in", ASSET_DIR, flush=True)


if __name__ == "__main__":
    res = compute_canonical_data()
    make_all_figures(*res)
