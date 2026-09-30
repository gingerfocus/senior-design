# ESP32 notch controller scaffold

This Arduino/PlatformIO scaffold targets a **classic ESP32 DevKit (`esp32dev`)**, a MAX30102 breakout, and an **added MCP4725 DAC**. Configure a different ESP32 board and pins before using an S2/S3/C3. It selects a coarse RF bank and supplies a calibrated fine-tuning code. The MAX30102 supplies independent optical telemetry; it cannot identify RF blocker frequency or power. Startup waits for blocker control setup with the output muted. No firmware was flashed during development.

## Signal and wiring concept

`ESP32 -> MCP4725 -> filtered external voltage gain stage -> varactor bias network`

`ESP32 -> switch driver -> two synchronized SP4T switches -> selected two-port RF filter`

An independent external RF mute/gate uses `RF_ENABLE`. This is an abstraction; an RF switch may have no enable input. Two SP4Ts require their actual input/output truth tables and appropriate drivers, not an assumed direct connection to PIN diodes. Change the bit mapping in `tune()` for the selected devices. A single DAC can serve identical shared bias controls; designs requiring independently biased resonators need extra DAC channels and extended calibration.

| Connection | Default | Notes |
|---|---|---|
| SDA / SCL | GPIO21 / GPIO22 | Shared I2C, 3.3 V bus pull-ups |
| MAX30102 address | `0x57` | Red + IR mode; no green LED |
| MCP4725 address | `0x60` | Check actual address; configure in `config.h` |
| Bank address bit 0 / 1 | GPIO25 / GPIO26 | Binary states 0–3; replace with switch truth table |
| RF_ENABLE | GPIO27 | Active-high external gate; external pull-down required |
| Ground | Common DC ground | Plan RF return and decoupling separately |

The **bare MAX30102** needs a 1.8 V core rail and a separate LED rail. Only power a breakout from 3.3 V if its schematic supports that supply and it provides compatible I2C levels. Check its regulator, pull-ups and any level shifters. Supply the MCP4725 at 3.3 V so its I2C interface matches the ESP32. Its ideal output is `3.3 * code / 4096` V, with code 0–4095. The RF diode requires a separate bias circuit; GPIO and DAC output are not a complete RF bias supply. Set gain, supply, output clamp and the calibration code envelope from the selected varactor's reverse-bias rating and measured gain. A provisional **0–10 V** bias design can be explored, but this is not a selected diode specification. At gain `10/3.3`, the ideal code increment is about 2.44 mV at the bias output; it does not establish frequency resolution.

Firmware starts with RF_ENABLE low and DAC code zero; a reset, unpowered ESP32 or stored DAC EEPROM value can produce different external behavior. Provide a real hardware default-off gate, pull-down and bias clamp. `setVoltage(..., false)` avoids EEPROM writes. Code zero is a muted bias condition, not a known notch frequency. Disabling the external gate does not imply the passive filter has disappeared.

## Build and serial commands

Install PlatformIO Core, then run from this directory:

```sh
pio run
pio device monitor --baud 115200
```

Upload only after checking actual hardware, pin assignments and bias limits: `pio run --target upload`. No upload is required to use or review this scaffold.

At 115200 baud, send newline-terminated commands:

| Command | Behavior |
|---|---|
| `freq 4.5` | Manual bench override: select calibrated bank/code for 4.5 GHz |
| `status` | Report requested target, bank, output status and optical validity |
| `off` | Disable auto control, mute external gate and request DAC zero |
| `manual` | Disable auto control and mute; wait for a frequency command |
| `auto` | Arm blocker control after threshold, settings, DAC and calibration checks |
| `blocker 4.5 -20` | Inject a TEST blocker event at 4.5 GHz, −20 dBm, timestamped locally |

Numeric manual requests outside 2–8 GHz, missing calibration, gaps in calibration, or DAC failure mute the output. Malformed syntax and unknown/oversized commands are rejected while preserving the previous output. Status retains the last successful target/bank when muted; it is **a command history, not RF measurement**. A DAC failure stays latched until reboot. An absent optical sensor does not prevent manual RF control.

