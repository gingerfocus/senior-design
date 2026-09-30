# Variable microwave notch: project and validation plan

Prepared 30 September 2026. This is an initial research and implementation scaffold.

## Working interpretation

The desired device is a two-port microstrip bandstop filter whose **notch center** can be commanded between 2 and 8 GHz. This differs from a fixed filter that rejects the entire 2–8 GHz band. The ESP32 provides low-frequency control signals to external RF tuning hardware; the MAX30102 provides optical pulse samples. Neither device measures microwave frequency or attenuation.

The notch responds to a blocker: a high-magnitude RF pulse at a nearby frequency. A separate RF measurement path must identify blocker frequency and level and send detection events to the ESP32. The MAX30102 remains independent optical telemetry; its readings do not drive the notch. Manual serial commands provide a bench override. See the [blocker control plan](blocker-control.md) for the event interface and unresolved measurement hardware.

Switched coarse bands with fine tuning are accepted for this project. The three proposed designs each use four coarse states with analog fine tuning. Their coverage intervals are design targets, not demonstrated results.

## Deliverables and how they fit

- [Literature review](literature-review.md): published architectures, demonstrated tuning ranges, limitations, and source links.
- [HFSS configurations](hfss-configurations.md): three alternative architectures and parameterized starting geometries. These are instructions for creating models, not solved HFSS projects.
- [Firmware](../firmware/README.md): external blocker events, manual bench overrides, MAX30102 telemetry, external DAC and coarse selection interfaces, and calibration scaffolding.

## Specify before optimization

Record required notch depth, attenuation bandwidth definition, passband insertion loss, return loss, RF input power, switching time, allowable extra notches, substrate, footprint, and acceptable gaps or discontinuities when changing states. Also specify the wanted-channel frequency/bandwidth, blocker power threshold and pulse duration, detector update rate, and maximum response latency. Use the HFSS document's initial performance goals only as proposed targets until these requirements are agreed.

Frequency range alone does not define a successful filter. For example, a geometry may move its transmission minimum across the range while its notch becomes too shallow, or may introduce an unwanted harmonic in another part of the band.

## First experiment

1. Create the uniform 50-ohm feed line with the specified substrate and verify its transmission and matching before adding a resonator.
2. Build one resonator in each architecture. First sweep an ideal capacitance to establish the available mode and useful tuning range.
3. Add conductor/dielectric loss, device series resistance, package inductance, pads, vias, actual RF switches, and the bias network. Repeat the sweep. Ideal-capacitor coverage is insufficient evidence of practical coverage.
4. Add all coarse states and evaluate every state with inactive branches and their parasitics present. Check state transitions for coverage gaps and extra notches.
5. Manufacture only after mesh convergence and a credible component model. Use a calibrated VNA at the intended reference planes to measure S11 and S21 over a wider band than the nominal tuning interval.
6. At each coarse state and actual applied bias, record measured notch frequency, depth, bandwidth, passband behavior, temperature, and repeatability. Include amplifier offset and DAC supply variation in the calibration. Store only accepted monotonic segments in the firmware table.
7. Test manual requests at endpoints and across state boundaries, then inject blocker events to check threshold decisions, state selection, event expiry, and detector-to-notch latency. Finally repeat with the actual RF sensing path and pulsed RF input.

## Calibration record

Use this schema for laboratory records; it is intentionally empty of frequency-to-voltage data:

```csv
topology,board_revision,bank,bias_V,dac_code,notch_GHz,s21_min_dB,bw_3dB_MHz,temperature_C,source
```

Here `bw_3dB_MHz` means the absolute S21 <= -3 dB rejected interval around the selected notch, not 3 dB above the notch bottom. Store other rejection thresholds separately if the specification calls for them. `source` must identify an HFSS solution or a measured trace. Keep simulated data separate from measured data, and do not enable hardware with an arbitrary demonstration table. Calibration depends on the particular topology, board, switch wiring, bias stage, and devices.

## Why wide tuning needs special attention

For a fixed-inductance lumped resonator, f = 1/(2*pi*sqrt(L*C)). A 4:1 frequency change therefore needs a 16:1 **effective** capacitance change. Stray capacitance reduces the usable ratio, and a distributed microstrip resonator does not obey this simple expression over every mode. The calculation is a screening estimate, not a prediction for the proposed layouts.

Device loss and package parasitics must accompany the capacitance model. Skyworks' primary application note discusses varactor series-resistance effects and switched resonator approaches; its oscillator examples provide component-model context, rather than evidence of notch-filter performance. [Skyworks APN1012](https://www.skyworksinc.com/-/media/6070BE2B49DB4487B364B67FBD3A181C.pdf).

Use the MAX30102 breakout's schematic when wiring power. The bare IC uses separate 1.8 V and LED supplies; a module's regulators and I2C pull-ups determine what can connect directly to the ESP32. [Analog Devices MAX30102 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/max30102.pdf).

## Current evidence boundary

No HFSS solve, fabricated RF board, VNA measurement, or ESP32 hardware test is included in this scaffold. Firmware compile and software test results are documented separately. A calibrated control command sets an expected notch frequency; RF feedback would require additional RF measurement hardware.
