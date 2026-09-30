# Three HFSS candidate configurations for a variable 2–8 GHz notch

These are parameterized **starting models**, not simulated designs or established 2–8 GHz products. The intended quantity is the frequency of a selectable transmission minimum, `f0 = argmin |S21|`, rather than the union of frequencies attenuated by a broad stopband. All dimensions below are engineering seeds unless explicitly attributed to a paper. No HFSS project or S-parameter result is included.

| Candidate | RF mechanism | Best reason to test | Principal concern |
|---|---|---|---|
| A | Direct shunt capacitively terminated stub | Simple analytic tuning seed | Bandwidth and termination parasitics |
| B | Side-coupled split-ring resonance | Potentially narrower notch | Coupling depth and capacitance floor |
| C | Varactor-loaded defected ground | Strong return-path coupling | Broad rejection and radiation |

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

## A. Directly connected capacitively terminated shunt stub bank

**Why test:** simplest model for understanding center tuning and comparing theory to HFSS. Expect strong rejection with adequate coupling, but bandwidth and passband matching can vary substantially. This is a single-pole transmission-line candidate rather than a reproduction of a published geometry.

Each coupon has a 32 mm-long straight 50 Ω through line centered at y=0 on a 32×34 mm board. At x=16 mm, attach a 0.35 mm-wide perpendicular stub extending toward +y. Terminate its far end with the anti-series varactor pair to a grounded top pad, then a 0.30 mm-diameter ground via through the substrate. Start ground pad diameter 0.8 mm, device gap 0.25 mm, and include the via/pad in HFSS. Count stub length from through-line center to the RF terminal; tune that length once pad geometry is included. Add a 100 kΩ reference resistor from the through-line/stub node to ground so the outer varactor terminal has a defined DC potential even with DC-blocked ports.

Ignoring parasitics, the line input becomes a shunt short when

`Zr tan(2π f L sqrt(εeff)/c) = 1/(2π f Ceff)`.

Using `Zr=90 Ω`, `εeff=2.6`, and `Ceff,min=0.20 pF` gives the following first-pass lengths. These deliberately use a capacitively shortened line, not a bare quarter-wave approximation.

| Bank | Stub L (mm) | Ceff at target low edge (pF) | Ceff at high edge (pF) |
|---|---:|---:|---:|
| 0 | 12.27 | 0.810 | 0.200 |
| 1 | 7.46 | 0.680 | 0.200 |
| 2 | 4.58 | 0.554 | 0.200 |
| 3 | 3.09 | 0.407 | 0.200 |

Sweep L ±20%, trace width 0.25–0.50 mm, and termination parasitics. If one stub has insufficient rejection, add a second identical shunt stub at a second x position and sweep their spacing; do not assume the two-notch interaction preserves the original bandwidth. Main risk: actual pad capacitance and grounded termination inductance prevent the optimistic high endpoint.

## B. Side-coupled varactor-loaded split-ring resonator bank

