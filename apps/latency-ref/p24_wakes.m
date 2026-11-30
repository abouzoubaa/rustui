// Unshipped diagnostic dylib. Record calls in the measured process only.
// The runner filters Mach timestamps to the application's measured window.
#import <AppKit/AppKit.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#import <dlfcn.h>
#import <mach/mach.h>
#import <mach/mach_time.h>
#import <objc/runtime.h>
#import <pthread.h>
#import <stdatomic.h>
#import <sys/resource.h>

typedef struct {
  uint64_t tick;
  const char *kind;
  const void *pc;
} Wake;
enum { capacity = 512 * 1024 };
static Wake rows[capacity];
static unsigned count;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static _Atomic bool enabled;
static void note(const char *kind, const void *pc) {
  if (!atomic_load_explicit(&enabled, memory_order_relaxed))
    return;
  pthread_mutex_lock(&lock);
  if (count < capacity)
    rows[count] = (Wake){mach_absolute_time(), kind, pc};
  count++;
  pthread_mutex_unlock(&lock);
}
#define NOTE(k)                                                                \
  note(k, __builtin_extract_return_addr(__builtin_return_address(0)))
#define REDIRECT(original, hook)                                               \
  __attribute__((used, section("__DATA,__interpose"))) static const struct {   \
    const void *replacement;                                                   \
    const void *replaced;                                                      \
  } redirect_##original = {(const void *)hook, (const void *)original}
