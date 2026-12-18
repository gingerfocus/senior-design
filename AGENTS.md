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
    - `sim/designs/hybrid-tuned-notch/simulate.py` — **Best-performing design.** Absorptive pair with two PIN-switched capacitors (coarse) plus an SMV2202 varactor (fine) per resonator, coupled to an unbroken 50 Ω line by an edge gap and a 12 nH chip inductor. `--stages 1`: 58–69 dB full-wave null, BW₋₃dB 94–145 MHz. `--stages 2`: ≥ 45 dB over a 10 MHz channel, BW₋₄₀dB 12–20 MHz. Passband loss ≤ 0.9 dB over 1.5–3.5 GHz, all with lossy copper. `explore.py` is the geometry search and `compare.py` re-runs the older designs with the same losses. Literature review and results: `docs/hybrid-tuned-notch.md`.
    - `sim/designs/six-part-notch/simulate.py` — **Fewest parts: six in total** (2 × SMV2202, 2 × 1.1 pF, 2 × 100 kΩ bias resistors). Absorptive pair whose resonator loop is ground via – printed bent stub – varactor – floating island – Cs – ground; the line couples to the island by a 0.35 mm edge gap, C12 is a printed T-head gap, and the line is narrowed to 1.84 mm beside the islands. Co-sim on the 360 µm mesh: BW₋₃dB 156–179 MHz, worst passband loss 0.69–0.85 dB, return loss ≈ 10 dB; pure full-wave ≥ 65 dB at 2.2–2.7 GHz after two bias corrections; reach 2.20–2.79 GHz in 1–14.5 V with the datasheet's typical C(V) (`--cj table`), 2.20–2.62 GHz with the SPICE fit. Fixed 17 dB stopband at 4.1 GHz, so it is not a wideband passband. No margin at 2.20 GHz: fabrication corners (`corners.py`) move the bottom of the range between 2.12 and 2.24 GHz. `explore.py` is the CMA-ES geometry search (C12 as an ideal port first, then `--printed`). Results and limits: `docs/six-part-notch.md`.
    - `sim/designs/absorptive-pair-notch/simulate.py` — Previous best; simpler (no PIN diodes). Jachowski absorptive pair (two tapped, varactor-tuned shorted stubs with mixed shared-via + C12 coupling on a straight 50 Ω line). SMV2201 varactors; two bias voltages give a ≥ 60 dB co-sim null anywhere in 2.17–2.83 GHz (trimmed pure full-wave: 50.5–67.6 dB; BW₋₃dB 141–195 MHz, BW₋₂₀dB 18–27 MHz). Uses 9-port EM extraction + circuit co-sim, then pure full-wave verification with space-mapped bias correction. `explore.py` is the EM-in-the-loop geometry sweep. Background and width limits: `docs/absorptive-notch-research.md`.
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

# Six-part notch (6 parts in total): extraction on the 360 um mesh, co-sim, full-wave check, tolerance, bias table.
# --cj table uses the datasheet's typical C(V); the default is the Skyworks SPICE fit (~1 h on 8 vCPU with --verify)
PATH="$HOME/opt/openEMS/bin:$PATH" uv run python designs/six-part-notch/simulate.py \
  --cj table --tag table --workers 5 --verify --refine 2 --tolerance 100 --bias-table 10

# Absorptive-pair notch: 9-port EM extraction (cached), co-sim tuning table at 5 targets,
# pure full-wave verification of every state, then --refine N full-wave bias corrections
# (~1 h on 8 cores; run heavy jobs on a Boat sandbox VM, not the laptop)
PATH="$HOME/opt/openEMS/bin:$PATH" uv run python designs/absorptive-pair-notch/simulate.py \
  --threads 1 --workers 5 --verify --refine 5
# re-optimize chip capacitors on the EM data (snaps to standard 0402 values):
#   ... simulate.py --optimize-chips

# Hybrid-tuned notch: extraction, co-sim, full-wave check with bias trim, tolerance run, 10 MHz bias table
# (~10 min on 8 vCPU; add --stages 2 --channel 10 for the two-stage version, ~25 min)
PATH="$HOME/opt/openEMS/bin:$PATH" uv run python designs/hybrid-tuned-notch/simulate.py \
  --workers 4 --verify --refine 3 --tolerance 100 --bias-table 10
