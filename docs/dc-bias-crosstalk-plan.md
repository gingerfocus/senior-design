# DC Bias Network and Crosstalk Elimination Plan for Varactor-Tuned 2–8 GHz Notch Filter

**Document:** `docs/dc-bias-crosstalk-plan.md`  
**Target System:** Switched-bank 2–8 GHz microstrip notch filter (Banks 0–3)  
**Active Components:** Anti-series microwave varactor pairs (e.g., MACOM MA46H120 / Skyworks SMV series)  
**Control Interface:** External low-noise amplified DAC stage (0–25 V reverse bias) commanded via ESP32  

---

## 1. Executive Summary & Design Challenges

Varactor diodes provide continuous analog frequency tuning by varying their reverse-biased depletion capacitance $C_j(V)$ from $\sim 0.85\text{ pF}$ down to $\sim 0.20\text{ pF}$. However, introducing DC bias lines into a planar microwave filter creates severe crosstalk and signal-degradation hazards if not properly isolated:

1. **RF Leakage into Bias Distribution:** The bias line acts as an unintended transmission line or patch antenna, bleeding RF signal from the resonator into the DC power rail.
2. **Inter-Bank Crosstalk (Coupon-to-Coupon Bypassing):** The 4 filter banks (covering 2.0–3.0 GHz, 2.9–4.4 GHz, 4.2–6.2 GHz, and 6.0–8.0 GHz) are switched using two SP4T switches (e.g., pSemi PE42542). If the varactors share a common un-isolated DC rail, RF power leaks from the active bank into the bias bus, circumvents the open SP4T switch, and re-enters inactive banks or leaks directly into the output port, severely degrading the notch rejection depth ($S_{21}$) and introducing spurious stopbands.
3. **Dynamic Bias Modulation & Intermodulation:** High-power RF signals (such as co-site radar pulses up to $+20\text{ dBm}$) present on the varactor terminal can modulate the instantaneous bias voltage across the diode. This self-biasing effect detunes the notch center frequency dynamically and produces intermodulation distortion.
4. **Radiated Cavity Crosstalk:** High-frequency currents on unshielded bias traces radiate into the enclosure cavity, coupling to sensitive RF sections.

This plan details the design of an ultra-low-crosstalk DC bias network employing **radial microstrip stubs ("cones")**, **distributed and conical RF chokes**, **star-routed per-bank isolation**, and **multi-tier decoupling ladders**.

---

## 2. Varactor DC/RF Topology: Anti-Series Configuration

To maximize RF power handling and minimize even-order harmonic distortion, each tunable node uses **two identical varactor diodes connected in anti-series (back-to-back common-cathode configuration)**:

```text
                  RF Node (Resonator / Stub End)
                                │
                                ├─── [DC Block / Reference Resistor to GND]
                                │
                            ┌───┴───┐
                            │   ▲   │  Diode D1 (Anode to RF Node)
                            │  ─┴─  │
                            └───┬───┘
                                │
                                ├─── Center Node (Common Cathodes: RF Floating, +V_bias)
                                │      ▲
                                │      │ [DC Bias Injection: Cones + Chokes]
                            ┌───┴───┐  │
                            │  ─┬─  │
                            │   ▼   │  Diode D2 (Cathode to Center Node, Anode to RF GND)
                            └───┬───┘
                                │
                         RF Ground / Via / Return
```

### Circuit Operation
- **DC Bias Voltage:** Injected as a positive potential ($+V_{\text{tune}} = 0\text{ to }25\text{ V}$) directly onto the common cathode node.
- **Outer Terminals (Anodes):** Maintained at DC ground ($0\text{ V}$) through either direct ground vias (on the grounded resonator end) or high-value DC reference bleed resistors ($R_{\text{ref}} = 100\text{ k}\Omega$) connected to the through line.
- **Effective RF Capacitance:**
  $$C_{\text{eff}} \approx \frac{C_{j1} \cdot C_{j2}}{C_{j1} + C_{j2}} = \frac{C_j(V)}{2}$$
