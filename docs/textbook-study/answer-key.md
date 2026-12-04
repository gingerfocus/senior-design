# Chapters 1–6 answer key

Use after completing [the quiz](quiz.md). Total: 72 points. Each multiple-choice answer is worth 2 points. For written answers, award 1 point for each listed criterion. Accept equivalent wording, valid alternative topologies, and sensible rounding. References use printed textbook pages; PDF page = printed page + 12.

## Chapter 1: Introduction

### 1

B. Select, reject, separate, or combine signals according to frequency.

Source: §1, p. 1.

### 2

C. 30–300 GHz, corresponding approximately to free-space wavelengths of 10–1 mm.

Source: §1, p. 1.

### 3

λ₀ = c/f = 50 mm. A microstrip guided wavelength depends on its effective dielectric constant, which reflects the substrate, air, and geometry; λg ≈ λ₀/√εeff.

Rubric (1 point each):

- Correct free-space wavelength with units
- Distinguishes guided wavelength and identifies effective permittivity

Source: §1, pp. 1–2; §4.1.5, p. 80.

### 4

Examples include size, insertion loss, selectivity, cost, weight, power handling, and fabrication constraints. Different physical implementations can realize the same circuit topology and response, so common network and synthesis methods remain useful.

Rubric (1 point each):

- Names two relevant constraints
- Explains shared network topology despite different physical realizations

Source: §1, pp. 1–3.

## Chapter 2: Network Analysis

### 5

A. a₂ = 0: port 2 is terminated in its reference impedance, so no wave is incident from that termination.

Source: §2.2, pp. 8–9, Eq. (2.6).

### 6

D. |S₁₁| → 1 because |S₁₁|² + |S₂₁|² = 1. Rejection can be produced by reflection.

Source: §2.2, p. 10, Eq. (2.16).

### 7

IL = −20 log₁₀(0.01) = 40 dB; positive RL = −20 log₁₀(0.20) = 13.98 dB; reflected power = 0.20² = 4%; VSWR = 1.20/0.80 = 1.50. It is not lossless: 0.0001 + 0.04 = 0.0401, below unity. The book labels 20 log₁₀|S₁₁| = −13.98 dB as return loss.

Rubric (1 point each):

- Correct IL, RL, reflected fraction, and VSWR
- Uses power conservation to explain why it is not lossless

Source: §2.2, pp. 9–10, Eqs. (2.9), (2.10), (2.16).

### 8

Multiplication in physical cascade order gives [[1+ZY,Z],[Y,1]]. Reversing gives [[1,Z],[Y,1+YZ]], which is generally different. Cascade matrices do not generally commute.

Rubric (1 point each):

- Correct cascade matrix
- Correct reversed matrix or a clear explanation of noncommutativity

Source: §2.5–2.7, pp. 12–17, Fig. 2.2 and Eq. (2.36).

### 9

Parallel: add Y matrices. Series: add Z matrices. Cascade: multiply ABCD matrices in order. Connected ports must use the same reference impedance when their S parameters are evaluated, or the data must first be consistently renormalized.

Rubric (1 point each):

- Correct representations and operations for all three connections
- States the matching reference-impedance requirement

Source: §2.7–2.8, pp. 14–18.

### 10

S₁₁ = (Γe+Γo)/2 = 0.20; S₂₁ = (Γe−Γo)/2 = 0.40. The even-mode half circuit is open at the symmetry plane; the odd-mode half circuit is shorted there.

Rubric (1 point each):

- Correct S₁₁ and S₂₁
- Correct even/open and odd/short boundary conditions

Source: §2.9, pp. 18–21, Eq. (2.44).

## Chapter 3: Basic Concepts and Theories of Filters

### 11

B. Butterworth. Its normalized amplitude-squared response is 1/(1+Ω²ⁿ).

Source: §3.1.3, pp. 31–32.

### 12

C. Elliptic. These zeros support a sharper transition for a given order, at the expense of ripple and delay behavior.

Source: §3.1.5, pp. 34–35.

### 13

n ≥ log₁₀(999)/(2 log₁₀2) ≈ 4.982, so choose n = 5. Order 4 gives about 24.10 dB; order 5 gives about 30.11 dB.

Rubric (1 point each):

- Correct numerical lower bound
- Rounds upward to order 5

Source: §3.2.1, p. 41, Eq. (3.25).

### 14

A series inductor becomes a parallel LC resonator in the series path; its ideal impedance is infinite at resonance. A shunt capacitor becomes a series LC resonator in a shunt branch; its ideal impedance is zero at resonance. Either blocks transmission at the center frequency.

