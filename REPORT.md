# Variable 2–8 GHz microstrip notch: research and design scaffold

Prepared 30 September 2026. Literature review, three HFSS candidates, and an ESP32/MAX30102 controller integration plan.

The configurations are unvalidated starting designs. The accompanying [firmware scaffold](firmware/README.md) requires measured calibration before enabling RF control.


## Variable microwave notch: project and validation plan

Prepared 30 September 2026. This is an initial research and implementation scaffold.

### Working interpretation

The desired device is a two-port microstrip bandstop filter whose **notch center** can be commanded between 2 and 8 GHz. This differs from a fixed filter that rejects the entire 2–8 GHz band. The ESP32 provides low-frequency control signals to external RF tuning hardware; the MAX30102 provides optical pulse samples. Neither device measures microwave frequency or attenuation.

The notch responds to a blocker: a high-magnitude RF pulse at a nearby frequency. A separate RF measurement path must identify blocker frequency and level and send detection events to the ESP32. The MAX30102 remains independent optical telemetry; its readings do not drive the notch. Manual serial commands provide a bench override. See the [blocker control plan](docs/blocker-control.md) for the event interface and unresolved measurement hardware.

Switched coarse bands with fine tuning are accepted for this project. The three proposed designs each use four coarse states with analog fine tuning. Their coverage intervals are design targets, not demonstrated results.

### Deliverables and how they fit

- [Literature review](docs/literature-review.md): published architectures, demonstrated tuning ranges, limitations, and source links.
- [HFSS configurations](docs/hfss-configurations.md): three alternative architectures and parameterized starting geometries. These are instructions for creating models, not solved HFSS projects.
- [Firmware](firmware/README.md): external blocker events, manual bench overrides, MAX30102 telemetry, external DAC and coarse selection interfaces, and calibration scaffolding.

### Specify before optimization

Record required notch depth, attenuation bandwidth definition, passband insertion loss, return loss, RF input power, switching time, allowable extra notches, substrate, footprint, and acceptable gaps or discontinuities when changing states. Also specify the wanted-channel frequency/bandwidth, blocker power threshold and pulse duration, detector update rate, and maximum response latency. Use the HFSS document's initial performance goals only as proposed targets until these requirements are agreed.

Frequency range alone does not define a successful filter. For example, a geometry may move its transmission minimum across the range while its notch becomes too shallow, or may introduce an unwanted harmonic in another part of the band.

### First experiment

1. Create the uniform 50-ohm feed line with the specified substrate and verify its transmission and matching before adding a resonator.
2. Build one resonator in each architecture. First sweep an ideal capacitance to establish the available mode and useful tuning range.
3. Add conductor/dielectric loss, device series resistance, package inductance, pads, vias, actual RF switches, and the bias network. Repeat the sweep. Ideal-capacitor coverage is insufficient evidence of practical coverage.
4. Add all coarse states and evaluate every state with inactive branches and their parasitics present. Check state transitions for coverage gaps and extra notches.
5. Manufacture only after mesh convergence and a credible component model. Use a calibrated VNA at the intended reference planes to measure S11 and S21 over a wider band than the nominal tuning interval.
6. At each coarse state and actual applied bias, record measured notch frequency, depth, bandwidth, passband behavior, temperature, and repeatability. Include amplifier offset and DAC supply variation in the calibration. Store only accepted monotonic segments in the firmware table.
7. Test manual requests at endpoints and across state boundaries, then inject blocker events to check threshold decisions, state selection, event expiry, and detector-to-notch latency. Finally repeat with the actual RF sensing path and pulsed RF input.

### Calibration record

Use this schema for laboratory records; it is intentionally empty of frequency-to-voltage data:

```csv
topology,board_revision,bank,bias_V,dac_code,notch_GHz,s21_min_dB,bw_3dB_MHz,temperature_C,source
```

Here `bw_3dB_MHz` means the absolute S21 <= -3 dB rejected interval around the selected notch, not 3 dB above the notch bottom. Store other rejection thresholds separately if the specification calls for them. `source` must identify an HFSS solution or a measured trace. Keep simulated data separate from measured data, and do not enable hardware with an arbitrary demonstration table. Calibration depends on the particular topology, board, switch wiring, bias stage, and devices.

### Why wide tuning needs special attention

For a fixed-inductance lumped resonator, f = 1/(2*pi*sqrt(L*C)). A 4:1 frequency change therefore needs a 16:1 **effective** capacitance change. Stray capacitance reduces the usable ratio, and a distributed microstrip resonator does not obey this simple expression over every mode. The calculation is a screening estimate, not a prediction for the proposed layouts.

Device loss and package parasitics must accompany the capacitance model. Skyworks' primary application note discusses varactor series-resistance effects and switched resonator approaches; its oscillator examples provide component-model context, rather than evidence of notch-filter performance. [Skyworks APN1012](https://www.skyworksinc.com/-/media/6070BE2B49DB4487B364B67FBD3A181C.pdf).