- **Anti-Series Advantages:** When a large RF swing drives one diode toward forward conduction, the other diode is driven deeper into reverse bias. This suppresses self-biasing and even-order harmonics by $> 20\text{ dB}$ compared to a single-diode configuration.
- **RF Floating Requirement:** The common cathode junction is an RF hot/floating node; the bias injection network connected to this point must present a near-infinite input impedance ($Z_{\text{in}} \to \infty$) across the operating band.

---

## 3. Radial "Cones" (Radial Stubs) & Quarter-Wave Transformers

### 3.1 Operating Principle of Radial Cones
A standard uniform-width open-ended transmission line stub provides a low input impedance only over a very narrow bandwidth around its quarter-wave resonance ($\theta = \pi/2$). In contrast, a **radial stub (fan/cone shaped)** has a characteristic impedance that decreases continuously with radius:
$$Z_0(r) \propto \frac{h}{r \cdot \alpha}$$
where $h$ is substrate thickness and $\alpha$ is the flare angle.

Because of this geometric tapering, the input reactance slope $dX_{\text{in}}/d\omega$ around resonance is significantly lower than that of a straight stub. A radial cone functions as a **broadband virtual short-circuit ($Z_{\text{stub}} \approx 0\ \Omega$)** at its apex over an octave or more, while establishing a precise, well-defined phase-reference point at its vertex.

```text
           Flare Angle α (60° to 90°)
                    \       /
                     \     /
                      \   /  Outer Radius r_o ≈ λ_g / 4
                       \ /
                        ● Vertex (Apex Radius r_i) -> Virtual RF Short (Z ≈ 0)
                        │
                        │ High-Impedance Line (Z_0,hi ≈ 90–100 Ω, Length l = λ_g / 4)
                        │
                        ▼
       RF Junction (Varactor Common Cathode Node) -> Virtual RF Open (Z_in → ∞)
```

### 3.2 Quarter-Wave Inversion
Connecting a high-impedance transmission line of length $l = \lambda_g / 4$ and characteristic impedance $Z_{0,\text{hi}}$ between the varactor RF node and the radial stub apex transforms the virtual short into a virtual open:
$$Z_{\text{in}} = \frac{Z_{0,\text{hi}}^2}{Z_{\text{stub}} + j Z_{0,\text{hi}} \tan\beta l} \xrightarrow{Z_{\text{stub}} \to 0,\ \beta l \to \pi/2} \infty$$

To maximize isolation and minimize parasitic loading on the resonator:
- **Maximize $Z_{0,\text{hi}}$:** Use the narrowest manufacturable microstrip line. On RO4350B ($h = 0.508\text{ mm}$, $\varepsilon_r = 3.66$), a trace width of $W = 0.35\text{ mm}$ yields $Z_{0,\text{hi}} \approx 91\ \Omega$ with $\varepsilon_{\text{eff}} \approx 2.64$.
- **Butterfly Configuration:** For enhanced bandwidth and symmetry, use two back-to-back radial cones (**butterfly stub** with $\alpha = 2 \times 60^\circ$). This halves the residual input resistance at the vertex and cancels asymmetric fringe fields.

### 3.3 Per-Bank Sizing Table (RO4350B, $h = 0.508\text{ mm}$)

Because the senior-design system is divided into four distinct switched sub-bands across 2–8 GHz, the radial cone and quarter-wave transformer dimensions are custom-tuned for the nominal center frequency $f_0$ of each bank coupon:

