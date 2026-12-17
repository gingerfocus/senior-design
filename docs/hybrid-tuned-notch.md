# Hybrid-tuned absorptive notch: literature review and design

Prepared 16 December 2026. Design folder: `sim/designs/hybrid-tuned-notch/`.

**Result.** One new board, in two versions, tunes a deep notch anywhere from 2.2 to 2.8 GHz. All figures are simulated, with copper, dielectric and component losses included.

| | One stage | Two stages | Best earlier design (absorptive pair, same losses) |
|---|---|---|---|
| Use it for | one narrow blocker | a blocker up to 10 MHz wide | |
| Notch depth | 58 to 69 dB at the target | 45 to 57 dB at the worst point of a 10 MHz channel | 60 dB or better at the target |
| Width at −3 dB | **94 to 145 MHz** | 149 to 222 MHz | 147 to 195 MHz |
| Width at −40 dB | 1.0 to 1.7 MHz | **12 to 20 MHz** | 1.8 to 2.5 MHz |
| Worst loss, 1.5–3.5 GHz | **0.7 dB** | **0.9 dB** | 3.6 to 4.3 dB |
| Board | 55 × 17 mm | 95 × 17 mm | 53 × 41 mm |

The hybrid columns are full-wave results; the absorptive-pair column is co-simulation. The narrower skirt is worth about half the width at 2.2 GHz but almost nothing at 2.8 GHz (Section 6). The price is four PIN diodes per stage, which need up to 40 mA and a −10 V rail. Nothing has been built, measured or checked in HFSS.

## 1. What was wrong with the existing designs

| Design | Weakness to fix |
|---|---|
| `absorptive-pair-notch` | 141–195 MHz wide at −3 dB; the −40 dB width is only about 2 MHz; tap-line spur of 2–4 dB near 1.5 GHz |
| `frontier-dual-stage` (`stag_champ_v2`) | Wide stop channel, but 465–654 MHz wide at −3 dB, with a −21 dB spur at 1.38 GHz |
| All of them | Simulated with **lossless copper** and 0.10 Ω capacitor ESR, so the published widths and losses are optimistic (Section 6 re-runs them with loss) |

`docs/absorptive-notch-research.md` already covers why an absorptive pair gives a deep null from lossy resonators, and why its −3 dB width cannot go below 2·f0/Qu. This review therefore asks a narrower question: **what raises Qu, flattens the width over tuning, and widens the deep part of the notch?**

## 2. Literature review

"Full" means the paper was read in full for this review; "abstract" means only the abstract or a search excerpt was available, so treat those numbers as reported by the authors and not checked.

### Keeping the width constant over tuning

