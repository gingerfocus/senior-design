"""Nonlinear RF power-handling, Si-diode breakdown, forward-conduction, thermal,
and IIP3 analysis for N-port EM-extracted varactor-tuned notch filters.

Works directly with any passive N-port S-matrix (from openEMS 3D FDTD) where
ports 1..2 are the 50-ohm microstrip line ports and ports 3..N are internal
lumped-component ports (varactors + chip capacitors).

Supports both:
  - Single varactor termination (standard SMV220x SPICE model)
  - Anti-series (back-to-back, common-cathode) varactor stack termination
"""

from __future__ import annotations

import numpy as np
from constraints import get_varactor, VaractorSpec

Z0 = 50.0
V_FWD_ON = 0.65       # Si p-n junction forward turn-on threshold (V)
V_FWD_CONSERV = 0.0   # Conservative zero-bias boundary (no forward excursion)
P_THERM_MAX_W = 0.25  # Skyworks 0402 varactor max RF dissipation (~250 mW)


def varactor_single_z(spec: VaractorSpec, v_dc: float, f_hz: np.ndarray) -> np.ndarray:
    """Single SMV220x SPICE impedance: (Rs + jwLs + 1/jwCj(V)) || jwCp."""
    cj = spec.cj_pf(v_dc) * 1e-12
    w = 2.0 * np.pi * np.asarray(f_hz, dtype=float)
    zs = spec.r_s_ohm + 1j * w * spec.l_s_nh * 1e-9 + 1.0 / (1j * w * cj)
    return 1.0 / (1.0 / zs + 1j * w * spec.c_p_pf * 1e-12)


def varactor_antiseries_z(spec: VaractorSpec, v_dc: float, f_hz: np.ndarray) -> np.ndarray:
    """Anti-series (back-to-back, common-cathode) pair of identical SMV220x varactors.
    At RF (floating center cathode via 100 kOhm bias resistor), total impedance is 2 * Z_single(V_dc).
    Effective junction capacitance is Cj/2, series R is 2*Rs, series L is 2*Ls, parallel Cp is Cp/2.
    """
    return 2.0 * varactor_single_z(spec, v_dc, f_hz)


def _diode_charge(spec: VaractorSpec, v: np.ndarray) -> np.ndarray:
    """Exact depletion charge Q(v) = integral_0^v Cj(u) du for Cj(u) = Cj0 (1 + u/Vj)^(-M)."""
    cj0 = spec.c_j0_pf * 1e-12
    vj = spec.v_j_v
    m = spec.m
    # For m != 1: integral (1 + u/vj)^(-m) du = vj/(1-m) * ((1 + v/vj)^(1-m) - 1)
    return cj0 * vj / (1.0 - m) * ((1.0 + v / vj) ** (1.0 - m) - 1.0)


def _diode_v_from_q(spec: VaractorSpec, q: np.ndarray) -> np.ndarray:
    """Inverse of _diode_charge: voltage v as a function of depletion charge q."""
    cj0 = spec.c_j0_pf * 1e-12
    vj = spec.v_j_v
    m = spec.m
    base = 1.0 + (1.0 - m) * q / (cj0 * vj)
    return vj * (base ** (1.0 / (1.0 - m)) - 1.0)