```

openEMS is built from source (`~/opt/src/openEMS-Project` → `~/opt/openEMS`) against conda-forge dependencies in the micromamba env `~/opt/mamba/envs/oems`. The `csxcad`/`openems` Python packages are installed into `sim/.venv` from that source tree. If `uv sync` removes them, reinstall with `uv pip install --no-build-isolation ~/opt/src/openEMS-Project/{CSXCAD,openEMS}/python` (set `CXXFLAGS`/`LDFLAGS` to both prefixes). On Apple Silicon macOS, `~/opt/src/build_openems_mac.sh <repo>/sim` rebuilds all of this; a Linux build does not carry over. The host CPU guard kills jobs above ~90% total CPU, so keep FDTD at ≤ 6 cores (`--threads 3 --workers 2`).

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
- **Deep (≥ 60 dB) nulls: use EM/circuit co-simulation.** Replace every chip component and varactor with a 50 Ω `AddLumpedPort` in the same gap box, extract the N-port once, then terminate the ports in Python. Keep the layout and x-mesh exactly mirror-symmetric so mirrored excitations come for free. A port that sits on the symmetry axis flips sign under the mirror. A −60 dB null is only ~100 kHz wide, so solve the bias voltages on the EM data and confirm with a pure lumped-element full-wave run at `EndCriteria=1e-6`. Port-vs-lumped-element mesh differences shift the full-wave null ~5 MHz (only ~25 dB at the co-sim voltages), so correct the bias by space mapping: fit the co-sim bias V′ that reproduces the full-wave S21, then rerun at V_target + (V_used − V′) on a 10 kHz grid near the target. Below ≈ −50 dB the FDTD truncation floor (EndCriteria 1e-6) makes S21 vs bias noisy, so Newton/secant trimming stalls at 50–68 dB; `simulate.py` reports the deepest cached null within ±5 MHz.
- **Lumped-port extraction needs a resistor-weighted voltage.** The default centre-line voltage and mid-plane current are 1–3 % non-reciprocal on a 0.6 mm pad, which fakes ~10 dB of null depth and shifts the notch by tens of MHz. Use `_port_waves` in `designs/hybrid-tuned-notch/simulate.py` (Thevenin source wave, voltage averaged over the port's resistor lines).
- **Never model "no capacitor" as a large series C** (e.g. 1 nF): its long tail keeps the run from ending. `LEtype=1` accepts R-L without C.
- **Check tuning coverage every ~10 MHz and on two meshes.** A 100 MHz target grid hides holes between PIN states or varactor ranges.
- **Compare designs only with the same losses.** `absorptive-pair-notch` and the `frontier-*` designs use lossless copper and 0.10 Ω chips, so their published widths and losses are optimistic; `designs/hybrid-tuned-notch/compare.py` re-runs two of them with loss.
- **Two-bias null feasibility has a closed form.** Reduce the board to line ports 1–2 and varactor ports a, b. With p = Y1aY1b/Y21 and K = (Yab − Y1a²/Y21)(Yab − Y1b²/Y21), S21 = 0 has a real-reactance solution only if Re √K ≥ G = Re(Yaa + Yvar − p). `Cosim.margin` in `designs/six-part-notch/simulate.py` uses it as a smooth coverage score; scoring missed targets by "pF distance to a null" misranked copper badly.
- **A pair tuned with two different voltages is not symmetric: S22 ≠ S11.** Never mirror S11 into S22 when writing an `.s2p`; take it from the co-sim matrix or from a second run driven at port 2, and check that the largest singular value stays ≤ 1. `designs/hybrid-tuned-notch/simulate.py` still mirrors it, so the S22 column of its `.s2p` files is not valid (S11 and S21 are).
- **Narrow gaps need a fine mesh.** With 0.35–0.4 mm gaps, 720 µm / 4-layer meshes gave 3.5–4 dB worse return loss and about 0.55 dB more passband loss than 360 µm / 6 layers, and 250 µm / 8 still added about 1 dB of return loss. Search coarse, report fine.
- **The SMV2202 SPICE fit overstates Cj by 36–39 % at 12–14 V** relative to the datasheet's typical C_T table (`constraints.CT_TABLE_PF`). Check the top of any tuning range with both.
- **Narrow-notch width is set by resonator Qu, not topology:** for any first-order absorptive notch, BW₋₃dB ≳ 2·f0/Qu. SMV220x + FR408 resonators reach Qu ≈ 25–60 over 2.2–2.8 GHz. Use tapped (not open-end) line coupling to keep Qe ≈ Qu across the tuning range. Keep tap feed lines short: a long thin tab (~15 mm of 0.3 mm line) resonates with Cc and puts a tunable spurious dip 0.6–0.9 GHz below the notch.
- **Substrate loss:** Convert `tanδ` to dielectric conductivity at the band center via `kappa = 2 * pi * f_ref * EPS0 * er * tand`. Use `PEC` sheets for initial topology screening to avoid conducting-sheet ADE instability inside PML regions.

## Rejected Topologies (Do Not Re-Propose)

The following topologies were screened in `openEMS` 3D FDTD and **removed** because they do not fit this narrow-notch use case:
- **Candidate A (directly connected capacitively terminated shunt stub):** Too broadband (`33–57%` −3 dB FBW vs `≤10%` narrow-notch target) and Bank 0's 2nd harmonic enters the 2–8 GHz passband at `7.96 GHz`.
- **Candidate C (varactor-loaded transverse dumbbell DGS):** Too broadband (`20–120%` −3 dB FBW) with ground-plane radiation and enclosure-spacing sensitivity.
