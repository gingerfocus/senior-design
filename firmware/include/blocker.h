#pragma once
#include <cmath>
#include <cstdint>
namespace blocker {
// Detector frequency estimate and calibrated power at a documented reference
// plane. Timestamp shares MCU millis() clock; remote clocks must be converted.
struct Event { float ghz; float dbm; uint32_t timestampMs; };
struct Settings { float thresholdDbm; float hysteresisDb; uint32_t freshnessMs; uint32_t holdMs; };
inline bool validSettings(const Settings& s) {
  return std::isfinite(s.thresholdDbm) && std::isfinite(s.hysteresisDb) && s.hysteresisDb >= 0 &&
    s.freshnessMs > 0 && s.holdMs > 0 && s.freshnessMs < 0x80000000u && s.holdMs < 0x80000000u;
}
class Tracker {
 public:
  explicit Tracker(Settings s) : settings(s) {}
  bool ingest(const Event& e, uint32_t now) {
    expire(now);
    if (!validSettings(settings) || !std::isfinite(e.ghz) || e.ghz < 2 || e.ghz > 8 ||
        !std::isfinite(e.dbm) || uint32_t(now - e.timestampMs) > settings.freshnessMs)
      return false;
    // Out-of-order detector events cannot overwrite newer observations.
    if (seen && uint32_t(e.timestampMs - lastEventMs) >= 0x80000000u) return false;
    seen = true; lastEventMs = e.timestampMs;
    if (e.dbm >= settings.thresholdDbm) active = true;
    else if (e.dbm <= settings.thresholdDbm - settings.hysteresisDb) active = false;
    if (active) { targetGHz = e.ghz; lastActiveMs = e.timestampMs; }
    return true;
  }
  void expire(uint32_t now) {
    if (active && uint32_t(now - lastActiveMs) > settings.holdMs) active = false;
  }
  void reset() { active = false; seen = false; targetGHz = NAN; }
  bool isActive() const { return active; }
  float target() const { return targetGHz; }
 private:
  Settings settings;
  bool active = false, seen = false;
  float targetGHz = NAN;
  uint32_t lastActiveMs = 0, lastEventMs = 0;
};
} // namespace blocker