def capacitance_taylor_coeffs(spec: VaractorSpec, v_dc: float, antiseries: bool = False) -> tuple[float, float, float]:
    """Return (C0, c1, c2) in C_eff(v) = C0 + c1*v + c2*v^2 around small-signal RF voltage v = 0.
    Units: C0 [F], c1 [F/V], c2 [F/V^2].
    For anti-series pair, c1 = 0 identically by odd-symmetry cancellation!
    """
    cj0 = spec.c_j0_pf * 1e-12
    vj = spec.v_j_v
    m = spec.m
    u = 1.0 + v_dc / vj
    c0 = cj0 * (u ** (-m))
    # dC/dV = -m * cj0 / vj * u^(-m-1)
    dc1 = -m * cj0 / vj * (u ** (-m - 1.0))
    # d^2C/dV^2 = m*(m+1) * cj0 / vj^2 * u^(-m-2)
    dc2 = m * (m + 1.0) * cj0 / (vj ** 2) * (u ** (-m - 2.0))
    if not antiseries:
        return float(c0), float(dc1), float(0.5 * dc2)

    # Exact analytical Taylor expansion for anti-series pair of two identical varactors:
    # For a single diode, dV/dQ = (1/C0) * ((1+V/Vj)/u)^m, giving
    #   V(Q0+q) - V_dc = r1*q + r2*q^2 + r3*q^3 + ...
    #   with r1 = 1/C0, r3 = m*(2m-1) / (6 * (Vj + V_dc)^2 * C0^3).
    # For anti-series pair, v(q) = [V(Q0+q)-V_dc] - [V(Q0-q)-V_dc] = 2*r1*q + 2*r3*q^3 + O(q^5).
    # Inverting: q(v) = (C0/2)*v - (r3*C0^4/8)*v^3 => C_eff(v) = dq/dv = C0/2 + c2_anti * v^2,
    # where c2_anti = -m*(2m-1)*C0 / (16 * (Vj + V_dc)^2). Notice c1 = 0 identically,
    # and at m = 0.5 (abrupt junction), c2_anti = 0 identically (Meyer/Buisman condition).
    c0_anti = 0.5 * c0
    c2_anti = -m * (2.0 * m - 1.0) * c0 / (16.0 * ((vj + v_dc) ** 2))
    return float(c0_anti), 0.0, float(c2_anti)


