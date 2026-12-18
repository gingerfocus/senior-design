# Six-part absorptive notch: literature review and design

Prepared 17 December 2026. Design folder: `sim/designs/six-part-notch/`.

**Goal.** The earlier boards need many parts: the hybrid-tuned notch uses 20 per stage and the absorptive pair 9. This design is limited to **six soldered parts in total, bias resistors included**: two varactors, two capacitors and two resistors. Everything else is printed copper. The aim was the narrowest, lowest-loss notch that still tunes across 2.2–2.8 GHz.

**Result.** All figures are simulated with copper, dielectric, varactor and capacitor losses (the same loss model as the hybrid design).

| | Six-part notch (this design) | Hybrid-tuned, one stage | Absorptive pair (old) |
|---|---|---|---|
| Parts on the board | **6** (2 varactors, 2 capacitors, 2 resistors) | 20 per stage | 9 |
| Bias | 2 voltages, no current | 2 voltages + 2 PIN lines, up to 40 mA, −10 V | 2 voltages |
| Notch depth | 65 dB or more full-wave at 2.2–2.7 GHz (2 bias corrections) | 58–69 dB full-wave | ≥ 60 dB co-sim |
| Width at −3 dB | **156–179 MHz** (6.4–7.1 %) | 94–145 MHz | 147–195 MHz |
| Width at −20 dB | 21–36 MHz | 10–17 MHz | 18–24 MHz |
| Worst loss, 1.5–3.5 GHz | **0.69–0.85 dB** | 0.6–0.7 dB | 3.6–4.3 dB |
| Worst return loss, 1.5–3.5 GHz | 9.9–10.1 dB (11.1 dB on the 250 µm mesh) | 14.4–14.9 dB | 6.1–15.2 dB |
| Tuning reach inside 1–14 V | 2.20–2.78 GHz with the datasheet's typical C(V) (2.79 GHz at 14.2 V); 2.20–2.60 GHz with the SPICE fit (2.62 GHz at 14.5 V) | 2.18–2.85 GHz | 2.17–2.83 GHz |
| Simulated board, with feeds | 61 × 18 mm (filter copper 28 × 9 mm) | 55 × 17 mm | 53 × 41 mm |

Six-part figures are EM/circuit co-simulation on the 360 µm mesh unless marked full-wave; the comparison columns are the like-for-like co-sim rows of `sim/out/hybrid-tuned-notch/comparison.json`. Nothing has been built, measured or checked in HFSS.

**In short:** with a third fewer parts than the old absorptive pair, it has about the same width and 3 dB less passband loss. The 20-part hybrid is still 40–65 MHz narrower and better matched.

## 1. Why the earlier designs need so many parts

| Design | Parts | What the extra parts do |
|---|---|---|
| `hybrid-tuned-notch` | 20 per stage | 4 PIN diodes and 4 chokes for coarse tuning, 4 switched capacitors, 2 line-coupling inductors |
| `absorptive-pair-notch` | 9 | 2 coupling capacitors to tapped lines, 2 DC blocks, a chip C12 |

An absorptive pair needs, at minimum, two independently tuned lossy resonators, coupling from each to the line, coupling between them, a DC return and DC block for each varactor, and a bias feed for each. The question was which of those can be copper.

## 2. Literature review

"Full" means the source was read in full here; "abstract/summary" means only an abstract, search excerpt or listing was available.

