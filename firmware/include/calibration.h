#pragma once
#include "tuning.h"

// Intentionally empty. Populate from VNA measurements of the actual assembly,
// checking notch depth/bandwidth as well as frequency at every point.
// Example syntax ONLY: constexpr tuning::Point bank0[] = {{f0_GHz, code0}, ...};
// Then use {0, bank0, sizeof(bank0)/sizeof(bank0[0]), true} below.
// Bank 0/1/2/3 goals: 2–3 / 2.9–4.4 / 4.2–6.2 / 6–8 GHz; NOT achieved claims.
constexpr tuning::Bank kBanks[] = {
  {0, nullptr, 0, false}, {1, nullptr, 0, false},
  {2, nullptr, 0, false}, {3, nullptr, 0, false}
};
constexpr size_t kBankCount = sizeof(kBanks) / sizeof(kBanks[0]);
