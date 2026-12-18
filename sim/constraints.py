"""Central project design constraints for the tunable microstrip notch filter.

Single source of truth imported by all designs under sim/designs/*:
- Substrate: Isola FR408, er = 3.68, h = 59 mils (1.4986 mm), max board 100 x 100 mm
- Tuning range: 2.20 - 2.80 GHz (center 2.50 GHz)
- Varactors: Skyworks SMV2201-040LF through SMV2205-040LF, reverse bias 0 - 15 V only
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Substrate: Isola FR408 (59 mil) ---
SUBSTRATE_MATERIAL = "Isola FR408"
SUBSTRATE_ER = 3.68
SUBSTRATE_TAND = 0.011  # nominal FR408 dissipation factor near 2.5 GHz
SUBSTRATE_H_MIL = 59.0
SUBSTRATE_H_MM = SUBSTRATE_H_MIL * 0.0254  # 1.4986 mm
SUBSTRATE_H_UM = SUBSTRATE_H_MM * 1000.0   # 1498.6 um
COPPER_T_MM = 0.035  # 1 oz copper
FEED_W50_MM = 3.24   # 50-ohm microstrip width on 59-mil FR408 (er=3.68, Z0=50.0 ohm at 2.5 GHz)
FEED_W50_UM = FEED_W50_MM * 1000.0

# --- Mechanical Board Size Limit ---
MAX_BOARD_X_MM = 100.0  # 10 cm
MAX_BOARD_Y_MM = 100.0  # 10 cm

# --- RF Tuning Target ---
TARGET_F_MIN_GHZ = 2.20
TARGET_F_CENTER_GHZ = 2.50
TARGET_F_MAX_GHZ = 2.80

# --- Bias Voltage Limit ---
VARACTOR_V_MIN = 0.0
VARACTOR_V_MAX = 15.0  # hard project limit: 0-15 V only


@dataclass(frozen=True)
class VaractorSpec:
    part: str
    v_br_min_v: float
    c_j0_pf: float
    v_j_v: float
    m: float
    c_p_pf: float
    l_s_nh: float
    r_s_ohm: float
    c_t_4v_min_pf: float
    c_t_4v_max_pf: float
    c_t_20v_min_pf: float
    c_t_20v_max_pf: float
    q_min_4v_50mhz: float
    status_note: str = "Datasheet marked DISCONTINUED; verify stock or drop-in equivalent before ordering"

    def cj_pf(self, v_bias: float) -> float:
        """Junction capacitance C_J(V) in pF (excluding parallel package C_P)."""
        check_bias_voltage(v_bias)
        return self.c_j0_pf / ((1.0 + v_bias / self.v_j_v) ** self.m)

    def ct_pf(self, v_bias: float) -> float:
        """Total capacitance C_T(V) = C_J(V) + C_P in pF."""
        return self.cj_pf(v_bias) + self.c_p_pf


# Skyworks SMV2201-040LF through SMV2205-040LF (Table 2 + Skyworks SPICE model)
VARACTORS: dict[str, VaractorSpec] = {
    "SMV2201-040LF": VaractorSpec(
        part="SMV2201-040LF",
        v_br_min_v=22.0,
        c_j0_pf=2.097,
        v_j_v=2.984,
        m=1.199,
        c_p_pf=0.075,
        l_s_nh=0.45,
        r_s_ohm=5.41,
        c_t_4v_min_pf=0.73,
        c_t_4v_max_pf=0.98,
        c_t_20v_min_pf=0.18,
        c_t_20v_max_pf=0.33,
        q_min_4v_50mhz=500.0,
    ),
    "SMV2202-040LF": VaractorSpec(
        part="SMV2202-040LF",
        v_br_min_v=22.0,
        c_j0_pf=3.159,
        v_j_v=3.944,
        m=1.305,
        c_p_pf=0.075,
        l_s_nh=0.45,
        r_s_ohm=3.00,
        c_t_4v_min_pf=1.18,
        c_t_4v_max_pf=1.53,
        c_t_20v_min_pf=0.28,
        c_t_20v_max_pf=0.43,
        q_min_4v_50mhz=500.0,
    ),
    "SMV2203-040LF": VaractorSpec(
        part="SMV2203-040LF",
        v_br_min_v=22.0,
        c_j0_pf=4.716,
        v_j_v=3.720,
        m=1.310,
        c_p_pf=0.075,
        l_s_nh=0.45,
        r_s_ohm=2.76,
        c_t_4v_min_pf=1.63,
        c_t_4v_max_pf=2.08,
        c_t_20v_min_pf=0.37,
        c_t_20v_max_pf=0.54,
        q_min_4v_50mhz=400.0,
    ),
    "SMV2204-040LF": VaractorSpec(
        part="SMV2204-040LF",
        v_br_min_v=22.0,
        c_j0_pf=7.162,
        v_j_v=4.196,
        m=1.439,
        c_p_pf=0.075,
        l_s_nh=0.45,
        r_s_ohm=2.19,
        c_t_4v_min_pf=2.53,
        c_t_4v_max_pf=3.18,
        c_t_20v_min_pf=0.53,
        c_t_20v_max_pf=0.78,
        q_min_4v_50mhz=400.0,
    ),
    "SMV2205-040LF": VaractorSpec(
        part="SMV2205-040LF",
        v_br_min_v=22.0,
        c_j0_pf=12.427,
        v_j_v=4.077,
        m=1.455,
        c_p_pf=0.075,
        l_s_nh=0.45,
        r_s_ohm=1.21,
        c_t_4v_min_pf=4.33,
        c_t_4v_max_pf=5.38,
        c_t_20v_min_pf=0.83,
        c_t_20v_max_pf=1.18,
        q_min_4v_50mhz=400.0,
    ),
}


# Typical total capacitance C_T (pF) against reverse voltage: Table 3 of the same datasheet (201953B, 11 May 2026).
# The SPICE model above runs up to 30 % high over 8-15 V (SMV2202 at 12 V: 0.59 pF against 0.45 pF here), so a real part
# needs less voltage than a model-based bias table says at the top of the band.
CT_TABLE_V = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20)
CT_TABLE_PF: dict[str, tuple[float, ...]] = {
    "SMV2201-040LF": (2.10, 1.44, 1.15, 0.95, 0.80, 0.67, 0.55, 0.46, 0.40, 0.36, 0.33, 0.29, 0.27, 0.25, 0.24, 0.23),
    "SMV2202-040LF": (3.14, 2.20, 1.79, 1.54, 1.34, 1.18, 1.04, 0.90, 0.76, 0.64, 0.55, 0.45, 0.39, 0.36, 0.33, 0.31),
    "SMV2203-040LF": (4.71, 3.24, 2.60, 2.20, 1.89, 1.63, 1.39, 1.16, 0.97, 0.84, 0.74, 0.62, 0.55, 0.50, 0.47, 0.44),
    "SMV2204-040LF": (7.17, 4.92, 3.95, 3.33, 2.86, 2.46, 2.09, 1.73, 1.43, 1.21, 1.06, 0.88, 0.77, 0.70, 0.65, 0.61),
    "SMV2205-040LF": (12.40, 8.49, 6.77, 5.67, 4.84, 4.13, 3.46, 2.84, 2.35, 2.01, 1.77, 1.47, 1.29, 1.17, 1.08, 1.02),
}


def check_bias_voltage(v_bias: float) -> None:
    if not (VARACTOR_V_MIN <= v_bias <= VARACTOR_V_MAX):
        raise ValueError(
            f"Varactor bias {v_bias} V violates project limit [{VARACTOR_V_MIN}, {VARACTOR_V_MAX}] V"
        )


def check_board_size(length_mm: float, width_mm: float) -> None:
    if length_mm > MAX_BOARD_X_MM or width_mm > MAX_BOARD_Y_MM:
        raise ValueError(
            f"Board size {length_mm:.2f} x {width_mm:.2f} mm exceeds max "
            f"{MAX_BOARD_X_MM:.0f} x {MAX_BOARD_Y_MM:.0f} mm"
        )


def get_varactor(part: str) -> VaractorSpec:
    if part not in VARACTORS:
        raise KeyError(f"Unknown varactor '{part}'. Valid parts: {list(VARACTORS)}")
    return VARACTORS[part]
