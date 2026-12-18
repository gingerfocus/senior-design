# Candidate configurations for a variable 2–8 GHz notch

These are parameterized **starting models** screened in `openEMS` 3D FDTD before full HFSS modeling. The intended quantity is the frequency of a selectable transmission minimum, `f0 = argmin |S21|`, rather than the union of frequencies attenuated by a broad stopband. All dimensions below are engineering seeds unless explicitly attributed to a paper.

| Design | RF mechanism | Status | Principal finding / concern |
|---|---|---|---|
| **Split-Ring Resonator** (`sim/designs/split-ring-resonator`) | Side-coupled varactor-loaded split ring (formerly Candidate B) | **Active** | Achieves narrow `0.2–1.7%` FBW; seed rings need ~0.65× scaling and tighter/dual-ring coupling to exceed 20 dB depth |
| **Interdigital Notch** (`sim/designs/interdigital-notch`) | Scaled meandered interdigital resonator with bottom DC-block cap and top-right varactor (formerly Circuit B) | **Active** | Compact (`4.41 × 3.57 mm` on Isola FR408, `εr = 3.65`); cleanly tunes **2.20–2.81 GHz** (centered at 2.50 GHz) with `C_var = 0.48–0.94 pF` and `26–35 dB` depth |
| **Absorptive-Pair Notch** (`sim/designs/absorptive-pair-notch`) | Jachowski absorptive pair: two tapped, SMV2201-tuned shorted stubs with shared-via + C12 coupling on a straight 50 Ω line | **Active** (previous best) | Two bias voltages give a **≥ 60 dB null anywhere in 2.17–2.83 GHz** in EM/circuit co-sim with standard 0402 parts; trimmed pure full-wave nulls reach 50.5–67.6 dB. Simulated widths: BW₋₃dB 141–195 MHz, BW₋₁₀dB 62–68 MHz, BW₋₂₀dB 18.5–27 MHz. The −3 dB < 50 MHz goal is below the varactor-Q floor (≈ 75–95 MHz); see `docs/absorptive-notch-research.md` |
| **Hybrid-Tuned Notch** (`sim/designs/hybrid-tuned-notch`) | Absorptive pair with PIN-switched coarse and SMV2202 fine tuning, coupled to an unbroken 50 Ω line by an edge gap and a 12 nH inductor; one or two stages | **Active — best performer** | Full-wave with copper loss, 2.2–2.8 GHz. One stage: 58.5–68.5 dB null, BW₋₃dB 94–145 MHz. Two stages: ≥ 45 dB over 10 MHz, BW₋₄₀dB 12–20 MHz. Passband loss ≤ 0.9 dB over 1.5–3.5 GHz, no 1.5 GHz spur. Needs PIN bias current; see `docs/hybrid-tuned-notch.md` |
| **Six-Part Notch** (`sim/designs/six-part-notch`) | Absorptive pair with only six parts: each resonator is ground via – printed bent stub – SMV2202 – floating island – 1.1 pF – ground; island edge-coupled to the line, printed T-head C12, 100 kΩ bias resistors | **Active — fewest parts** | Co-sim on the 360 µm mesh with loss: BW₋₃dB 156–179 MHz, worst passband loss 0.69–0.85 dB, return loss ≈ 10 dB; pure full-wave null ≥ 65 dB at 2.2–2.7 GHz; reach 2.20–2.79 GHz with datasheet-typical C(V) (2.20–2.62 GHz with the SPICE fit) inside 1–14.5 V. See `docs/six-part-notch.md` |
| ~~Candidate A~~ | Directly connected capacitively terminated shunt stub | **Removed (does not fit use case)** | `openEMS` 3D FDTD showed `33–57%` −3 dB FBW (far too broadband for narrow-notch filtering) plus Bank 0's 2nd harmonic entering the passband at `7.96 GHz` |
| ~~Candidate C~~ | Varactor-loaded transverse dumbbell DGS | **Removed (does not fit use case)** | `openEMS` 3D FDTD showed `20–120%` −3 dB FBW (broadband stopband) plus ground-plane radiation and enclosure-spacing sensitivity |