| Filter Bank | Target Band (GHz) | Nominal $f_0$ (GHz) | Guided Wavelength $\lambda_g$ (mm) | $\lambda_g / 4$ Line Length $l$ (mm) | Line Width $W_{\text{line}}$ (mm) | Cone Outer Radius $r_o$ (mm) | Cone Apex $r_i$ (mm) | Flare Angle $\alpha$ |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Bank 0** | 2.0 – 3.0 | 2.45 | 75.3 | **18.8** | 0.35 | **17.5** | 0.35 | $60^\circ$ |
| **Bank 1** | 2.9 – 4.4 | 3.57 | 51.7 | **12.9** | 0.35 | **12.0** | 0.35 | $60^\circ$ |
| **Bank 2** | 4.2 – 6.2 | 5.10 | 36.2 | **9.0** | 0.35 | **8.4** | 0.35 | $60^\circ$ |
| **Bank 3** | 6.0 – 8.0 | 6.93 | 26.6 | **6.6** | 0.35 | **6.2** | 0.35 | $60^\circ$ |

*(Note: Cone radius is slightly shorter than $\lambda_g/4$ due to fringe-field extension at the outer curved edge; exact values to be fine-tuned in HFSS eigenmode/driven modal sweeps).*

---

## 4. Multi-Stage RF Chokes & Broadband Isolation

While the radial stub provides excellent isolation across its design sub-band ($> 30\text{ dB}$ RF rejection), a single distributed element cannot provide total rejection across the full DC-to-8 GHz spectrum. To prevent low-frequency spurious noise, out-of-band leakage, and conducted DC crosstalk, a **multi-stage hybrid choke architecture** is implemented:

```text
                  VARACTOR BIAS NODE (RF Floating)
                                │
                   [λ_g / 4 High-Z Line (91 Ω)]
                                │
                                ├─── [Radial Cone Stub (Broadband RF Virtual Short)]
                                │
                   [Stage 1: Microwave Conical Choke / 0402 Choke Inductor]
                                │
                                ├─── [C_bypass1: 10 pF Ultra-Low ESR High-Q ATC 600S / 0201]
                                │
                   [Stage 2: Series Isolation Resistor R_bias = 10 kΩ – 100 kΩ]
                                │
                                ├─── [C_bypass2: 100 pF 0402 Capacitor]
                                ├─── [C_bypass3: 10 nF 0402 Capacitor]
                                │
                   [Stage 3: Pi-Filter / Feedthrough Capacitor (C_FT = 1 µF)]
                                │
                                ▼
                   TO PER-BANK DAC DRIVER OP-AMP BUFFER
```

### 4.1 Broadband Conical Inductors (Chokes)
- **Why Standard SMT Inductors Fail:** Commercial chip inductors (0402/0603) suffer from parallel self-resonant frequencies (SRF) typically between 1.5 GHz and 3 GHz due to inter-turn capacitance. Beyond the SRF, they behave as capacitors, offering zero RF isolation at 5–8 GHz.
- **Conical Microwave Choke Advantage:** Conical wirewound microwave inductors (e.g., Piconics CC series or Coilcraft broadband conical chokes, $0.2\ \mu\text{H}$ to $1.0\ \mu\text{H}$) feature a continuously expanding winding diameter. This geometry distributes the parasitic capacitance non-uniformly, preventing distinct lumped resonance poles and maintaining monotonic high impedance ($|Z| > 500\ \Omega$) continuously from 10 MHz to over 10 GHz.
- **Alternative for SMT Assembly:** If conical through-hole chokes are prohibited by assembly constraints, use an ultra-high SRF ceramic inductor (e.g., Murata LQW15AN series or Coilcraft 0402HP) sized specifically to have its primary choke band centered on the coupon's operating frequency, paired with the series isolation resistor.

