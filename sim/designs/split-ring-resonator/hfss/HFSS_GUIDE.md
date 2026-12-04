# Ansys HFSS Construction & Import Guide — Design 2 (`split-ring-resonator`)

Exact HFSS handoff package generated directly from `sim/designs/split-ring-resonator/simulate.py` on **59-mil Isola FR408** (`εr = 3.68`, `tanδ = 0.011`, `h = 1.4986 mm`, `W_50 = 3.24 mm`, board **`89.40 × 51.62 mm`**), including the Round 2 DFM fix widening all 3 `C_dec` GND via pads to **`0.80 × 0.80 mm`** around `Ø0.30 mm` drills.

---

## Option A: One-Click Automated Build in HFSS (Recommended)

1. Open **Ansys Electronics Desktop (HFSS)**.
2. Go to **Tools → Run Script...** and select **`build_hfss.py`** in this folder.
3. HFSS automatically creates:
   - Custom material **`Isola_FR408`** (`εr = 3.68`, `tanδ = 0.011`)
   - Parameterized design variables **`V_bias`** (`0–15 V`) plus per-stage **`V_s0`, `V_s1`, `V_s2`** (defaulting to `V_bias`, ready for 3-channel independent DAC trim & mismatch studies!) with Skyworks **`SMV2202-040LF`** `C_J(V)` equations
   - `Substrate_FR408` (`89.40 × 51.62 × 1.4986 mm`), `Ground_Plane`, **14 unioned top-copper islands** (50 Ω through-line, 6 DC-isolated ring halves, `+V_bias` bus + smooth 60° butterfly radial stub + Port 3 launch, and 6 widened GND via pads) assigned **`Finite Conductivity: copper, 35 µm`**, `6×` plated `Ø0.30 mm` copper vias, and `≥ 38 mm` `AirBox` (`Radiation`)
   - All **18 lumped RLC sheets** (`3× Varactor Series`, `3× Varactor Cp`, `3× C_block 0.56 pF`, `3× R_gnd 100 kΩ`, `3× R_bias 100 kΩ`, `3× C_dec 10 pF`) with exact `Serial` / `Parallel` types and `CurrentLine` vectors
   - **3 Lumped Ports** (`Port1_RF_In`, `Port2_RF_Out`, `Port3_DC_Bias` — `50 Ω`, `+z` integration lines)
   - `Setup1` (`2.5 GHz`, `MaxDeltaS = 0.01`), `Sweep_1_5GHz` (`1.0–5.0 GHz`, `5 MHz` step), and `ParametricSetup1` (`V_bias = 0, 2.2, 5, 8, 12, 15 V`)
4. Right-click **Optimetrics → ParametricSetup1 → Analyze** (or **Analysis → Setup1 → Analyze** to solve the `8.0 V` center state first).

---

## Option B: Import 2D Geometry via DXF

If you prefer setting up boundaries manually in an existing HFSS project:

1. Create an **HFSS → Driven Modal** design and set units to **mm** (`Modeler → Units → mm`).
2. Go to **Modeler → Import...**, select **`split_ring_resonator_fr408.dxf`**, set Import Units to **mm**, and import all layers:
   - **`BOARD_OUTLINE`** (`z = 0`): Duplicate once; sweep one copy along `+Z` by **`1.4986 mm`** → assign material `Isola_FR408`. Keep the `z = 0` sheet as `Ground_Plane` (`Finite Conductivity: copper, 35 µm`).
   - **`TOP_COPPER`** (14 already-unioned DC-isolated copper islands): Move to **`z = 1.4986 mm`** → assign `Finite Conductivity: copper, 35 µm`.
   - **`VIAS`**: Sweep all 6 `Ø0.30 mm` circles from `z = 0` to `z = 1.4986 mm` → assign solid material **`copper`**.
   - **`LUMPED_RLC`**: Move all 18 sheets to **`z = 1.4986 mm`** and assign Lumped RLC boundaries per the table below.
   - **`PORTS_2D`**: Reference markers for building vertical `z = 0 → 1.4986 mm` lumped port sheets.

---

## Exact Geometry, Via, Port & Lumped Component Tables (All Coordinates in mm)

### Stackup & Ring Geometry
- **Substrate bounds:** `x ∈ [-45.000, 44.400] mm` (`89.40 mm`), `y ∈ [-11.620, 40.000] mm` (`51.62 mm`), `z ∈ [0, 1.4986] mm`
- **3 Cascaded Single-Sided (`+y`) Double-Split Rings:**
  - Stage centers: `x = -17.50, 0.00, +17.50 mm` (`pitch = 17.50 mm ≈ λg/4`)
  - Outer dimensions: **`11.20 × 4.60 mm`**, ring trace width **`1.00 mm`**
  - Coupling gap to `3.24 mm` 50 Ω line: **`g_couple = 0.18 mm`** (`7.1 mil`, `y = 1.62 → 1.80 mm`)
  - Both splits (far bar for varactor, near bar for `C_block = 0.56 pF`): **`g_split = 0.40 mm`**