Use the MAX30102 breakout's schematic when wiring power. The bare IC uses separate 1.8 V and LED supplies; a module's regulators and I2C pull-ups determine what can connect directly to the ESP32. [Analog Devices MAX30102 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/max30102.pdf).

### Current evidence boundary

No HFSS solve, fabricated RF board, VNA measurement, or ESP32 hardware test is included in this scaffold. Firmware compile and software test results are documented separately. A calibrated control command sets an expected notch frequency; RF feedback would require additional RF measurement hardware.

---

## Prior literature: electronically tunable microstrip notch filters

Research scaffold prepared 30 September 2026. Scope: planar microstrip bandstop/notch filters with electrical tuning, especially evidence relevant to a desired **notch center anywhere from 2 to 8 GHz**. This is a focused prior-art review, not an exhaustive systematic review. Proposed hardware remains unbuilt and unsimulated.

### Main finding

The strongest directly inspected microwave example is Li, Chen, and Yang's measured 3.8–9 GHz coupled-microstrip filter. Its frequency ratio is about 2.37:1. Zeng and Bai's apparently matching “1.8–8.0 GHz” result describes the union of broad rejection bands; their center-frequency range is about 2.5–5.5 GHz. Neither demonstrates a narrow notch center swept continuously over the project's full 4:1 range. [Li et al., 2019](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/el.2019.1855), [Zeng and Bai, 2021, full paper](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_pdf/-char/en).

The practical scaffold should therefore investigate **coarse switched resonator bands plus fine varactor tuning**. Full 2–8 GHz coverage is an engineering target to verify in HFSS and on a VNA, not an achieved performance claim.

### Definitions needed before comparing papers

- **Center tuning range**: frequencies of the intended notch minimum, or explicitly defined stopband center, as bias changes.
- **Stopband edges**: frequencies at which transmission crosses a threshold such as −10 dB. A wide band rejecting 3–8 GHz does not put a narrow notch at every center in that interval.
- **Rejection**: −S21 at the notch in dB; larger is better. “Insertion loss at 4 GHz” inside a rejected band means attenuation, not passband loss.
- **Passband insertion loss**: attenuation outside the rejected band. Its frequency interval must be specified.
- **Bandwidth**: state the threshold, e.g. −3 dB, −10 dB, or −20 dB. These are not interchangeable.
- **Tuning percentage**: papers use different definitions. Report endpoints and ratio first. The symmetric definition `200 × (fmax−fmin)/(fmax+fmin)` gives 120% for 2–8 GHz, while `(fmax−fmin)/fmin × 100` gives 300%.

### Evidence table

“Inspected” describes material accessed for this review; an abstract-only entry is deliberately limited to abstract claims. A dash means a metric was not reliably recovered, not zero.

| Source | Structure / tuning mechanism | Verified frequency evidence | Verified performance / limitation | Material inspected |
|---|---|---|---|---|
| Hunter, 1981 [1] | Varactor-tuned microwave integrated filters; capacitively decoupled resonators on a uniform main line | Bandstop design 3.5–4.5 GHz | Three resonators, designed 1% bandwidth at 20 dB rejection; experiments and loss-inclusive analysis | Thesis abstract and Chapter 3 summary; suspended-substrate stripline, adjacent to microstrip |
| Wang et al., 2007 [2] | Compact slotted-ground microstrip resonator with embedded varactors | 13% tuning around 2.36 or 2.67 GHz | More than 40% area reduction versus comparator DGS structures | Author-institution full-paper PDF, abstract/intro |
| Huang and Lee, 2009 [3] | E-shaped patterned-ground microstrip cell and tunable resonator | Numerical tuning endpoints not reliably extracted | Compact cell with high Q and sharp transition; useful geometry precedent | Author-hosted PDF, introductory/design text only |
| Kim et al., 2012 [4] | Microstrip line coupled to SRRs and varactors; one-stage frequency and two-stage bandwidth variants | Frequency tuning 19.8% around a 4 GHz example | Around 20 dB rejected-band attenuation; maximum frequency-variant BW 5%; separate bandwidth variant has 19–34% 10 dB BW at 0–10 V | Publisher and author-lab abstracts |
| Lin et al., 2013 [5] | H-shaped DGS plus E-shaped defected microstrip, independently biased | Measured first notch 1.2–2.1 GHz; second 4.25–4.55 GHz | First >15 dB rejection, second >10 dB; high-frequency measured rejection worse than simulation | Publisher full paper, Section 3 and tables |
| Ebrahimi et al., 2018 [6] | Dual-mode planar circuit; microstrip inductive traces, ground coupling trace, varactors | Measured center 0.66–0.99 GHz | 27 dB rejection; ~18% −3 dB fractional stopband BW; PB loss <0.55 dB | Author preprint full text |
| Li et al., 2019 [7] | Nine symmetric coupled resonator pairs, back-to-back varactors, double ground vias | Measured center 3.8–9 GHz at 0–25 V; simulated 3.95–9 GHz | Measured rejection >40 dB; reported PB loss <1 dB; many resonators required | Publisher full text |
| Zeng and Bai, 2021 [8] | Three varactor-loaded dual-slotted dumbbell DGS cells with compensating line stubs | Table center range 2.5–5.5 GHz; measured −10 dB edge intervals 1.8–3.2 and 3.1–8.0 GHz | Broad rejection rather than narrow notch; package/solder effects shift upper edge | Publisher full PDF, Sections 2–3, Table I |