## Populate real calibration

`include/calibration.h` deliberately contains **four empty, unmeasured tables**. Every frequency command is rejected until they are populated. Proposed bank coverage is 2–3, 2.9–4.4, 4.2–6.2 and 6–8 GHz; coverage has not been achieved or verified.

1. Validate a selected geometry in HFSS including bias and switch parasitics. Use simulated tables for planning, labeled as simulated outside this hardware image.
2. With a VNA and bench bias supply, sweep each fabricated bank through allowed bias. Record the desired notch minimum, attenuation, width, out-of-notch loss, temperature and applied DAC code after measuring the DAC/gain stage. Reject spurious minima and unusable shallow notches.
3. Store each bank as `{frequency_GHz, dac_code}` rows in **strictly increasing frequency order**, with strictly increasing or strictly decreasing DAC codes on a single monotonic branch. Split or redesign a nonmonotonic branch rather than interpolate through a turn. Do not set `measured=true` on simulated or illustrative values.
4. Replace each empty bank descriptor with its array and count, then set its `measured` flag to true. Keep uncovered banks unmeasured. Build, check endpoints and intermediate targets with the VNA, and add rows where linear interpolation error is too large.

The lookup validates 2–8 GHz limits, 12-bit codes, bank IDs 0–3, monotonicity and measured flags. It interpolates only within a bank and never extrapolates. Overlapping tables prefer the current bank to limit switching; otherwise the first covering bank wins. A bank transition mutes, changes address/code, waits a provisional 10 ms, and enables the gate. Set the delay from the actual switch/bias settling measurement. RF depth, bandwidth, power handling, thermal drift and calibration uncertainty remain engineering work.

## External RF blocker control

The project has a separate antenna that can receive or transmit, but its RF receiver/transceiver model and protocol have not been selected. The antenna alone cannot report frequency or calibrated magnitude. The intended receive path is `antenna -> RF protection/front-end -> receiver or frequency-discriminating estimator -> detector event -> ESP32`. The ESP32's onboard 2.4 GHz radio does not supply broadband 2–8 GHz detection. `pollExternalDetector()` remains an explicit empty adapter until this hardware is selected. `blocker::Event` carries `{ghz, dbm, timestampMs}` into the `onBlockerEvent()` integration hook. A future receiver, spectrum estimator or frequency-discriminating detector must supply frequency and calibrated power at a documented RF reference plane. A simple broadband envelope amplitude does not identify frequency. Timestamp must use the MCU `millis()` clock; synchronize/convert external timestamps. The MAX30102 is not part of this control path.

`blocker <GHz> <dBm>` supplies synthetic bench events only. It prints `TEST INJECTION`; it does not read physical RF power. Configure `blockerThresholdDbm` in `config.h` from the detector calibration and blocker requirements. It defaults to **NAN**, so `auto` refuses to arm. Auto also requires a responding DAC and at least one measured RF calibration bank. Targets outside covered banks still mute. `auto` clears prior events and waits muted for a new event. `freq` switches to manual control, independent of event expiration; `off` disables automatic decisions.

Provisional settings are 3 dB release hysteresis, 500 ms event freshness, and 1000 ms hold expiration. These are scaffold timing values, not established pulse requirements. A fresh event at or above threshold activates/retunes to its reported frequency. While active, events in the hysteresis interval retain the track and refresh its hold time; events at or below threshold minus hysteresis release immediately. An inactive track needs the full threshold to activate. No events or only rejected events allow the hold to expire, which mutes the external gate and requests DAC zero. **Mute is not bypass**: implement and specify a separate RF bypass state if the wanted signal must continue when no blocker is detected.

Events with invalid frequency/power, stale or future timestamps, or timestamps older than the latest accepted event are rejected. Unsigned timestamp subtraction supports normal `millis()` rollover; timing intervals must be below half the 32-bit clock range, and the event source must be polled frequently. The tracker handles one candidate blocker. A detector frontend must arbitrate multiple candidates and protected/wanted channels; no wanted-channel frequency was assumed here. Hysteresis applies to the supplied candidate stream, so a real frontend must track blocker identity consistently when candidates change.