def analyze_port_rf_stress(
    S_freq: np.ndarray,
    f_hz: float,
    gam_internal: np.ndarray,
    varactor_indices_0based: list[int],
    v_dc_list: list[float],
    part: str,
    antiseries: bool = False,
) -> dict:
    """Compute exact RF voltage magnification, breakdown/forward-conduction power limits,
    thermal limit, and approximate 2-tone IIP3 at a single frequency f_hz.

    Parameters
    ----------
    S_freq : (N, N) complex passive S-matrix at f_hz (ports 0, 1 are RF I/O; 2..N-1 internal)
    f_hz : frequency in Hz
    gam_internal : (N-2,) complex reflection coefficients of internal ports 2..N-1
    varactor_indices_0based : list of 0-based port indices in S_freq that are varactors (e.g., [2, 3])
    v_dc_list : DC reverse bias voltage (V) for each varactor port
    part : Skyworks SMV220x part string
    antiseries : True if each varactor port holds a back-to-back anti-series pair
    """
    spec = get_varactor(part)
    n_int = S_freq.shape[0] - 2
    Spp = S_freq[:2, :2]
    Spi = S_freq[:2, 2:]
    Sip = S_freq[2:, :2]
    Sii = S_freq[2:, 2:]

    G = np.diag(gam_internal)
    M = np.linalg.solve(np.eye(n_int) - Sii @ G, Sip)
    S2port = Spp + Spi @ G @ M

    # Drive port 1 with 1 W incident power (a1 = sqrt(2 * 1 W) = sqrt(2))
    a_p = np.array([np.sqrt(2.0), 0.0], dtype=complex)
    b_i = M @ a_p              # waves incident ON internal loads from EM network
    a_i = gam_internal * b_i   # waves reflected FROM internal loads into EM network
    v_int_1w = np.sqrt(Z0) * (b_i + a_i)  # peak RF voltage across internal port at P_in = 1 W (+30 dBm)
    i_int_1w = (b_i - a_i) / np.sqrt(Z0)  # peak RF current into internal port at P_in = 1 W

    w = 2.0 * np.pi * f_hz
    per_diode = []
    p_max_fwd_w = np.inf
    p_max_fwd0_w = np.inf
    p_max_br_w = np.inf
    p_max_therm_w = np.inf

    # Accumulate 3rd-order nonlinear current contribution to port 2 for IIP3 estimate
    # For two equal tones at f1, f2 near f_hz with incident voltage amplitude a_tone (power P_tone = |a_tone|^2 / 2):
    # At each varactor port, nonlinear current i_nl(3rd) = j*w * (3/4) * c_eff3 * V_j^2 * V_j^*
    # where for single diode, second-order mixing through C1^2 adds to c2; for anti-series, c1 = 0!
    im3_trans_1w = 0.0 + 0.0j
    # Transimpedance from internal port current injection to output port 2 wave b2:
    # b2_inj = (Spi @ (I - G @ Sii)^-1) ... simpler: by reciprocity, transfer from internal port k
    # current source i_k to Port 2 matched load b2 when Port 1,2 are matched:
    # If port k injects delta_a_k = -Z0/2 * delta_i_k (Norton current across port k):
    # Actually: a_k = Gamma_k * b_k - (1 + Gamma_k)/2 * sqrt(Z0) * i_nl_k
    # Wait: let's derive exact b2 / i_nl_k using linear port equations:
    # V_k = sqrt(Z0)(b_k + a_k), I_k (into load) = (b_k - a_k)/sqrt(Z0) = Y_load_k V_k + i_nl_k
    # => b_k - a_k = (Z0 Y_load_k)(b_k + a_k) + sqrt(Z0) i_nl_k
    # => a_k = Gamma_k b_k - (1/(1 + Z0 Y_load_k)) sqrt(Z0) i_nl_k
    # Note: 1/(1 + Z0 Y_load_k) = (1 + Gamma_k)/2!
    # So a_i = G b_i + s_i where s_k = -0.5 * (1 + Gamma_k) * sqrt(Z0) * i_nl_k.
    # Since b_i = Sii a_i = Sii G b_i + Sii s_i => b_i = (I - Sii G)^-1 Sii s_i
    # => a_i = G b_i + s_i = (I - G Sii)^-1 s_i
    # => b_p = Spi a_i = Spi (I - G Sii)^-1 s_i.
    T_p_from_s = Spi @ np.linalg.inv(np.eye(n_int) - G @ Sii)

    for idx_port, v_dc in zip(varactor_indices_0based, v_dc_list):
        k = idx_port - 2
        v_port_1w = v_int_1w[k]
        cj = spec.cj_pf(v_dc) * 1e-12
        zs_single = spec.r_s_ohm + 1j * w * spec.l_s_nh * 1e-9 + 1.0 / (1j * w * cj)
        # Voltage across the junction capacitance of ONE diode
        div_j = (1.0 / (1j * w * cj)) / zs_single
        if antiseries:
            v_j_per_diode_1w = 0.5 * v_port_1w * div_j
            v_j_stack_1w = v_port_1w * div_j
            i_series_1w = (0.5 * v_port_1w) / zs_single
            n_diodes = 2
        else:
            v_j_per_diode_1w = v_port_1w * div_j
            v_j_stack_1w = v_j_per_diode_1w
            i_series_1w = v_port_1w / zs_single
            n_diodes = 1

        vmag = abs(v_j_per_diode_1w)
        # Incident RF voltage at Port 1 for 1 W is V_inc_pk = sqrt(2 * Z0 * 1 W) = 10.0 V
        v_mag_ratio = vmag / np.sqrt(2.0 * Z0)

        # Forward conduction limits (on a single junction):
        # V_dc - v_pk <= -V_FWD_ON  => v_pk_max = V_dc + V_FWD_ON
        v_headroom_fwd = max(0.0, v_dc + V_FWD_ON)
        v_headroom_fwd0 = max(0.0, v_dc - V_FWD_CONSERV)
        # Reverse breakdown limit:
        # V_dc + v_pk >= V_BR => v_pk_max = V_BR - V_dc
        v_headroom_br = max(0.0, spec.v_br_min_v - v_dc)

        pfwd = (v_headroom_fwd / vmag) ** 2 if vmag > 0 else np.inf
        pfwd0 = (v_headroom_fwd0 / vmag) ** 2 if vmag > 0 else np.inf
        pbr = (v_headroom_br / vmag) ** 2 if vmag > 0 else np.inf

        # Thermal limit: 0.5 * |i_series|^2 * Rs per diode <= P_THERM_MAX_W
        p_diss_1w_per_diode = 0.5 * (abs(i_series_1w) ** 2) * spec.r_s_ohm
        ptherm = P_THERM_MAX_W / p_diss_1w_per_diode if p_diss_1w_per_diode > 0 else np.inf

        p_max_fwd_w = min(p_max_fwd_w, pfwd)
        p_max_fwd0_w = min(p_max_fwd0_w, pfwd0)
        p_max_br_w = min(p_max_br_w, pbr)
        p_max_therm_w = min(p_max_therm_w, ptherm)

        # Effective 3rd-order nonlinear capacitance contribution for IM3 at f_hz
        c0, c1, c2 = capacitance_taylor_coeffs(spec, v_dc, antiseries=antiseries)
        # For anti-series, c1 = 0 so IM3 comes purely from c2 * v_stack^3 (3/4 factor in 2-tone IM3).
        # For single diode, 2nd-order harmonic mixing also contributes via c1^2 / C0 (order-of-magnitude ~ c1^2/(2*C0));
        # Wait: exact 3rd-order Taylor current of Q(v) = C0 v + (c1/2) v^2 + (c2/3) v^3 is:
        #   i_3(2f1-f2) = j*w * (c2 / 4) * 3 * V1^2 * V2^*  (since d/dt[(c2/3) v^3] -> j*w * c2 * (3/4) V^2 V^* for two equal tones!)
        # For single diode, there is ALSO an indirect 2nd-order feedback term at 2f and baseband (f1-f2) from c1:
        # At baseband (f1-f2), the DC bias resistor R_bias = 100k creates an open circuit so self-bias charge q_bb = 0
        # -> v_bb = -(c1 / (2*C0)) * |V|^2 -> adds -(c1^2 / (2*C0)) to effective cubic coefficient!
        # Exact 3rd-order Taylor charge Q(v) = C0 v + (c1/2) v^2 + (c2/3) v^3 =>
        # for two equal tones, (c2/3) * (3/4) V^3 = (1/4) * c2 * V^3 -> factor is 0.25!
        c3_eff = c2 - (0.5 * (c1 ** 2) / c0 if not antiseries else 0.0)
        i_nl_1w = 1j * w * (0.25 * c3_eff) * (abs(v_j_stack_1w) ** 2) * v_j_stack_1w
        # Scale by current divider from junction back to port terminals (div_j)
        i_port_nl_1w = i_nl_1w * div_j
        s_k = -0.5 * (1.0 + gam_internal[k]) * np.sqrt(Z0) * i_port_nl_1w
        im3_trans_1w += T_p_from_s[1, k] * s_k

        per_diode.append({
            "port": idx_port + 1,
            "v_dc": round(float(v_dc), 3),
            "v_j_pk_at_0dbm_v": round(float(vmag * np.sqrt(1e-3)), 4),
            "v_mag_ratio": round(float(v_mag_ratio), 3),
            "p_fwd_on_dbm": round(float(10 * np.log10(pfwd * 1e3)), 2),
            "p_fwd_0v_dbm": round(float(10 * np.log10(pfwd0 * 1e3)), 2),
            "p_br_dbm": round(float(10 * np.log10(pbr * 1e3)), 2),
            "p_therm_dbm": round(float(10 * np.log10(ptherm * 1e3)), 2),
            "c0_pf": round(c0 * 1e12, 4),
            "c1_pf_v": round(c1 * 1e12, 4),
            "c2_pf_v2": round(c2 * 1e12, 5),
        })

    p_safe_w = min(p_max_fwd_w, p_max_br_w, p_max_therm_w)
    p_safe0_w = min(p_max_fwd0_w, p_max_br_w, p_max_therm_w)

    # IIP3 (referenced to passband |S21| = 1, i.e. standard blocker-to-passband OIP3/IIP3 convention):
    # At P_tone = 1 W (+30 dBm), IM3 output wave is b2_im3 = im3_trans_1w => P_im3(1W) = 0.5 * |im3_trans_1w|^2.
    # Since P_im3 scales as P_tone^3 and linear reference output scales as P_tone (with unity passband gain):
    # IIP3_W = sqrt(1.0 / P_im3(1W))  => IIP3_dBm = 30 - 0.5 * P_im3_at_30dBm_dBm
    p_im3_1w = 0.5 * (abs(im3_trans_1w) ** 2)
    iip3_dbm = float(30.0 - 5.0 * np.log10(max(p_im3_1w, 1e-30)))

    return {
        "f_ghz": round(f_hz / 1e9, 4),
        "s21_db": round(float(20 * np.log10(abs(S2port[1, 0]) + 1e-30)), 2),
        "s11_db": round(float(20 * np.log10(abs(S2port[0, 0]) + 1e-30)), 2),
        "p_max_fwd_on_dbm": round(float(10 * np.log10(p_max_fwd_w * 1e3)), 2),
        "p_max_fwd_0v_dbm": round(float(10 * np.log10(p_max_fwd0_w * 1e3)), 2),
        "p_max_br_dbm": round(float(10 * np.log10(p_max_br_w * 1e3)), 2),
        "p_max_therm_dbm": round(float(10 * np.log10(p_max_therm_w * 1e3)), 2),
        "p_safe_dbm": round(float(10 * np.log10(p_safe_w * 1e3)), 2),
        "p_safe_strict0v_dbm": round(float(10 * np.log10(p_safe0_w * 1e3)), 2),
        "in_notch_iip3_dbm": round(iip3_dbm, 2),
        "limiting_mechanism": (
            "forward_conduction" if p_max_fwd_w <= min(p_max_br_w, p_max_therm_w)
            else ("reverse_breakdown" if p_max_br_w <= p_max_therm_w else "thermal_dissipation")
        ),
        "per_diode": per_diode,
    }


