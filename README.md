# Tunable microstrip notch — senior design scaffold

Research and starting designs for a commanded notch center in the 2–8 GHz band, with an ESP32 controller and MAX30102 optical heart-rate sensor.

- [Standalone research and design report](REPORT.md)
- [Prior literature](docs/literature-review.md)
- [Microstrip textbook, chapters 1–6 quiz, and chapter 6 notch circuit diagrams](docs/textbook-study/README.md)
- [Three HFSS candidate configurations](docs/hfss-configurations.md)
- [DC bias network and crosstalk mitigation plan](docs/dc-bias-crosstalk-plan.md)
- [Project assumptions and validation plan](docs/project-plan.md)
- [One-year design budget and component quantities](docs/annual-budget.md)
- [Blocker detection and control integration](docs/blocker-control.md)
- [Firmware setup, wiring, commands, and calibration](firmware/README.md)
- [Completed software checks](docs/software-validation.md)

Start with the report, then model the first HFSS candidate. The proposed architectures use four overlapping coarse bands plus fine varactor tuning. Their 2–8 GHz coverage is a design objective awaiting simulation and measurement.

The intended controller tunes in response to external blocker frequency/level events, with manual tuning as a bench override. The MAX30102 supplies independent heart-rate telemetry. RF control remains disabled until you supply measured calibration, and automatic mode also requires a configured blocker threshold. The ESP32 requires an external DAC, bias circuitry, RF switching hardware, and a separate RF sensing path.

No solved HFSS project or verified RF prototype is included. See the firmware README for the software checks actually run.
