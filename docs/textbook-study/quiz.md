# Chapters 1–6 quiz

Based on Jia-Sheng Hong and M. J. Lancaster, *Microstrip Filters for RF/Microwave Applications* (2001), printed pp. 1–190 (PDF pp. 13–202). These are original study questions based on the supplied textbook.

Allow 60–90 minutes. Try a first pass without the book; use a calculator. All 36 questions are worth 2 points, for 72 total. Multiple-choice questions receive 2 or 0; written questions have two 1-point criteria in the separate answer key. Use c = 3.00 × 10⁸ m/s. All logarithms are base 10. Assume lossless, nondispersive lines only when specified.

This quiz uses **positive return loss**, RL = −20 log₁₀|S₁₁|. The textbook often labels the negative quantity 20 log₁₀|S₁₁| as return loss. Printed page numbers exclude the front matter; add 12 for the PDF viewer’s page number.

[Open the browser quiz](quiz.html) for automatic multiple-choice scoring and written-answer self-assessment. [Separate answer key](answer-key.md). [Chapter 6 circuit gallery](chapter-6-circuits/README.md). For figure-identification questions, use the extracted plates after your first recall attempt.

## Chapter 1: Introduction

### 1. Which function best describes an RF/microwave filter?

- **A.** Generate a new carrier frequency
- **B.** Select, reject, separate, or combine signals according to frequency
- **C.** Measure substrate thickness
- **D.** Guarantee impedance matching at every frequency

### 2. Using the frequency ranges in this edition, which range is called millimeter waves?

- **A.** 300 kHz–3 MHz
- **B.** 300 MHz–3 GHz
- **C.** 30–300 GHz
- **D.** 300 GHz–3 THz

### 3. At 6 GHz, calculate the free-space wavelength. Explain why it is insufficient by itself to size a microstrip resonator.

Answer: ________________________________________________

### 4. Name two practical filter-design constraints besides the desired center frequency. Why can the same network theory be useful for microstrip, coaxial, and waveguide realizations?

Answer: ________________________________________________

## Chapter 2: Network Analysis

### 5. For S₂₁ = b₂/a₁, what condition applies at port 2?

- **A.** Matched termination, a₂ = 0
- **B.** Open circuit, I₂ = 0
- **C.** Short circuit, V₂ = 0
- **D.** Port 2 has zero transmitted wave, b₂ = 0

### 6. An ideal passive lossless two-port notch has |S₂₁| → 0 at its notch center. What happens to |S₁₁| with port 2 matched?

- **A.** It necessarily tends to zero
- **B.** It must be 0.5
- **C.** All input power is dissipated in the substrate
- **D.** It tends to one

### 7. At one frequency, |S₂₁| = 0.01 and |S₁₁| = 0.20. Calculate insertion loss, positive return loss, reflected power fraction, and VSWR. Is the device lossless under these conditions?

Answer: ________________________________________________

### 8. A series impedance Z is followed by a shunt admittance Y. Their ABCD matrices are [[1,Z],[0,1]] and [[1,0],[Y,1]]. Find the cascade matrix. Would reversing the order generally give the same matrix?

Answer: ________________________________________________

### 9. Choose the convenient network representation for (a) parallel connection, (b) series connection, and (c) cascade connection. When connecting subnetworks described by S parameters, what reference-impedance condition must hold at their interface?

Answer: ________________________________________________

### 10. For a symmetric reciprocal two-port, the even-mode reflection coefficient is Γe = 0.60 and the odd-mode coefficient is Γo = −0.20. Find S₁₁ and S₂₁. What boundary condition is used at the symmetry plane for each mode?

Answer: ________________________________________________

## Chapter 3: Basic Concepts and Theories of Filters

### 11. Which response has a maximally flat amplitude near the origin and no finite transmission zeros in its lowpass prototype?

- **A.** Elliptic
- **B.** Butterworth
- **C.** All-pass
- **D.** Gaussian/Bessel maximally flat group delay

### 12. Which response has equal ripple in both passband and stopband and finite-frequency transmission zeros?

- **A.** Butterworth
- **B.** Chebyshev as defined in §3.1.4
- **C.** Elliptic
- **D.** All-pass

### 13. A Butterworth lowpass prototype must provide at least 30 dB attenuation at Ωs = 2. Use n ≥ log₁₀(10^(As/10)−1)/(2 log₁₀Ωs) to find the minimum integer order.

Answer: ________________________________________________

### 14. Under a lowpass-to-bandstop transformation, what replaces (a) a series inductor and (b) a shunt capacitor? Explain why both new branches reject the center frequency.

Answer: ________________________________________________

### 15. Scale a normalized series inductance gL = 1 and shunt capacitance gC = 2 to a 50 Ω lowpass with fc = 2 GHz. Use L = Z₀gL/(2πfc) and C = gC/(Z₀2πfc).

Answer: ________________________________________________

### 16. Why does finite unloaded Q limit notch depth? Name two physical loss mechanisms and explain the distinction between unloaded Q and coupling to the external circuit.

Answer: ________________________________________________

## Chapter 4: Transmission Lines and Components

### 17. Why is ordinary microstrip usually treated as quasi-TEM rather than exactly TEM?

- **A.** Its inhomogeneous air/substrate medium produces small longitudinal fields
- **B.** Its entire field lies in a single homogeneous dielectric
- **C.** Its conductor is necessarily superconducting
- **D.** Its electrical length is always much less than 90°

### 18. An electrically short, high-impedance line in a lower-impedance through path primarily approximates which element?