Account for local transmitter leakage, receiver saturation, duplexing/isolation, and time alignment if the separate antenna is also transmitting. Place the detector before the notch or on an independent sampled RF path so suppression does not hide the event from its own detector. Response includes detector acquisition/estimation, transport, ESP32 processing, DAC and switch changes, and the provisional **10 ms bias settling delay**. Serial injection and optical/I2C polling add scheduling delay. This scaffold cannot guarantee suppression of a short pulse already in progress; that needs specified pulse timing and measured system latency, potentially a faster parallel control path. No real-time RF suppression was tested.

## Independent MAX30102 telemetry

SparkFun's `MAX30105` class supports the MAX30102 using red + IR mode. The scaffold configures 100 samples/s, no FIFO averaging and a 411 µs pulse width. It polls and drains the FIFO, detects backlogs exceeding the library's three unread entries, and discards them because timing is unreliable. It uses the library beat detector, a three-second contact warm-up, three accepted intervals, a configurable IR presence/saturation gate, plausible 40–180 BPM interval rejection, a 500 ms sample timeout and a three-second beat timeout. Thresholds and timing are provisional. These checks do **not** establish signal quality, diagnostic heart-rate accuracy, or SpO2; motion rejection and a stronger signal quality estimator remain future work. `status` reports this telemetry. Optical readings never set RF targets or RF detector thresholds.

## Validation

Pure calibration logic can be checked without an ESP32:

```sh
clang++ -std=c++11 -Wall -Wextra -Werror -I include tests/tuning_test.cpp -o /tmp/notch-tuning-test
/tmp/notch-tuning-test
clang++ -std=c++11 -Wall -Wextra -Werror -I include tests/blocker_test.cpp -o /tmp/notch-blocker-test
/tmp/notch-blocker-test
```

The synthetic test fixtures check endpoint/intermediate interpolation, decreasing-code tables, preferred bank selection in overlaps, rejected gaps/out-of-range/NaN values, missing/unmeasured calibration, duplicate frequencies, nonmonotonic DAC codes and invalid codes/bank IDs. They are not RF calibration data. Blocker tests cover threshold entry, hysteresis release, no-event expiration, stale/future/out-of-order event rejection, invalid settings, and timestamp rollover using synthetic events. On brickbook on 2026-09-30, the host tests **passed**, and `pio run` **passed** for `esp32dev` using Espressif platform 6.12.0 / Arduino 2.0.17. The revised blocker-control build used 22,088 bytes RAM and 300,909 bytes flash. The SparkFun dependency emits an `I2C_BUFFER_LENGTH` macro-redefinition warning (32 versus the ESP32 Wire default 128); its driver uses the conservative 32-byte read size. Hardware sensing, DAC voltage, switching and RF behavior require physical testing.

## Primary references

- [Analog Devices MAX30102 product and datasheet](https://www.analog.com/en/products/max30102.html): device supply domains and optical sensor function.
- [Espressif ESP32 datasheet](https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf): the onboard radio operates in the 2.4 GHz band; broadband 2–8 GHz sensing requires an external front end.
- [SparkFun library API header](https://github.com/sparkfun/SparkFun_MAX3010x_Sensor_Library/blob/master/src/MAX30105.h) and [heart-rate example](https://github.com/sparkfun/SparkFun_MAX3010x_Sensor_Library/blob/master/examples/Example5_HeartRate/Example5_HeartRate.ino): MAX30102 compatibility and sensing APIs.
- [Microchip MCP4725 datasheet](https://ww1.microchip.com/downloads/aemDocuments/documents/MSLD/ProductDocuments/DataSheets/MCP4725-Data-Sheet-20002039E.pdf): 12-bit conversion and VDD reference.
- [Adafruit MCP4725 driver](https://github.com/adafruit/Adafruit_MCP4725): `begin()` and checked `setVoltage(code, false)` API.

Accessed 2026-09-30. Pinned dependency versions are in `platformio.ini`.
