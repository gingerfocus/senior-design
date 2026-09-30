#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_MCP4725.h>
#include <MAX30105.h> // SparkFun's class name; MAX30102 uses RED+IR mode below.
#include <heartRate.h>
#include "config.h"
#include "calibration.h"
#include "blocker.h"
#include <cstdlib>
#include <cstring>

Adafruit_MCP4725 dac;
MAX30105 optical;
bool dacReady = false, sensorReady = false, rfActive = false;
enum class Mode { BlockerWaiting, Auto, Manual };
Mode mode = Mode::BlockerWaiting;
const blocker::Settings blockerSettings = {config::blockerThresholdDbm, config::blockerHysteresisDb,
  config::blockerFreshnessMs, config::blockerHoldMs};
blocker::Tracker blockerTracker(blockerSettings);
int currentBank = -1;
float targetGHz = NAN, bpm = NAN;
uint32_t lastSample = 0, lastBeat = 0, contactStart = 0;
uint8_t goodIntervals = 0;
bool fingerPresent = false;

void clearPulse() { bpm = NAN; lastBeat = 0; goodIntervals = 0; contactStart = 0; }
void mute() {
  // External pull-down + actual gate/mute required for reset/unpowered behavior.
  digitalWrite(config::rfEnable, LOW);
  rfActive = false;
  if (dacReady && !dac.setVoltage(0, false)) dacReady = false;
}
bool tune(float ghz) {
  tuning::Command command{};
  if (!dacReady || !tuning::lookup(ghz, kBanks, kBankCount, command, currentBank)) {
    mute();
    Serial.println("REJECT: missing DAC, invalid target, or no measured calibration; RF muted");
    return false;
  }
  digitalWrite(config::rfEnable, LOW);
  rfActive = false;
  // Replace this binary mapping with the selected RF switch/driver truth table.
  digitalWrite(config::bankBit0, command.bank & 1);
  digitalWrite(config::bankBit1, (command.bank >> 1) & 1);
  if (!dac.setVoltage(command.dac, false)) {
    dacReady = false; mute();
    Serial.println("REJECT: DAC I2C write failed; RF muted");
    return false;
  }
  delay(config::biasSettleMs);
  digitalWrite(config::rfEnable, HIGH);
  rfActive = true; currentBank = command.bank; targetGHz = ghz;
  Serial.printf("COMMAND target_GHz=%.4f bank=%u dac=%u (not RF measurement)\n",
                ghz, command.bank, command.dac);
  return true;
}
bool pulseValid(uint32_t now) {
  return sensorReady && fingerPresent && goodIntervals >= 3 && std::isfinite(bpm) &&
         now - lastSample <= config::sampleTimeoutMs && now - lastBeat <= config::beatTimeoutMs;
}
void pollOptical() {
  if (!sensorReady) return;
  const uint16_t fetched = optical.check();
  // Library ring stores only three unread entries. Backlog means lost timing.
  if (fetched > 3) {
    while (optical.available()) optical.nextSample();
    fingerPresent = false; clearPulse();
    return;
  }
  while (optical.available()) {
    const uint32_t now = millis();
    // 100 sps, averaging 1; approximate sample time for a short retained backlog.
    const uint32_t sampleTime = now - (optical.available() - 1u) * 10u;
    const uint32_t ir = optical.getFIFOIR();
    optical.nextSample(); lastSample = now;
    fingerPresent = ir >= config::fingerIrMin && ir < config::irSaturation;
    if (!fingerPresent) { clearPulse(); continue; }
    if (!contactStart) contactStart = sampleTime;
    const bool beat = checkForBeat(static_cast<int32_t>(ir));
    if (sampleTime - contactStart < 3000) continue; // Detector warm-up after contact.
    if (beat) {
      if (lastBeat) {
        const uint32_t interval = sampleTime - lastBeat;
        const float candidate = interval ? 60000.0f / interval : NAN;
        if (candidate >= 40 && candidate <= 180) {
          bpm = std::isfinite(bpm) ? 0.75f * bpm + 0.25f * candidate : candidate;
          if (goodIntervals < 3) ++goodIntervals;
        } else { bpm = NAN; goodIntervals = 0; }
      }
      lastBeat = sampleTime;
    }
  }
  if (millis() - lastSample > config::sampleTimeoutMs ||
      (lastBeat && millis() - lastBeat > config::beatTimeoutMs)) {
    fingerPresent = false; clearPulse();
  }
}
// Integration hook for a future RF detector. Serial injection is a bench test
// source only; an envelope amplitude or MAX30102 sample is not a GHz estimate.
void onBlockerEvent(const blocker::Event& event) {
  if (mode != Mode::Auto) {
    Serial.println("EVENT received; auto control is not armed");
    return;
  }
  if (!blockerTracker.ingest(event, millis())) {
    Serial.println("REJECT: invalid, stale, or out-of-order detector event");
    return;
  }
  if (!blockerTracker.isActive()) { if (rfActive) mute(); return; }
  if (!rfActive || targetGHz != blockerTracker.target()) tune(blockerTracker.target());
}
void pollExternalDetector() {
  // TODO: Read events from the separate antenna's receiver/front-end, with
  // calibrated RF frequency and power, then call onBlockerEvent(event).
  // No receiver model/protocol chosen. ESP32 radio and MAX30102 are not a
  // 2–8 GHz detector. Keep this adapter nonblocking and align event clocks.
}
void status() {
  const char* modeName = mode == Mode::Auto ? "blocker-auto" :
                        mode == Mode::Manual ? "manual" : "blocker-waiting";
  Serial.printf("STATUS rf=%s target_GHz=%.4f bank=%d DAC=%s MAX30102=%s mode=%s threshold_dBm=%.2f pulse_valid=%d bpm=%.1f\n",
    rfActive ? "enabled" : "muted", targetGHz, currentBank, dacReady ? "ready" : "fault",
    sensorReady ? "ready" : "absent", modeName, config::blockerThresholdDbm, pulseValid(millis()), bpm);
}
bool parseNumber(char*& input, float& out) {
  while (*input == ' ') ++input;
  char* end = nullptr; out = strtof(input, &end);
  if (end == input) return false;
  input = end; return true;
}
bool atEnd(char* input) { while (*input == ' ') ++input; return !*input; }
void handleLine(char* line) {
  if (!strcmp(line, "status")) { status(); return; }
  if (!strcmp(line, "off") || !strcmp(line, "manual")) {
    mode = Mode::Manual; blockerTracker.reset(); mute(); return;
  }
  if (!strcmp(line, "auto")) {
    bool calibrationReady = false;
    for (const auto& bank : kBanks) calibrationReady |= tuning::valid(bank);
    mode = Mode::BlockerWaiting; blockerTracker.reset(); mute();
    if (!blocker::validSettings(blockerSettings) || !calibrationReady || !dacReady) {
      Serial.println("REJECT: auto needs configured detector threshold, valid settings, measured calibration and DAC");
    } else { mode = Mode::Auto; Serial.println("AUTO armed; waiting for external RF detector events"); }
    return;
  }
  if (!strncmp(line, "blocker ", 8)) {
    char* input = line + 8; float ghz, dbm;
    if (!parseNumber(input, ghz) || *input != ' ' || !parseNumber(input, dbm) || !atEnd(input)) {
      Serial.println("REJECT: syntax is blocker <GHz> <calibrated_dBm>"); return;
    }
    Serial.println("TEST INJECTION: not a physical RF measurement");
    onBlockerEvent({ghz, dbm, millis()}); return;
  }
  if (!strncmp(line, "freq ", 5)) {
    char* input = line + 5; float ghz;
    if (!parseNumber(input, ghz) || !atEnd(input)) {
      Serial.println("REJECT: syntax is freq <GHz>"); return;
    }
    mode = Mode::Manual; blockerTracker.reset(); tune(ghz); return;
  }
  Serial.println("Commands: freq <GHz>, blocker <GHz> <dBm> [TEST], auto, status, off, manual");
}
void pollSerial() {
  static char line[64]; static size_t used = 0; static bool overflow = false;
  // Bound work per loop so long serial input cannot starve the optical FIFO.
  for (unsigned i = 0; i < 32 && Serial.available(); ++i) {
    const char c = static_cast<char>(Serial.read());
    if (c == '\r') continue;
    if (c == '\n') {
      if (!overflow) { line[used] = '\0'; handleLine(line); }
      else Serial.println("REJECT: command too long");
      used = 0; overflow = false;
    } else if (used < sizeof(line) - 1 && !overflow) line[used++] = c;
    else overflow = true;
  }
}
void setup() {
  digitalWrite(config::rfEnable, LOW); pinMode(config::rfEnable, OUTPUT);
  pinMode(config::bankBit0, OUTPUT); pinMode(config::bankBit1, OUTPUT);
  digitalWrite(config::bankBit0, LOW); digitalWrite(config::bankBit1, LOW);
  Serial.begin(115200);
  Wire.begin(config::sda, config::scl);
  Wire.setTimeOut(20);
  dacReady = dac.begin(config::dacAddress, &Wire);
  mute();
  sensorReady = optical.begin(Wire, I2C_SPEED_FAST, 0x57);
  if (sensorReady) {
    // RED+IR only: MAX30102 has no green channel. 100 samples/s, no averaging.
    optical.setup(0x1F, 1, 2, 100, 411, 4096);
    optical.clearFIFO();
  }
  Serial.println("Notch scaffold: blocker-waiting, muted; threshold and RF calibration required");
  status();
}
void loop() {
  pollExternalDetector(); pollOptical(); pollSerial();
  const uint32_t now = millis();
  if (mode == Mode::Auto) {
    blockerTracker.expire(now);
    if (!blockerTracker.isActive() && rfActive) mute();
  }
  delay(1);
}