## Common architecture and range assumption

Switched bands with fine tuning are accepted for this project. For each alternative, build four independent two-port filter coupons, then select one with an input SP4T and an output SP4T. This keeps inactive resonators outside the selected RF path. Each coupon has a fine analog varactor control. First simulate coupons individually; combine their S-parameters with the switches in a circuit simulator before modeling the complete switch PCB.

| Bank/address | Intended center coverage (GHz) | Nominal center (GHz) | Frequency ratio |
|---|---:|---:|---:|
| 0 / `00` | 2.0–3.0 | 2.45 | 1.50 |
| 1 / `01` | 2.9–4.4 | 3.57 | 1.52 |
| 2 / `10` | 4.2–6.2 | 5.10 | 1.48 |
| 3 / `11` | 6.0–8.0 | 6.93 | 1.33 |

These are design targets; calibration must establish the actual intervals and overlap. At fixed inductance, `f ∝ 1/sqrt(C_total)`, so a 4:1 center range would require approximately 16:1 **total** capacitance ratio. Parasitic capacitance reduces the usable ratio. Distributed stubs require their transmission-line equation instead, and changing capacitance also changes coupling, loss, and bandwidth.

The [pSemi PE42542](https://www.psemi.com/pdf/datasheets/pe42542ds.pdf) is an example of a two-bit SP4T with frequency rating extending beyond 8 GHz. Its published insertion loss is 1.10 dB per switch at 3 GHz, so two selectors materially increase system loss. Use its manufacturer S-parameters and package layout; do not represent it as an ideal connection in final assessment. Binary firmware addresses must be translated to the selected switch's truth table. Firmware `RF_ENABLE` is an external gate/mute abstraction and does not imply this chip has an enable input. Route DC-blocked RF to switch ports when filter bias could be present.

## Shared substrate and simulation setup

Use a two-layer RO4350B starting stackup: dielectric thickness `h = 0.508 mm`, copper `t = 0.035 mm`, solid ground except candidate C. Enter design permittivity `εr = 3.66`, and use `tanδ = 0.0037` as a conservative constant seed. The [Rogers material datasheet](https://www.rogerscorp.com/-/media/project/rogerscorp/documents/advanced-electronics-solutions/english/data-sheets/ro4000-laminates-ro4003c-and-ro4350b---data-sheet.pdf) distinguishes process and design dielectric constants; its quoted loss is frequency-dependent. Confirm the purchased stackup and repeat with dielectric/roughness tolerances.

Coordinates: propagation is x, board width is y, ground top surface is z=0, substrate occupies 0≤z≤h, top traces begin at z=h. A `W50 = 1.10 mm` line is approximately 50.6 Ω using a thin-conductor quasi-static estimate. A `Wr = 0.35 mm` resonator trace is approximately 91 Ω with effective permittivity about 2.64. Resolve actual impedance and fringing in HFSS; these calculations do not include copper thickness.

* Driven Modal, two 50 Ω lumped ports at line ends. Each rectangular port sheet connects strip to ground; integration line goes from signal to reference conductor. Keep ports at least 8 mm of uniform feed line from the resonator initially; compare extended feed lengths and de-embed to common coupon reference planes. Wave ports are an alternative, but require sufficiently wide/tall cross sections and ground reference.
* Finite-conductivity copper, substrate loss, actual capacitor pads, and at least initial via cylinders. Use PEC only for the first loss-free topology check, then replace it before reporting depth or passband loss.
* Air region extends at least 37.5 mm from exposed board metal at a 2 GHz sweep minimum with a radiation boundary; if sweeping down to 1 GHz, increase that to 75 mm. This follows the [Ansys radiation-boundary quarter-wavelength guidance](https://ansyshelp.ansys.com/public/views/secured/electronics/v261/en/subsystems/hfss/Content/HFSS/AssigningRadiationBoundaries.htm). Increase padding to check sensitivity, especially for slots in ground. PML is an alternative with its own convergence check.
* Adaptive solutions at 2, 5, and 8 GHz (or per-bank endpoints and midpoint), initial maximum ΔS=0.02; repeat selected difficult states at 0.01. Locally mesh diode gaps, pads, slot ends, vias, and coupling gaps. Refine until center shifts <1% and notch depth changes <1 dB, rather than treating the initial ΔS criterion as sufficient by itself.
* Sweep 2–8 GHz initially, then 1–12 GHz for spurious responses with the larger air region. Use discrete verification near narrow minima and both stopband edges; interpolation can miss a narrow notch. Begin 10 MHz spacing, then refine near the minimum to resolve both center and bandwidth.

### Diode model and bias interface

A tunable effective capacitance is a simulation parameter, not a promise that a selected part produces it at a given voltage. Start with `Ceff = 0.20, 0.30, 0.45, 0.65, 0.85 pF`. For realism, sweep equivalent series `Rs = 0.5, 1, 2, 4 Ω`, package/interconnect `Ls = 0.05, 0.15, 0.30 nH`, and extra pad capacitance `Cp = 0, 0.03, 0.08 pF`. These are sensitivity assumptions; replace them with device-specific models. The capacitance-only result is an optimistic upper bound. At 8 GHz, 0.3 nH already has about 15 Ω reactance.

A useful bias arrangement is two varactors in anti-series with common cathodes: `RF node — diode — bias node — diode — RF ground/other ring end`. Inject positive reverse bias at the middle node through a high resistance; give both outer nodes DC reference paths without shorting their RF behavior. With equal junction capacitances, `Ceff ≈ Cj/2` before parasitics. The intermediate cathode must remain an RF floating node, so model its feed and pads. For a floating ring, a second 100 kΩ reference resistor from one ring node to ground establishes DC potential. Directly placing a lone varactor across a ring split or continuous-ground slot can short its DC bias through the remaining metal; do not omit the DC circuit.

The [MACOM MA46 family datasheet](https://cdn.macom.com/datasheets/MA46%20Series.pdf) is a starting source for C(V), package choice, and reverse-bias limits, not an endorsement of every family member at 8 GHz. The flip-chip MA46H120 is a literature precedent for the DGS candidate. Verify availability and part-specific minimum/maximum capacitance, voltage rating, and high-frequency parasitics before procurement. Keep the controller's voltage ceiling below the selected part's allowed reverse voltage, including amplifier error and transients; a paper's voltage setting does not transfer to another package.

The firmware supplies a DAC command and bank address. Use an external low-noise amplified DAC bias stage, supply decoupling, and a resistor near each RF bias node; ESP32 pins cannot generate a microwave tuning signal or a high reverse-bias voltage directly. Initial bias resistor: 100 kΩ, swept up to 1 MΩ. Model the physical bias trace, resistor parasitic capacitance, and bypass capacitors; a large generic lumped choke is not broadband isolation across 2–8 GHz. Each calibration row must record **bank, frequency, DAC code, measured voltage**, and valid limits.

For HFSS diode gaps, use rectangular lumped RLC sheets and current-flow lines across the gap. [Ansys lumped RLC instructions](https://ansyshelp.ansys.com/public/Views/Secured/Electronics/v252/en/Subsystems/HFSS/Content/HFSS/AssigningLumpedRLCBoundaries.htm) support series/parallel representation; version behavior differs. Ensure `Rs + jωLs + 1/(jωCeff)` is modeled as a **series** impedance. If the installed dialog only supports parallel RLC, use adjacent individual sheets for R, L, C or circuit co-simulation. Put pad `Cp` in parallel separately. Never enter all three values into a parallel-only boundary and call it a series diode model.

## Rejected candidates (removed)

* **Candidate A (directly connected capacitively terminated shunt stub):** Removed — does not work for this narrow-notch use case. Full-wave `openEMS` screening across all 4 banks (`Ceff = 0.20–0.85 pF`) produced `33.1–56.6%` −3 dB fractional bandwidth (far above the `≤10%` narrow-notch target) and a Bank 0 second harmonic entering the 2–8 GHz passband at `7.96 GHz`.
* **Candidate C (varactor-loaded transverse dumbbell DGS):** Removed — does not work for this narrow-notch use case. Full-wave `openEMS` screening across all 4 banks produced `20.3–120.1%` −3 dB fractional bandwidth (an overly broad stopband) along with ground-plane radiation and enclosure-spacing sensitivity.

## Active design 1: Side-coupled varactor-loaded split-ring resonator (`sim/designs/split-ring-resonator`)

**Why test:** a potentially narrower notch with independently adjustable feed coupling; useful when preserving nearby frequencies matters. A measured precedent is [Kim et al., compact SRR/varactor stopband filters](https://www.sciencedirect.com/science/article/abs/pii/S1434841112000490), which reports a 19.8% tuning range near 4 GHz. That result motivates the topology; it does **not** validate this design's per-bank intervals or 4:1 aggregate range.

Use a 36×26 mm coupon and 36 mm-long through line centered at y=0. Place one rectangular split ring at x=18 mm on +y side, parallel to the line. Outer side lengths per bank: **8.0, 5.5, 4.0, 3.0 mm**. Ring trace width 0.35 mm; nearest ring edge is `g_couple = 0.20 mm` from the through trace edge. Put a 0.25 mm split at the midpoint of the ring's far side; connect the two ring ends through an anti-series pair with common-cathode bias. A 100 kΩ ring-to-ground resistor sets DC reference. Model that ground connection and bias route away from the coupling region.

These square sizes are seeds, not calculated resonances. Sweep outer side 0.7–1.3× the seed, coupling gap 0.10–0.60 mm, and Ceff 0.20–0.85 pF. Extract the first useful resonance and fit `f0(C)` rather than relying on a bare half-wave perimeter. If the first notch is too shallow, simulate a symmetric second ring on −y or two longitudinal stages, then re-evaluate width and spurious modes. Ring inductance, split-pad capacitance, and coupling must be fitted together. Main risks: shallow notch at low capacitance, bias-wire loading, frequency splitting for multiple rings, and insufficient tuning overlap.

## Active design 2: Scaled meandered interdigital notch (`sim/designs/interdigital-notch`)

**Why test:** compact series-embedded resonator (adapted from the meandered interdigital notch topology) with a split bottom bridge loaded by a lumped DC-blocking capacitor (`47 pF`) so reverse bias can be applied to a varactor across the top-right gap without shorting DC.

* **Substrate:** Isola FR408 (`εr = 3.65`, `tanδ = 0.011`, `h = 0.508 mm`, `W50 = 1.10 mm`).
* **Scaled geometry (`2.80×`):** `4.41 × 3.57 mm` body, `0.70 mm` end pads, `0.21 mm` finger width and inter-finger/tip gap, `0.30 mm` bottom DC-block gap (`C_block = 47 pF`, `0.15 Ω` ESR).
* **`openEMS` 3D FDTD result:** Sweeping `C_var = 0.48–0.94 pF` tunes cleanly from **2.81 GHz** through **2.50 GHz** (`0.67 pF`, `26.4 dB` depth at `Rs = 1 Ω`) down to **2.195 GHz** (`32.1–34.6 dB` ideal depth, `6.9–10.8%` −10 dB FBW).

## Active design 3: Absorptive-pair notch (`sim/designs/absorptive-pair-notch`)

**Why:** a conventional reflective notch cannot reach −60 dB with Qu ≈ 50 varactor resonators. The Jachowski absorptive pair can: the line path cancels the resonator path, so the null depth is unlimited for any Qu and is set only by two bias voltages. Background, references and the width floor are in [absorptive-notch-research.md](absorptive-notch-research.md).

**Layout:**
- **Board and line:** FR408, 59 mil, board 52.6 × 41.4 mm. A straight 50 Ω line runs along it.
- **Coupling caps:** two 0402 coupling caps `Cc = 0.6 pF` sit at x = ±10 mm, so the coupling points are ≈ 90° apart. Each feeds a 0.3 mm tab.
- **Taps:** each tab taps its stub 5 mm above the stub's open end.
- **Stubs:** two 3 × 9 mm stubs with a 2 mm gap, joined at the top by a 2.4 mm bridge. The bridge carries a shared **1.4 mm ground via**, which provides the magnetic k12.
- **Gap cap:** `C12 = 0.15 pF` (0402) bridges the open ends.
- **Varactors:** each open end feeds an **SMV2201-040LF** through a `Cs = 10 pF` DC block.
- **Bias:** a 100 kΩ resistor to each cathode pad.

**Method:**
- **Co-simulation:** every chip and varactor becomes a 50 Ω lumped port. A single 9-port openEMS extraction (five runs, using mirror symmetry) is then terminated in Python with the chip model and the Skyworks SPICE model.
- **Bias solve:** (V1, V2) is solved for a null at each target.
- **Full-wave check:** every state is re-run as a pure lumped-element full-wave model at EndCriteria 1e-6. The bias is then trimmed from the full-wave results, as the controller would do on hardware: space mapping first, then local Newton and secant steps.

| f_t (GHz) | V1 / V2 co-sim (V) | null co-sim | BW₋₃dB co-sim (MHz) | BW₋₁₀dB (MHz) | BW₋₂₀dB (MHz) | trimmed full-wave V1 / V2 (V) | pure full-wave null (offset from f_t) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2.20 | 2.31 / 2.67 | > 290 dB | 195 | 66 | 20.0 | 2.442 / 2.613 | **58.8 dB** at +0.2 MHz (BW₋₃dB 194 MHz) |
| 2.35 | 3.64 / 4.15 | > 290 dB | 174 | 62 | 18.5 | 3.791 / 4.117 | **50.5 dB** at +0.7 MHz (BW₋₃dB 174 MHz) |
| 2.50 | 5.26 / 6.01 | > 290 dB | 161 | 62 | 19.5 | 5.411 / 6.020 | **62.9 dB** at +1.8 MHz (BW₋₃dB 163 MHz) |
| 2.65 | 7.35 / 8.57 | > 290 dB | 150 | 65 | 22.0 | 7.561 / 8.627 | **59.2 dB** at +1.4 MHz (BW₋₃dB 155 MHz) |
| 2.80 | 10.39 / 12.43 | > 290 dB | 141 | 68 | 27.0 | 10.599 / 12.539 | **67.6 dB** at +0.6 MHz (BW₋₃dB 149 MHz) |

- **Full-wave depth:** the trim loop ran two space-mapping passes, Newton steps, and a full-wave-only secant fit, about 6–9 runs per target.
  - The pure lumped-element full-wave nulls reach **58.8 / 50.5 / 62.9 / 59.2 / 67.6 dB** within 0.2–1.8 MHz of the target.
  - The co-sim voltages alone give only ~25 dB, because the full-wave null sits ~5 MHz low.
  - Below about −50 dB the full-wave S21 stops responding smoothly to bias. This is the FDTD truncation floor (EndCriteria 1e-6 ≈ −60 dB residual energy), so the last few dB at 2.35/2.65 GHz could not be trimmed reliably in openEMS.
  - Confirm ≥ 60 dB at every state with HFSS (adaptive mesh, interpolating sweep) or on hardware with the two-voltage trim. The trim needed is only ≈ 0.1–0.2 V away from the co-sim voltages.
- **Passband:** ≤ 0.86 dB loss and S11 ≤ −13 dB over 1.7–3.5 GHz, outside ±250 MHz of the notch.
- **Spurious response:** the only one is a −2 to −4 dB parasitic tab resonance at 1.50–1.55 GHz. This is why `evaluate.py` reports a 2.2–3.7 dB worst "passband IL" over its 1.5–3.5 GHz window.
- **Tolerance:**
  - The null survives Cc ± 10 %, Cs ± 5 % and C12 = 0.13–0.16 pF at 2.17, 2.2, 2.35, 2.5, 2.65, 2.8 and 2.83 GHz.
  - All of those cases stay within 2.0–13.9 V bias.
  - Use a tight-tolerance (±0.02–0.05 pF) part for C12.
- **Width:** the −3 dB width (141–195 MHz) is about 1.6–2× the 2f0/Qu floor. It does **not** meet a < 50 MHz −3 dB goal, and no SMV220x/FR408 design can. The −20 dB width (18.5–27 MHz) does.
- **Narrower variants:** BW₋₃dB 70–120 MHz is possible, but only with a stronger tab-mode spur (3–15 dB passband dips). The cleaner SMV2202 variant (Cs ≈ 1.24 pF) holds BW₋₃dB to 142–168 MHz with ≤ 1.3 dB loss, but standard parts only cover 2.35–2.65 GHz with it. Both are recorded in `sim/out/absorptive-pair-notch/explore.jsonl`.

## Active design 4: Hybrid-tuned absorptive notch (`sim/designs/hybrid-tuned-notch`) — best performer

**Why:** the width of an absorptive notch cannot go below 2·f0/Qu, and a varactor that has to tune the whole band sets Qu. Here two PIN-switched capacitors do the coarse tuning, so the varactor stores less energy. A chip inductor and an edge gap replace the tap lines, which removes the 1.5 GHz spur. Literature review, parts, bias tables and limits are in [hybrid-tuned-notch.md](hybrid-tuned-notch.md).

**Layout (per stage, board 55.2 × 17.1 mm; two stages 95.2 × 17.1 mm, 40 mm apart):**
- **Stubs:** two mirror-image shorted stubs, 6.3 × 1.5 mm, with 2.1 × 1.0 mm legs, 0.4 mm from a straight 50 Ω line.
- **Line coupling:** the 0.4 mm gap plus one 12 nH 0402 inductor from line to stub.
- **Tuning:** 0.5 pF and 0.25 pF, each behind an SMP1340-040LF PIN diode, and an SMV2202-040LF behind 1.3 pF.
- **Resonator coupling:** printed fingers with a 0.4 mm gap.

| | One stage, full-wave | Two stages, full-wave, 10 MHz channel |
|---|---|---|
| Rejection | 58.5–68.5 dB at the target | 45.2–56.8 dB at the worst point of the channel |
| BW₋₃dB | 94–145 MHz (≤ 5.2 %) | 149–222 MHz (≤ 8.1 %) |
| BW₋₄₀dB | 1.0–1.7 MHz | 12–20 MHz |
| Worst loss / return loss, 1.5–3.5 GHz | 0.66 dB / 14.4 dB | 0.87 dB / 15.5 dB |
| Gates | all pass at 7 of 7 targets | all pass at 7 of 7 targets |

- These figures include copper loss; the design 3 figures above do not. With the same losses, design 3 gives BW₋₃dB 147–195 MHz and 3.6–4.3 dB worst loss.
- **Needs:** +10 mA per ON diode (up to 40 mA per stage), −10 V for OFF, and tight 0.5 and 0.25 pF capacitors (±0.02 pF).
- **Open:** no HFSS package yet (`export_hfss.py` does not cover this design), and nothing is measured.

## Active design 5: Six-part absorptive notch (`sim/designs/six-part-notch`) — fewest parts

**Why:** the other absorptive designs need 9–20 parts. Here the line couples to a floating island instead of the stub, one 1.1 pF capacitor per resonator is DC block, RF return and loss dilution at once, and the resonator-to-resonator coupling is printed, so the whole board has two varactors, two capacitors and two bias resistors. Review, layout, results and limits are in [six-part-notch.md](six-part-notch.md).

**Layout (copper 28.0 × 9.2 mm; simulated board 61.0 × 17.6 mm):** islands 12.5 × 0.7 mm, 0.35 mm from the line; bent grounded stubs (1.1 × 3.2 mm plus a 1.4 × 3.1 mm arm); centre fingers with 4.4 mm T-heads, 0.4 mm apart; through line narrowed to 1.84 mm beside the islands.

- Same loss model as design 4, so the widths compare directly: 156–179 MHz against 94–145 MHz (hybrid) and 147–195 MHz (old pair, with loss).
- **Full-wave (360 µm mesh, datasheet C(V), two bias corrections):** 65 dB or deeper at 2.2, 2.3, 2.4, 2.5, 2.6 and 2.7 GHz. Over 1.5–3.5 GHz all gates pass at 2.2–2.5 GHz; at 2.6 and 2.7 GHz the worse port has 9.99 and 9.94 dB return loss. A fixed 17 dB stopband at 4.1 GHz fails the gates over the 2–8 GHz window that `evaluate.py` uses by default. On the 250 µm mesh the co-sim passes every gate at all six targets.
- **Fabrication corners (etch ±0.05 mm, εr ±0.1, thickness ±5 %):** no tuning holes, but the bottom of the range moves between 2.12 and 2.24 GHz and worst return loss between 7.3 and 11.0 dB.
- **Open:** no margin at 2.20 GHz; return loss sits on the 10 dB gate on the 360 µm mesh; the top of the reach depends on which varactor C(V) is right above 10 V; no HFSS package and nothing measured.

## Decision and verification gates

Begin with A to verify the control-to-resonance workflow, then compare B for selectivity and C for broader rejection. Give all three the same stackup, frequency definition, parasitic corners, and calibration format.

1. For every bank, solve ideal-C states, then realistic diode/bias states. Track the same fundamental notch branch; an unrelated harmonic minimum is not successful tuning.
2. Report f0, S21(f0), absolute/Fractional −3 dB notch bandwidth, −10 dB rejection bandwidth, and worst passband insertion loss/return loss outside the notch guard region. Define coupon −3 dB width using the absolute `S21 ≤ −3 dB` crossings surrounding the tracked notch; state the guard region explicitly. For an assembled switched path, report baseline-relative width separately because selector insertion loss can already approach or exceed 3 dB, making an absolute width misleading or undefined. A usable narrow-notch provisional target is ≤10% fractional width, ≥20 dB rejection, coupon passband loss ≤1 dB, and return loss ≥10 dB outside ±1.5 notch bandwidths. These are project goals, not measured results; revise if the user needs a broad bandstop.
3. Confirm that the union of **validated center intervals** includes every target from 2.0 to 8.0 GHz and that neighboring banks overlap after tolerance. Test targets every 100 MHz plus both band edges and overlap boundaries. A successful S21 minimum anywhere in a giant stopband does not demonstrate useful selectivity.
4. Sweep substrate εr ±0.1, h ±5%, etch width/gap ±0.05 mm, diode model corners, and bias-feed parasitics. Record states where a 20 dB notch cannot be obtained; do not hide them in an interpolated LUT.
5. Cascade the switch and launch S-parameters and state the assembled path loss separately. Budget ≥2.2 dB for the pair of PE42542 switches at 3 GHz before adding coupons and launches; use the full frequency-dependent model for other frequencies. RF on/off leakage and isolation also require assembly verification.
6. On fabricated coupons, use VNA S21/S11 under stepped bias, establish voltage limits, produce monotonic per-bank lookup tables, and load those into the ESP32 scaffold. External blocker frequency/level events drive tuning; the MAX30102 supplies independent optical telemetry. Validate wanted-channel loss at the selected blocker notch, pulsed-power handling, and detector-to-notch settling time in hardware; steady-state S-parameters do not establish pulse response.

Machine-readable seeds are in [initial-parameters.json](../sim/initial-parameters.json). The geometry and actuator connection still require CAD implementation and calibration. Neither the JSON nor the firmware example constitutes an Ansys HFSS simulation result.
