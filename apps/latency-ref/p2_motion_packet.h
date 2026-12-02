// One atomic pipe write per motion event. Both binaries use the native ABI.
#pragma once
#include <stdint.h>
typedef struct {
  uint64_t sequence, deadline;
  double x, y;
} P2MotionPacket;

static inline P2MotionPacket p2motionPacket(unsigned sequence, uint64_t deadline) {
  unsigned phase = sequence % 480, step = phase <= 240 ? phase : 480 - phase;
  return (P2MotionPacket){sequence, deadline, 132. + 3. * step,
                         132. + 1.5 * step + 2. * (sequence / 240)};
}