#define BLOCK_CALL(name)                                                       \
  static void obs_##name(dispatch_queue_t q, dispatch_block_t block) {         \
    NOTE(#name);                                                               \
    name(q, block);                                                            \
  }                                                                            \
  REDIRECT(name, obs_##name)
#define FUNCTION_CALL(name)                                                    \
  static void obs_##name(dispatch_queue_t q, void *ctx,                        \
                         dispatch_function_t f) {                              \
    NOTE(#name);                                                               \
    name(q, ctx, f);                                                           \
  }                                                                            \
  REDIRECT(name, obs_##name)
BLOCK_CALL(dispatch_async);
BLOCK_CALL(dispatch_sync);
BLOCK_CALL(dispatch_barrier_async);
FUNCTION_CALL(dispatch_async_f);
FUNCTION_CALL(dispatch_sync_f);
FUNCTION_CALL(dispatch_barrier_async_f);
static void obs_after(dispatch_time_t time, dispatch_queue_t q,
                      dispatch_block_t block) {
  NOTE("dispatch_after");
  dispatch_after(time, q, block);
}
REDIRECT(dispatch_after, obs_after);
// Each context belongs to exactly one asynchronous invocation. The library
// is injected into diagnostic builds only. Never change a dispatch block's
// cancellation or QoS flags by substituting a new block.
typedef struct {
  void *context;
  dispatch_function_t callback;
  const void *caller;
} AfterCall;
enum { timer_capacity = 64 * 1024 };
static AfterCall after_calls[timer_capacity];
static _Atomic unsigned after_count;
static void observed_timer_fire(void *context) {
  AfterCall saved = *(AfterCall *)context;
  note("dispatch_after_f_fired", saved.caller);
  saved.callback(saved.context);
}
static void obs_after_f(dispatch_time_t time, dispatch_queue_t q, void *ctx,
                        dispatch_function_t f) {
  if (!atomic_load_explicit(&enabled, memory_order_relaxed)) {
    dispatch_after_f(time, q, ctx, f);
    return;
  }
  const void *site = __builtin_extract_return_addr(__builtin_return_address(0));
  note("dispatch_after_f", site);
  unsigned i = atomic_fetch_add_explicit(&after_count, 1, memory_order_relaxed);
  if (i >= timer_capacity) {
    fputs("P24_OVERFLOW delayed callbacks\n", stderr);
    abort();
  }
  AfterCall *call = &after_calls[i];
  *call = (AfterCall){ctx, f, site};
  dispatch_after_f(time, q, call, observed_timer_fire);
}
REDIRECT(dispatch_after_f, obs_after_f);
static void obs_group(dispatch_group_t group, dispatch_queue_t q,
                      dispatch_block_t block) {
  NOTE("dispatch_group_async");
  dispatch_group_async(group, q, block);
}
REDIRECT(dispatch_group_async, obs_group);

static IMP ca_commit, metal_commit;
static void observed_ca(id obj, SEL sel) {
  NOTE("CATransaction.commit");
  ((void (*)(id, SEL))ca_commit)(obj, sel);
}
static void observed_metal(id obj, SEL sel) {
  NOTE("MTLCommandBuffer.commit");
  ((void (*)(id, SEL))metal_commit)(obj, sel);
}

static struct {
  bool valid;
  uint32_t switches;
  uint64_t interrupt_wakes, idle_wakes;
} os_counts[2];

void p24_os_boundary(unsigned phase) {
  if (phase > 1 || !atomic_load(&enabled))
    return;
  task_events_info_data_t events;
  task_power_info_data_t power;
  mach_msg_type_number_t es = TASK_EVENTS_INFO_COUNT,
                         ps = TASK_POWER_INFO_COUNT;
  if (task_info(mach_task_self(), TASK_EVENTS_INFO, (task_info_t)&events,
                &es) != KERN_SUCCESS ||
      task_info(mach_task_self(), TASK_POWER_INFO, (task_info_t)&power, &ps) !=
          KERN_SUCCESS)
    abort();
  os_counts[phase] = (typeof(os_counts[0])){true, (uint32_t)events.csw,
                                            power.task_interrupt_wakeups,
                                            power.task_platform_idle_wakeups};
}

static void flush(void) {
  atomic_store(&enabled, false);
  pthread_mutex_lock(&lock);
  unsigned n = count;
  pthread_mutex_unlock(&lock);
  if (n >= capacity) {
    fprintf(stderr, "P24_OVERFLOW %u\n", n);
    return;
  }
  if (os_counts[0].valid && os_counts[1].valid) {
    fprintf(stderr, "P24_OS %u %llu %llu\n",
            os_counts[1].switches - os_counts[0].switches,
            os_counts[1].interrupt_wakes - os_counts[0].interrupt_wakes,
            os_counts[1].idle_wakes - os_counts[0].idle_wakes);
  }
  @autoreleasepool {
    NSMutableDictionary *sites = [NSMutableDictionary dictionary];
    for (unsigned i = 0; i < n; i++) {
      Wake row = rows[i];
      NSValue *key = [NSValue valueWithPointer:row.pc];
      NSNumber *site = sites[key];
      if (!site) {
        site = @(sites.count + 1);
        sites[key] = site;
        Dl_info info = {0};
        dladdr(row.pc, &info);
        fprintf(stderr, "P24_SITE %u %p %p %s\t%s\n", site.unsignedIntValue,
                row.pc, info.dli_fbase, info.dli_fname ?: "unknown",
                info.dli_sname ?: "unknown");
      }
      fprintf(stderr, "P24_CALL %llu %s %u\n", row.tick, row.kind,
              site.unsignedIntValue);
    }
  }
}
__attribute__((constructor)) static void install(void) {
  const char *flag = getenv("RUSTUI_P24_WAKES");
  if (!flag || strcmp(flag, "1") || getenv("RUSTUI_P24_PID_GUARD"))
    return;
  @autoreleasepool {
    Method ca = class_getClassMethod([CATransaction class], @selector(commit));
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> queue = [device newCommandQueue];
    id<MTLCommandBuffer> buffer = [queue commandBuffer];
    Method metal =
        class_getInstanceMethod(object_getClass(buffer), @selector(commit));
    if (!ca || !metal)
      abort();
    ca_commit = method_setImplementation(ca, (IMP)observed_ca);
    metal_commit = method_setImplementation(metal, (IMP)observed_metal);
    // The unshipped app spawns a feeder and CPU sampler. Never instrument them.
    setenv("RUSTUI_P24_PID_GUARD", "1", 1);
    atexit(flush);
    atomic_store(&enabled, true);
  }
}
