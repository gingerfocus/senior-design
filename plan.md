An excellent real-world RF problem to anchor your tunable bandstop (notch) filter design is **co-site interference mitigation in tactical tactical edge nodes or naval/airborne multi-function aperture platforms**.

---

### Operational Context & Spectrum Conflict

Modern 5 GHz Wi-Fi (IEEE 802.11a/h/n/ac/ax/be) operates across the **5.150 GHz to 5.850 GHz** range, divided into U-NII bands.

Right in the middle lies the **5.250–5.350 GHz (U-NII-2A)** and **5.470–5.725 GHz (U-NII-2C)** bands, which share spectrum directly with high-power maritime, air-surveillance, and weather radar systems (typically C-band, roughly 5.25–5.85 GHz).

```
         Tactical C-Band Radar (Sweeping / Hopping: 5.25 - 5.75 GHz)
                 [ 50 kW - 1 MW Peak EIRP Pulse ]
                                 │
                                 ▼
   Tactical Base / Shipboard Aperture (Co-located Radios)
┌──────────────────────────────────────────────────────────────┐
│  Broadband / Wi-Fi Tactical Data Link Receiver (LNA Front-End)│
│                                                              │
│  [ Antenna ] ──► [ Tunable Notch Filter ] ──► [ LNA ] ──► ...│
│                          ▲                                   │
│                          │ Tuning Control (Varactor/RF-MEMS) │
│                          │ Tracks Radar PRF / Frequency Hop  │
└──────────────────────────────────────────────────────────────┘

```

While commercial Wi-Fi devices use Dynamic Frequency Selection (DFS) to shut off channels when radar is sensed, military communications operating in contested or disaster-response zones cannot afford to yield their high-throughput local data links (tactical Wi-Fi meshes, drone backhauls, or sensor relays).

---

### The Use Case: Co-Located Tactical Radar & Mesh Receiver Protection

#### 1. The Operational Problem

A naval vessel, airborne command platform, or expeditionary tactical operations center (TOC) hosts two co-located systems:

* **Emitter:** High-power C-band tactical surveillance radar emitting intermittent, high-peak-power pulses (e.g., peak power $P_{\text{peak}} \ge 100\text{ kW}$) that hop across frequencies between 5.25 GHz and 5.725 GHz to resist electronic jamming or adapt to target tracking.
* **Receiver:** Tactical high-throughput communications link (modified 5 GHz Wi-Fi / COFDM mesh operating across U-NII bands) passing situational awareness video, telemetry, and squad voice data.

Due to physical proximity on the mast or chassis (limited antenna isolation, often only 20–40 dB), high-power radar pulses leak directly into the receiver's front end. This causes:

1. **LNA Saturation & Burnout:** Exceeding the low-noise amplifier's 1 dB compression point ($P_{1\text{dB}}$) or damage threshold ($+15$ to $+20\text{ dBm}$).
2. **Desensitization / Receiver Blocking:** Radar pulse sidebands push the LNA into nonlinear compression, dropping communication packet delivery to zero.

---

### Filter Architecture & Tunability Justification

A fixed notch filter fails in this application because modern tactical radars employ **Frequency-Agile Pulse-to-Pulse or Burst-to-Burst Hopping** across the 5.25–5.725 GHz band. A fixed notch wide enough to cover the whole radar band would knock out the entire tactical Wi-Fi communications band.

Your **tunable notch filter** provides a narrow, surgical rejection notch that tracks the radar's active frequency without blinding the data receiver to the rest of the spectrum.

#### Critical Engineering Specifications for the Filter

| Parameter | Target Specification | Design Rationale |
| --- | --- | --- |
| **Tuning Range ($f_0$)** | 5.25 GHz – 5.85 GHz | Spans the co-channel C-band tactical radar and upper U-NII bands. |
| **Notch Depth (Rejection)** | $\ge 30\text{ dB}$ (target $\ge 40\text{ dB}$) | Suppresses radar leakage from $\sim +10\text{ dBm}$ down to safe LNA input levels ($\le -20\text{ dBm}$). |
| **Fractional Bandwidth (3 dB or 10 dB)** | Narrow ($\le 1.5\%$ to $3\%$, $\approx 80 - 150\text{ MHz}$) | Preserves adjacent Wi-Fi subchannels (20/40/80 MHz channels) outside the active radar pulse band. |
| **Passband Insertion Loss** | $\le 1.0\text{ to } 1.5\text{ dB}$ | Essential ahead of the LNA; every 1 dB of loss directly degrades the receiver noise figure (NF) by 1 dB. |
| **Tuning Speed** | Microseconds ($\mu\text{s}$) to Nanoseconds ($\text{ns}$) | Must track radar pulse bursts (RF-MEMS, BST ferroelectrics, or GaAs/GaN varactors). |
| **Power Handling** | $\ge +20\text{ dBm to }+30\text{ dBm}$ (CW/Peak) | Must handle direct leaked pulse power without self-biasing or varactor intermodulation distortion. |

---

### Operational Control Flow

1. **Trigger / Look-Through:**
* **Open-loop (Blanking Bus):** On co-site military platforms, the radar transmitter controller outputs a synchronized pre-trigger signal (pulse repetition frequency / hop command) to the co-located communications suite.
* **Closed-loop (Fast Sniffer/Detector):** An auxiliary broadband diode detector or fast frequency discriminator on the comms receiver detects the incoming pulse carrier frequency within tens of nanoseconds.


2. **Notch Retuning:** The tuning mechanism (e.g., bias DAC driving varactor diodes or capacitive RF-MEMS) shifts the notch center frequency $f_0$ to align directly over the radar carrier.
3. **Link Preservation:** Wi-Fi subcarrier channels outside the instantaneous radar slot continue transceiving without LNA saturation or packet dropouts.

---

### Suggested Framing for an Academic Paper or Portfolio Project

To present this use case convincingly in an engineering report, simulation, or design document, title and frame it around:

> **"Adaptive Pre-Select Interference Mitigation: A Tunable 5.2–5.8 GHz Bandstop Filter for Co-Site Radar Rejection in Tactical C-Band / 802.11 Data Links"**

This grounds your circuit design in a recognized microwave engineering challenge: **RF spectrum coexistence and co-site front-end survival**.
