# AGENTS.md — Tunable Microstrip Notch Filter Senior Design

This repository contains pre-HFSS full-wave EM simulations (`openEMS` 3D FDTD), design documentation, and ESP32 controller firmware for a tunable microstrip notch filter.

## Repository Layout

- `sim/` — Python (`uv`) simulation harness using **`openEMS` v0.37** + **`CSXCAD` v0.7** + **`scikit-rf`**.
  - `sim/constraints.py` — Single source of truth for active design constraints (Isola FR408 `εr = 3.68`, `59 mil` thickness, `≤ 100 × 100 mm` max board, `2.2–2.8 GHz` tuning range, Skyworks `SMV2201–SMV2205-040LF` SPICE models restricted to `0–15 V` bias).
  - `sim/initial-parameters.json` — Machine-readable stackup, varactor specs, and active/rejected design records.
  - `sim/evaluate.py` — Shared 2-port Touchstone (`.s2p`) / `skrf.Network` metric extractor enforcing the decision gates in `docs/hfss-configurations.md`.
  - `sim/export_hfss.py` — Generates Ansys HFSS handoff packages (`*.dxf`, native AEDT `build_hfss.py`, and `HFSS_GUIDE.md`) directly from each design's geometry builder into `sim/designs/<design-name>/hfss/`.
  - `sim/designs/<design-name>/` — One self-contained folder per RF topology:
    - `sim/designs/split-ring-resonator/simulate.py` — Side-coupled varactor-loaded split-ring resonator (formerly Candidate B).
    - `sim/designs/interdigital-notch/simulate.py` — Scaled meandered interdigital notch with bottom lumped DC-block capacitor and top-right varactor on Isola FR408 (formerly Circuit B).
  - `sim/out/<design-name>/` — Generated outputs (gitignored): Touchstone `.s2p` files, `summary.json`, and diagnostic `.png` plots.
- `docs/` — Design notes, literature review, bias/crosstalk plans, and `docs/hfss-configurations.md`.
- `firmware/` — PlatformIO ESP32 controller scaffold and unit tests.
- `papers/` — Reference textbook and IEEE papers.

## Running EM Simulations (`openEMS`)

`openEMS` and `CSXCAD` are installed natively at `~/opt/openEMS`, with Python bindings installed inside `sim/.venv`. Always put `~/opt/openEMS/bin` on `PATH` when running simulations:

```bash
cd sim

# Run the scaled tunable interdigital notch on Isola FR408 (2.2–2.8 GHz, centered at 2.5 GHz)
PATH="$HOME/opt/openEMS/bin:$PATH" uv run python designs/interdigital-notch/simulate.py

# Custom scale / DC-block / varactor sweep example:
PATH="$HOME/opt/openEMS/bin:$PATH" uv run python designs/interdigital-notch/simulate.py \
  --scale 2.8 --c-block 47 --c-vars 0.48 0.56 0.67 0.79 0.94 --rs-check 1.0

# Run the side-coupled split-ring resonator (all 4 banks × 3 varactor states)
PATH="$HOME/opt/openEMS/bin:$PATH" uv run python designs/split-ring-resonator/simulate.py
```

### Evaluating Any `.s2p` File

`sim/evaluate.py` works identically on Touchstone files from `openEMS`, HFSS, or VNA measurements:

```bash
cd sim
uv run python evaluate.py out/interdigital-notch/s2p/fr408_s2.80_cb47_cv0.67.s2p --fmin 1.5 --fmax 4.0
```

## Adding a New Design

1. Create a dedicated folder: `sim/designs/<descriptive-name>/simulate.py`.
2. Add `SIM_ROOT = Path(__file__).resolve().parents[2]` to `sys.path` to import `evaluate` (`evaluate_network`, `summarize_bank_coverage`).
3. Write outputs (`.s2p` files, `summary.json`, and an overview `.png` that includes a 2D copper layout panel alongside `|S21|`) to `sim/out/<descriptive-name>/`.
4. Visually inspect the generated `.png` before reporting results to confirm smooth, passive, ripple-free S-parameters.

## `openEMS` Modeling Rules (Learned on This Repo)

- **Never put port excitation or measurement planes inside `PML_8`:** With `PML_8` on `±x`, keep microstrip feed extensions `>= 14–18 mm`, set `FeedShift` well past 8 coarse PML cells (`5.5–7.5 mm`), and set `MeasPlaneShift` cleanly inside the uniform 50 Ω feed (`9.5–12.5 mm`). Overlapping `PML_8` causes trapped energy and standing-wave ripples.
- **Avoid DC energy in Gaussian excitation:** Use `SetGaussExcite(f_center, f_bw)` with `f_center > f_bw` (e.g., `f_center = 5.5e9, f_bw = 4.5e9` for 1–10 GHz, or `3.25e9, 2.75e9` for 0.5–6 GHz).
- **Series lumped RLC elements:** In `CSXCAD`, `LEtype=0` (default) is **parallel** RLC. Always pass `LEtype=1` for series varactor models (`Rs + C_var`) or series capacitor ESR (`R=0.15, C=47e-12, LEtype=1`), with `caps=True` and exact mesh lines on the lumped box edges.
- **High-Q narrow notches:** Use `EndCriteria=1e-5` (not `1e-4`) and sufficient `NrTS` (e.g., `150000`) for weakly coupled resonators like SRRs so FDTD doesn't terminate prematurely on an energy zero-crossing.
- **Substrate loss:** Convert `tanδ` to dielectric conductivity at the band center via `kappa = 2 * pi * f_ref * EPS0 * er * tand`. Use `PEC` sheets for initial topology screening to avoid conducting-sheet ADE instability inside PML regions.

## Rejected Topologies (Do Not Re-Propose)

The following topologies were screened in `openEMS` 3D FDTD and **removed** because they do not fit this narrow-notch use case:
- **Candidate A (directly connected capacitively terminated shunt stub):** Too broadband (`33–57%` −3 dB FBW vs `≤10%` narrow-notch target) and Bank 0's 2nd harmonic enters the 2–8 GHz passband at `7.96 GHz`.
- **Candidate C (varactor-loaded transverse dumbbell DGS):** Too broadband (`20–120%` −3 dB FBW) with ground-plane radiation and enclosure-spacing sensitivity.