Rubric (1 point each):

- Correct transformed LC structures and placement
- Explains series open and shunt short at resonance

Source: §3.3.4, pp. 53–55, Fig. 3.16.

### 15

L = 3.979 nH and C = 3.183 pF. The prototype is normalized to unit cutoff angular frequency and unit source impedance or admittance; scaling sets the physical frequency and impedance.

Rubric (1 point each):

- Correct inductance with units
- Correct capacitance with units

Source: §3.3.1, pp. 49–50, Eqs. (3.37)–(3.38).

### 16

Conductor resistance, dielectric loss, and radiation or housing loss dissipate stored energy, making the resonator’s ideal short/open imperfect and limiting maximum rejection. Unloaded Q describes the resonator’s own loss; external loading/coupling also shapes the observed bandwidth and response, so a measured notch bandwidth alone is not automatically the unloaded Q.

Rubric (1 point each):

- Connects finite Q to finite resonance impedance and notch depth
- Names two losses and distinguishes internal loss from external coupling

Source: §3.6.1, pp. 70–71; §3.6.3, pp. 73–75; §4.3.3, pp. 102–104.

## Chapter 4: Transmission Lines and Components

### 17

A. Its fields occupy both air and substrate. Longitudinal field components exist but can be small enough for a TEM approximation.

Source: §4.1.1–4.1.3, pp. 77–78.

### 18

D. A series inductor. Its unwanted shunt susceptance becomes less significant when the impedance contrast is sufficiently large.

Source: §4.3.2.2, p. 97, Fig. 4.7.

### 19

λg = c/(f√εeff) = 50 mm; quarter-wave = 12.5 mm; half-wave = 25 mm.

Rubric (1 point each):

- Correct guided wavelength with units
- Correct quarter-wave and half-wave lengths

Source: §4.1.5, p. 80, Eqs. (4.6)–(4.9).

### 20

At a quarter wavelength, an open-terminated stub presents a short circuit and a short-terminated stub presents an open circuit. The shunt open-terminated quarter-wave stub shorts the through line and produces a notch. The shunt short-terminated quarter-wave stub does not short the through line at this frequency.

Rubric (1 point each):

- Correct quarter-wave impedances for both terminations
- Identifies the shunt open-terminated stub as the notch element

Source: §2.6, p. 14; §4.3.2.2–4.3.2.3, pp. 98–101.

### 21

Begin with 12.5−0.4 = 12.1 mm. Fringing fields extend beyond the metal end, making the stub electrically longer than its physical conductor length.

Rubric (1 point each):

- Correct physical length
- Explains fringing fields and the sign of the correction

Source: §4.3.1.2, p. 91; §5.1.2, p. 113.

### 22

Even: equal voltages or same-sign charges, with a magnetic wall at the symmetry plane. Odd: opposite voltages or opposite-sign charges, with an electric wall. The different field distributions sample air and substrate differently, producing different effective permittivities and phase velocities.

Rubric (1 point each):

- Correct voltage relationships and walls for both modes
- Explains unequal effective permittivities and phase velocities

Source: §4.2, pp. 84–87, Fig. 4.3.

## Chapter 5: Lowpass and Bandpass Filters

### 23

B. High-impedance sections approximate series inductors; low-impedance sections approximate shunt capacitors.

Source: §5.1.1, pp. 109–111.

### 24

C. Quarter-wave resonators with alternating shorted ends. Its second passband is approximately at 3f₀ rather than the usual 2f₀ response of half-wave filters.

Source: §5.2.4, pp. 133–134.

### 25

Parallel coupling usually gives stronger coupling for a practical spacing because adjacent resonators interact over an extended parallel region, allowing wider bandwidth than end-gap coupling. A hairpin folds a half-wave resonator into a U shape to save area; folding changes coupling lengths and introduces interaction between the arms.

Rubric (1 point each):

- Correct coupling and bandwidth comparison
- Explains hairpin folding and a coupling consequence

Source: §5.2.1–5.2.3, pp. 121–131.

### 26

Qe,in = Qe,out = 10.316; M₁₂ = M₂₃ ≈ 0.09192. External Q sets the required input/output loading, while M sets coupling between neighboring resonators.

Rubric (1 point each):

- Both external Q values correct
- Both coupling coefficients correct

Source: §5.2.3, p. 129, Eq. (5.24).

### 27

A grounded combline resonator with capacitance at its other end resonates with a line shorter than λg₀/4. Increasing loading can reduce size and move the next passband farther from the desired one. It also requires heavier loading and can reduce unloaded Q; lumped capacitors provide a means of tuning.

