# Deep narrow notches with lossy varactor resonators: research and feasibility

Prepared 9 December 2026 for the goal **|S21| ≤ −60 dB notch depth with < 50 MHz width, tunable 2.2–2.8 GHz on 59-mil Isola FR408 with Skyworks SMV2201–SMV2205 varactors (0–15 V).** Paper citations were checked against Crossref/OpenAlex/IEEE abstract records. The full texts of the Jachowski and Guyette IMS papers were not accessible, so their key equations were re-derived and checked numerically (see "Design equations").

## Bottom line

1. **−60 dB depth is achievable.** A conventional reflective notch is not the way to get it. Its depth is 20·log10(1 + Qu/Qe), so 60 dB at a 2% bandwidth would need resonator Qu ≈ 50 000. An **absorptive / "Q-enhanced" notch** cancels the through-line path against a resonator path, which gives a theoretically infinite null for *any* Qu. Depth is then set by tuning precision, i.e. two bias voltages.
2. **A −3 dB width below 50 MHz is not physically achievable with SMV220x varactors tuned over 2.2–2.8 GHz.** It isn't achievable on FR408 even with an ideal lossless board.
   - For every first-order absorptive structure, BW₋₃dB ≥ ≈ 2·f0/Qu. Lee et al. confirmed this in measurement (Qu = 62 → 3.22% minimum FBW = 2/62).
   - A constrained optimizer allowed any two-resonator coupling topology converged back to exactly 2.00·f0/Qu.
   - Varactor loss caps Qu at about 45–60 over this tuning range. That makes the floor about **75–95 MHz**, and real layouts land at roughly 1.5–2.5× that.
3. **The width target *is* met at deeper levels.** The −20 dB width is about 0.1× the −3 dB width, and the −40 dB width about 0.01×.
4. **Result in this repo** (`sim/designs/absorptive-pair-notch`, details in `docs/hfss-configurations.md`):
   - **Parts:** SMV2201 pair on FR408, standard 0402 parts (Cc 0.6 pF, Cs 10 pF, C12 0.15 pF), bias 2.3–12.6 V.
   - **Depth:** the EM/circuit co-sim nulls every target from 2.17 to 2.83 GHz at ≥ 60 dB. Trimmed pure full-wave nulls reach 50.5–67.6 dB, limited by the FDTD accuracy floor.
   - **Width:** BW₋₃dB = 141–195 MHz, BW₋₁₀dB = 58–68 MHz and **BW₋₂₀dB = 17–27 MHz**.
   - **Passband:** ≤ 0.86 dB loss over 1.7–3.5 GHz. A −2 to −4 dB tab spur sits at 1.50–1.55 GHz.
   - **Narrower variants:** BW₋₃dB 70–120 MHz layouts exist in `explore.jsonl`. They pay for it with a 3–15 dB spurious dip, a parasitic resonance of the long tap tab 0.6–0.9 GHz below the notch.

## Papers (most relevant first)

