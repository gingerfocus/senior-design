# Prior literature: electronically tunable microstrip notch filters

Research scaffold prepared 30 September 2026. Scope: planar microstrip bandstop/notch filters with electrical tuning, especially evidence relevant to a desired **notch center anywhere from 2 to 8 GHz**. This is a focused prior-art review, not an exhaustive systematic review. Proposed hardware remains unbuilt and unsimulated.

## Main finding

The strongest directly inspected microwave example is Li, Chen, and Yang's measured 3.8–9 GHz coupled-microstrip filter. Its frequency ratio is about 2.37:1. Zeng and Bai's apparently matching “1.8–8.0 GHz” result describes the union of broad rejection bands; their center-frequency range is about 2.5–5.5 GHz. Neither demonstrates a narrow notch center swept continuously over the project's full 4:1 range. [Li et al., 2019](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/el.2019.1855), [Zeng and Bai, 2021, full paper](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_pdf/-char/en).

The practical scaffold should therefore investigate **coarse switched resonator bands plus fine varactor tuning**. Full 2–8 GHz coverage is an engineering target to verify in HFSS and on a VNA, not an achieved performance claim.

## Definitions needed before comparing papers

- **Center tuning range**: frequencies of the intended notch minimum, or explicitly defined stopband center, as bias changes.
- **Stopband edges**: frequencies at which transmission crosses a threshold such as −10 dB. A wide band rejecting 3–8 GHz does not put a narrow notch at every center in that interval.
- **Rejection**: −S21 at the notch in dB; larger is better. “Insertion loss at 4 GHz” inside a rejected band means attenuation, not passband loss.
- **Passband insertion loss**: attenuation outside the rejected band. Its frequency interval must be specified.
- **Bandwidth**: state the threshold, e.g. −3 dB, −10 dB, or −20 dB. These are not interchangeable.
- **Tuning percentage**: papers use different definitions. Report endpoints and ratio first. The symmetric definition `200 × (fmax−fmin)/(fmax+fmin)` gives 120% for 2–8 GHz, while `(fmax−fmin)/fmin × 100` gives 300%.

## Evidence table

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

## What the papers contribute to this project