Rubric (1 point each):

- Correct direction of the length change and one benefit
- Identifies a relevant loading or Q limitation

Source: §5.2.5, pp. 142–145.

### 28

The short-circuited stubs are λg₀/4; the open-circuited replacements are λg₀/2, often implemented as two quarter-wave portions. Both have zero admittance at the desired midband, and the synthesis matches their susceptance at a passband edge. Their other resonance conditions differ, so transmission zeros and spurious passbands differ.

Rubric (1 point each):

- Correct stub lengths and terminations
- Explains local passband matching versus different out-of-band resonances

Source: §5.2.7, pp. 151–157.

## Chapter 6: Highpass and Bandstop Filters

### 29

A. The direct open-stub synthesis demands impractically high stub impedances as the stopband becomes very narrow, while coupled resonators provide another way to realize the needed slope parameters.

Source: §6.2.1, pp. 168–175; §6.2.2, pp. 176–178.

### 30

D. The connecting unit elements contribute to the synthesized filtering response instead of serving only as redundant separation elements.

Source: §6.2.3, pp. 182–188.

### 31

f₀ = √11.55 ≈ 3.39853 GHz; FBW ≈ 0.058849 = 5.8849%. These are the 0.1 dB equal-ripple edges in the example, not the single-resonator −3 dB edges used for slope extraction.

Rubric (1 point each):

- Correct f₀ and FBW
- Distinguishes equal-ripple edges from the −3 dB extraction bandwidth

Source: §6.2.1, pp. 169–175, Eq. (6.10).

### 32

x/Z₀ = 3.4/(2×0.10) = 17. If the width becomes 0.20 GHz, the slope becomes 8.5, half as large. These relations apply to the single-resonator narrow-band extraction model; the series parallel-resonant model has the same formula for b/Y₀.

Rubric (1 point each):

- Correct normalized slope
- Correct inverse relationship and new value

Source: §6.2.1, pp. 172–174, Eqs. (6.17), (6.22).

### 33

Fig. 6.5(a): electric coupling to straight resonators. Fig. 6.5(b): magnetic coupling to hairpins. Fig. 6.8: mixed electric and magnetic coupling to L-resonators. The resonators are approximately λg₀/2 long and spaced λg₀/4 apart along the main line.

Rubric (1 point each):

- Correct coupling descriptions for all three figures
- Correct nominal resonator lengths and main-line spacings

Source: §6.2.1, pp. 168–175, Figs. 6.5, 6.8.

### 34

f₀ = 2.5 GHz; FBW = 1.0 = 100%; next spurious stopband is at 3f₀ = 7.5 GHz. The equal-electrical-length line synthesis uses a tangent/Richards mapping and arithmetic symmetry about f₀; the narrow-band prototype transformation in Question 31 uses the geometric center. Center and bandwidth definitions must follow the synthesis being used.

Rubric (1 point each):

- Correct center, FBW, and next spurious stopband
- Explains the different synthesis mappings and center conventions

Source: §6.2.2, pp. 177–182, Eqs. (6.23)–(6.24).

### 35

RF travels between ports 1 and 2; DC enters port 3 and reaches the RF line through the bias branch. The radial stub presents a low RF impedance, and a quarter-wave connecting line transforms it into a high impedance at junction A, preventing the bias branch from loading the RF path. RF rejection is assessed from RF-to-bias transmission S₃₁, while the desired RF through path is S₂₁; the intended notch is in the bias branch.

Rubric (1 point each):

- Correct RF/DC paths and impedance transformation
- Distinguishes S₃₁ rejection from desired S₂₁ transmission

Source: §6.2.4, pp. 188–190, Fig. 6.15.

### 36

One plausible starting topology is the coupled L-resonator network of Fig. 6.8: changing effective resonator length or introducing reactive loading would move resonance. Figs. 6.5 or 6.11(a) are also acceptable with a correct explanation. Check the center, rejection, bandwidth, passband loss/match, losses, parasitics, spurious responses, and tolerances across the entire tuning range in EM simulation and measurements. The chapter’s fixed-frequency examples do not demonstrate a commanded 2–8 GHz tunable device; multiple resonators and their coupling must remain suitable as tuning changes.

Rubric (1 point each):

- Chooses a signal-path topology and explains a plausible resonance shift
- Names two useful validations and treats the requested range as unverified

Source: §6.2.1–6.2.3, pp. 168–188; application question based on those topologies.
