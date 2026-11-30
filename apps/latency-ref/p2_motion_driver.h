// The unshipped P2 motion helper shares a preallocated sample ledger with SCK.
// Each entry has five 64-bit words: scheduled, posted, handled, cumulative
// precise wheel delta (device pixels), and native event timestamp (Mach ticks).
#include "p2_motion_packet.h"
#import <fcntl.h>
#import <errno.h>
#import <libproc.h>
#import <stdatomic.h>
#import <sys/mman.h>
#import <sys/resource.h>
static uint64_t *p2log;
static _Atomic unsigned p2count;
static bool p2wheel, p2regular, p2started;
static double p2ticks, p2duration, p2scroll;
static NSInteger p2window;
static NSPoint p2base;
static CGFloat p2sign;
static CGPoint p2scrollPoint;
static NSString *p2dir;
enum { P2_HEADER = 12, P2_WORDS = 5, P2_CAP = 9000 };
typedef struct {
  uint64_t tick, hardware, version;
  double change;
} P2Arrival;
static P2Arrival p2arrivals[P2_CAP];
static unsigned p2arrived;
// Read the process CPU counters at the same Mach boundaries used by SCK.
static bool p23measure, p23idle, p23instructions, p4passive;
static uint64_t p4_observed_appends;
typedef struct {
  int flavor, error, v6_error;
  uint64_t instructions, cycles, energy_nj, end_tick;
} P23Hardware;

static void p23readHardware(P23Hardware *sample, int flavor) {
#ifdef RUSAGE_INFO_V6
  if (flavor != RUSAGE_INFO_V4) {
    struct rusage_info_v6 usage = {0};
    sample->flavor = RUSAGE_INFO_V6;
    if (proc_pid_rusage(getpid(), RUSAGE_INFO_V6, (rusage_info_t *)&usage) == 0) {
      sample->instructions = usage.ri_instructions;
      sample->cycles = usage.ri_cycles;
      sample->energy_nj = usage.ri_energy_nj;
      return;
    }
    sample->v6_error = errno;
    if (flavor == RUSAGE_INFO_V6 ||
        (errno != EINVAL && errno != ENOTSUP && errno != ENOSYS)) {
      sample->error = errno;
      return;
    }
  }
#else
  sample->v6_error = ENOTSUP;
#endif
  struct rusage_info_v4 usage = {0};
  sample->flavor = RUSAGE_INFO_V4;
  if (proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&usage) != 0) {
    sample->error = errno;
    return;
  }
  sample->instructions = usage.ri_instructions;
  sample->cycles = usage.ri_cycles;
}

