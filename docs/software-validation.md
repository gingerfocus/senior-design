# Controller scaffold and completed software checks

The [firmware README](../firmware/README.md) documents wiring, dependencies, serial commands, calibration entry format, and optical acquisition. Main control code is [main.cpp](../firmware/src/main.cpp); the intentionally empty hardware calibration is [calibration.h](../firmware/include/calibration.h).

External blocker frequency/level events qualify through a configured power threshold and hysteresis before selecting a measured calibration segment. Automatic control starts unarmed, with the threshold unset. Event expiry disables the external gate. Manual `freq <GHz>` commands remain a bench override. Four bank IDs match the HFSS configuration targets. External switching, DAC, bias amplification, a physical gate, and an antenna-connected RF measurement front end remain required hardware; the MAX30102 provides independent optical telemetry.

Checks completed on brickbook (macOS), 30 September 2026:

| Check | Command or method | Result |
|---|---|---|
| Initial ESP32 firmware build | `/tmp/senior-design-pio/bin/pio run -d firmware` | Passed; ESP32 Arduino 2.0.17 on pinned PlatformIO espressif32 6.12.0; superseded by blocker-controller rebuild below |
| Revised blocker-controller build | `/tmp/senior-design-pio/bin/pio run -d firmware` | Passed; RAM 22,088 bytes, flash 300,909 bytes |
| Calibration control tests | `clang++ -std=c++11 -Wall -Wextra -Werror -I firmware/include firmware/tests/tuning_test.cpp -o /tmp/senior-design-tuning-test`, then run the executable | Passed; interpolation, endpoints, overlap preference, unmeasured/missing tables, gaps, invalid values, and monotonicity |
| Blocker decision tests | `clang++ -std=c++11 -Wall -Wextra -Werror -I firmware/include firmware/tests/blocker_test.cpp -o /tmp/senior-design-blocker-test`, then run the executable | Passed; threshold entry, hysteresis release, expiry, stale/future/out-of-order events, invalid settings, and clock rollover |
| Stub analytical cross-check | Recomputed capacitance from the stated loaded-line equation at each band endpoint | Matches tabulated values to their displayed precision; validates arithmetic only |

PlatformIO Core was installed in a temporary development environment; the repository contains pinned build configuration, not that temporary installation. With PlatformIO installed, use `pio run` from `firmware/`. Synthetic test points are isolated in the test file and are not loaded into the firmware's hardware calibration.

No firmware was flashed. Sensor readings, motion tolerance, DAC voltages, external gate operation, settling time, switch truth tables, and notch performance have not been tested on hardware. No HFSS model has been solved. These are the next experimental tasks, not completed validation.