- **DC Bias Network (`+y` only, zero crossings over 50 Ω line):**
  - Per-ring left & right taps at RF voltage null `y_mid = 4.10 mm` (`W = 0.40 mm`, `0.50 mm` stub → `0.40 mm` 0402 resistor gap)
  - Horizontal `+V_bias` bus at `y = 11.50 mm` (`W = 0.40 mm`) with `3×` shunt `10 pF` decoupling caps + GND vias
  - Symmetric **60° butterfly radial stub** at `(0, 21.50) mm`, **`r_o = 12.40 mm`** → `50 Ω` Port 3 launch (`y = 25.0 → 40.0 mm`)
- **Airbox:** Extend `≥ 38 mm` (`> λ0/4` at `2.0 GHz`) past board edges in `±x`, `±y`, `+z` and `15 mm` below ground in `-z`; assign **Radiation** boundary.

### Plated Ground Vias (`z = 0 → 1.4986 mm`, Solid `copper`)
| Via Name | `cx` (mm) | `cy` (mm) | Drill Diameter | Pad Size |
|---|---:|---:|---:|---:|
| `Via_Rgnd_S0` | `-24.500` | `4.100` | `0.30 mm` | `1.00 mm` |
| `Via_Cdec_S0` | `-10.800` | `12.500` | `0.30 mm` | `0.80 mm` |
| `Via_Rgnd_S1` | `-7.000` | `4.100` | `0.30 mm` | `1.00 mm` |
| `Via_Cdec_S1` | `6.700` | `12.500` | `0.30 mm` | `0.80 mm` |
| `Via_Rgnd_S2` | `10.500` | `4.100` | `0.30 mm` | `1.00 mm` |
| `Via_Cdec_S2` | `24.200` | `12.500` | `0.30 mm` | `0.80 mm` |

### Lumped RLC Boundaries (`z = 1.4986 mm`)
| Sheet Name | `x` Range (mm) | `y` Range (mm) | Current Line | HFSS RLC Type | Values & Role |
|---|---|---|---|---|---|
| `Varactor_S0_Series` | `-17.700` to `-17.300` | `5.400` to `5.800` | `X` | `Serial` | Stage 0 SMV2202-040LF series: Rs=3.0 Ohm, Ls=0.45 nH, Cj(V_s0) |
| `Varactor_S0_Cp` | `-17.700` to `-17.300` | `6.000` to `6.400` | `X` | `Parallel` | Stage 0 SMV2202-040LF parallel Cp=0.075 pF |
| `Varactor_S1_Series` | `-0.200` to `0.200` | `5.400` to `5.800` | `X` | `Serial` | Stage 1 SMV2202-040LF series: Rs=3.0 Ohm, Ls=0.45 nH, Cj(V_s1) |
| `Varactor_S1_Cp` | `-0.200` to `0.200` | `6.000` to `6.400` | `X` | `Parallel` | Stage 1 SMV2202-040LF parallel Cp=0.075 pF |
| `Varactor_S2_Series` | `17.300` to `17.700` | `5.400` to `5.800` | `X` | `Serial` | Stage 2 SMV2202-040LF series: Rs=3.0 Ohm, Ls=0.45 nH, Cj(V_s2) |
| `Varactor_S2_Cp` | `17.300` to `17.700` | `6.000` to `6.400` | `X` | `Parallel` | Stage 2 SMV2202-040LF parallel Cp=0.075 pF |
| `C_block_S0` | `-17.700` to `-17.300` | `1.800` to `2.800` | `X` | `Serial` | Stage 0 DC-block / Q-booster: 0.56 pF (+/-0.02 pF NP0), 0.15 Ohm, 0.45 nH |
| `C_block_S1` | `-0.200` to `0.200` | `1.800` to `2.800` | `X` | `Serial` | Stage 1 DC-block / Q-booster: 0.56 pF (+/-0.02 pF NP0), 0.15 Ohm, 0.45 nH |
| `C_block_S2` | `17.300` to `17.700` | `1.800` to `2.800` | `X` | `Serial` | Stage 2 DC-block / Q-booster: 0.56 pF (+/-0.02 pF NP0), 0.15 Ohm, 0.45 nH |
| `R_gnd_S0` | `-24.000` to `-23.600` | `3.900` to `4.300` | `X` | `Parallel` | Stage 0 Left-Half 0 V DC GND return: 100 kOhm || 0.04 pF (0402) |
| `R_gnd_S1` | `-6.500` to `-6.100` | `3.900` to `4.300` | `X` | `Parallel` | Stage 1 Left-Half 0 V DC GND return: 100 kOhm || 0.04 pF (0402) |
| `R_gnd_S2` | `11.000` to `11.400` | `3.900` to `4.300` | `X` | `Parallel` | Stage 2 Left-Half 0 V DC GND return: 100 kOhm || 0.04 pF (0402) |
| `R_bias_S0` | `-11.400` to `-11.000` | `3.900` to `4.300` | `X` | `Parallel` | Stage 0 Right-Half +V_bias isolation: 100 kOhm || 0.04 pF (0402) |
| `R_bias_S1` | `6.100` to `6.500` | `3.900` to `4.300` | `X` | `Parallel` | Stage 1 Right-Half +V_bias isolation: 100 kOhm || 0.04 pF (0402) |
| `R_bias_S2` | `23.600` to `24.000` | `3.900` to `4.300` | `X` | `Parallel` | Stage 2 Right-Half +V_bias isolation: 100 kOhm || 0.04 pF (0402) |
| `C_dec_S0` | `-11.000` to `-10.600` | `11.700` to `12.100` | `Y` | `Serial` | Stage 0 +V_bias bus RF bypass: 10 pF, 0.15 Ohm, 0.45 nH (SRF 2.37 GHz) |
| `C_dec_S1` | `6.500` to `6.900` | `11.700` to `12.100` | `Y` | `Serial` | Stage 1 +V_bias bus RF bypass: 10 pF, 0.15 Ohm, 0.45 nH (SRF 2.37 GHz) |
| `C_dec_S2` | `24.000` to `24.400` | `11.700` to `12.100` | `Y` | `Serial` | Stage 2 +V_bias bus RF bypass: 10 pF, 0.15 Ohm, 0.45 nH (SRF 2.37 GHz) |

