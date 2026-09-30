#pragma once
#include <cstdint>
#include <cmath>
namespace config {
constexpr int sda = 21, scl = 22;
constexpr int bankBit0 = 25, bankBit1 = 26, rfEnable = 27;
constexpr uint8_t dacAddress = 0x60; // Inspect your MCP4725 breakout address.
constexpr float blockerThresholdDbm = NAN; // Set after calibrating the RF detector.
constexpr float blockerHysteresisDb = 3.0f;
constexpr uint32_t blockerFreshnessMs = 500, blockerHoldMs = 1000;
constexpr uint32_t fingerIrMin = 50000; // Bench-tune; crude presence gate only.
constexpr uint32_t irSaturation = 250000; // 18-bit acquisition, reject near full scale.
constexpr uint32_t sampleTimeoutMs = 500, beatTimeoutMs = 3000;
constexpr uint32_t biasSettleMs = 10; // Replace after checking the bias network.
} // namespace config
