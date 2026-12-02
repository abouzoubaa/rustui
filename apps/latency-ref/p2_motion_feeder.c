// Unshipped native input generator. The measured app owns the event queue.
#include "p2_motion_packet.h"
#include <errno.h>
#include <mach/mach_time.h>
#include <math.h>
#include <pthread.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv) {
  if (argc != 3) return 1;
  char *end;
  uint64_t start = strtoull(argv[1], &end, 10);
  if (*end || !start) return 1;
  long count = strtol(argv[2], &end, 10);
  if (*end || count < 1 || count > 7200) return 1;
  mach_timebase_info_data_t tb;
  if (mach_timebase_info(&tb) != KERN_SUCCESS) return 1;
  double ticks = 1e9 * tb.denom / tb.numer;
  pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
  for (unsigned n = 1; n <= (unsigned)count; ++n) {
    uint64_t deadline = start + llround((n - .5) * ticks / 120.);
    P2MotionPacket packet = p2motionPacket(n, deadline);
    mach_wait_until(deadline - (uint64_t)(.0015 * ticks));
    while (mach_absolute_time() < deadline) {}
    ssize_t size;
    do { size = write(STDOUT_FILENO, &packet, sizeof(packet)); } while (size < 0 && errno == EINTR);
    if (size != sizeof(packet)) return 1;
  }
  // Keep the helper PID available at the closing CPU snapshot. Parent exit
  // also closes this pipe if the app is interrupted.
  char byte;
  ssize_t n;
  do { n = read(STDIN_FILENO, &byte, 1); } while (n < 0 && errno == EINTR);
  return n != 0;
}
