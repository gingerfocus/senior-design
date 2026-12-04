# Chapter 6 circuit plates for notch / bandstop use

Extracted from the supplied Hong & Lancaster textbook (2001), §6.2, printed pp. 168–190. A notch is a narrow bandstop response; the broader bandstop topologies are included as related starting points. Figures 6.1–6.4 belong to the highpass section and are not included as notch designs.

[Browse the image gallery](../circuits.html) · [Download the nine-page circuit collection](chapter-6-circuit-plates.pdf) · [Original textbook](../../../papers/Microstrip%20Filters%20for%20RF-Microwave%20Applications.pdf) · [Quiz](../quiz.md)

For a narrow signal-path notch, start by studying **Figs. 6.5, 6.7, and 6.8**. Figs. 6.11, 6.13, and 6.14 show direct open-stub and broader bandstop architectures. Fig. 6.15 is a bias-feed RF choke. These are fixed-frequency examples; adapting them to commanded 2–8 GHz tuning requires new design, simulation, and measurement.

The PNG crops preserve the source artwork and dimensions. Response plots and surrounding prose remain in the original PDF. Figure 6.12 includes the lowpass starting circuit to keep its transformation sequence intelligible. The collection also includes the Fig. 6.10(a) prototype photograph.

| Figure | Printed page | PDF page | Role |
| --- | ---: | ---: | --- |
| [6.5(a,b)](#fig-6-05) | 170 | 182 | signal-path |
| [6.7(a,b)](#fig-6-07) | 171 | 183 | equivalent-circuit |
| [6.8](#fig-6-08) | 174 | 186 | signal-path |
| [6.10(a)](#fig-6-10a) | 176 | 188 | photograph |
| [6.11(a)](#fig-6-11a) | 177 | 189 | signal-path |
| [6.12(a–d)](#fig-6-12) | 179 | 191 | synthesis |
| [6.13(a)](#fig-6-13a) | 183 | 195 | signal-path |
| [6.14(a)](#fig-6-14a) | 187 | 199 | signal-path |
| [6.15(a)](#fig-6-15a) | 189 | 201 | bias-feed |

<a id="fig-6-05"></a>

## Figure 6.5(a,b): Electric and magnetic coupling to half-wave resonators

Printed p. 170 · PDF p. 182

![Figure 6.5(a,b): Electric and magnetic coupling to half-wave resonators](fig-6-05.png)

Direct signal-path notch candidates. Panel (a) couples a through line electrically to straight half-wave resonators; panel (b) uses magnetic coupling to half-wave hairpins. Nominal spacing along the through line is λg₀/4. Section 6.2.1 also permits grounded quarter-wave resonators as alternatives.

<a id="fig-6-07"></a>

## Figure 6.7(a,b): Shunt series-LC and series parallel-LC notch equivalent circuits

Printed p. 171 · PDF p. 183

![Figure 6.7(a,b): Shunt series-LC and series parallel-LC notch equivalent circuits](fig-6-07.png)

Equivalent notch circuits, useful for initial circuit simulation. Panel (a) uses shunt series-LC branches that short the line at resonance. Panel (b) uses parallel-LC branches in the series path that open the line at resonance. The 90° sections act as immittance inverters near the design center.

<a id="fig-6-08"></a>

## Figure 6.8: Five L-shaped coupled resonators

Printed p. 174 · PDF p. 186

![Figure 6.8: Five L-shaped coupled resonators](fig-6-08.png)

A narrow-band signal-path notch with mixed electric and magnetic coupling. The five-resonator example uses equal-ripple edges of 3.3 and 3.5 GHz, giving a geometric center of 3.3985 GHz. The 50 Ω main line and resonators are 1.1 mm wide on εr = 10.8, h = 1.27 mm material. The text gives lh = 8.9 mm, lv = 7.9 mm, and gaps s₁ = s₅ = 0.292 mm, s₂ = s₄ = 0.221 mm, s₃ = 0.102 mm. Dimensions are specific to this substrate and frequency.

<a id="fig-6-10a"></a>

## Figure 6.10(a): Photograph of the fabricated L-resonator filter

Printed p. 176 · PDF p. 188

![Figure 6.10(a): Photograph of the fabricated L-resonator filter](fig-6-10a.png)

Companion photograph of the fabricated Fig. 6.8 topology; included as implementation evidence, rather than an additional topology. The source compares measured and simulated responses in panel (b), which remains in the original PDF. The authors used a copper enclosure to reduce radiation loss and discuss trimming resonator length to correct tolerances.

<a id="fig-6-11a"></a>

## Figure 6.11(a): Quarter-wave open stubs separated by quarter-wave unit elements

Printed p. 177 · PDF p. 189

![Figure 6.11(a): Quarter-wave open stubs separated by quarter-wave unit elements](fig-6-11a.png)

Direct open-stub bandstop network. Quarter-wave open stubs create RF shorts at the stopband center; quarter-wave connecting lines separate them. This particular synthesis is more practical for wider stopbands, because very narrow stopbands demand excessively high stub impedances. With nondispersive commensurate lines, additional stopbands occur at odd multiples of f₀.

<a id="fig-6-12"></a>

## Figure 6.12(a–d): Lowpass-to-bandstop transformation and Kuroda intermediate networks

Printed p. 179 · PDF p. 191

![Figure 6.12(a–d): Lowpass-to-bandstop transformation and Kuroda intermediate networks](fig-6-12.png)

Synthesis context rather than a finished PCB layout. Panel (a) is the original lowpass ladder, not a notch circuit. Panels (b)–(d) are distributed bandstop intermediate networks produced by mapping, adding matched unit elements, and applying Kuroda identities. Further transformations produce Fig. 6.11(a). Series shorted stubs make the intermediate forms less convenient for ordinary microstrip fabrication.

<a id="fig-6-13a"></a>

## Figure 6.13(a): Wide-band three-stub microstrip bandstop layout

Printed p. 183 · PDF p. 195

![Figure 6.13(a): Wide-band three-stub microstrip bandstop layout](fig-6-13a.png)

Three-stub, wide-band signal-path bandstop example: arithmetic center f₀ = 2.5 GHz; equal-ripple edges 1.25 and 3.75 GHz; FBW = 100%; 0.05 dB prototype passband ripple. Substrate εr = 6.15, h = 1.27 mm. The lines between stubs are redundant unit elements in this design. Useful for broad rejection, rather than a demonstrated narrow tunable notch.

<a id="fig-6-14a"></a>

## Figure 6.14(a): Optimum three-stub microstrip bandstop layout

Printed p. 187 · PDF p. 199

![Figure 6.14(a): Optimum three-stub microstrip bandstop layout](fig-6-14a.png)

Optimum three-stub signal-path bandstop example at the same 2.5 GHz center and 100% fractional bandwidth as Fig. 6.13, on εr = 6.15, h = 1.27 mm material. Synthesizing the connecting lines as filtering elements improves the attenuation slope and produces more uniform stub widths. The example specifies the book’s −20 dB return-loss level (positive RL = 20 dB), so the two examples are not identical in every passband specification.

<a id="fig-6-15a"></a>

## Figure 6.15(a): Radial-stub bias T: RF rejection in the DC bias branch

Printed p. 189 · PDF p. 201

![Figure 6.15(a): Radial-stub bias T: RF rejection in the DC bias branch](fig-6-15a.png)

RF choke / bias-feed application. The radial stubs and quarter-wave high-impedance lines reject RF from the signal line toward DC port 3 while preserving the desired RF path from ports 1 to 2. The example targets better than 40 dB RF-to-bias rejection over 3.5–5.5 GHz on εr = 10.8, h = 1.27 mm material. This is useful for a tuning/bias network; it is not intended to place that rejection band in the main S₂₁ path.

## Provenance and regeneration

Source: `papers/Microstrip Filters for RF-Microwave Applications.pdf` (485 PDF pages, 9,215,264 bytes). SHA-256:

```text
a290323c4f7a3a92f02d74d13e947db63723f98b742b5cec2ace7f147404049c
```

[manifest.json](manifest.json) records each source page, crop rectangle, role, and output filename. PNGs are rendered at 216 dpi; the companion PDF preserves source vector artwork where present.

To regenerate from the repository root with PyMuPDF installed:

```sh
python3 tools/extract_microstrip_figures.py
```