| Source | Read | What it shows | Used here |
|---|---|---|---|
| D. R. Jachowski, US 7,323,955 B2, "Narrow-band absorptive bandstop filter with multiple signal paths" ([Google Patents](https://patents.google.com/patent/US7323955B2/en)) | Full | The absorptive-pair theory: lossy resonators on a through line plus a resonator-to-resonator path give an infinite null for any Qu. Coupling design rule k01 = Yt·√(g² + k11²)/(k11·sin φ); the narrowest relative width is about 2/Qu at φ = 90°. Its second embodiment uses **DC-floating microstrip resonators with grounded varactor anodes**: 50 dB over 1.5–2.44 GHz, 3 dB width 220–235 MHz, 0–22 V bias, Qu 22–88. | Topology; a floating resonator piece needs no DC-block chip of its own |
| D. R. Jachowski, US 8,013,690 B2 ([Google Patents](https://patents.google.com/patent/US8013690B2/en)) | Full | Absorptive notch built around a quadrature hybrid. | Not used: the hybrid and its terminations cost board and parts |
| D. R. Jachowski, "Tunable lumped-element notch filter with constant bandwidth," ICWITS 2010 ([DTIC ADA532951](https://apps.dtic.mil/sti/citations/ADA532951)), read for `docs/hybrid-tuned-notch.md` | Full | With capacitive tuning, line coupling that does not grow with frequency keeps the width constant. | The island coupling below is a printed way to get that |
| A. Ebrahimi et al., "Continuously tunable dual-mode bandstop filter," [arXiv 1805.03783](https://arxiv.org/pdf/1805.03783) | Full | 0.66–0.99 GHz, 27 dB, 18 % width, with four or more varactors plus capacitors and resistors. | Confirms that published tunable bandstops rarely go below about 8 parts |
| Skyworks, SMV2201–SMV2205-040LF datasheet 201953B ([PDF](https://www.skyworksinc.com/-/media/SkyWorks/Documents/Products/1601-1700/SMV2201-SMV2205_201953B_discontinued.pdf)) | Full | SPICE model and Table 3 typical C_T(V). The SPICE fit gives **8–11 % more** junction capacitance than Table 3 at 1–2 V and 8 V, and **36–39 % more** at 12–14 V. | Both curves are in `simulate.py` (`--cj spice` / `--cj table`) |
| DigiKey listing for SMV2202-040LF ([page](https://www.digikey.ca/en/products/detail/skyworks-solutions-inc/SMV2202-040LF/5396318)) | Summary only (page refused automated access) | A search summary reported a last-time-buy date in October 2026 and stock of a few thousand. | Buy parts early; not verified first-hand |

### What the review led to

1. **Coupling the line to a floating piece of copper**, not to the stub, removes the two line-coupling chips. The patent's floating resonators do the same.
2. **One capacitor per resonator can do three jobs:** DC block for the varactor, RF return to ground, and dilution of the varactor's loss.
3. **The resonator-to-resonator coupling is a printed gap.** About 100–200 fF is needed, which is easy to print and awkward as a chip.

## 3. The design

![Six-part notch: layout and full-wave response](figures/six-part-notch.png)

Each half of the board is one resonator; the left half mirrors the right.

```
              GND via
          ┌────────┐        bent stub (the inductor)
          │  ┌─────┘
  T-head  │  │
   ─┤ ├───┘  │                      GND
   finger    D               Rb→Vbias Cs
             ╧═══════════════╧═══════╧══   floating island, edge-coupled to the line
   ═════════════════════════════════════   through line (narrowed beside the islands)
```

- **Resonator loop:** ground via → printed stub → varactor D → floating island → Cs → ground.
- **Line coupling:** the island runs 12.5 mm alongside the line, 0.35 mm away. The island's voltage is set by the fixed Cs, so the coupled power follows the resonator current, and the width varies only 15 % across the band. When the line couples to the stub directly, as in the hybrid's edge gap, the width grows roughly as f² to f⁴.
- **Bias:** Rb feeds the island, the stub grounds the varactor's other side, and Cs blocks DC. Each varactor has its own bias voltage.
- **C12:** two fingers with 4.4 mm T-heads, 0.4 mm apart, between the stub tops.
- **Through line:** 1.84 mm wide (about 60 Ω) beside the islands, 3.24 mm (50 Ω) elsewhere. The narrow section offsets the capacitance that the grounded islands add to the line, which raises return loss from 8.7 to about 10 dB. It also strengthens the coupling: with a plain 3.24 mm line the notch is 22 MHz narrower, but the range starts only at 2.28 GHz.

| Dimension | Value (mm) | | Dimension | Value (mm) |
|---|---|---|---|---|
| Line–island gap `g` | 0.35 | | Stub lower part `wa × a1` | 1.1 × 3.2 |
| Island inner end from centre `xa` | 1.3 | | Stub arm (bent outward) `wb × a2` | 1.4 × 3.1 |
| Island length `lc`, width `w1` | 12.5, 0.7 | | Centre gap `g12`, T-head `th` | 0.4, 4.4 |
| Varactor/stub offset from island end `dd` | 0.3 | | Line beside islands `wl` | 1.84 |

### Parts (the whole bill of materials)

| Qty | Part | Role |
|---|---|---|
| 2 | SMV2202-040LF varactor | Tuning, one per resonator |
| 2 | 1.1 pF 0402 C0G, ±0.05 pF class (e.g. Murata GJM15) | DC block, RF return, loss dilution |
| 2 | 100 kΩ 0402 resistor | Bias feed to each island |

Two DAC channels drive the varactors (1–14 V). The bias pins draw no current. Like the old absorptive pair, both ports are DC-isolated from the resonators: the line itself carries no DC path to ground.

### Why SMV2202 and Cs ≈ 1 pF

A circuit study of the Qu floor (2·f0/Qu at matched coupling, all five Skyworks parts, with and without Cs) gave the narrowest floor for SMV2202 behind a series Cs: about 151 MHz at 2.18 GHz to 141 MHz at 2.82 GHz. Without Cs the floor is 167–186 MHz. In the same circuit model, SMV2203 gave 157–179 MHz, SMV2204 151–185 MHz and SMV2201 163–207 MHz.

## 4. What limits it (found during the EM search)

**When can two bias voltages null S21 at all?** Reduce the board to the two line ports and the two varactor ports, with Y its admittance matrix. Write a and b for the coupling from line port 1 to the near and far varactor, y = Y21, and m for the resonator-to-resonator coupling. With D1, D2 the admittances at the two varactor nodes, S21 = 0 reads

(D1 − p)(D2 − p) = K, with p = ab/y and K = (m − a²/y)(m − b²/y).

Two real reactances solve this only if **Re √K ≥ G**, where G = Re(D − p) is the loss at the varactor node. (This condition was derived for this design; it plays the role of the patent's coupling rule, but works on EM data.) `Cosim.margin` evaluates it, and the search uses it as a smooth score at frequencies the notch cannot reach yet. It explained every coverage failure:

- **Bottom of the band:** G is largest at low bias (large Cj), so the coupling margin is smallest at 2.2 GHz.
- **C12 cannot follow:** at the stub tops the needed C12 falls about 2.5× from 2.17 to 2.83 GHz (close to ω^−3.5), because the stub-top voltage grows with frequency. A fixed gap is therefore a compromise between the two band edges. Moving the gap to the islands' inner ends makes the needed C12 almost flat. However, it couples the two islands into one half-wave resonator at about 3.2 GHz, with 1 dB return loss in the passband, so that option was rejected (`c12_on=1` keeps it for reference).
- **Top of the band:** the two varactors must be detuned in opposite directions, by about 1 V each way. Above 2.78 GHz (datasheet C(V)) or 2.60 GHz (SPICE fit) one of them then needs more than 14 V.

**Return loss.** Each island with its Cs is a quarter-wave resonator to ground at 4.1 GHz (a fixed stopband, independent of bias, with about 17 dB of rejection). Above the notch, the grounded islands load the line into a lower impedance and S11 flattens at about −9 dB. Narrowing the line beside the islands raises its impedance and brings return loss back to about 10 dB. A smaller Cs raises the island voltage: it couples more strongly and moves the range up, but costs loss and match (numbers in section 7).

## 5. Results

The loss model is the same as the hybrid design: copper σ = 2×10⁷ S/m (roughness and ground-plane loss folded in), FR408 tan δ 0.011, 0402 capacitor ESR, varactor Rs and Ls. The passband window is 1.5–3.5 GHz, outside ±1.5 notch widths, as in the hybrid's document. `evaluate.py` run on its own uses 2–8 GHz instead, and over that range this design fails the loss and return loss gates because of the fixed stopband at 4.1 GHz.

### Co-simulation, 360 µm mesh

The width, loss and return loss at a given frequency are the same for both C(V) curves; only the bias voltage needed to get there differs.

| Target (GHz) | V1 / V2, datasheet C(V) | V1 / V2, SPICE C(V) | −3 dB width (MHz) | −20 dB width (MHz) | −40 dB width (MHz) | Worst loss (dB) | Worst return loss (dB) | Depth left by a 1 mV bias error |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2.2 | 5.90 / 6.07 | 5.74 / 5.91 | 156 | 21.1 | 2.1 | 0.85 | 10.1 | −63 dB |
| 2.3 | 6.98 / 7.34 | 7.06 / 7.62 | 162 | 23.5 | 2.4 | 0.82 | 10.1 | −62 dB |
| 2.4 | 7.89 / 8.35 | 8.58 / 9.45 | 166 | 26.2 | 2.7 | 0.78 | 10.1 | −61 dB |
| 2.5 | 8.76 / 9.32 | 10.30 / 11.48 | 170 | 29.1 | 3.0 | 0.74 | 10.0 | −60 dB |
| 2.6 | 9.67 / 10.50 | 12.23 / 13.80 | 174 | 32.3 | 3.4 | 0.71 | 10.0 | −61 dB |
| 2.7 | 10.87 / 12.15 | out of reach | 177 | 35.6 | 3.9 | 0.69 | 9.9 | −63 dB |
| 2.8 | 12.49 / 14.52 (just past the 14.5 V limit) | out of reach | — | — | — | — | — | — |

The 10 MHz bias table (`bias_table.json` in `sim/out/six-part-notch/table/`) searches 1–14.5 V. With the datasheet C(V) it nulls 60 of 61 steps, 2.20–2.79 GHz (2.20–2.78 GHz inside 14 V). With the SPICE fit it nulls 2.20–2.62 GHz (2.20–2.60 GHz inside 14 V). Return loss is within 0.1 dB of the 10 dB gate everywhere: it passes at 2.2–2.5 GHz, misses by up to 0.1 dB above that, and passes everywhere on the finer mesh (below). The 10 MHz table is co-simulation only; the full-wave check below covers the 100 MHz steps.

### Full-wave check, 360 µm mesh

Pure openEMS runs of the whole board with all six parts as lumped elements (no co-simulation), datasheet C(V), end criterion 10⁻⁶. Starting from the co-sim voltages, the bias was corrected twice by space mapping (`--refine 2`). Data: `sim/out/six-part-notch/table/summary.json`.

| Target (GHz) | V1 / V2 (V) | Null at (GHz) | Depth (dB) | −3 dB width (MHz) | −20 dB width (MHz) | −40 dB width (MHz) | Worst loss (dB) | Worst return loss (dB) | All gates |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 2.2 | 6.061 / 6.169 | 2.2000 | 65 | 157 | 20.6 | 2.1 | 0.85 | 10.12 | pass |
| 2.3 | 7.091 / 7.424 | 2.3000 | 72 | 162 | 23.2 | 2.4 | 0.81 | 10.10 | pass |
| 2.4 | 7.986 / 8.411 | 2.3999 | > 70 | 167 | 25.8 | 2.6 | 0.78 | 10.07 | pass |
| 2.5 | 8.841 / 9.386 | 2.5000 | 69 | 171 | 28.6 | 3.0 | 0.75 | 10.04 | pass |
| 2.6 | 9.756 / 10.587 | 2.6002 | > 70 | 175 | 31.4 | 3.3 | 0.72 | 10.01 | pass (9.99 dB from port 2) |
| 2.7 | 10.995 / 12.255 | 2.6999 | 70 | 179 | 34.4 | 3.7 | 0.71 | 9.97 | return loss 0.03 dB short (9.94 dB from port 2) |

Depths past about 70 dB are below the FDTD truncation floor and mean only "deeper than 70 dB" (the raw numbers were 87 and 83 dB).

- **First round, at the co-sim voltages:** the null sat 6–10 MHz low and was 37–40 dB deep. This is the known shift between a lumped port and a lumped element in the same gap. One correction (+0.07 to +0.17 V) gave 57–64 dB within 0.6 MHz of every target, and the second gave 65 dB or more.
- **Everything except the null position matches the co-sim:** width within 1–2 MHz, loss and return loss within 0.03 dB.
- **The notch absorbs part of the power and reflects the rest.** S11 at the null is −5.9 dB at 2.2 GHz, rising to −3.6 dB at 2.7 GHz; from port 2 it is −5.7 to −3.1 dB.
- **Both ports agree.** The final bias of every target was also run from port 2: S12 equals S21 to 0.4 %, and the worst return loss is 10.12–9.94 dB (2.6 GHz lands at 9.99 dB, 0.01 dB under the gate). The two-port files are passive, with a largest singular value of 0.998.
- **Out of band:** the island stopband sits at 4.12 GHz (−17 dB). A shallow dip near 4.9 GHz moves with bias and costs up to 3 dB at 5–6 GHz.
- **SPICE C(V):** the same check with the SPICE fit gave 58–70 dB after the second correction at 2.2, 2.3, 2.4, 2.5 and 2.6 GHz, with the same widths, loss and return loss as above. The voltages differ (12.42 / 13.95 V at 2.6 GHz), and 2.7 GHz is out of reach. Data: `sim/out/six-part-notch/summary.json`.
- **Coarse mesh, all seven targets:** the same check on the 720 µm mesh (`mesh720-table/`) nulled every target from 2.2 to 2.8 GHz to 70 dB or more after two corrections. That mesh overstates loss and mismatch (table below), but it shows that the bias procedure also works at the 2.8 GHz edge.

### Mesh convergence

The results moved with the mesh more than in the earlier designs, because the 0.35–0.4 mm gaps and 0.7 mm island are only a few cells wide. Co-sim with the datasheet C(V), the same copper and Cs = 1.1 pF on every mesh (10 MHz bias table, 1–14.5 V):

| Mesh (cell, substrate layers) | FDTD cells | Reach, 1–14.5 V | −3 dB width (MHz) | Worst loss (dB) | Worst return loss (dB) |
|---|---:|---|---:|---:|---:|
| 720 µm, 4 | 0.12 M | 2.20–2.80 GHz | 175–194 | 1.22–1.44 | 6.0–6.6 |
| 500 µm, 5 | 0.31 M | 2.20–2.80 GHz | 164–185 | 0.91–1.04 | 7.7–8.2 |
| **360 µm, 6 (reported)** | 0.71 M | 2.20–2.79 GHz | 156–179 | 0.68–0.85 | 9.9–10.1 |
| 250 µm, 8 | 1.85 M | 2.20–2.78 GHz | 151–174 | 0.60–0.82 | 11.1 |

Each refinement made the notch 5–11 MHz narrower, cut the loss (by 0.4 dB at first, under 0.1 dB in the last step) and added 1–2 dB of return loss, so the 360 µm numbers are conservative for width, loss and match. They are slightly optimistic for reach. On the 250 µm mesh every target from 2.2 to 2.7 GHz passes all the gates of `docs/hfss-configurations.md` (−3 dB width 151–172 MHz, worst loss 0.63–0.82 dB, return loss 11.1 dB). The top of the reach dropped 10 MHz in the last step (2.77 GHz inside 14 V at 250 µm).

### Tolerance, bias precision and power

- **Part tolerance:** 100 random boards (Cs ±0.02, ±0.05 or ±0.1 pF each; varactor Cj ±10 % common and ±2 % between the pair; bias re-solved per board in 1–14.5 V). With the datasheet C(V), every board still nulls at 2.3–2.7 GHz, and 42–54 % reach 2.8 GHz. At 2.2 GHz, the band edge, 74–81 % do, so boards that must reach exactly 2.20 GHz should be tested and sorted. The Cs tolerance class barely changes these numbers; the varactor spread dominates. With the SPICE fit the top edge is the limit instead: 100 % at 2.3–2.5 GHz, 68–78 % at 2.6 GHz, almost none at 2.7 GHz.
- **Fabrication corners:** each corner was re-extracted on the 360 µm mesh and the bias re-solved every 10 MHz in 1–14.5 V with the datasheet C(V) (`corners.py`, results in `corners.json`). Every corner tunes without holes, but the range shifts by up to 80 MHz at the bottom and the match moves both ways:

  | Corner | Reach (GHz) | −3 dB width, in band (MHz) | Worst loss (dB) | Worst return loss (dB) |
  |---|---|---:|---:|---:|
  | Nominal | 2.20–2.79 | 156–179 | 0.85 | 9.9 |
  | Over-etched: copper −0.05 mm, gaps +0.05 mm | **2.22**–2.77 | 150–172 | 0.83 | 11.0 |
  | Under-etched: copper +0.05 mm, gaps −0.05 mm | 2.12–2.81 | 166–184 | 1.14 | **7.3** |
  | εr −0.1 | 2.21–2.80 | 156–180 | 0.83 | 10.4 |
  | εr +0.1 | 2.18–2.79 | 157–179 | 0.87 | 9.4 |
  | Board 5 % thinner | **2.24**–2.82 | 155–178 | 0.86 | 10.6 |
  | Board 5 % thicker | 2.16–2.77 | 160–181 | 0.84 | 9.2 |

- **Bias precision:** a 1 mV error on both voltages leaves the notch at about −60 to −63 dB. A 12-bit DAC over 15 V (3.7 mV steps, so up to 1.8 mV of error) guarantees only about 55 dB; 14 bits gives 60 dB or more. Bias noise and the varactors' temperature drift were not modelled, so holding 60 dB in practice needs calibration or feedback.
- **Power:** the shared linear-network estimate gives about +14 to +17 dBm at the notch before a varactor conducts or breaks down (`summary.json`, `power`).

## 6. Like-for-like comparison

Co-simulation, seven targets 2.2–2.8 GHz, same copper and component losses. Six-part rows are on the 360 µm mesh with the datasheet C(V) (2.2–2.7 GHz; 2.8 GHz is outside 1–14.5 V).

| Design | Parts | −3 dB width (MHz) | −20 dB width (MHz) | −40 dB width (MHz) | Worst loss, 1.5–3.5 GHz (dB) | Worst return loss (dB) |
|---|---:|---:|---:|---:|---:|---:|
| **Six-part notch (this design)** | **6** | 156 to 177 | 21 to 36 | 2.1 to 3.9 | 0.69 to 0.85 | 9.9 to 10.1 |
| Hybrid, one stage | 20 | 93 to 144 | 10 to 17 | 1.0 to 1.7 | 0.6 to 0.7 | 14.5 to 14.9 |
| Absorptive pair (old) | 9 | 147 to 195 | 18 to 24 | 1.8 to 2.5 | 3.6 to 4.3 | 6.1 to 15.2 |
| Dual stage champion (old) | — | 527 to 596 | 86 to 105 | 25.6 to 31.1 | 0.9 to 10.8 | 1.4 to 11.8 |

- **Against the old absorptive pair:** a third fewer parts, about the same −3 dB width (narrower at 2.2–2.4 GHz, wider at 2.5–2.7 GHz), 3 dB less passband loss and steadier return loss. The old pair tunes a little further, 2.17–2.83 GHz.
- **Against the hybrid:** 14 fewer parts and no PIN current, for a notch 40–65 MHz wider and about 4.5 dB worse return loss.

## 7. Limits and open items

- **Not measured and not in HFSS.** `export_hfss.py` covers neither this design nor the hybrid yet.
- **Mesh.** Width, loss and return loss were still improving from the 360 µm to the 250 µm mesh (the 360 µm figures are the conservative ones), and the bias needed for a given frequency moves by up to about 1 V between meshes. Calibrate the bias on each built board.
- **The SPICE fit and the datasheet disagree above 10 V.** Inside 14.5 V the board reaches 2.62 GHz with the SPICE fit and 2.79 GHz with Table 3. Measuring a few varactors' C(V) at 10–14 V settles which applies. Cs shifts the range without new copper (co-sim, 360 µm mesh, datasheet C(V), 1–14.5 V): 1.0 pF gives 2.21–2.83 GHz with 0.94 dB worst loss and 9.7 dB return loss, 1.1 pF gives 2.20–2.79 GHz, and 1.2 pF gives 2.18–2.76 GHz. No single value covers all of 2.2–2.8 GHz with margin at both ends.
- **The band edges have no margin.** The range starts at 2.20 GHz exactly, so an over-etched or thin board loses the bottom 20–40 MHz, while an under-etched one drops to 7.3 dB return loss. Order controlled etch and choose Cs after measuring the first board. With Table 3, 2.80 GHz needs 14.52 V on one varactor: inside the project's 15 V limit, but without the margin kept for the rest of the band.
- **Return loss is on the 10 dB gate** at the standard 360 µm mesh (2.7 GHz misses it by 0.03 dB in full-wave), and above it on the finer mesh.
- **Not a wideband passband.** The fixed island stopband takes out 17 dB at 4.1 GHz, with more than 3 dB lost over about 3.9–4.35 GHz. If signals above 3.5 GHz must pass, use the hybrid.
- **Supply.** The SMV2201–2205 datasheet is marked discontinued, and a distributor listing reportedly showed a last-time-buy date that has passed. Buy the varactors before committing a layout.

## 8. How to run

```bash
cd sim
export PATH="$HOME/opt/openEMS/bin:$PATH"
# extraction (360 um mesh), co-sim at 7 targets, full-wave check with bias trim, tolerance run, 10 MHz bias table
uv run python designs/six-part-notch/simulate.py --cj table --tag table --workers 5 --verify --refine 2 --tolerance 100 --bias-table 10
# the same with the Skyworks SPICE C(V) (project default)
uv run python designs/six-part-notch/simulate.py --workers 5 --verify --refine 2 --tolerance 100 --bias-table 10
# mesh check
uv run python designs/six-part-notch/simulate.py --cj table --set res_um=250 nz=8 --tag mesh250-table --bias-table 10
# etch, permittivity and thickness corners (~25 min)
uv run python designs/six-part-notch/corners.py --workers 5
# geometry search (hours; use a VM): C12 as an ideal port first, then the printed gap
uv run python designs/six-part-notch/explore.py --coarse --gens 30 --pop 12 --workers 5
uv run python designs/six-part-notch/explore.py --printed --best --bend 1 --sigma 0.06 --gens 12 --pop 10 --workers 5
```

On an 8-vCPU VM, the extraction takes about 4–8 minutes on the 360 µm mesh and the full-wave check 1–1.5 hours (four rounds of six 10–13 minute runs, five at a time; the last round drives port 2).

## 9. Modelling lessons

- **Score coverage with the exact null condition.** An earlier score measured how far (in pF) a missed target was from a null. It did not track the real feasibility windows, and it ranked copper that could cover 2.4–2.6 GHz as covering nothing. The Re √K ≥ G margin fixed the search.
- **Correct a circuit surrogate with a lossless-preserving map.** Adding the EM-minus-circuit S-matrix difference let the optimizer invent lossless behaviour (predicted widths far below the Qu floor). S_pred = U·S_ckt(x)·Uᵀ with U = (S_EM·S_ckt⁻¹)^½ at the base point is exact there, stays symmetric and keeps a lossless circuit lossless.
- **Gaps a few cells wide need a fine mesh.** From 720 µm/4 layers to 360 µm/6, return loss went from 6.0–6.6 to 9.9–10.1 dB and worst loss from 1.22–1.44 to 0.68–0.85 dB, while the full-wave null itself was equally easy to hit on both. Search on a coarse mesh, but report on a converged one.
- **Two bias voltages make the board asymmetric.** S22 differs from S11 near the notch, so the `.s2p` files take S22 from the co-sim matrix or from a second full-wave run driven at port 2. An earlier version copied S11 into S22, which made the files non-passive (largest singular value 1.10 instead of 0.997).
- **The SPICE fit is not the datasheet.** For SMV2202 the fit overstates Cj by 36–39 % at 12–14 V; check the top of any tuning range against Table 3.
