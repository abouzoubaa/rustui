// Unshipped external observer. A thread seen waiting and subsequently charged
// more CPU has run again. Multiple intervening scheduling events count once.
#include <errno.h>
#include <inttypes.h>
#include <libproc.h>
#include <mach/mach_time.h>
#include <mach/thread_info.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/proc_info.h>
#include <time.h>
#include <unistd.h>

enum { max_threads = 512, max_events = 512 * 1024 };
typedef struct {
    uint64_t handle, previous_cpu;
    unsigned last_seen;
    bool waiting;
    char name[MAXTHREADNAMESIZE + 1];
} ObservedThread;
typedef struct { uint64_t tick; unsigned index; } Resume;
static ObservedThread threads[max_threads];
static Resume events[max_events];

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    pid_t pid = (pid_t)strtol(argv[1], NULL, 10);
    if (pid < 1) return 2;
    size_t nt = 0, ne = 0;
    unsigned pass = 0, races = 0;
    while (kill(pid, 0) == 0) {
        uint64_t handles[max_threads];
        int n = proc_pidinfo(pid, PROC_PIDLISTTHREADS, 0, handles, sizeof(handles));
        if (n <= 0 && (errno == ESRCH || kill(pid, 0) < 0)) break;
        if (n <= 0 || n >= (int)sizeof(handles) || n % sizeof(*handles)) {
            perror("PROC_PIDLISTTHREADS"); return 1;
        }
        ++pass;
        for (size_t j = 0; j < (size_t)n / sizeof(*handles); j++) {
            struct proc_threadinfo current;
            if (proc_pidinfo(pid, PROC_PIDTHREADINFO, handles[j], &current, sizeof(current)) != sizeof(current)) {
                // A workqueue thread can exit between enumeration and inspection.
                if (errno != ESRCH && kill(pid, 0) == 0) { perror("PROC_PIDTHREADINFO"); return 1; }
                ++races; continue;
            }
            size_t i = 0;
            for (; i < nt; ++i) {
                if (threads[i].handle == handles[j] && threads[i].last_seen + 1 == pass) break;
            }
            if (i == nt) {
                if (nt == max_threads) { fputs("too many thread lifetimes\n", stderr); return 1; }
                threads[nt++].handle = handles[j];
            }
            ObservedThread *thread = &threads[i];
            uint64_t cpu = current.pth_user_time + current.pth_system_time;
            if (thread->last_seen && cpu < thread->previous_cpu) {
                fputs("thread CPU went backwards\n", stderr); return 1;
            }
            if (thread->waiting && cpu > thread->previous_cpu) {
                if (ne == max_events) { fputs("resume buffer full\n", stderr); return 1; }
                events[ne++] = (Resume){mach_absolute_time(), (unsigned)i};
            }
            thread->previous_cpu = cpu;
            thread->waiting = current.pth_run_state == TH_STATE_WAITING;
            thread->last_seen = pass;
            if (current.pth_name[0]) strlcpy(thread->name, current.pth_name, sizeof(thread->name));
        }
        struct timespec interval = {0, 4000000};
        nanosleep(&interval, NULL);
    }
    if (!pass || !nt) return 1;
    for (size_t i = 0; i < nt; i++)
        printf("THREAD %zu %" PRIx64 " %s\n", i, threads[i].handle,
               threads[i].name[0] ? threads[i].name : "(unnamed)");
    for (size_t i = 0; i < ne; i++)
        printf("RESUME %" PRIu64 " %u\n", events[i].tick, events[i].index);
    printf("SAMPLES %u %u\n", pass, races);
    return 0;
}
