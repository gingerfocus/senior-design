#include "tuning.h"
#include <cassert>
#include <limits>
#include <iostream>
int main() {
  // Synthetic fixtures only: verify math and rejection, not RF performance.
  const tuning::Point rising[] = {{2, 100}, {3, 1100}, {4, 2100}};
  const tuning::Point falling[] = {{3, 4000}, {4, 2000}, {5, 0}};
  const tuning::Bank banks[] = {{0, rising, 3, true}, {1, falling, 3, true}};
  tuning::Command out{};
  assert(tuning::lookup(2, banks, 2, out) && out.dac == 100);
  assert(tuning::lookup(2.5, banks, 2, out) && out.bank == 0 && out.dac == 600);
  assert(tuning::lookup(3.5, banks, 2, out, 1) && out.bank == 1 && out.dac == 3000);
  assert(tuning::lookup(5, banks, 2, out) && out.dac == 0);
  assert(!tuning::lookup(6, banks, 2, out)); // Gap, no extrapolation.
  assert(!tuning::lookup(1.9, banks, 2, out));
  assert(!tuning::lookup(8.1, banks, 2, out));
  assert(!tuning::lookup(std::numeric_limits<float>::quiet_NaN(), banks, 2, out));
  const tuning::Bank unmeasured = {0, rising, 3, false};
  assert(!tuning::lookup(2.5, &unmeasured, 1, out));
  assert(!tuning::lookup(3, nullptr, 0, out));
  const tuning::Point bad[] = {{2, 10}, {2, 20}};
  assert(!tuning::valid({0, bad, 2, true}));
  const tuning::Point badCode[] = {{2, 10}, {3, 4096}};
  assert(!tuning::valid({0, badCode, 2, true}));
  const tuning::Point badFreq[] = {{2, 10}, {9, 20}};
  assert(!tuning::valid({0, badFreq, 2, true}));
  const tuning::Point turning[] = {{2, 100}, {3, 300}, {4, 200}};
  assert(!tuning::valid({0, turning, 3, true}));
  assert(!tuning::valid({4, rising, 3, true}));
  assert(tuning::valid({3, rising, 3, true}));
  std::cout << "Calibration control tests passed\n";
}
