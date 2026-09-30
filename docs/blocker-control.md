# Blocker-driven notch control

The user has specified that high-magnitude pulses at nearby RF frequencies trigger notch tuning, and that a separate antenna is used for transmit and receive. Switched coarse bands with fine electronic tuning are accepted. The controller should place the notch at the detected **blocker carrier frequency**, while preserving the wanted channel as far as the notch bandwidth allows. Pulse repetition rate and the MAX30102 optical beat rate do not identify that carrier frequency.

## Measurement path to add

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

## Scaffold interface

The firmware accepts events carrying frequency in GHz, calibrated level in dBm at a declared measurement reference plane, and a controller-local timestamp. A real detector adapter must calibrate its level and frequency and convert timestamps to this local time base. Serial event injection is a software test route; it does not constitute an RF measurement. Do not assign dBm units to uncalibrated ADC counts.

An explicitly configured level threshold qualifies events. Hysteresis prevents a marginal level from repeatedly changing qualification. Event freshness/hold time expires stale detections; the scaffold then disables the external gate. This is a demonstration release policy, not a passive-filter bypass. Actual receiver continuity may need a separate bypass path and a different release policy.

Only valid, qualified events proceed to the measured frequency-to-DAC calibration lookup. Calibration gaps reject commands rather than extrapolating. Manual frequency requests remain available for bench characterization. Multiple simultaneous blockers, wanted-channel exclusion, a frequency confidence measure, and optimum notch-width selection are future extensions; this scaffold does not arbitrate those cases.

## Timing and selectivity experiment

Measure detection latency, transport delay, bank-switch delay, bias settling, and notch settling together. The existing provisional bias delay alone is 10 ms. A short isolated pulse may end before software can tune; protecting against that first pulse requires a sufficiently fast detection/control path, prediction, or a different RF architecture. For repeated pulses, measure whether tuning completes before later pulses and whether the notch remains effective during the hold interval. Neither HFSS steady-state sweeps nor firmware compilation establish that behavior.

Before choosing a threshold or timing constants, specify pulse width, repetition interval, level reference plane, wanted-channel frequency/bandwidth, frequency separation, and the permitted transient loss during coarse switching. Sweep notch offset and width in HFSS to quantify rejection at the blocker and insertion loss across the wanted channel. Then test pulsed RF on the real board, including varactor nonlinearity and compression at the intended blocker power.

Remaining input: the antenna-connected RF transceiver/receiver or detector model and how it supplies blocker frequency and magnitude. The software adapter remains a stub until that hardware and its protocol are defined. The MAX30102 remains an optical sensor, not the RF blocker detector. [Analog Devices MAX30102 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/max30102.pdf).
