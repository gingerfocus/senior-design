#include "blocker.h"
#include <cassert>
#include <iostream>
#include <limits>
int main() {
  // Synthetic events exercise controller decisions; not detector measurements.
  blocker::Tracker t({-30, 3, 100, 500});
  assert(t.ingest({4, -31, 100}, 100) && !t.isActive());
  assert(t.ingest({4, -30, 110}, 110) && t.isActive() && t.target() == 4);
  assert(t.ingest({4.2f, -32, 120}, 120) && t.isActive());
  assert(t.target() == 4.2f); // Hysteresis retains and refreshes an active track.
  assert(t.ingest({4.2f, -33, 130}, 130) && !t.isActive());
  assert(t.ingest({5, -32, 140}, 140) && !t.isActive());
  assert(!t.ingest({5, -20, 100}, 140)); // Out of order.
  assert(!t.ingest({5, -20, 140}, 241)); // Stale.
  assert(!t.ingest({5, -20, 300}, 250)); // Future timestamp.
  assert(!t.ingest({9, -20, 250}, 250));
  assert(t.ingest({5, -20, 250}, 250));
  t.expire(750); assert(t.isActive());
  t.expire(751); assert(!t.isActive()); // No events -> hold expiration.
  t.reset(); assert(!t.isActive());
  const uint32_t beforeWrap = 0xfffffff0u;
  assert(t.ingest({6, -20, beforeWrap}, beforeWrap));
  assert(t.ingest({6, -31, 10}, 20) && t.isActive());
  t.expire(511); assert(!t.isActive());
  blocker::Tracker missing({NAN, 3, 100, 500});
  assert(!missing.ingest({4, -20, 1}, 1));
  assert(!blocker::validSettings({-30, -1, 100, 500}));
  assert(!blocker::validSettings({-30, 3, 0, 500}));
  assert(!blocker::validSettings({-30, 3, 100, 0x80000000u}));
  std::cout << "Blocker event control tests passed\n";
}