typedef struct {
  uint64_t tick;
  struct rusage usage;
  P23Hardware hw;
} P23CpuBoundary;
static P23CpuBoundary p23cpu[2];
static _Atomic unsigned p23samples;
static void p23scheduleCpu(uint64_t start, uint64_t end) {
  dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), ^{
    const uint64_t boundaries[] = {start, end};
    for (unsigned i = 0; i < 2; ++i) {
      mach_wait_until(boundaries[i]);
      P23CpuBoundary *sample = &p23cpu[i];
      sample->tick = mach_absolute_time();
      p24_os_sample(i);
      if (getrusage(RUSAGE_SELF, &sample->usage) != 0) abort();
      if (p23instructions) {
        p23readHardware(&sample->hw, i == 0 ? 0 : p23cpu[0].hw.flavor);
        sample->hw.end_tick = mach_absolute_time();
      }
    }
    atomic_store_explicit(&p23samples, 2, memory_order_release);
  });
}
static double p23seconds(struct timeval t) {
  return t.tv_sec + t.tv_usec / 1e6;
}
static void p2flushArrivals(void) {
  for (unsigned i = 0; i < p2arrived; i++) {
    P2Arrival r = p2arrivals[i];
    fprintf(stderr, "P2_EVENT %llu %llu %llu %.6f\n",
            (unsigned long long)r.tick, (unsigned long long)r.hardware,
            (unsigned long long)r.version, r.change);
  }
}
static void p2arrival(NSEvent *event, uint64_t version) {
  if (!p2log || !p2started)
    return;
  if (!(p2wheel ? event.type == NSEventTypeScrollWheel
                : event.type == NSEventTypeLeftMouseDragged))
    return;
  uint64_t tick = mach_absolute_time();
  if (tick < p2log[4] || tick >= p2log[5])
    return;
  if (p2arrived >= P2_CAP)
    abort();
  p2arrivals[p2arrived++] =
      (P2Arrival){tick, (uint64_t)llround(event.timestamp * p2ticks), version,
                  p2wheel ? -event.scrollingDeltaY : 1.};
}
static uint64_t *p2entry(unsigned n) {
  return p2log + P2_HEADER + n * P2_WORDS;
}
static unsigned p2DragVersion(NSEvent *event) {
  if (!p2log || p2wheel || event.type != NSEventTypeLeftMouseDragged ||
      event.windowNumber != p2window)
    return 0;
  NSPoint point = event.locationInWindow;
  double x = point.x - p2base.x - 132.,
         y = (point.y - p2base.y) / p2sign - 132.;
  long step = lround(x / 3.), lane = lround((y - 1.5 * step) / 2.);
  if (step < 0 || step > 240 || lane < 0 || fabs(x - 3. * step) > .01 ||
      fabs(y - 1.5 * step - 2. * lane) > .01)
    return 0;
  unsigned n = (unsigned)(lane * 240 + (lane % 2 == 0 ? step : 240 - step));
  if (!n || n >= P2_CAP || !p2entry(n)[1])
    return 0;
  return n;
}
static void p2handled(unsigned n, uint64_t tick, NSEvent *e) {
  if (!p2log || !n || n >= P2_CAP ||
      !(e.type == NSEventTypeLeftMouseDragged ||
        e.type == NSEventTypeScrollWheel))
    return;
  uint64_t *rec = p2entry(n);
  if (e.type == NSEventTypeScrollWheel)
    p2scroll -= e.scrollingDeltaY;
  rec[3] = (uint64_t)(int64_t)llround(p2scroll * 2);
  rec[4] = (uint64_t)llround(e.timestamp * p2ticks);
  atomic_store_explicit((_Atomic uint64_t *)&rec[2], tick,
                        memory_order_release);
}
static void p2post(P2MotionPacket packet, bool independent) {
  unsigned n = (unsigned)packet.sequence;
  if (n >= P2_CAP)
    abort();
  uint64_t *rec = p2entry(n);
  rec[0] = packet.deadline;
  rec[1] = mach_absolute_time();
  atomic_store_explicit((_Atomic uint64_t *)&p2log[6], n, memory_order_release);
  double x = packet.x, y = packet.y;
  if (!independent) {
    if (!g5_native_post(p2wheel ? 5 : 2, n, p2wheel ? 400. : x,
                        p2wheel ? -1. : y))
      abort();
  } else if (p2wheel) {
    CGEventRef ev =
        CGEventCreateScrollWheelEvent(NULL, kCGScrollEventUnitPixel, 1, -1);
    CGEventSetLocation(ev, p2scrollPoint);
    CGEventSetIntegerValueField(ev, kCGEventSourceUserData,
                                (int64_t)(magic | n));
    CGEventPost(kCGHIDEventTap, ev);
    CFRelease(ev);
  } else {
    NSPoint p = NSMakePoint(p2base.x + x, p2base.y + p2sign * y);
    NSEvent *ev = [NSEvent mouseEventWithType:NSEventTypeLeftMouseDragged
                                     location:p
                                modifierFlags:0
                                    timestamp:CACurrentMediaTime()
                                 windowNumber:p2window
                                      context:nil
                                  eventNumber:(NSInteger)(0x4c310000ULL | n)
                                   clickCount:1
                                     pressure:1.];
    objc_setAssociatedObject(ev, &version_key, @(n),
                             OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    [NSApp postEvent:ev atStart:NO];
  }
}
static NSTask *p2feeder;
static NSPipe *p2feederLifetime;
static void p2startFeeder(unsigned count) {
  NSURL *dir = NSBundle.mainBundle.executableURL.URLByDeletingLastPathComponent;
  p2feeder = [[NSTask alloc] init];
  p2feeder.executableURL = [dir URLByAppendingPathComponent:@"p2-motion-feeder"];
  p2feeder.arguments = @[@(p2log[4]).stringValue, @(count).stringValue];
  NSPipe *events = [NSPipe pipe];
  p2feederLifetime = [NSPipe pipe];
  p2feeder.standardInput = p2feederLifetime;
  p2feeder.standardOutput = events;
  NSError *error = nil;
  if (![p2feeder launchAndReturnError:&error]) {
    NSLog(@"P2 motion feeder failed to start: %@", error);
    abort();
  }
  fprintf(stderr, "P2_FEEDER %d\n", p2feeder.processIdentifier);
  // Only the target app can address its NSWindow in the local AppKit queue.
  // This adapter blocks between packets. All scheduling and spinning are external.
  dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), ^{
    int fd = events.fileHandleForReading.fileDescriptor;
    for (unsigned n = 1; n <= count; ++n) @autoreleasepool {
      P2MotionPacket packet;
      size_t received = 0;
      while (received < sizeof(packet)) {
        ssize_t size = read(fd, (char *)&packet + received, sizeof(packet) - received);
        if (size < 0 && errno == EINTR) continue;
        if (size <= 0) abort();
        received += (size_t)size;
      }
      if (packet.sequence != n) abort();
      p2post(packet, true);
    }
  });
}
static int p2control(unsigned action, NSWindow *win) {
  if (action == 11) {
    p2dir = NSProcessInfo.processInfo.environment[@"RUSTUI_P2_MOTION_DIR"];
    if (!p2dir)
      return 0;
    p23measure = [NSProcessInfo.processInfo.environment[@"RUSTUI_P23_MEASURE"] isEqualToString:@"1"];
    p23instructions = [NSProcessInfo.processInfo.environment[@"RUSTUI_P23_INSTRUCTIONS"] isEqualToString:@"1"];
    p23idle = [NSProcessInfo.processInfo.environment[@"RUSTUI_P2_SCENE"] isEqualToString:@"idle"];
    NSString *scene = NSProcessInfo.processInfo.environment[@"RUSTUI_P2_SCENE"];
    p4passive = [scene isEqualToString:@"typing"] || [scene isEqualToString:@"log"];
    p2wheel = [NSProcessInfo.processInfo.environment[@"RUSTUI_P2_SCENE"]
        isEqualToString:@"scroll"];
    p2regular = [NSProcessInfo.processInfo.environment[@"RUSTUI_P2_DRIVER"]
        isEqualToString:@"regular"];
    p2duration = [NSProcessInfo.processInfo.environment[@"RUSTUI_P2_SECONDS"]
        doubleValue];
    if (p2duration < 1 || p2duration > 60)
      return 0;
    int fd = open([p2dir stringByAppendingPathComponent:@"inputs.bin"]
                      .fileSystemRepresentation,
                  O_CREAT | O_EXCL | O_RDWR, 0600);
    size_t bytes = (P2_HEADER + P2_WORDS * P2_CAP) * sizeof(uint64_t);
    if (fd < 0 || ftruncate(fd, bytes) != 0)
      abort();
    p2log = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (p2log == MAP_FAILED)
      abort();
    mach_timebase_info_data_t b;
    mach_timebase_info(&b);
    p2ticks = 1e9 * b.denom / b.numer;
    p2log[0] = 0x503232;
    p2log[1] = getpid();
    p2log[2] = b.numer;
    p2log[3] = b.denom;
    p2log[7] = win.screen.maximumFramesPerSecond;
    p2log[8] = win.windowNumber;
    p2log[9] = p2wheel;
    p2log[10] = p2regular;
    p2log[11] = win.backingScaleFactor;
    p2window = win.windowNumber;
    NSView *v = win.contentView;

    p2base =
        [v convertPoint:NSMakePoint(0, v.isFlipped ? 0 : NSHeight(v.bounds))
                 toView:nil];
    p2sign = [v convertPoint:NSMakePoint(
                                 0, v.isFlipped ? 1. : NSHeight(v.bounds) - 1.)
                      toView:nil]
                 .y -
             p2base.y;
    atexit(p2flushArrivals);
    NSPoint sc =
        [win convertPointToScreen:NSMakePoint(400, NSHeight(v.bounds) / 2)];
    p2scrollPoint = CGPointMake(
        sc.x, CGRectGetMaxY(CGDisplayBounds(CGMainDisplayID())) - sc.y);
    return 1;
  }
  if (!p2log)
    return 0;
  if (action == 14) {
    if (!p2started || !p4passive) return 250;
    double seconds = (double)((int64_t)mach_absolute_time() - (int64_t)p2log[4]) / p2ticks;
    if (seconds >= p2duration || p4_observed_appends >= (uint64_t)llround(p2duration * 10.))
      return 250;
    // A scheduled edge can wake Lab before the publisher. Retry that same
    // unobserved edge instead of advancing to the next append interval.
    double edge = (p4_observed_appends + .5) / 10.;
    return (int)ceil(fmax(1., (edge - seconds) * 1000.));
  }
  if (action == 13) {
    if (!p2started || !p4passive || mach_absolute_time() >= p2log[5]) return 0;
    p4_observed_appends = atomic_load_explicit(
        (_Atomic uint64_t *)&p2log[6], memory_order_acquire);
    return (int)p4_observed_appends;
  }
  if (!p2started) {
    if (![[NSFileManager defaultManager]
            fileExistsAtPath:[p2dir stringByAppendingPathComponent:@"ready"]])
      return 1;
    p2started = true;
    if (!p23idle && !p4passive && !p2wheel && !g5_native_post(3, 0, 132, 132))
      abort();
    p2log[4] = mach_absolute_time() + (uint64_t)((p23measure ? 3. : 1.) * p2ticks);
    p2log[5] = p2log[4] + llround(p2duration * p2ticks);
    if (p23measure) {
      p23scheduleCpu(p2log[4], p2log[5]);
    }
    if (!p23idle && !p4passive && p2regular)
      p2startFeeder((unsigned)llround(p2duration * 120.));
  }
  uint64_t now = mach_absolute_time();
  if (now >= p2log[5] + (uint64_t)(.35 * p2ticks)) {
    if (p23measure) {
      // Stay alive while the runner reads its closing per-PID counters.
      if (atomic_load_explicit(&p23samples, memory_order_acquire) != 2 ||
          ![[NSFileManager defaultManager] fileExistsAtPath:[p2dir stringByAppendingPathComponent:@"sampled"]])
        return 1;
      if (p23instructions) {
        for (unsigned i = 0; i < 2; ++i) {
          const P23Hardware *hw = &p23cpu[i].hw;
          fprintf(stderr, "P23_HW %u %d %llu %llu %d %d %d %llu %llu %llu\n",
                  i, getpid(), p23cpu[i].tick, hw->end_tick, hw->flavor, hw->error,
                  hw->v6_error, hw->instructions, hw->cycles, hw->energy_nj);
        }
      }
      fprintf(stderr,"P23_CPU %llu %llu %.9f %.9f\n",
              (unsigned long long)p23cpu[0].tick, (unsigned long long)p23cpu[1].tick,
              p23seconds(p23cpu[1].usage.ru_utime) - p23seconds(p23cpu[0].usage.ru_utime),
              p23seconds(p23cpu[1].usage.ru_stime) - p23seconds(p23cpu[0].usage.ru_stime));
    }
    if (p2feeder) {
      [p2feederLifetime.fileHandleForWriting closeFile];
      [p2feeder waitUntilExit];
      if (p2feeder.terminationStatus != 0) abort();
    }
    if (!p23idle && !p4passive && !p2wheel)
      g5_native_post(4, 0, 132, 132);
    return 0;
  }
  if (!p23idle && !p4passive && !p2regular && now >= p2log[4] && now < p2log[5])
    p2post(p2motionPacket(++p2count, now), false);
  return 1;
}
