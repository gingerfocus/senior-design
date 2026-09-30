#pragma once
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace tuning {
constexpr float kMinGHz = 2.0f, kMaxGHz = 8.0f;
struct Point { float ghz; uint16_t dac; };
struct Bank { uint8_t id; const Point* points; size_t count; bool measured; };
struct Command { uint8_t bank; uint16_t dac; };

// Frequencies must increase strictly. DAC may increase OR decrease with f.
// No extrapolation, and no interpolation across coarse switch states.
inline bool valid(const Bank& b) {
  if (!b.measured || b.id > 3 || !b.points || b.count < 2) return false;
  int direction = 0;
  for (size_t i = 0; i < b.count; ++i) {
    const auto& p = b.points[i];
    if (!std::isfinite(p.ghz) || p.ghz < kMinGHz || p.ghz > kMaxGHz || p.dac > 4095)
      return false;
    if (i) {
      if (p.ghz <= b.points[i - 1].ghz) return false;
      const int delta = int(p.dac) - int(b.points[i - 1].dac);
      if (!delta) return false;
      const int stepDirection = delta > 0 ? 1 : -1;
      if (direction && direction != stepDirection) return false;
      direction = stepDirection;
    }
  }
  return true;
}
inline bool lookup(float ghz, const Bank* banks, size_t count, Command& out,
                   int preferredBank = -1) {
  if (!std::isfinite(ghz) || ghz < kMinGHz || ghz > kMaxGHz || !banks) return false;
  // Prefer current bank in overlaps to reduce switch chatter.
  for (int pass = 0; pass < 2; ++pass) {
    for (size_t i = 0; i < count; ++i) {
      const auto& b = banks[i];
      if ((pass == 0 && b.id != preferredBank) || (pass == 1 && b.id == preferredBank)) continue;
      if (!valid(b) || ghz < b.points[0].ghz || ghz > b.points[b.count - 1].ghz) continue;
      for (size_t j = 1; j < b.count; ++j) {
        const auto& a = b.points[j - 1]; const auto& z = b.points[j];
        if (ghz <= z.ghz) {
          const float t = (ghz - a.ghz) / (z.ghz - a.ghz);
          out = {b.id, static_cast<uint16_t>(std::lround(a.dac + t * (float(z.dac) - a.dac)))};
          return true;
        }
      }
    }
  }
  return false;
}
} // namespace tuning