| Source | Read | What it shows | Used here |
|---|---|---|---|
| D. R. Jachowski, "Tunable lumped-element notch filter with constant bandwidth," ICWITS 2010 ([DTIC ADA532951](https://apps.dtic.mil/sti/citations/ADA532951)) | Full | With capacitive tuning, **inductive** line coupling keeps the absolute width constant and capacitive coupling does not. If the line coupling is inductive, the resonator-to-resonator coupling must be capacitive. Three offset-tuned first-order stages give a wide −30 dB band: 1.625 MHz at −30 dB inside 5.1 MHz at −3 dB, 26–50 MHz tuning. | Chip inductor from line to stub; printed capacitive C12; offset-tuned second stage |
| A. C. Guyette, "Alternative architectures for narrowband varactor-tuned bandpass filters," EuMC 2009 ([DTIC ADA532901](https://apps.dtic.mil/sti/citations/ADA532901)) | Full | **Mixing** electric and magnetic coupling shapes coupling against frequency. Microstrip on 60-mil RO4003, close to this stackup. | Edge (magnetic) and shunt-inductive coupling used together |
| M. D. Hickle and D. Peroulis, "Tunable constant-bandwidth substrate-integrated bandstop filters," IEEE TMTT 66(1), 2018; Hickle, [PhD thesis, Purdue 2016](https://docs.lib.purdue.edu/dissertations/AAI10247715) | Abstract | Two coupling paths that oppose each other cut width variation by up to 90 % over an octave. | Confirms the mixed-coupling idea in bandstop form |
| Zheng et al., doublet-based tunable bandstop with constant absolute bandwidth, [PIER C 160, 219–224, 2025](https://www.jpier.org/issues/volume.html?paper=25080507) | Abstract | Recent microstrip doublet with constant absolute bandwidth. | Background |

### Depth and selectivity from lossy resonators

| Source | Read | What it shows | Used here |
|---|---|---|---|
| D. R. Jachowski and A. C. Guyette, "Filter technology for spectrum management," IEEE EMC 2010 ([DTIC ADA532945](https://apps.dtic.mil/sti/citations/ADA532945)) | Full | Microstrip absorptive notch, 480–925 MHz: > 60 dB over 3 MHz for most of the range, −3 dB width < 84 MHz varying < 24 %, 0.7–1.2 dB loss. States the trade directly: "Extending the achievable tuning range of the filters reduces their selectivity." | The reason for coarse/fine tuning: give each varactor less range |
| D. R. Jachowski, "Octave tunable lumped-element notch filter," IMS 2012, [doi:10.1109/MWSYM.2012.6258432](https://doi.org/10.1109/MWSYM.2012.6258432) | Abstract | 20–55 MHz, 40 dB, about 2.5 MHz wide, IIP3 > +40 dBm. | Cascading first-order stages |
| M. D. Hickle and D. Peroulis, "Theory and design of frequency-tunable absorptive bandstop filters," IEEE TCAS-I 65(6), 2018, [doi:10.1109/TCSI.2017.2766206](https://doi.org/10.1109/TCSI.2017.2766206) | Abstract | General theory of tunable absorptive notches with frequency-dependent coupling. | Cross-check |

### Raising resonator Q: coarse/fine tuning

| Source | Read | What it shows | Used here |
|---|---|---|---|
| "Absorptive reconfigurable bandstop filter with ultrawide frequency tuning range using distributed lossy resonators," [IJMWT 16(3), 400–408, 2024](https://www.cambridge.org/core/journals/international-journal-of-microwave-and-wireless-technologies/article/absorptive-reconfigurable-bandstop-filter-with-ultrawide-frequency-tuning-range-using-distributed-lossy-resonators/BEBF7637802A5BE30A77463B20B784C2) | Abstract | Varactor **and PIN** diodes in one absorptive notch, 3.03–6.39 GHz. | Closest published precedent for this combination |
| TV-white-space filter with a PIN capacitor bank plus varactor ([paper](https://oak.go.kr/central/journallist/articlepdf.do?article_seq=21351)), and patent [US 9,905,898](https://patents.google.com/patent/US9905898) (PIN digitally tuned notch) | Abstract | Switched capacitors set the band; the varactor only fills between steps. | Tuning architecture |
| [Skyworks SMP1340 datasheet, 200051X](https://www.skyworksinc.com/-/media/SkyWorks/Documents/Products/101-200/SMP1340-Series_200051X.pdf) | Full | 0.85 Ω at 10 mA, 0.45 nH. Off-state loss read from its curves. | PIN model and choice |

### Looked at and not used

| Idea | Why not |
|---|---|
| Negative-resistance (active) Q enhancement | The resonator node reaches roughly 0.8 V at −10 dBm input, so the active device compresses under exactly the strong blocker the notch is for. |
| N-path switched-capacitor notch ([Ghaffari et al., JSSC 2013](https://ris.utwente.nl/ws/files/6779729/ghaffari_IEEE_JSSC_June_2013.pdf)) | Published at 0.1–1.2 GHz; needs an IC process and multi-phase clocks at the notch frequency. |
| Acoustic-wave absorptive bandstop | Narrow and deep, but cannot tune over 600 MHz. |
| SOI antenna-tuner switch (e.g. SKY19257) instead of PIN | No bias current, but 2 Ω on-resistance costs more Qu than the 0.85 Ω PIN. Worth revisiting if the 20–40 mA of PIN current matters. |

## 3. How narrow and how deep is possible?

Two limits were worked out before drawing any copper.

**Width floor, from resonator loss.** Using datasheet losses (varactor Rs, 0402 capacitor ESR, PIN on/off loss, choke, copper, FR408) and the best component values for each case, the narrowest possible −3 dB width (2·f0/Qu, worst point over 2.18–2.82 GHz) is:

| PIN bits per resonator | 0 (varactor only) | 1 | **2** | 3 |
|---|---|---|---|---|
| Width floor | 154 MHz | 118 MHz | **100 MHz** | 90 MHz |

Two bits take most of the benefit; a third adds two more diodes for 10 MHz.

**Width versus depth, from the number of stages.** For N absorptive stages with equal Qu, |S21| is bounded by a product of N first-order terms (Schwarz–Pick inequality). In units of 2·f0/Qu:

| Stages | −3 dB width | −40 dB width, zeros together | −40 dB width, zeros spread for equal ripple |
|---|---|---|---|
| 1 | 1.00 | 0.010 | 0.010 |
| 2 | 1.56 | 0.10 | 0.14 |
| 3 | 1.97–2.01 | 0.22 | 0.36 |

So a second stage buys **10–14 times** more −40 dB bandwidth for 1.56 times the −3 dB width. That is the case for the two-stage version. The bound was derived here and checked numerically; it does not come from a paper.

## 4. The design

One stage is two L-shaped shorted stubs beside an unbroken 50 Ω line, mirror images of each other. A two-stage board repeats the stage 40 mm further along the same line.

![One-stage layout and full-wave response](figures/hybrid-tuned-notch-single-stage.png)

| Feature | Value | Why |
|---|---|---|
| Line coupling | 0.4 mm edge gap **plus** a 12 nH 0402 chip inductor from line to stub | Edge coupling grows with frequency, the inductor does not. Using both holds the width nearer constant. There is no tap line, so the 1.5 GHz spur is gone. |
| Resonator | Shorted stub 6.3 × 1.5 mm, leg 2.1 × 1.0 mm | Short and wide, for low copper loss |
| Coarse tuning | 0.5 pF (bit 1) and 0.25 pF (bit 2), each switched by an SMP1340-040LF PIN diode | Four overlapping sub-bands, listed below |
| Fine tuning | SMV2202-040LF behind 1.3 pF | The varactor stores only part of the energy, so its loss matters less |
| Resonator-to-resonator coupling | Printed fingers, 0.4 mm gap | Only tens of femtofarads are needed, too small for a chip |
| Size | 55 × 17 mm (one stage), 95 × 17 mm (two) | Includes the 16.5 mm simulation feeds at each end |

Range over which each PIN state can place an exact null, from co-simulation on two meshes (both ends of the full range are limits of the 2.18–2.82 GHz check):

| PIN bits | Standard mesh (GHz) | Fine mesh (GHz) |
|:---:|---|---|
| 11 | 2.18–2.36 | 2.20–2.37 |
| 10 | 2.31–2.48 | 2.32–2.48 |
| 01 | 2.44–2.66 | 2.48–2.69 |
| 00 | 2.66–2.82 | 2.68–2.82 |

**Why V1 ≠ V2.** The null needs the two resonators slightly detuned from each other. The common voltage sets the frequency and the difference sets the depth. (V1, V2) and (V2, V1) are mirror twins, so the solver always returns V1 ≤ V2 for one stage.

### Parts and bias

| Per stage | Qty | Part |
|---|---|---|
| Varactor | 2 | SMV2202-040LF (datasheet marked discontinued, so check stock) |
| PIN diode | 4 | SMP1340-040LF |
| Capacitors | 6 | 1.3, 0.5, 0.25 pF, 0402 C0G or thin-film, **±0.02 pF** for the two small values |
| Inductor, line to stub | 2 | 12 nH 0402 wirewound, LQW15AN class |
| PIN bias choke | 4 | 47 nH 0402 wirewound (LQW15AN47N), far end bypassed to ground |
| Varactor bias resistor | 2 | 100 kΩ 0402 |

- **PIN control:** two lines, shared by every resonator on the board. ON is +10 mA per diode, OFF is −10 V. With both bits on that is 40 mA per stage.
- **Varactor control:** two DAC channels per stage, 1.0–14.5 V.
- **Precision:** the notch stays at 64 dB or better with a 1 mV error on both voltages, and 50 dB or better at 5 mV. A 12-bit DAC over 15 V (3.7 mV steps) is therefore marginal for 60 dB; 14 bits is comfortable.
- **DC on the line:** the inductor and the stub short the RF line to ground at DC. Add a series DC block if either port carries a supply voltage.

## 5. Results

Everything below includes copper, dielectric, varactor, PIN, choke, inductor and capacitor loss. "Full-wave" means one openEMS run of the whole board with lumped parts in place and no circuit co-simulation. The passband window is 1.5–3.5 GHz, outside ±1.5 notch widths.

### One stage, full-wave

| Target (GHz) | PIN bits | V1 / V2 (V) | Depth (dB) | −3 dB width (MHz) | −20 dB width (MHz) | −40 dB width (MHz) | Worst passband loss (dB) | Worst return loss (dB) |
|---:|:---:|---:|---:|---:|---:|---:|---:|---:|
| 2.2 | 11 | 3.10 / 3.82 | 64.6 | 94 | 9.7 | 0.98 | 0.65 | 14.8 |
| 2.3 | 11 | 6.59 / 8.81 | 58.5 | 103 | 12.6 | 1.27 | 0.55 | 14.7 |
| 2.4 | 10 | 6.98 / 8.64 | 68.5 | 103 | 11.5 | 1.16 | 0.58 | 14.6 |
| 2.5 | 01 | 4.94 / 5.84 | 65.0 | 121 | 12.9 | 1.29 | 0.66 | 14.6 |
| 2.6 | 01 | 7.95 / 10.03 | 65.1 | 136 | 16.2 | 1.63 | 0.57 | 14.5 |
| 2.7 | 00 | 6.92 / 7.39 | 60.1 | 132 | 13.8 | 1.38 | 0.60 | 14.5 |
| 2.8 | 00 | 9.59 / 11.22 | 66.5 | 145 | 17.1 | 1.72 | 0.53 | 14.4 |

- **All four gates pass at every state** (≥ 20 dB depth, ≤ 10 % width, ≤ 1 dB loss, ≥ 10 dB return loss).
- **There are no gaps.** Co-simulation finds an exact null at every 10 MHz step from 2.18 to 2.85 GHz, 93–144 MHz wide inside 2.2–2.8 GHz.
- **Trimming is easy.** The untrimmed co-sim voltages already gave 31–45 dB within 4 MHz of the target, and one or two corrections centred the null. Depths near 60 dB are at the FDTD noise floor, so they jitter by several dB from run to run.
- **Tolerances:** 100 random boards were drawn (±5 % inductors, ±10 % varactor capacitance, ±15 % PIN off-capacitance) and the bias re-solved at 13 frequencies. Share of boards that reach 60 dB:

| Capacitor tolerance | At 2.20 GHz | Worst of the other 12 frequencies |
|---|---:|---:|
| ±0.02 pF | 99 % | 99 % |
| ±0.05 pF | 92 % | 98 % |
| ±0.1 pF | 79 % | 94 % |

### Two stages, full-wave, tuned for a 10 MHz stop channel

| Target (GHz) | PIN bits | V1 / V2 / V3 / V4 (V) | Worst rejection over 10 MHz (dB) | −3 dB width (MHz) | −40 dB width (MHz) | Worst passband loss (dB) | Worst return loss (dB) |
|---:|:---:|---:|---:|---:|---:|---:|---:|
| 2.2 | 11 | 3.52 / 3.14 / 3.24 / 4.00 | 45.2 | 149 | 12.2 | 0.87 | 15.9 |
| 2.3 | 11 | 8.74 / 7.01 / 8.69 / 6.47 | 51.1 | 154 | 15.7 | 0.78 | 15.7 |
| 2.4 | 10 | 6.75 / 8.75 / 7.24 / 8.63 | 47.3 | 159 | 13.8 | 0.81 | 15.6 |
| 2.5 | 01 | 4.70 / 5.78 / 5.83 / 5.34 | 49.8 | 190 | 15.0 | 0.86 | 15.5 |
| 2.6 | 01 | 7.51 / 9.79 / 10.22 / 8.58 | 53.2 | 209 | 17.5 | 0.73 | 15.5 |
| 2.7 | 00 | 7.57 / 6.59 / 7.43 / 7.14 | 46.2 | 211 | 16.7 | 0.81 | 15.5 |
| 2.8 | 00 | 11.36 / 9.29 / 10.09 / 11.03 | 56.8 | 222 | 20.0 | 0.75 | 15.5 |

![Two-stage layout and full-wave response](figures/hybrid-tuned-notch-two-stage.png)

All four gates pass here too. The stages are offset-tuned, so each response has two zeros with a ripple between them; the rejection column is the worst point in the channel. The tolerance study was not repeated for two stages.

### Power handling (linear-network estimate, same helper as the earlier designs)

| | One stage |
|---|---|
| Largest blocker at the notch before a varactor conducts or breaks down | +15.4 to +20.9 dBm |
| IIP3 at the notch | +24 to +28 dBm |
| IIP3 300 MHz above the notch | +49 to +56 dBm |
| Blocker at which an OFF PIN loses its −10 V bias | +19 dBm or more |

## 6. Like-for-like comparison with the earlier designs

`compare.py` re-extracts the earlier designs with this design's copper and capacitor losses, then compares all four by co-simulation at seven targets from 2.2 to 2.8 GHz.

| Design (co-sim, same losses) | −3 dB width (MHz) | −20 dB width (MHz) | −40 dB width (MHz) | Worst loss, 1.5–3.5 GHz (dB) | Worst return loss (dB) |
|---|---:|---:|---:|---:|---:|
| Hybrid, one stage (new) | 93 to 144 | 10 to 17 | 1.0 to 1.7 | 0.6 to 0.7 | 14.5 to 14.9 |
| Hybrid, two stages (new) | 148 to 216 | 33 to 56 | 12.1 to 20.0 | 0.8 to 0.8 | 15.6 to 16.0 |
| Absorptive pair (old) | 147 to 195 | 18 to 24 | 1.8 to 2.5 | 3.6 to 4.3 | 6.1 to 15.2 |
| Dual stage champion (old) | 527 to 596 | 86 to 105 | 25.6 to 31.1 | 0.9 to 10.8 | 1.4 to 11.8 |

−3 dB width in MHz by target frequency:

| Design | 2.2 GHz | 2.3 GHz | 2.4 GHz | 2.5 GHz | 2.6 GHz | 2.7 GHz | 2.8 GHz |
|---|---:|---:|---:|---:|---:|---:|---:|
| Hybrid, one stage (new) | 93 | 101 | 102 | 120 | 132 | 131 | 144 |
| Hybrid, two stages (new) | 148 | 153 | 157 | 188 | 197 | 207 | 216 |
| Absorptive pair (old) | 195 | 181 | 171 | 163 | 157 | 151 | 147 |
| Dual stage champion (old) | 596 | 578 | 567 | 562 | 557 | 558 | 527 |

![Comparison of the new and earlier designs](figures/hybrid-tuned-notch-comparison.png)

- **Skirt:** one stage is 52 % narrower than the old pair at 2.2 GHz, 26 % at 2.5 GHz and 2 % at 2.8 GHz.
- **Passband:** the old pair loses 3.6 dB or more, and the old dual stage up to 10.8 dB, because each has a spur near 1.4–1.5 GHz at the edge of the window. The new layout has no spur there.
- **Choosing:** use one stage for a single narrowband blocker, and two stages for a modulated channel up to about 10 MHz wide. The old dual stage still has the widest −40 dB channel, if a notch over 500 MHz wide is acceptable.

## 7. Limits and open items

- **Not measured, and not cross-checked in HFSS.** `export_hfss.py` does not cover this design yet.
- **Width still grows with frequency.** The higher sub-bands run with the PIN diodes off, where the varactor carries more of the tuning.
- **One stage has a narrower −40 dB channel than the old pair** (1.0–1.7 MHz against 1.8–2.5 MHz). That follows from the narrower skirt; the second stage is the fix.
- **2.2 GHz is the thin edge.** On the fine mesh the lowest exact null is at 2.196 GHz, and it is the frequency most exposed to capacitor tolerance. Tight capacitors matter there.
- **Mesh:** a mesh with three times the cells moves the notch +2, +13 and +20 MHz at 2.2, 2.5 and 2.8 GHz for the same voltages. Re-solving the bias recovers every target, and the notch comes out slightly narrower (87–131 MHz, at most 0.68 dB loss, at least 13.6 dB return loss). Expect measured bias voltages to differ from the table; calibrate each board.
- **Outside the 1.5–3.5 GHz window:** return loss falls below 10 dB under about 1.2 GHz, because the two 12 nH inductors shunt the line. A second resonance appears at 4.5–5 GHz whenever bit 2 is on: up to 2.7 dB of loss for one stage and 6.8 dB for two. The response was not checked above 5 GHz.
- **Component models are datasheet models.** The weakest are the PIN off-state loss, read from a curve and scaled to 2.5 GHz, and the roughness factor in the copper. Both shift the width, not the ability to null.
- **Absorption is incomplete at the notch.** S11 there is −7 to −15 dB, so this is not a reflectionless filter.

## 8. How to run

```bash
cd sim
export PATH="$HOME/opt/openEMS/bin:$PATH"
# one stage: extraction, co-sim at 7 targets, full-wave check with bias trim, tolerance run, 10 MHz bias table
uv run python designs/hybrid-tuned-notch/simulate.py --workers 4 --verify --refine 3 --tolerance 100 --bias-table 10
# two stages with a 10 MHz stop channel
uv run python designs/hybrid-tuned-notch/simulate.py --stages 2 --channel 10 --workers 4 --verify --refine 4
# comparison with the earlier designs
uv run python designs/hybrid-tuned-notch/compare.py --workers 4
# geometry search (hours; use a VM)
uv run python designs/hybrid-tuned-notch/explore.py --gens 12 --workers 8
```

On the 8-vCPU VM the first command took about 10 minutes and the second about 25.

## 9. Modelling lessons

- **Lumped-port extraction needs a resistor-weighted voltage.** openEMS reports the centre-line voltage and a mid-plane current. On a 0.6 mm pad that pair is 1–3 % non-reciprocal, enough to fake 10 dB of null depth and shift the notch 22 MHz. `_port_waves` averages the voltage over the port's own resistor lines and uses the Thevenin source wave. Reciprocity between lumped ports improved from 1.5 % to 0.04 %, and the co-sim now predicts full-wave to within 4 MHz.
- **Never stand in for "no capacitor" with a large series C.** A 1 nF stand-in left a 50 ns tail that stopped runs from ending. This openEMS build accepts a series R-L with no C.
- **Check tuning coverage on a dense grid and on two meshes.** A 100 MHz target grid hid holes between PIN states where the null was only 30 dB deep. An earlier capacitor set covered the band on one mesh and left a 2.46–2.48 GHz hole on the finer one.
- **Earlier results in this repo use lossless copper.** Compare widths only after adding loss.