### Lumped Ports (`50 Ω`, Integration Line `z = 0 → 1.4986 mm`)
| Port | Plane | Location (mm) | Size (`W × H` mm) | DC Potential |
|---|---|---|---|---|
| `Port1_RF_In` | `YZ` (`x = -45.000`) | `y ∈ [-1.620, +1.620]` | `3.240 × 1.4986` | **`0 V`** (air-gap coupled) |
| `Port2_RF_Out` | `YZ` (`x = 44.400`) | `y ∈ [-1.620, +1.620]` | `3.240 × 1.4986` | **`0 V`** (air-gap coupled) |
| `Port3_DC_Bias` | `XZ` (`y = 40.000`) | `x ∈ [-1.620, +1.620]` | `3.240 × 1.4986` | **`+V_bias`** (`0–15 V` DC; measures `|S31|`) |

---

## Pre-Fabrication HFSS Verification Checklist (From Round 2 Review)
1. **Commit to `±0.02 pF` NP0/C0G `C_block` (`0.56 pF`) + 3 independent ESP32 DAC channels:** Because `0.56 pF < C_var`, `±0.05 pF` shifts `f0` by `±64–81 MHz`. Use tight `±0.02 pF` high-Q 0402 NP0 caps (e.g., Murata GJM / Johanson / ATC) and split the horizontal `+V_bias` bus into 3 independent DAC-trimmed rails (`V_s0`, `V_s1`, `V_s2`) so software calibration cancels both `C_block` and `SMV2202` lot spread.
2. **Check `2.20 GHz` depth under lossy 1 oz copper:** PEC `openEMS` gave `18.02 dB` at `2.20 GHz` (`≥ 20 dB` from `2.28–2.92 GHz`). With `35 µm` finite copper + `0.5 µm` roughness in HFSS, expect `~14.5–16 dB` at `2.20 GHz`; if strict `≥ 20 dB` is required down to `2.20 GHz`, tighten `g_couple` slightly (`0.15–0.16 mm`) or qualify an active drop-in varactor with lower `R_S` (`~1.5–2.0 Ω`, also resolving `SMV2202-040LF`'s discontinued status).
3. **Check worst-case `+18% C_J` + `C_block` upper corner at `15 V`:** If worst-case high-capacitance corners fall slightly below `2.80 GHz` at `15 V`, trim `outer_side_x` by `~0.3–0.4 mm` (`~3%`) in HFSS to add extra high-end margin.
4. **Full 3-port passive Touchstone export & `4.34 GHz` check:** HFSS solves all 3 ports automatically (yielding strictly passive `.s3p` files). Note the out-of-band spurious dip near `4.34 GHz` (`|S21| ≈ −6 dB`); verify off-board DC filtering if strong C-band signals exist.