**Why test:** a potentially narrower notch with independently adjustable feed coupling; useful when preserving nearby frequencies matters. A measured precedent is [Kim et al., compact SRR/varactor stopband filters](https://www.sciencedirect.com/science/article/abs/pii/S1434841112000490), which reports a 19.8% tuning range near 4 GHz. That result motivates the topology; it does **not** validate this design's per-bank intervals or 4:1 aggregate range.

Use a 36×26 mm coupon and 36 mm-long through line centered at y=0. Place one rectangular split ring at x=18 mm on +y side, parallel to the line. Outer side lengths per bank: **8.0, 5.5, 4.0, 3.0 mm**. Ring trace width 0.35 mm; nearest ring edge is `g_couple = 0.20 mm` from the through trace edge. Put a 0.25 mm split at the midpoint of the ring's far side; connect the two ring ends through an anti-series pair with common-cathode bias. A 100 kΩ ring-to-ground resistor sets DC reference. Model that ground connection and bias route away from the coupling region.

These square sizes are seeds, not calculated resonances. Sweep outer side 0.7–1.3× the seed, coupling gap 0.10–0.60 mm, and Ceff 0.20–0.85 pF. Extract the first useful resonance and fit `f0(C)` rather than relying on a bare half-wave perimeter. If the first notch is too shallow, simulate a symmetric second ring on −y or two longitudinal stages, then re-evaluate width and spurious modes. Ring inductance, split-pad capacitance, and coupling must be fitted together. Main risks: shallow notch at low capacitance, bias-wire loading, frequency splitting for multiple rings, and insufficient tuning overlap.

## C. Varactor-loaded dumbbell defected-ground resonator bank

**Why test:** a compact, strongly coupled alternative that modifies the microstrip's return-current path. It naturally tends toward a broad stopband. It may fail a narrow-notch requirement even if its center can be selected.

[Zeng and Bai's 2021 dual-slot DGS filter](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_article/-char/en) is the most relevant reference: the full paper reports center tuning approximately 2.5–5.5 GHz. Its 1.8–8.0 GHz statement concerns the union of broad rejection-band edges; do not claim a single notch center sweeps that entire span. The paper's three varactors and line-compensation stubs make it more complex than the single-cell seed below.

Use a 40×30 mm coupon with a 40 mm straight 50 Ω top line. In ground directly below x=20 mm, remove two square apertures, one on each side of y=0, connected by a narrow slit across the feed direction. For bank 0 start square side `a=5.0 mm`, slit width in x `s=0.30 mm`, and aperture-edge separation in y `d=2.0 mm`. Aperture centers are `(20, ±(a+d)/2)`; the connector slit spans `x=20±s/2`, `y=−d/2…+d/2`. Thus the dumbbell long axis lies along y, transverse to the top line. Place a small anti-series varactor bridge across the slit in x at y=0: outer terminals contact the two ground banks at x=20±s/2, and the center cathode gets an insulated bias feed. Both outer terminals are at DC ground, while their RF differential is provided by the slot resonance. Keep bias feed metal from shorting the slot.

For banks 1–3 scale `a,d` by **0.69, 0.48, 0.35**, respectively; retain a manufacturable 0.20–0.30 mm slit/device gap and actual pad sizes instead of scaling the diode package. These scale factors follow the ratio of nominal center frequencies and only seed geometry; loaded DGS scaling is not exact. Sweep `a` ±30%, d=0.5–3.0 mm, slit width 0.15–0.50 mm, and Ceff 0.20–0.85 pF. If this produces an overly broad stopband, compare narrower coupling and a two-slot variant; if passband matching is poor, add paired top-line stubs and optimize their dimensions after the unloaded DGS is understood. Main risks: radiation, altered ground reference, broad unwanted rejection, assembly loading underneath the slot, and package capacitance limiting the upper bank. Model the intended enclosure spacing; placing a metal shield immediately under the apertures can invalidate the free-space result.

## Decision and verification gates

Begin with A to verify the control-to-resonance workflow, then compare B for selectivity and C for broader rejection. Give all three the same stackup, frequency definition, parasitic corners, and calibration format.

1. For every bank, solve ideal-C states, then realistic diode/bias states. Track the same fundamental notch branch; an unrelated harmonic minimum is not successful tuning.
2. Report f0, S21(f0), absolute/Fractional −3 dB notch bandwidth, −10 dB rejection bandwidth, and worst passband insertion loss/return loss outside the notch guard region. Define coupon −3 dB width using the absolute `S21 ≤ −3 dB` crossings surrounding the tracked notch; state the guard region explicitly. For an assembled switched path, report baseline-relative width separately because selector insertion loss can already approach or exceed 3 dB, making an absolute width misleading or undefined. A usable narrow-notch provisional target is ≤10% fractional width, ≥20 dB rejection, coupon passband loss ≤1 dB, and return loss ≥10 dB outside ±1.5 notch bandwidths. These are project goals, not measured results; revise if the user needs a broad bandstop.
3. Confirm that the union of **validated center intervals** includes every target from 2.0 to 8.0 GHz and that neighboring banks overlap after tolerance. Test targets every 100 MHz plus both band edges and overlap boundaries. A successful S21 minimum anywhere in a giant stopband does not demonstrate useful selectivity.
4. Sweep substrate εr ±0.1, h ±5%, etch width/gap ±0.05 mm, diode model corners, and bias-feed parasitics. Record states where a 20 dB notch cannot be obtained; do not hide them in an interpolated LUT.
5. Cascade the switch and launch S-parameters and state the assembled path loss separately. Budget ≥2.2 dB for the pair of PE42542 switches at 3 GHz before adding coupons and launches; use the full frequency-dependent model for other frequencies. RF on/off leakage and isolation also require assembly verification.
6. On fabricated coupons, use VNA S21/S11 under stepped bias, establish voltage limits, produce monotonic per-bank lookup tables, and load those into the ESP32 scaffold. External blocker frequency/level events drive tuning; the MAX30102 supplies independent optical telemetry. Validate wanted-channel loss at the selected blocker notch, pulsed-power handling, and detector-to-notch settling time in hardware; steady-state S-parameters do not establish pulse response.

Machine-readable seeds are in [initial-parameters.json](../hfss/initial-parameters.json). The geometry and actuator connection still require CAD implementation and calibration. Neither the JSON nor the firmware example constitutes an Ansys simulation result.
