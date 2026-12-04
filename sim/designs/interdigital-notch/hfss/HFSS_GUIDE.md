# Ansys HFSS Construction & Import Guide — Design 1 (`interdigital-notch`)

Exact HFSS handoff package generated directly from `sim/designs/interdigital-notch/simulate.py` on **59-mil Isola FR408** (`εr = 3.68`, `tanδ = 0.011`, `h = 1.4986 mm`, `W_50 = 3.24 mm`, board **`56.25 × 47.59 mm`**).

---

## Option A: One-Click Automated Build in HFSS (Recommended)

1. Open **Ansys Electronics Desktop (HFSS)**.
2. Go to **Tools → Run Script...** and select **`build_hfss.py`** in this folder.
3. HFSS automatically creates:
   - Custom material **`Isola_FR408`** (`εr = 3.68`, `tanδ = 0.011`)
   - Parameterized design variable **`V_bias`** (`0–15 V`) with the exact Skyworks **`SMV2202-040LF`** `C_J(V_bias)` equation
   - `Substrate_FR408` (`56.25 × 47.59 × 1.4986 mm`), `Ground_Plane`, **4 unioned top-copper islands** (including the 80° `12.40 mm` radial stub) assigned **`Finite Conductivity: copper, 35 µm`**, plated `Ø0.30 mm` `Via_DC_GND`, and `≥ 38 mm` `AirBox` (`Radiation`)
   - All **5 lumped RLC sheets** (`Varactor_Series`, `Varactor_Cp`, `C_block_Bottom`, `C_block_Port2`, `R_gnd_100k`) with exact `Serial` / `Parallel` types and `CurrentLine` vectors
   - **3 Lumped Ports** (`Port1_RF_In`, `Port2_RF_Out`, `Port3_DC_Bias` — `50 Ω`, `+z` integration lines)
   - `Setup1` (`2.5 GHz`, `MaxDeltaS = 0.01`), `Sweep_1_5GHz` (`1.0–5.0 GHz`, `5 MHz` step), and `ParametricSetup1` (`V_bias = 0, 2.5, 5, 6.5, 8.5, 12, 15 V`)
4. Right-click **Optimetrics → ParametricSetup1 → Analyze** (or **Analysis → Setup1 → Analyze** to solve the `8.5 V` center state first).

---

## Option B: Import 2D Geometry via DXF

If you prefer setting up boundaries manually in an existing HFSS project:

1. Create an **HFSS → Driven Modal** design and set units to **mm** (`Modeler → Units → mm`).
2. Go to **Modeler → Import...**, select **`interdigital_notch_fr408.dxf`**, set Import Units to **mm**, and import all layers:
   - **`BOARD_OUTLINE`** (`z = 0`): Duplicate once; sweep one copy along `+Z` by **`1.4986 mm`** → assign material `Isola_FR408`. Keep the `z = 0` sheet as `Ground_Plane` (`Finite Conductivity: copper, 35 µm`).
   - **`TOP_COPPER`** (4 already-unioned closed polygons): Move to **`z = 1.4986 mm`** → assign `Finite Conductivity: copper, 35 µm`.
   - **`VIAS`**: Sweep the `Ø0.30 mm` circle at `(-4.425, 2.970) mm` from `z = 0` to `z = 1.4986 mm` → assign solid material **`copper`**.
   - **`LUMPED_RLC`**: Move all 5 sheets to **`z = 1.4986 mm`** and assign Lumped RLC boundaries per the table below.
   - **`PORTS_2D`**: Reference markers for building vertical `z = 0 → 1.4986 mm` lumped port sheets.

---

## Exact Geometry, Port & Lumped Component Tables (All Coordinates in mm)

### Stackup & Board Outline
- **Substrate bounds:** `x ∈ [-23.425, 32.825] mm` (`56.25 mm`), `y ∈ [-12.000, 35.591] mm` (`47.59 mm`), `z ∈ [0, 1.4986] mm`
- **Resonator body (`7` strips):** `l_body = 3.85 mm`, `h_body = 3.25 mm` (`3.75 mm` with outward 0402 pads), `w_pad = 0.75 mm`, `w_f = g_f = g_tip = 0.25 mm`, `g_var = g_dc = 0.45 mm`, 0402 pads `0.55 × 0.50 mm` (`0.25 mm` clearance to adjacent fingers)
- **Right `+V_bias` Radial Stub Choke:** tap at `x = 4.425 mm`, `W_bias = 0.35 mm`, `L_qw = 18.50 mm` (apex `y = 20.120 mm`), radial stub **`R = 12.40 mm`, `80°` fanning `+x`**, `L_dc = 4.00 mm` to `1.20 × 1.20 mm` DC pad
- **Left `0 V` DC GND Return:** tap at `x = -4.425 mm`, `0.50 mm` stub → `R_gnd_100k` (`0.45 mm` gap) → `0.80 × 0.80 mm` pad + `Ø0.30 mm` via at `(-4.425, 2.970) mm`
- **Airbox:** Extend `≥ 38 mm` (`> λ0/4` at `2.0 GHz`) past board edges in `±x`, `±y`, `+z` and `15 mm` below ground in `-z`; assign **Radiation** boundary.