### What the papers contribute to this project

**Resonator phase and coupling matter as much as resonance.** Hunter's early work explicitly accounts for phase between resonators and dissipation. A microwave notch should not be treated as just an ideal lumped LC calculation. His thesis uses suspended substrate stripline, so geometry cannot be copied directly into ordinary grounded microstrip. [Hunter's original thesis](https://etheses.whiterose.ac.uk/id/eprint/3116/1/Hunter_IC_Electrical_Electronic_Engineering_PhD_1981_.pdf).

**DGS permits compact loading and varied shapes.** Wang's lengthened slot reduces footprint while accepting varactors; Huang's E-shaped cell is another geometry worth examining when choosing a compact resonator. They supply design precedents, not evidence for the full target coverage. Ground apertures also make the surrounding enclosure and neighboring conductors part of the EM model. [Wang's author-institution paper](https://repository.hkust.edu.hk/ir/bitstream/1783.1-3310/1/tunable.pdf), [Huang and Lee's paper](https://doi.org/10.1109/TMTT.2009.2013313).

**SRRs offer a clean alternative to ground slots.** Kim's work establishes microstrip/SRR/varactor notch operation around 4 GHz, but its demonstrated tuning percentage is modest. It is best treated as a fine-tuning resonator family within several coarse banks. [Author-lab abstract](https://mnm.ece.ufl.edu/publications.php?id=7&mode=view&type=journal).

**Independent control channels are useful.** Lin's combined DMS/DGS example independently adjusts two rejection bands. Ebrahimi controls resonance and rejection through different capacitances and validates diode loss in its simulations. For this scaffold, retain room for a second bias output even if the first prototype ties symmetric resonators to one voltage. Neither paper's tuning span transfers automatically to 8 GHz. [Lin's full paper](https://www.jpier.org/ac_api/download.php?id=13060602), [Ebrahimi's author preprint](https://arxiv.org/pdf/1805.03783).

**Li is the best upper-band design anchor.** It uses a 0.508 mm, εr=2.2 substrate and MA46H201 diodes (5–0.22 pF). One pair provides only 9.2 dB simulated high-end rejection; nine pairs achieve >40 dB measured. A one-pair scaffold cannot inherit that rejection. Packaging also produces a 9.32 GHz spurious notch at high capacitance. [Li's full paper](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/el.2019.1855).

**Zeng is a broad-stopband benchmark.** It uses 0.381 mm TMM3 (εr=3.27), three MA46H120 diodes and 0–18 V bias. Measured arithmetic midpoints are 2.5 and 5.55 GHz, about 75% center tuning. It supports broad-band rejection experiments but does not establish 2–8 GHz narrow-center tuning. [Zeng's full paper](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_pdf/-char/en).

### Engineering implications and unresolved requirements

The following are **project deductions**, not published prototype results.

For an ideal fixed-L resonator, `f = 1/(2π√(LC))`; a 4:1 frequency ratio requires a 16:1 **total effective** capacitance ratio. Fixed pad capacitance, distributed line capacitance and package parasitics reduce the useful ratio. A varactor's nominal capacitance ratio therefore does not establish 4:1 filter tuning. At the upper end, full-wave simulation must include component series resistance, package inductance, parasitic capacitance, pads, vias, and actual bias routing.

Three plausible experimental families are coupled microstrip resonators, SRR/open-loop resonators, and slotted-ground resonators. Each should use overlapping coarse bands if full center coverage is mandatory. For example, exploratory bands 2.0–3.0, 2.9–4.4, 4.2–6.2, and 6.0–8.0 GHz need individual tuning ratios no larger than approximately 1.52:1. These numbers are planning targets; overlap, switch loss, inactive-path resonances and matching require simulation. See [the separate HFSS configuration scaffold](docs/hfss-configurations.md) for geometry and sweep plans.

Before optimizing, choose required rejection depth, maximum passband loss, maximum notch bandwidth, allowed bias voltage, RF power, substrate, and whether coarse switching is acceptable. A useful initial experiment can compare a 20 dB rejection target and recorded −3/−10/−20 dB widths without asserting these targets have been achieved.

The ESP32 controls DC biases and RF switches in response to externally detected RF blockers. The MAX30102 supplies independent optical telemetry; it cannot observe the GHz notch or identify a blocker. Frequency calibration must come from HFSS/VNA data, with measured calibration required for the hardware controller. Automatic blocker targeting requires a separate frequency-resolving RF measurement path; an amplitude detector alone does not locate an unknown blocker.

### Primary bibliography and access notes

1. Ian Charles Hunter, **Microwave electronically tunable filters**, PhD thesis, University of Leeds, 1981. [University repository](https://etheses.whiterose.ac.uk/id/eprint/3116/). No thesis DOI listed. Related later article: I. C. Hunter and J. D. Rhodes, **Electronically Tunable Microwave Bandstop Filters**, *IEEE Transactions on Microwave Theory and Techniques*, 30(9), 1361–1367, 1982, [DOI 10.1109/TMTT.1982.1131261](https://doi.org/10.1109/TMTT.1982.1131261). The journal article itself was not independently inspected; thesis evidence is used above.
2. Xiao-Hua Wang, Bing-Zhong Wang, Hualiang Zhang, Kevin J. Chen, **A Tunable Bandstop Resonator Based on a Compact Slotted Ground Structure**, *IEEE TMTT*, 55(9), 1912–1918, 2007. [DOI 10.1109/TMTT.2007.904045](https://doi.org/10.1109/TMTT.2007.904045); [institutional full text](https://repository.hkust.edu.hk/ir/bitstream/1783.1-3310/1/tunable.pdf).
3. Shao Ying Huang, Yee Hui Lee, **A Compact E-Shaped Patterned Ground Structure and Its Applications to Tunable Bandstop Resonator**, *IEEE TMTT*, 57(3), 657–666, 2009. [DOI 10.1109/TMTT.2009.2013313](https://doi.org/10.1109/TMTT.2009.2013313). Author-hosted PDF was indexed and partly readable during review, but later access returned 404; exact tuning metrics remain unverified here.
4. Cheolbok Kim, Xiaoyu Cheng, David E. Senior, Yong-Kyu Yoon, **Compact frequency and bandwidth tunable stopband filters using split ring resonators and varactors coupled transmission line**, *AEU – International Journal of Electronics and Communications*, 66(11), 865–870, 2012. [DOI 10.1016/j.aeue.2012.03.004](https://doi.org/10.1016/j.aeue.2012.03.004); [author abstract](https://mnm.ece.ufl.edu/publications.php?id=7&mode=view&type=journal). Full paper not inspected.
5. Ming Zhong Lin, Qiu-Yi Wu, Zi Han Wu, Xiao-Wei Shi, **A Compact Tunable Dual-Stop-Band Filter Based on DMS and DGS**, *Progress In Electromagnetics Research Letters*, 42, 23–36, 2013. [DOI 10.2528/PIERL13060602](https://doi.org/10.2528/PIERL13060602); [publisher full text](https://www.jpier.org/ac_api/download.php?id=13060602).
6. Amir Ebrahimi, Thomas Baum, James Scott, Kamran Ghorbani, **Continuously Tunable Dual-mode Bandstop Filter**, *IEEE Microwave and Wireless Components Letters*, 28(5), 419–421, 2018. [DOI 10.1109/LMWC.2018.2821841](https://doi.org/10.1109/LMWC.2018.2821841); [author preprint](https://arxiv.org/abs/1805.03783).
7. Qun Li, Xiong Chen, Tao Yang, **Tunable bandstop filter with high suppression and wide tuning range**, *Electronics Letters*, 55(16), 910–912, 2019. [DOI / publisher full text 10.1049/el.2019.1855](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/el.2019.1855).
8. Zeng Zhibin, Bai Lei (names reproduced in publisher order), **Frequency-reconfigurable wideband bandstop filter using varactor-based dual-slotted defected ground structure**, *IEICE Electronics Express*, 18(10), article 20210154, 2021. [DOI 10.1587/elex.18.20210154](https://doi.org/10.1587/elex.18.20210154); [publisher full text](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_pdf/-char/en).

Evidence limits: published prototype results were not independently reproduced. Different bandwidth thresholds, substrates, resonator counts, bias ranges and frequency ranges prevent a simple ranking by rejection alone. The review records actual observed access limits and does not infer missing measurements.

---

## Three HFSS candidate configurations for a variable 2–8 GHz notch

These are parameterized **starting models**, not simulated designs or established 2–8 GHz products. The intended quantity is the frequency of a selectable transmission minimum, `f0 = argmin |S21|`, rather than the union of frequencies attenuated by a broad stopband. All dimensions below are engineering seeds unless explicitly attributed to a paper. No HFSS project or S-parameter result is included.

| Candidate | RF mechanism | Best reason to test | Principal concern |
|---|---|---|---|
| A | Direct shunt capacitively terminated stub | Simple analytic tuning seed | Bandwidth and termination parasitics |
| B | Side-coupled split-ring resonance | Potentially narrower notch | Coupling depth and capacitance floor |
| C | Varactor-loaded defected ground | Strong return-path coupling | Broad rejection and radiation |

### Common architecture and range assumption

Switched bands with fine tuning are accepted for this project. For each alternative, build four independent two-port filter coupons, then select one with an input SP4T and an output SP4T. This keeps inactive resonators outside the selected RF path. Each coupon has a fine analog varactor control. First simulate coupons individually; combine their S-parameters with the switches in a circuit simulator before modeling the complete switch PCB.

| Bank/address | Intended center coverage (GHz) | Nominal center (GHz) | Frequency ratio |
|---|---:|---:|---:|
| 0 / `00` | 2.0–3.0 | 2.45 | 1.50 |
| 1 / `01` | 2.9–4.4 | 3.57 | 1.52 |
| 2 / `10` | 4.2–6.2 | 5.10 | 1.48 |
| 3 / `11` | 6.0–8.0 | 6.93 | 1.33 |

These are design targets; calibration must establish the actual intervals and overlap. At fixed inductance, `f ∝ 1/sqrt(C_total)`, so a 4:1 center range would require approximately 16:1 **total** capacitance ratio. Parasitic capacitance reduces the usable ratio. Distributed stubs require their transmission-line equation instead, and changing capacitance also changes coupling, loss, and bandwidth.

The [pSemi PE42542](https://www.psemi.com/pdf/datasheets/pe42542ds.pdf) is an example of a two-bit SP4T with frequency rating extending beyond 8 GHz. Its published insertion loss is 1.10 dB per switch at 3 GHz, so two selectors materially increase system loss. Use its manufacturer S-parameters and package layout; do not represent it as an ideal connection in final assessment. Binary firmware addresses must be translated to the selected switch's truth table. Firmware `RF_ENABLE` is an external gate/mute abstraction and does not imply this chip has an enable input. Route DC-blocked RF to switch ports when filter bias could be present.

### Shared substrate and simulation setup

Use a two-layer RO4350B starting stackup: dielectric thickness `h = 0.508 mm`, copper `t = 0.035 mm`, solid ground except candidate C. Enter design permittivity `εr = 3.66`, and use `tanδ = 0.0037` as a conservative constant seed. The [Rogers material datasheet](https://www.rogerscorp.com/-/media/project/rogerscorp/documents/advanced-electronics-solutions/english/data-sheets/ro4000-laminates-ro4003c-and-ro4350b---data-sheet.pdf) distinguishes process and design dielectric constants; its quoted loss is frequency-dependent. Confirm the purchased stackup and repeat with dielectric/roughness tolerances.

Coordinates: propagation is x, board width is y, ground top surface is z=0, substrate occupies 0≤z≤h, top traces begin at z=h. A `W50 = 1.10 mm` line is approximately 50.6 Ω using a thin-conductor quasi-static estimate. A `Wr = 0.35 mm` resonator trace is approximately 91 Ω with effective permittivity about 2.64. Resolve actual impedance and fringing in HFSS; these calculations do not include copper thickness.

* Driven Modal, two 50 Ω lumped ports at line ends. Each rectangular port sheet connects strip to ground; integration line goes from signal to reference conductor. Keep ports at least 8 mm of uniform feed line from the resonator initially; compare extended feed lengths and de-embed to common coupon reference planes. Wave ports are an alternative, but require sufficiently wide/tall cross sections and ground reference.
* Finite-conductivity copper, substrate loss, actual capacitor pads, and at least initial via cylinders. Use PEC only for the first loss-free topology check, then replace it before reporting depth or passband loss.
* Air region extends at least 37.5 mm from exposed board metal at a 2 GHz sweep minimum with a radiation boundary; if sweeping down to 1 GHz, increase that to 75 mm. This follows the [Ansys radiation-boundary quarter-wavelength guidance](https://ansyshelp.ansys.com/public/views/secured/electronics/v261/en/subsystems/hfss/Content/HFSS/AssigningRadiationBoundaries.htm). Increase padding to check sensitivity, especially for slots in ground. PML is an alternative with its own convergence check.
* Adaptive solutions at 2, 5, and 8 GHz (or per-bank endpoints and midpoint), initial maximum ΔS=0.02; repeat selected difficult states at 0.01. Locally mesh diode gaps, pads, slot ends, vias, and coupling gaps. Refine until center shifts <1% and notch depth changes <1 dB, rather than treating the initial ΔS criterion as sufficient by itself.
* Sweep 2–8 GHz initially, then 1–12 GHz for spurious responses with the larger air region. Use discrete verification near narrow minima and both stopband edges; interpolation can miss a narrow notch. Begin 10 MHz spacing, then refine near the minimum to resolve both center and bandwidth.

#### Diode model and bias interface

A tunable effective capacitance is a simulation parameter, not a promise that a selected part produces it at a given voltage. Start with `Ceff = 0.20, 0.30, 0.45, 0.65, 0.85 pF`. For realism, sweep equivalent series `Rs = 0.5, 1, 2, 4 Ω`, package/interconnect `Ls = 0.05, 0.15, 0.30 nH`, and extra pad capacitance `Cp = 0, 0.03, 0.08 pF`. These are sensitivity assumptions; replace them with device-specific models. The capacitance-only result is an optimistic upper bound. At 8 GHz, 0.3 nH already has about 15 Ω reactance.

A useful bias arrangement is two varactors in anti-series with common cathodes: `RF node — diode — bias node — diode — RF ground/other ring end`. Inject positive reverse bias at the middle node through a high resistance; give both outer nodes DC reference paths without shorting their RF behavior. With equal junction capacitances, `Ceff ≈ Cj/2` before parasitics. The intermediate cathode must remain an RF floating node, so model its feed and pads. For a floating ring, a second 100 kΩ reference resistor from one ring node to ground establishes DC potential. Directly placing a lone varactor across a ring split or continuous-ground slot can short its DC bias through the remaining metal; do not omit the DC circuit.

The [MACOM MA46 family datasheet](https://cdn.macom.com/datasheets/MA46%20Series.pdf) is a starting source for C(V), package choice, and reverse-bias limits, not an endorsement of every family member at 8 GHz. The flip-chip MA46H120 is a literature precedent for the DGS candidate. Verify availability and part-specific minimum/maximum capacitance, voltage rating, and high-frequency parasitics before procurement. Keep the controller's voltage ceiling below the selected part's allowed reverse voltage, including amplifier error and transients; a paper's voltage setting does not transfer to another package.

The firmware supplies a DAC command and bank address. Use an external low-noise amplified DAC bias stage, supply decoupling, and a resistor near each RF bias node; ESP32 pins cannot generate a microwave tuning signal or a high reverse-bias voltage directly. Initial bias resistor: 100 kΩ, swept up to 1 MΩ. Model the physical bias trace, resistor parasitic capacitance, and bypass capacitors; a large generic lumped choke is not broadband isolation across 2–8 GHz. Each calibration row must record **bank, frequency, DAC code, measured voltage**, and valid limits.

For HFSS diode gaps, use rectangular lumped RLC sheets and current-flow lines across the gap. [Ansys lumped RLC instructions](https://ansyshelp.ansys.com/public/Views/Secured/Electronics/v252/en/Subsystems/HFSS/Content/HFSS/AssigningLumpedRLCBoundaries.htm) support series/parallel representation; version behavior differs. Ensure `Rs + jωLs + 1/(jωCeff)` is modeled as a **series** impedance. If the installed dialog only supports parallel RLC, use adjacent individual sheets for R, L, C or circuit co-simulation. Put pad `Cp` in parallel separately. Never enter all three values into a parallel-only boundary and call it a series diode model.

### A. Directly connected capacitively terminated shunt stub bank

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

### B. Side-coupled varactor-loaded split-ring resonator bank

**Why test:** a potentially narrower notch with independently adjustable feed coupling; useful when preserving nearby frequencies matters. A measured precedent is [Kim et al., compact SRR/varactor stopband filters](https://www.sciencedirect.com/science/article/abs/pii/S1434841112000490), which reports a 19.8% tuning range near 4 GHz. That result motivates the topology; it does **not** validate this design's per-bank intervals or 4:1 aggregate range.

Use a 36×26 mm coupon and 36 mm-long through line centered at y=0. Place one rectangular split ring at x=18 mm on +y side, parallel to the line. Outer side lengths per bank: **8.0, 5.5, 4.0, 3.0 mm**. Ring trace width 0.35 mm; nearest ring edge is `g_couple = 0.20 mm` from the through trace edge. Put a 0.25 mm split at the midpoint of the ring's far side; connect the two ring ends through an anti-series pair with common-cathode bias. A 100 kΩ ring-to-ground resistor sets DC reference. Model that ground connection and bias route away from the coupling region.

These square sizes are seeds, not calculated resonances. Sweep outer side 0.7–1.3× the seed, coupling gap 0.10–0.60 mm, and Ceff 0.20–0.85 pF. Extract the first useful resonance and fit `f0(C)` rather than relying on a bare half-wave perimeter. If the first notch is too shallow, simulate a symmetric second ring on −y or two longitudinal stages, then re-evaluate width and spurious modes. Ring inductance, split-pad capacitance, and coupling must be fitted together. Main risks: shallow notch at low capacitance, bias-wire loading, frequency splitting for multiple rings, and insufficient tuning overlap.

### C. Varactor-loaded dumbbell defected-ground resonator bank

**Why test:** a compact, strongly coupled alternative that modifies the microstrip's return-current path. It naturally tends toward a broad stopband. It may fail a narrow-notch requirement even if its center can be selected.

[Zeng and Bai's 2021 dual-slot DGS filter](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_article/-char/en) is the most relevant reference: the full paper reports center tuning approximately 2.5–5.5 GHz. Its 1.8–8.0 GHz statement concerns the union of broad rejection-band edges; do not claim a single notch center sweeps that entire span. The paper's three varactors and line-compensation stubs make it more complex than the single-cell seed below.

Use a 40×30 mm coupon with a 40 mm straight 50 Ω top line. In ground directly below x=20 mm, remove two square apertures, one on each side of y=0, connected by a narrow slit across the feed direction. For bank 0 start square side `a=5.0 mm`, slit width in x `s=0.30 mm`, and aperture-edge separation in y `d=2.0 mm`. Aperture centers are `(20, ±(a+d)/2)`; the connector slit spans `x=20±s/2`, `y=−d/2…+d/2`. Thus the dumbbell long axis lies along y, transverse to the top line. Place a small anti-series varactor bridge across the slit in x at y=0: outer terminals contact the two ground banks at x=20±s/2, and the center cathode gets an insulated bias feed. Both outer terminals are at DC ground, while their RF differential is provided by the slot resonance. Keep bias feed metal from shorting the slot.

For banks 1–3 scale `a,d` by **0.69, 0.48, 0.35**, respectively; retain a manufacturable 0.20–0.30 mm slit/device gap and actual pad sizes instead of scaling the diode package. These scale factors follow the ratio of nominal center frequencies and only seed geometry; loaded DGS scaling is not exact. Sweep `a` ±30%, d=0.5–3.0 mm, slit width 0.15–0.50 mm, and Ceff 0.20–0.85 pF. If this produces an overly broad stopband, compare narrower coupling and a two-slot variant; if passband matching is poor, add paired top-line stubs and optimize their dimensions after the unloaded DGS is understood. Main risks: radiation, altered ground reference, broad unwanted rejection, assembly loading underneath the slot, and package capacitance limiting the upper bank. Model the intended enclosure spacing; placing a metal shield immediately under the apertures can invalidate the free-space result.

### Decision and verification gates

Begin with A to verify the control-to-resonance workflow, then compare B for selectivity and C for broader rejection. Give all three the same stackup, frequency definition, parasitic corners, and calibration format.

1. For every bank, solve ideal-C states, then realistic diode/bias states. Track the same fundamental notch branch; an unrelated harmonic minimum is not successful tuning.
2. Report f0, S21(f0), absolute/Fractional −3 dB notch bandwidth, −10 dB rejection bandwidth, and worst passband insertion loss/return loss outside the notch guard region. Define coupon −3 dB width using the absolute `S21 ≤ −3 dB` crossings surrounding the tracked notch; state the guard region explicitly. For an assembled switched path, report baseline-relative width separately because selector insertion loss can already approach or exceed 3 dB, making an absolute width misleading or undefined. A usable narrow-notch provisional target is ≤10% fractional width, ≥20 dB rejection, coupon passband loss ≤1 dB, and return loss ≥10 dB outside ±1.5 notch bandwidths. These are project goals, not measured results; revise if the user needs a broad bandstop.
3. Confirm that the union of **validated center intervals** includes every target from 2.0 to 8.0 GHz and that neighboring banks overlap after tolerance. Test targets every 100 MHz plus both band edges and overlap boundaries. A successful S21 minimum anywhere in a giant stopband does not demonstrate useful selectivity.
4. Sweep substrate εr ±0.1, h ±5%, etch width/gap ±0.05 mm, diode model corners, and bias-feed parasitics. Record states where a 20 dB notch cannot be obtained; do not hide them in an interpolated LUT.
5. Cascade the switch and launch S-parameters and state the assembled path loss separately. Budget ≥2.2 dB for the pair of PE42542 switches at 3 GHz before adding coupons and launches; use the full frequency-dependent model for other frequencies. RF on/off leakage and isolation also require assembly verification.
6. On fabricated coupons, use VNA S21/S11 under stepped bias, establish voltage limits, produce monotonic per-bank lookup tables, and load those into the ESP32 scaffold. External blocker frequency/level events drive tuning; the MAX30102 supplies independent optical telemetry. Validate wanted-channel loss at the selected blocker notch, pulsed-power handling, and detector-to-notch settling time in hardware; steady-state S-parameters do not establish pulse response.

Machine-readable seeds are in [initial-parameters.json](hfss/initial-parameters.json). The geometry and actuator connection still require CAD implementation and calibration. Neither the JSON nor the firmware example constitutes an Ansys simulation result.

---

## Blocker-driven notch control

The user has specified that high-magnitude pulses at nearby RF frequencies trigger notch tuning, and that a separate antenna is used for transmit and receive. Switched coarse bands with fine electronic tuning are accepted. The controller should place the notch at the detected **blocker carrier frequency**, while preserving the wanted channel as far as the notch bandwidth allows. Pulse repetition rate and the MAX30102 optical beat rate do not identify that carrier frequency.

### Measurement path to add

```text
Antenna ── Tx/Rx isolation ── sampling coupler ── selected RF notch ── wanted receiver
                 │
                 └── frequency-resolving RF measurement ── blocker events ── ESP32
                                                                        │
                                       RF selectors + DAC/bias stage ◀───┘
MAX30102 ── optical telemetry ── ESP32
```

This is a proposed receive architecture; the coupler, Tx/Rx isolation, and RF sensing hardware are not selected. The antenna couples RF energy; a receiver or detector front end must produce readings that the controller can use. A transmit-capable antenna does not itself supply a digital frequency/power measurement. Sample upstream of the notch or use an independent measurement path so successful rejection does not make the detector falsely conclude that the incoming blocker disappeared. A broadband envelope/log detector can measure level, but locating an unknown blocker also requires frequency information, such as a channelized receiver, tunable measurement filter, or RF instrument. A channelized detector might instead provide a known channel center with its level; channel spacing then limits targeting accuracy.

For a shared transmit/receive antenna, define the transmit path and whether reception is simultaneous or alternates with transmission. The diagram concerns the receive path only. Transmit leakage can look like a strong blocker; the eventual detector adapter needs transmit-state information and suitable isolation or a policy for excluding those observations. RF input power limits and protection depend on the chosen front end. The scaffold has no transmitter driver or self-transmit discrimination.

For example, the AD8318 converts RF input magnitude into a decibel-scaled voltage over a specified microwave range. Its scalar output is not a frequency estimate. It is a component example, not a selected blocker receiver or a complete detector design. [Analog Devices AD8318 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/AD8318.pdf).

### Scaffold interface

The firmware accepts events carrying frequency in GHz, calibrated level in dBm at a declared measurement reference plane, and a controller-local timestamp. A real detector adapter must calibrate its level and frequency and convert timestamps to this local time base. Serial event injection is a software test route; it does not constitute an RF measurement. Do not assign dBm units to uncalibrated ADC counts.

An explicitly configured level threshold qualifies events. Hysteresis prevents a marginal level from repeatedly changing qualification. Event freshness/hold time expires stale detections; the scaffold then disables the external gate. This is a demonstration release policy, not a passive-filter bypass. Actual receiver continuity may need a separate bypass path and a different release policy.

Only valid, qualified events proceed to the measured frequency-to-DAC calibration lookup. Calibration gaps reject commands rather than extrapolating. Manual frequency requests remain available for bench characterization. Multiple simultaneous blockers, wanted-channel exclusion, a frequency confidence measure, and optimum notch-width selection are future extensions; this scaffold does not arbitrate those cases.

### Timing and selectivity experiment

Measure detection latency, transport delay, bank-switch delay, bias settling, and notch settling together. The existing provisional bias delay alone is 10 ms. A short isolated pulse may end before software can tune; protecting against that first pulse requires a sufficiently fast detection/control path, prediction, or a different RF architecture. For repeated pulses, measure whether tuning completes before later pulses and whether the notch remains effective during the hold interval. Neither HFSS steady-state sweeps nor firmware compilation establish that behavior.

Before choosing a threshold or timing constants, specify pulse width, repetition interval, level reference plane, wanted-channel frequency/bandwidth, frequency separation, and the permitted transient loss during coarse switching. Sweep notch offset and width in HFSS to quantify rejection at the blocker and insertion loss across the wanted channel. Then test pulsed RF on the real board, including varactor nonlinearity and compression at the intended blocker power.

Remaining input: the antenna-connected RF transceiver/receiver or detector model and how it supplies blocker frequency and magnitude. The software adapter remains a stub until that hardware and its protocol are defined. The MAX30102 remains an optical sensor, not the RF blocker detector. [Analog Devices MAX30102 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/max30102.pdf).

---

## Controller scaffold and completed software checks

The [firmware README](firmware/README.md) documents wiring, dependencies, serial commands, calibration entry format, and optical acquisition. Main control code is [main.cpp](firmware/src/main.cpp); the intentionally empty hardware calibration is [calibration.h](firmware/include/calibration.h).

External blocker frequency/level events qualify through a configured power threshold and hysteresis before selecting a measured calibration segment. Automatic control starts unarmed, with the threshold unset. Event expiry disables the external gate. Manual `freq <GHz>` commands remain a bench override. Four bank IDs match the HFSS configuration targets. External switching, DAC, bias amplification, a physical gate, and an antenna-connected RF measurement front end remain required hardware; the MAX30102 provides independent optical telemetry.

Checks completed on brickbook (macOS), 30 September 2026:

| Check | Command or method | Result |
|---|---|---|
| Initial ESP32 firmware build | `/tmp/senior-design-pio/bin/pio run -d firmware` | Passed; ESP32 Arduino 2.0.17 on pinned PlatformIO espressif32 6.12.0; superseded by blocker-controller rebuild below |
| Revised blocker-controller build | `/tmp/senior-design-pio/bin/pio run -d firmware` | Passed; RAM 22,088 bytes, flash 300,909 bytes |
| Calibration control tests | `clang++ -std=c++11 -Wall -Wextra -Werror -I firmware/include firmware/tests/tuning_test.cpp -o /tmp/senior-design-tuning-test`, then run the executable | Passed; interpolation, endpoints, overlap preference, unmeasured/missing tables, gaps, invalid values, and monotonicity |
| Blocker decision tests | `clang++ -std=c++11 -Wall -Wextra -Werror -I firmware/include firmware/tests/blocker_test.cpp -o /tmp/senior-design-blocker-test`, then run the executable | Passed; threshold entry, hysteresis release, expiry, stale/future/out-of-order events, invalid settings, and clock rollover |
| Stub analytical cross-check | Recomputed capacitance from the stated loaded-line equation at each band endpoint | Matches tabulated values to their displayed precision; validates arithmetic only |

PlatformIO Core was installed in a temporary development environment; the repository contains pinned build configuration, not that temporary installation. With PlatformIO installed, use `pio run` from `firmware/`. Synthetic test points are isolated in the test file and are not loaded into the firmware's hardware calibration.

No firmware was flashed. Sensor readings, motion tolerance, DAC voltages, external gate operation, settling time, switch truth tables, and notch performance have not been tested on hardware. No HFSS model has been solved. These are the next experimental tasks, not completed validation.