| Paper | What it shows | Relevance |
|---|---|---|
| D. R. Jachowski, "Compact, frequency-agile, absorptive bandstop filters," IMS 2005, pp. 513–516, [doi:10.1109/MWSYM.2005.1516645](https://doi.org/10.1109/MWSYM.2005.1516645); patent [US 7,323,955](https://patents.google.com/patent/US7323955) | Introduces the **absorptive pair**: two resonators coupled to a through line at points 90° apart, plus coupled to each other. Varactor-tuned microstrip prototype. Max attenuation is independent of Qu; loss limits only the minimum bandwidth. | **Topology used here** |
| D. R. Jachowski & C. Rauscher, "Frequency-agile bandstop filter with tunable attenuation," IMS 2009, pp. 649–652, [doi:10.1109/MWSYM.2009.5165780](https://doi.org/10.1109/MWSYM.2009.5165780); patent [US 8,305,164](https://patents.google.com/patent/US8305164) | Six varactor-tuned microstrip resonators on **60-mil RO4003**, 1.8–2.2 GHz. The first-order two-resonator stage alone gave **> 60 dB at 1.5, 2.0 and 2.5 GHz** with two bias voltages. Describes "over-couple, then null with the varactor stagger". | Closest published match to this project |
| D. R. Jachowski, "Passive enhancement of resonator Q in microwave notch filters," IMS 2004, pp. 1315–1318, [doi:10.1109/MWSYM.2004.1338808](https://doi.org/10.1109/MWSYM.2004.1338808) | Microstrip bridged-T. "Effective Q" ×325 means the Q a *reflective* notch would need for the same depth, **not** a narrower −3 dB width. | Explains why depth and width decouple |
| A. C. Guyette, I. C. Hunter, R. D. Pollard, D. R. Jachowski, "Perfectly-matched bandstop filters using lossy resonators," IMS 2005, pp. 517–520, [doi:10.1109/MWSYM.2005.1516646](https://doi.org/10.1109/MWSYM.2005.1516646) | Infinite attenuation with perfect match from lossy resonators (all-pass synthesis). | Theory |
| T.-C. Lee, J. Lee, E. J. Naglich, D. Peroulis, "Octave tunable lumped-element notch filter with resonator-Q-independent zero reflection coefficient," IMS 2014, [doi:10.1109/MWSYM.2014.6848573](https://doi.org/10.1109/MWSYM.2014.6848573) | Two varactor resonators, ≥ 64 dB, Qu = 62, **minimum 3.22% FBW = 2/Qu**. | Measured confirmation of the width floor |
| M. D. Hickle & D. Peroulis, "Theory and design of frequency-tunable absorptive bandstop filters," IEEE TCAS-I 65(6):1862–1874, 2018, [doi:10.1109/TCSI.2017.2766206](https://doi.org/10.1109/TCSI.2017.2766206) | Full theory: sensitivity, tuning range, frequency-dependent coupling and Q; four varactor microstrip prototypes. | Best single reference to obtain |
| E. J. Naglich et al., "Switchless tunable bandstop-to-all-pass reconfigurable filter," IEEE TMTT 60(5):1258–1265, 2012, [doi:10.1109/TMTT.2012.2188723](https://doi.org/10.1109/TMTT.2012.2188723) | Same source–load-coupled two-resonator topology; 69 dB with Qu > 500 cavities. | Narrow widths need high Q |
| D. Psychogiou, R. Gómez-García, D. Peroulis, RWS 2018, [doi:10.1109/RWS.2018.8304990](https://doi.org/10.1109/RWS.2018.8304990) (`papers/Wide-passband_filters_…pdf`) | Two independently tunable quasi-absorptive microstrip notches at 2 GHz. | Already in `papers/` |
| Zhao & Psychogiou, IEEE LMWT 2023, [doi:10.1109/LMWT.2022.3228572](https://doi.org/10.1109/LMWT.2022.3228572); Chieh & Rowland, MWCL 2016, [doi:10.1109/LMWC.2016.2537787](https://doi.org/10.1109/LMWC.2016.2537787); Hagag et al., WAMICON 2018, [doi:10.1109/WAMICON.2018.8363502](https://doi.org/10.1109/WAMICON.2018.8363502) | 73.6 dB (GaAs MMIC with staggered tuning), > 50 dB (bridged-T), > 47 dB (hybrid-coupler) absorptive notches. | Confirms 50–70 dB is routine with absorptive designs |

The two PDFs already in `papers/` are not notch references. `tang-hong.pdf` is Tang & Hong, "Tunable microstrip quasi-elliptic function bandpass filters" (EuMC 2009), a bandpass filter. `zhibin-lei.pdf` is Zeng & Bai (IEICE ELEX 2021), a wideband DGS bandstop, essentially the rejected Candidate C.

## Design equations

**Conventional single-resonator notch** (shunt resonator on a matched line, Qe = external Q, δ = (f − f0)/f0):
S21(δ) = (1/Qu + j2δ)/(1/QL + j2δ), so |S21|min = Qe/(Qe + Qu) and BW₋₃dB ≈ f0/Qe.

**Absorptive pair** (coupling-matrix form; S, L = ports, 1, 2 = resonators; M_SL = 1 represents the 90° line; mᵢ² = 2/Qe,ᵢ; b = stagger):

```
A = [[-j, m1, 0, Msl], [m1, Ω+b-j/Qu, k12, 0], [0, k12, Ω-b-j/Qu, m2], [Msl, 0, m2, -j]]
S21 = -2j·inv(A)[L,S]        zero condition:  2·k12/√(Qe1·Qe2) = k12² + 1/Qu² + b²
```

- A real solution needs √(Qe1·Qe2) ≤ Qu, i.e. the pair must be critically coupled or over-coupled.
- It also needs **m1·k12·m2 to have the same sign as the line path**. In this layout that means *magnetic* inter-resonator coupling (a shared ground via) for a 90° line. A purely capacitive k12 had no solution at all in the circuit optimization, matching Jachowski's sign condition.
- At the narrowest point, Qe = Qu and k12 = 1/Qu, which gives S11 = S21 = 0 and BW₋₃dB = 2f0/Qu. The −20 dB width ≈ 0.2·f0/Qu and the −60 dB width ≈ 0.002·f0/Qu (≈ 100 kHz). The null must therefore be held with a precise, low-noise bias DAC.
- With **two bias voltages**, the common mode sets f0 and the difference sets b. Any over-coupled pair can then be nulled exactly, which absorbs component tolerances.

## Why the −3 dB width can't reach 50 MHz with SMV220x (quantified)

| Limit | Value at 2.5 GHz | Source |
|---|---|---|
| FR408 dielectric Q of a microstrip resonator | 98–116 (tanδ = 0.011) | Filling-factor formula; `skrf` MLine gives line Q ≈ 79–89 including copper |
| SMV220x varactor Q = 1/(ωCjRs) | 4–52 (worst at low bias) | `sim/constraints.py` SPICE values |
| Best possible resonator Qu tuning 2.2–2.8 GHz | 46–59 worst case (Q_fixed = 200–1000) | Exhaustive search over L, C0, series Cs, part, 0–15 V, with resonance-mode tracking |
| → −3 dB width floor 2f/Qu | **74–94 MHz** (worst point in band) | |

What it would take to get **< 50 MHz at −3 dB** across 2.2–2.8 GHz (same search, SMV2202 C–V curve):

| Change | Worst-case 2f/Qu |
|---|---|
| Baseline SMV2202, FR408 (Q_fixed ≈ 100) | 92 MHz |
| Same, Q_fixed ≈ 250 (low-loss laminate such as RO4350B, or air-core inductor) | 78 MHz |
| Varactor with **Rs/2** (1.5 Ω at the same C–V), FR408 | 57 MHz |
| Varactor with Rs/2 **and** Q_fixed ≈ 250 | **44 MHz** |
| Varactor with **Rs/3** (≈ 1 Ω), FR408 | **46 MHz** |
| Switched sub-bands, SMV2202 on FR408: 2.20–2.50 / 2.50–2.80 GHz | 58 / 69 MHz |

So the −3 dB target needs a varactor with roughly **2–3× lower series resistance at the same capacitance** (e.g. a GaAs hyperabrupt part, as Jachowski used). Alternatively it needs a narrower tuning range per resonator combined with a low-loss laminate. Higher-order absorptive filters make the notch deeper and wider, not narrower at −3 dB.