### Lumped RLC Boundaries (`z = 1.4986 mm`)
| Sheet Name | `x` Range (mm) | `y` Range (mm) | Current Line | HFSS RLC Type | Values & Role |
|---|---|---|---|---|---|
| `Varactor_Series` | `0.725` to `1.175` | `1.375` to `1.500` | `X` | `Serial` | SMV2202-040LF series branch: Rs=3.0 Ohm, Ls=0.45 nH, Cj(V_bias) |
| `Varactor_Cp` | `0.725` to `1.175` | `1.625` to `1.875` | `X` | `Parallel` | SMV2202-040LF parallel package capacitance Cp=0.075 pF |
| `C_block_Bottom` | `-0.225` to `0.225` | `-1.875` to `-1.375` | `X` | `Serial` | Bottom bridge DC-block: 10 pF, 0.15 Ohm ESR, 0.45 nH ESL (SRF 2.37 GHz) |
| `C_block_Port2` | `8.700` to `9.150` | `-0.250` to `0.250` | `X` | `Serial` | Port 2 series DC-block: 10 pF, 0.15 Ohm ESR, 0.45 nH ESL (0 V on Port 2 SMA) |
| `R_gnd_100k` | `-4.675` to `-4.175` | `2.120` to `2.570` | `Y` | `Parallel` | Left 0 V DC ground return: 100 kOhm || 0.04 pF (0402) |

### Lumped Ports (`50 Ω`, Integration Line `z = 0 → 1.4986 mm`)
| Port | Plane | Location (mm) | Size (`W × H` mm) | DC Potential |
|---|---|---|---|---|
| `Port1_RF_In` | `YZ` (`x = -23.425`) | `y ∈ [-1.620, +1.620]` | `3.240 × 1.4986` | `0 V` (DC-grounded via `100 kΩ`) |
| `Port2_RF_Out` | `YZ` (`x = 32.825`) | `y ∈ [-1.620, +1.620]` | `3.240 × 1.4986` | `0 V` (series `10 pF` DC-blocked) |
| `Port3_DC_Bias` | `YZ` (`x = 4.425`) | `y ∈ [24.370, 25.070]` | `0.700 × 1.4986` | `+V_bias` (`0–15 V` DC; measures `|S31|, |S32|`) |

---

## Pre-Fabrication HFSS Verification Checklist (From Round 2 Review)
1. **Re-center radial stub in FEM:** Smooth curved radial stub + finite copper may shift the `−51 dB` isolation null by `~50–150 MHz`; trim `R_rad` (`±0.5–1.0 mm`) if needed to re-center at `2.50 GHz`.
2. **Verify full 3-port passivity & `|S32|` at band edges:** HFSS excites all 3 ports automatically, ensuring strictly passive `.s3p` exports (`σ_max ≤ 1.0`). Check `|S32| ≤ −20 dB` at `5.0 V` and `12.0 V` in addition to `8.5 V`.
3. **Replace Port 3 `50 Ω` probe with real bypass network:** Before PCB release, terminate Port 3 in circuit co-sim (or HFSS) with your actual `100 pF–10 nF` decoupling cap + `1–10 kΩ` series DAC isolation resistor to confirm no reactive bias-line resonance.
4. **Finite copper depth & varactor sourcing:** `SMV2202-040LF` (`R_S = 3.0 Ω`) is marked **DISCONTINUED**; qualifying an active drop-in with lower `R_S` (`~1.0–1.5 Ω`) recovers `+4 to +7 dB` of notch depth under lossy 1 oz copper.
5. **PCB DFM polish:** Add a `0.55 × 0.50 mm` solder-mask-defined opening on the right end pad to prevent 0402 varactor tombstoning, and consider a short 45° taper into the `0.50 mm`-wide `C_block_Port2` pad to improve `S22` above `3.5 GHz`.