**Resonator phase and coupling matter as much as resonance.** Hunter's early work explicitly accounts for phase between resonators and dissipation. A microwave notch should not be treated as just an ideal lumped LC calculation. His thesis uses suspended substrate stripline, so geometry cannot be copied directly into ordinary grounded microstrip. [Hunter's original thesis](https://etheses.whiterose.ac.uk/id/eprint/3116/1/Hunter_IC_Electrical_Electronic_Engineering_PhD_1981_.pdf).

**DGS permits compact loading and varied shapes.** Wang's lengthened slot reduces footprint while accepting varactors; Huang's E-shaped cell is another geometry worth examining when choosing a compact resonator. They supply design precedents, not evidence for the full target coverage. Ground apertures also make the surrounding enclosure and neighboring conductors part of the EM model. [Wang's author-institution paper](https://repository.hkust.edu.hk/ir/bitstream/1783.1-3310/1/tunable.pdf), [Huang and Lee's paper](https://doi.org/10.1109/TMTT.2009.2013313).

**SRRs offer a clean alternative to ground slots.** Kim's work establishes microstrip/SRR/varactor notch operation around 4 GHz, but its demonstrated tuning percentage is modest. It is best treated as a fine-tuning resonator family within several coarse banks. [Author-lab abstract](https://mnm.ece.ufl.edu/publications.php?id=7&mode=view&type=journal).

**Independent control channels are useful.** Lin's combined DMS/DGS example independently adjusts two rejection bands. Ebrahimi controls resonance and rejection through different capacitances and validates diode loss in its simulations. For this scaffold, retain room for a second bias output even if the first prototype ties symmetric resonators to one voltage. Neither paper's tuning span transfers automatically to 8 GHz. [Lin's full paper](https://www.jpier.org/ac_api/download.php?id=13060602), [Ebrahimi's author preprint](https://arxiv.org/pdf/1805.03783).

**Li is the best upper-band design anchor.** It uses a 0.508 mm, εr=2.2 substrate and MA46H201 diodes (5–0.22 pF). One pair provides only 9.2 dB simulated high-end rejection; nine pairs achieve >40 dB measured. A one-pair scaffold cannot inherit that rejection. Packaging also produces a 9.32 GHz spurious notch at high capacitance. [Li's full paper](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/el.2019.1855).

**Zeng is a broad-stopband benchmark.** It uses 0.381 mm TMM3 (εr=3.27), three MA46H120 diodes and 0–18 V bias. Measured arithmetic midpoints are 2.5 and 5.55 GHz, about 75% center tuning. It supports broad-band rejection experiments but does not establish 2–8 GHz narrow-center tuning. [Zeng's full paper](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_pdf/-char/en).

## Engineering implications and unresolved requirements

The following are **project deductions**, not published prototype results.

For an ideal fixed-L resonator, `f = 1/(2π√(LC))`; a 4:1 frequency ratio requires a 16:1 **total effective** capacitance ratio. Fixed pad capacitance, distributed line capacitance and package parasitics reduce the useful ratio. A varactor's nominal capacitance ratio therefore does not establish 4:1 filter tuning. At the upper end, full-wave simulation must include component series resistance, package inductance, parasitic capacitance, pads, vias, and actual bias routing.

Three plausible experimental families are coupled microstrip resonators, SRR/open-loop resonators, and slotted-ground resonators. Each should use overlapping coarse bands if full center coverage is mandatory. For example, exploratory bands 2.0–3.0, 2.9–4.4, 4.2–6.2, and 6.0–8.0 GHz need individual tuning ratios no larger than approximately 1.52:1. These numbers are planning targets; overlap, switch loss, inactive-path resonances and matching require simulation. See [the separate HFSS configuration scaffold](hfss-configurations.md) for geometry and sweep plans.

Before optimizing, choose required rejection depth, maximum passband loss, maximum notch bandwidth, allowed bias voltage, RF power, substrate, and whether coarse switching is acceptable. A useful initial experiment can compare a 20 dB rejection target and recorded −3/−10/−20 dB widths without asserting these targets have been achieved.

The ESP32 controls DC biases and RF switches in response to externally detected RF blockers. The MAX30102 supplies independent optical telemetry; it cannot observe the GHz notch or identify a blocker. Frequency calibration must come from HFSS/VNA data, with measured calibration required for the hardware controller. Automatic blocker targeting requires a separate frequency-resolving RF measurement path; an amplitude detector alone does not locate an unknown blocker.

## Primary bibliography and access notes

1. Ian Charles Hunter, **Microwave electronically tunable filters**, PhD thesis, University of Leeds, 1981. [University repository](https://etheses.whiterose.ac.uk/id/eprint/3116/). No thesis DOI listed. Related later article: I. C. Hunter and J. D. Rhodes, **Electronically Tunable Microwave Bandstop Filters**, *IEEE Transactions on Microwave Theory and Techniques*, 30(9), 1361–1367, 1982, [DOI 10.1109/TMTT.1982.1131261](https://doi.org/10.1109/TMTT.1982.1131261). The journal article itself was not independently inspected; thesis evidence is used above.
2. Xiao-Hua Wang, Bing-Zhong Wang, Hualiang Zhang, Kevin J. Chen, **A Tunable Bandstop Resonator Based on a Compact Slotted Ground Structure**, *IEEE TMTT*, 55(9), 1912–1918, 2007. [DOI 10.1109/TMTT.2007.904045](https://doi.org/10.1109/TMTT.2007.904045); [institutional full text](https://repository.hkust.edu.hk/ir/bitstream/1783.1-3310/1/tunable.pdf).
3. Shao Ying Huang, Yee Hui Lee, **A Compact E-Shaped Patterned Ground Structure and Its Applications to Tunable Bandstop Resonator**, *IEEE TMTT*, 57(3), 657–666, 2009. [DOI 10.1109/TMTT.2009.2013313](https://doi.org/10.1109/TMTT.2009.2013313). Author-hosted PDF was indexed and partly readable during review, but later access returned 404; exact tuning metrics remain unverified here.
4. Cheolbok Kim, Xiaoyu Cheng, David E. Senior, Yong-Kyu Yoon, **Compact frequency and bandwidth tunable stopband filters using split ring resonators and varactors coupled transmission line**, *AEU – International Journal of Electronics and Communications*, 66(11), 865–870, 2012. [DOI 10.1016/j.aeue.2012.03.004](https://doi.org/10.1016/j.aeue.2012.03.004); [author abstract](https://mnm.ece.ufl.edu/publications.php?id=7&mode=view&type=journal). Full paper not inspected.
5. Ming Zhong Lin, Qiu-Yi Wu, Zi Han Wu, Xiao-Wei Shi, **A Compact Tunable Dual-Stop-Band Filter Based on DMS and DGS**, *Progress In Electromagnetics Research Letters*, 42, 23–36, 2013. [DOI 10.2528/PIERL13060602](https://doi.org/10.2528/PIERL13060602); [publisher full text](https://www.jpier.org/ac_api/download.php?id=13060602).
6. Amir Ebrahimi, Thomas Baum, James Scott, Kamran Ghorbani, **Continuously Tunable Dual-mode Bandstop Filter**, *IEEE Microwave and Wireless Components Letters*, 28(5), 419–421, 2018. [DOI 10.1109/LMWC.2018.2821841](https://doi.org/10.1109/LMWC.2018.2821841); [author preprint](https://arxiv.org/abs/1805.03783).
7. Qun Li, Xiong Chen, Tao Yang, **Tunable bandstop filter with high suppression and wide tuning range**, *Electronics Letters*, 55(16), 910–912, 2019. [DOI / publisher full text 10.1049/el.2019.1855](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/el.2019.1855).
8. Zeng Zhibin, Bai Lei (names reproduced in publisher order), **Frequency-reconfigurable wideband bandstop filter using varactor-based dual-slotted defected ground structure**, *IEICE Electronics Express*, 18(10), article 20210154, 2021. [DOI 10.1587/elex.18.20210154](https://doi.org/10.1587/elex.18.20210154); [publisher full text](https://www.jstage.jst.go.jp/article/elex/18/10/18_18.20210154/_pdf/-char/en).

Evidence limits: published prototype results were not independently reproduced. Different bandwidth thresholds, substrates, resonator counts, bias ranges and frequency ranges prevent a simple ranking by rejection alone. The review records actual observed access limits and does not infer missing measurements.