### 4.2 Series Isolation Resistor ($R_{\text{bias}}$)
Because reverse-biased varactor diodes draw negligible DC leakage current ($I_{\text{leak}} < 10\text{ nA}$ at $25^\circ\text{C}$):
- Placing a large series resistor ($R_{\text{bias}} = 10\text{ k}\Omega\text{ to }100\text{ k}\Omega$) introduces a DC voltage drop of less than $1\text{ mV}$ ($10\text{ nA} \times 100\text{ k}\Omega = 1\text{ mV}$), which is completely negligible compared to the 0–25 V tuning range.
- **RF Suppression:** At microwave frequencies, this resistor provides an immediate $\ge 40\text{ dB}$ attenuation barrier to any residual RF current reaching the DC distribution network.
- **Settling Time Constant:** The tuning settling time is determined by $\tau = R_{\text{bias}} \cdot C_{\text{total}}$. With $C_{\text{eff}} \approx 1\text{ pF}$ and $R_{\text{bias}} = 10\text{ k}\Omega$:
  $$\tau = 10\text{ k}\Omega \times 1\text{ pF} = 10\text{ ns}$$
  Even with $R_{\text{bias}} = 100\text{ k}\Omega$, $\tau = 100\text{ ns}$, well within the fast-hopping radar blocker response requirements ($< 1\ \mu\text{s}$).

---

## 5. Crosstalk Elimination Strategy Across Filter Banks

In a switched 4-bank system, the greatest risk is **inter-bank crosstalk via the common bias rail**. If all four banks are wired together on a shared DC rail:

```text
[Active Bank 1] ─── RF Leakage ───> [Common Bias Rail] ─── RF Injection ───> [Inactive Bank 0 / 2 / 3]
                                            │                                              │
                                            └──────── Bypass Open SP4T Switch ─────────────┘
```

This sneak path completely destroys the $> 30\text{ dB}$ off-isolation of the PE42542 RF switches.

### 5.1 Architecture: Star Routing with Dedicated Per-Bank Buffers
1. **No Shared Copper at RF/Microwave Nodes:** Each filter bank coupon receives its own completely independent DC bias feed from the control board.
2. **Dedicated Per-Bank Low-Noise DAC Buffers:** Use quad operational amplifiers (e.g., Analog Devices ADA4077-4 or Texas Instruments OPA4197 high-voltage rail-to-rail precision amps) configured as unity-gain buffers driving each bank line independently.
3. **Channel-to-Channel Electrical Isolation:** Each op-amp output is isolated by its own $R_{\text{bias}}$ resistor and decoupling ladder, providing $> 80\text{ dB}$ of conductive isolation between bank control channels at DC–100 MHz, and $> 60\text{ dB}$ at microwave frequencies.

```text
                           ┌────────────────────────────┐
                           │   Quad Precision DAC       │
                           │   (or Single DAC + MUX)    │
                           └─────────────┬──────────────┘
                                         │
                   ┌─────────────────────┴─────────────────────┐
                   │                                           │
             Bank 0 Bias                                 Bank 1 Bias
                   │                                           │
         ┌─────────┴─────────┐                       ┌─────────┴─────────┐
         │ Op-Amp Buffer 0   │                       │ Op-Amp Buffer 1   │
         └─────────┬─────────┘                       └─────────┬─────────┘
                   │                                           │
         [10 kΩ Isolation R]                         [10 kΩ Isolation R]
                   │                                           │
         [Choke + Decoupling]                        [Choke + Decoupling]
                   │                                           │
         [Radial Cone Stub]                          [Radial Cone Stub]
                   │                                           │
         [Bank 0 Varactors]                          [Bank 1 Varactors]
```

### 5.2 Board-Level Layout & Shielding Rules
1. **Bias Line Shielding via Stripline Routing:** Do not route long DC bias traces on the top RF microstrip layer. Drop the bias trace through a via immediately after the radial cone vertex/choke into an inner stripline layer (Layer 3) sandwiched between solid ground planes (Layer 2 and Layer 4).
2. **Via Fences (Ground Stitching):** Surround each filter coupon and its RF through line with a double via fence connecting top ground to bottom ground. Via spacing must be:
   $$s \le \frac{\lambda_g(8\text{ GHz})}{10} \approx \frac{22\text{ mm}}{10} = 2.2\text{ mm}$$
   Use $1.5\text{ mm}$ pitch with $0.3\text{ mm}$ via diameter.