- **A.** A shunt inductor
- **B.** A series capacitor
- **C.** A shunt capacitor
- **D.** A series inductor

### 19. For f = 3 GHz and εeff = 4, calculate λg, the nominal quarter-wave length, and the nominal half-wave length. Ignore dispersion and end effects.

Answer: ________________________________________________

### 20. For a lossless stub with electrical length θ, use Zopen = −jZc cotθ and Zshort = jZc tanθ. What input impedance does each present at θ = π/2? Which shunt-connected stub can produce a notch there?

Answer: ________________________________________________

### 21. An open-ended quarter-wave stub needs an effective length of 12.5 mm, and its modeled open-end extension is Δl = 0.4 mm. What physical length should you begin with? Why is this correction needed?

Answer: ________________________________________________

### 22. Describe the voltage relationship and symmetry-plane wall for the even and odd modes of symmetric coupled microstrip lines. Why must a model allow the modes to have different phase velocities?

Answer: ________________________________________________

## Chapter 5: Lowpass and Bandpass Filters

### 23. In a stepped-impedance lowpass, which line sections approximate the prototype elements?

- **A.** High impedance → shunt capacitance; low impedance → series inductance
- **B.** High impedance → series inductance; low impedance → shunt capacitance
- **C.** All sections are half-wave resonators
- **D.** All sections must have the same characteristic impedance

### 24. Which description matches a conventional interdigital bandpass filter in this chapter?

- **A.** Half-wave open resonators coupled only through end gaps
- **B.** Identical radial stubs in a DC feed
- **C.** Quarter-wave resonators with alternating shorted ends
- **D.** Only series capacitors in a through path

### 25. Compare end-coupled and parallel-coupled half-wave bandpass filters. Which usually supports a wider bandwidth for a given practical gap, and why? What is the physical idea behind a hairpin filter?

Answer: ________________________________________________

### 26. For a three-resonator bandpass, let g₀ = g₄ = 1, g₁ = g₃ = 1.0316, g₂ = 1.1474, and FBW = 0.10. Use Qe,in = g₀g₁/FBW, Qe,out = g₃g₄/FBW, and M₁₂ = FBW/√(g₁g₂). Find the two external Q values and M₁₂ = M₂₃.

Answer: ________________________________________________

### 27. How does capacitive loading change the resonator length in a conventional combline filter? Name one useful consequence and one limitation of increasing the loading.

Answer: ________________________________________________

### 28. In the stub bandpass examples, what lengths are used for (a) short-circuited shunt stubs and (b) their open-circuited replacements? Why can similar passbands coexist with different stopbands?

Answer: ________________________________________________

## Chapter 6: Highpass and Bandstop Filters

### 29. For a narrow notch, why can the coupled-resonator structures of Fig. 6.5 be preferable to the direct open-stub synthesis in §6.2.2?

- **A.** Very narrow direct open-stub designs can require impractically high stub impedances
- **B.** Open stubs have no transmission zeros
- **C.** Coupled resonators guarantee unlimited tuning range
- **D.** Direct open stubs cannot reject RF

### 30. What makes the optimum bandstop design in §6.2.3 more selective for the same number of stubs?

- **A.** Every conductor is made lossless
- **B.** The filter uses no connecting lines
- **C.** The resonance frequency must be increased
- **D.** The unit elements contribute to the filtering function

### 31. For the narrow-band example with equal-ripple edges f₁ = 3.3 GHz and f₂ = 3.5 GHz, calculate f₀ = √(f₁f₂) and FBW = (f₂−f₁)/f₀. Are these specified edges the −3 dB edges?

Answer: ________________________________________________

### 32. A single narrow-band bandstop resonator has f₀ = 3.4 GHz and a −3 dB notch width Δf₃dB = 0.10 GHz. Find x/Z₀ using x/Z₀ = f₀/(2Δf₃dB). If the width doubles at fixed f₀, what happens to this normalized slope?

Answer: ________________________________________________

### 33. Identify the main-line/resonator coupling in Fig. 6.5(a), Fig. 6.5(b), and Fig. 6.8. What are the nominal half-wave resonator lengths and inter-resonator spacings in the Fig. 6.5 narrow-band structures?

Answer: ________________________________________________

### 34. The open-stub bandstop example has edges 1.25 and 3.75 GHz. Use the arithmetic center f₀ = (f₁+f₂)/2 and FBW = (f₂−f₁)/f₀ for this commensurate-line design. Find f₀ and FBW, then predict the next spurious stopband center for nondispersive lines. Why is this center definition different from the one in Question 31?

Answer: ________________________________________________

### 35. In Fig. 6.15(a), trace the intended RF path and the DC bias path. Why is a quarter-wave connecting line needed before the first radial stub? Does this arrangement intend to notch the through RF path?

Answer: ________________________________________________

### 36. You want to adapt a chapter 6 circuit to this project’s commanded 2–8 GHz notch. Pick one signal-path figure as a starting topology, describe how geometry or loading could move its notch, and list two checks needed before claiming that tuning range.

Answer: ________________________________________________

## Score sheet

| Chapter | Questions | Possible | Your score |
| --- | --- | ---: | ---: |
| 1 | 1–4 | 8 | |
| 2 | 5–10 | 12 | |
| 3 | 11–16 | 12 | |
| 4 | 17–22 | 12 | |
| 5 | 23–28 | 12 | |
| 6 | 29–36 | 16 | |
| Total | 1–36 | 72 | |

Use missed questions to choose sections to reread. Reattempt calculations without the key until you can explain the result and its assumptions.