if __name__ == "__main__":
    # Quick diagnostic on the existing baseline absorptive-pair-notch!
    import sys
    from pathlib import Path
    import skrf as rf
    SIM_ROOT = Path(__file__).resolve().parent
    sys.path.insert(0, str(SIM_ROOT / "designs" / "absorptive-pair-notch"))
    import simulate as base_sim

    s9p = SIM_ROOT / "out" / "absorptive-pair-notch" / "passive_9port.s9p"
    net = rf.Network(str(s9p))
    p = base_sim.DesignParams()
    print("=== BASELINE absorptive-pair-notch RF Power & Si-Diode Breakdown Analysis ===")
    for ft in [2.2, 2.35, 2.5, 2.65, 2.8]:
        (v1, v2), dnull, fk = base_sim.solve_null(net.s, net.f, p, ft * 1e9, p.cc_pf, p.cs_pf, p.c12_pf)
        k = int(np.argmin(np.abs(net.f - fk)))
        gam = base_sim.terminations(p, np.array([fk]), v1, v2, p.cc_pf, p.cs_pf, p.c12_pf)[0]
        res = analyze_port_rf_stress(net.s[k], fk, gam, [2, 3], [v1, v2], p.varactor_part, antiseries=False)
        # Also evaluate passband stress at f0 + 300 MHz
        k_pb = int(np.argmin(np.abs(net.f - (fk + 0.3e9))))
        gam_pb = base_sim.terminations(p, np.array([net.f[k_pb]]), v1, v2, p.cc_pf, p.cs_pf, p.c12_pf)[0]
        res_pb = analyze_port_rf_stress(net.s[k_pb], net.f[k_pb], gam_pb, [2, 3], [v1, v2], p.varactor_part, antiseries=False)
        print(
            f"f0={ft:.2f} GHz V=({v1:.2f},{v2:.2f})V | "
            f"V_mag={max(d['v_mag_ratio'] for d in res['per_diode']):.2f}x | "
            f"P_fwd(0V)={res['p_max_fwd_0v_dbm']:+.1f} P_fwd(0.65V)={res['p_max_fwd_on_dbm']:+.1f} "
            f"P_br={res['p_max_br_dbm']:+.1f} P_th={res['p_max_therm_dbm']:+.1f} dBm | "
            f"P_safe={res['p_safe_dbm']:+.1f} dBm ({res['limiting_mechanism']}) | "
            f"IIP3_notch={res['in_notch_iip3_dbm']:+.1f} dBm | IIP3_pb(+300MHz)={res_pb['in_notch_iip3_dbm']:+.1f} dBm"
        )