3. **Cavity Compartmentalization:** In the aluminum housing, mill individual isolated channel cavities for each coupon. Inactive coupons are physically screened from active coupons, eliminating free-space radiated crosstalk.
4. **DC Blocking on RF Paths:** Place broadband microwave DC blocking capacitors ($10\text{--}18\text{ pF}$, e.g. ATC 500S series) at both the input and output of every filter coupon to isolate the SP4T switches from any DC potential.

---

## 6. Simulation & HFSS Verification Plan

### 6.1 Port Definition & S-Parameter Metrics
In HFSS, set up a 3-port or 4-port simulation for each filter coupon:
- **Port 1:** RF Input (50 Ω lumped/wave port)
- **Port 2:** RF Output (50 Ω lumped/wave port)
- **Port 3:** DC Bias Input Terminal (50 Ω test termination in simulation)
- **Port 4 (for multi-bank check):** Bias terminal of adjacent coupon

#### Pass/Fail Verification Gates:
1. **RF Insertion Loss & Notch Depth ($S_{21}$):**
   - In-band passband insertion loss penalty caused by adding the bias network must be $< 0.15\text{ dB}$.
   - Notch depth at $f_0$ must exceed $25\text{ dB}$ (target $\ge 30\text{ dB}$).
2. **RF-to-Bias Rejection ($S_{31}$):**
   - Transmission from RF input (Port 1) to the bias injection terminal (Port 3) must be $S_{31} \le -35\text{ dB}$ across the bank's active tuning range (target $\le -45\text{ dB}$).
3. **Inter-Bank Bias Crosstalk ($S_{43}$):**
   - Transmission between Port 3 and Port 4 across adjacent channels on the assembled PCB must be $S_{43} \le -60\text{ dB}$.
4. **Varactor Modeling Integrity:**
   - Model the varactor using a series lumped RLC boundary ($R_s = 1.0\ \Omega$, $L_s = 0.15\text{ nH}$, $C_v = 0.20\text{ to }0.85\text{ pF}$) across the physical diode gap. Never place $R$, $L$, and $C$ in a single parallel lumped boundary.

---

## 7. Benchtop Laboratory Validation Procedure

1. **Passive Bias Tee Isolation Measurement:**
   - Connect VNA Port 1 to the coupon RF input, Port 2 to the RF output, and Port 3 to the SMA bias pin.
   - Sweep 1 to 10 GHz with 0 V applied to verify that $S_{31}$ remains below $-35\text{ dB}$ everywhere.
2. **Active Notch Tuning & Linearity Check:**
   - Step the DAC bias voltage from 0 V to 24 V in 0.5 V increments.
   - Record notch frequency $f_0$, notch depth $S_{21}(f_0)$, and $-3\text{ dB}$ bandwidth.
   - Increase RF input power from $-10\text{ dBm}$ to $+15\text{ dBm}$ to verify that self-biasing does not shift $f_0$ by more than $0.5\%$.
3. **Inter-Bank Sneak Path Verification:**
   - Switch the PE42542 SP4T to select Bank 1. Terminate Bank 0, 2, and 3 RF ports into 50 Ω loads.
   - Measure RF leakage at Bank 0/2/3 output ports. Verify total isolation exceeds $40\text{ dB}$, confirming that the shared chassis and bias infrastructure does not introduce sneak paths.

---

## 8. Layout Artifacts & Reference Visuals

- **Planar Microstrip Circuit Board Layout (Interactive HTML):** [docs/varactor-circuit-board-layout.html](varactor-circuit-board-layout.html)
- **Top-View PCB Layout Vector Drawing (SVG):** [docs/varactor-circuit-board-layout.svg](varactor-circuit-board-layout.svg)
- **End-to-End System Powering Architecture (SVG):** [docs/varactor-bias-powering-diagram.svg](varactor-bias-powering-diagram.svg)
