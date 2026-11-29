"""macOS CPU boundaries for the Stage P runner. Percentages refer to one core."""
import ctypes
import json
import math
import os
import re
import subprocess
import sys
import time


def output(*command):
    return subprocess.check_output(command, env={**os.environ, "LC_ALL": "C"}, text=True)


def timed(read):
    start = time.monotonic()
    value = read()
    end = time.monotonic()
    return ((start + end) / 2, end - start, value)


def cpu_seconds(value):
    # ps uses total minutes; top switches long-running tasks to hours:mm:ss.
    match = re.fullmatch(r"(?:(\d+):)?(\d+):(\d{2})(\.\d+)?", value)
    if not match:
        raise ValueError(f"invalid cumulative CPU time {value!r}")
    hours, minutes, seconds, fraction = match.groups()
    if int(seconds) >= 60 or (hours and int(minutes) >= 60):
        raise ValueError(f"invalid cumulative CPU time {value!r}")
    return 3600 * int(hours or 0) + 60 * int(minutes) + int(seconds) + float(fraction or 0)


def processes():
    rows = {}
    for line in output("/bin/ps", "-Aww", "-o", "pid=,ppid=,lstart=,time=,comm=").splitlines():
        pid, parent, weekday, month, day, clock, year, cpu, command = line.strip().split(None, 8)
        pid = int(pid)
        if pid in rows:
            raise ValueError(f"duplicate process {pid}")
        rows[pid] = ((int(parent), weekday, month, day, clock, year, command), cpu_seconds(cpu))
    return rows


def codex_processes(rows, boundaries):
    """Walk from desktop bundles and CLI agents, stopping at benchmark processes."""
    children = {}
    roots = []
    for pid, (identity, _) in rows.items():
        parent, executable = identity[0], identity[-1]
        children.setdefault(parent, []).append(pid)
        if ("/ChatGPT.app/Contents/" in executable or "/Codex.app/Contents/" in executable
                or os.path.basename(executable) == "codex"):
            roots.append(pid)
    found = set()
    while roots:
        pid = roots.pop()
        if pid in found or pid in boundaries:
            continue
        found.add(pid)
        roots.extend(children.get(pid, ()))
    return found


def kernel():
    data = output("/usr/bin/top", "-l", "1", "-pid", "0", "-stats", "pid,time,command")
    values = re.findall(r"(?m)^\s*0\s+(\S+)\s+kernel_task\s*$", data)
    if len(values) != 1:
        raise ValueError("missing or ambiguous kernel_task")
    return cpu_seconds(values[0])


def host():
    # HOST_CPU_LOAD_INFO (mach/host_info.h). user, system, idle, nice.
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    port = lib.mach_host_self()
    ticks = (ctypes.c_uint32 * 4)()
    count = ctypes.c_uint32(4)
    try:
        if lib.host_statistics(port, 3, ticks, ctypes.byref(count)) or count.value != 4:
            raise ValueError("host_statistics failed")
        return list(ticks)
    finally:
        lib.mach_port_deallocate(ctypes.c_uint32.in_dll(lib, "mach_task_self_").value, port)


def snapshot(end=False):
    # Place the expensive protected-PID scan outside the process/host
    # boundaries at both ends. Each source divides by its own midpoint delta.
    result = {}
    def identity():
        result["boot"] = output("/usr/sbin/sysctl", "-n", "kern.bootsessionuuid").strip()
        result["cores"] = os.cpu_count()
    sources = (("kernel", kernel), ("ps", processes), ("host", host))
    if not end:
        identity()
    for key, read in (reversed(sources) if end else sources):
        result[key] = timed(read)
    if end:
        identity()
    return result


def interval(a, b, key, minimum):
    t0, width0, v0 = a[key]
    t1, width1, v1 = b[key]
    elapsed = t1 - t0
    if elapsed < minimum or max(width0, width1) > min(2, elapsed / 5):
        raise ValueError(f"{key}: invalid interval {elapsed:.3f}s or wide snapshot "
                         f"{width0:.3f}/{width1:.3f}s")
    return elapsed, v0, v1


def account(a, b, pid=None, app_seconds=None, work_seconds=None, minimum=9, harness_pids=(), details=False, expected_seconds=60):
    if not a["boot"] or a["boot"] != b["boot"] or not a["cores"] or a["cores"] != b["cores"]:
        raise ValueError("host identity or CPU capacity changed")
    cores = a["cores"]
    kh, k0, k1 = interval(a, b, "kernel", minimum)
    ph, p0, p1 = interval(a, b, "ps", minimum)
    hh, h0, h1 = interval(a, b, "host", minimum)
    if max(kh, ph, hh) - min(kh, ph, hh) > 1.5:
        raise ValueError("boundary clocks disagree")
    ticks = [(v - u) % (2**32) for u, v in zip(h0, h1)]
    # Darwin updates the aggregate in scheduler ticks. A wrap is legal,
    # a reset that implies billions of ticks in a minute is not.
    if not 0 < sum(ticks) <= hh * cores * 10000:
        raise ValueError(f"invalid host tick delta {ticks}")
    host_pct = 100 * cores * (sum(ticks) - ticks[2]) / sum(ticks)
    kernel_pct = 100 * (k1 - k0) / kh
    ws = [p for p, (identity, _) in p0.items() if os.path.basename(identity[-1]) == "WindowServer"]
    if len(ws) != 1:
        raise ValueError("WindowServer identity ambiguous or missing")
    same = {p for p in p0.keys() & p1.keys() if p0[p][0] == p1[p][0]}
    if ws[0] not in same or (pid is not None and pid not in same):
        raise ValueError("required process exited, changed image, or PID was reused")
    harness = set(harness_pids)
    if not harness <= same or harness.intersection((pid, ws[0], 0)):
        raise ValueError("invalid harness process identity or overlapping CPU exclusions")
    rates = {p: 100 * (p1[p][1] - p0[p][1]) / ph for p in same}
    system_pct = rates[ws[0]]
    if any(not 0 <= rate <= 100 * cores for rate in [*rates.values(), kernel_pct]):
        raise ValueError("negative or impossible per-PID CPU delta")
    app_pct = 0.0
    if pid is not None:
        if not (work_seconds is not None and work_seconds >= expected_seconds and
                abs(work_seconds - hh) <= 2 and app_seconds is not None and
                math.isfinite(app_seconds) and 0 < app_seconds <= work_seconds * cores):
            raise ValueError("missing, short, or mismatched application window")
        # ps has 10ms resolution. The boundary helper blocks the application
        # thread but other application threads can run between snapshots.
        if abs(rates[pid] * ph / 100 - app_seconds) > .05 + abs(ph - work_seconds) * cores:
            raise ValueError("per-PID CPU disagrees with process getrusage")
        app_pct = 100 * app_seconds / work_seconds
    harness_pct = sum(rates[p] for p in harness)
    boundaries = harness | {pid, ws[0], 0}
    codex = codex_processes(p0, boundaries) & codex_processes(p1, boundaries) & same
    codex_pct = sum(rates[p] for p in codex)
    background = host_pct - app_pct - system_pct - kernel_pct - harness_pct - codex_pct
    if not math.isfinite(background) or background < 0:
        raise ValueError(f"excluded CPU exceeds host busy: residual {background:.3f}%")
    others = sorted(((rate, p, p0[p][0][-1]) for p, rate in rates.items()
                     if p not in boundaries and p not in codex), reverse=True)
    # Short-lived tasks can contribute to the host residual while absent from
    # a process table. Persistent tasks give an independent lower bound.
    lower = sum(r[0] for r in others)
    # Quantization: kernel_task +/-1 second, ps +/-0.01 s per survivor.
    # Sample skew: up to half the endpoint scan widths at full host capacity.
    uncertainty = (100 / kh + sum(r[0] > 0 for r in others) / ph +
                   50 * cores * sum(s[k][1] for s in (a, b) for k in ("kernel", "ps")) / hh)
    if lower > background + uncertainty:
        raise ValueError(f"PID sum {lower:.2f}% exceeds host residual {background:.2f}%")
    diagnostic = {}
    if details:
        by_name = {}
        for rate, _, path in others:
            name = os.path.basename(path)
            by_name[name] = by_name.get(name, 0.0) + rate
        diagnostic = dict(top10=others[:10], background_by_name=by_name)
    return dict(**diagnostic, codex_pids=sorted(codex), codex_one_core_percent=codex_pct,
                harness_pids=sorted(harness), harness_one_core_percent=harness_pct,
                one_core_percent=background, window_server_one_core_percent=system_pct,
                kernel_task_one_core_percent=kernel_pct, host_one_core_percent=host_pct,
                app_one_core_percent=app_pct, elapsed_s=hh, kernel_elapsed_s=kh,
                ps_elapsed_s=ph, window_server_pid=ws[0], app_pid=pid, boot=a["boot"],
                observed_background_percent=lower, survivor_count=len(same),
                disappeared=len(p0.keys() - same), appeared=len(p1.keys() - same),
                top5=others[:5], kernel_resolution_s=1, accounting_tolerance_percent=uncertainty,
                raw=dict(kernel_cpu_s=[k0,k1], host_ticks=[h0,h1], ps_window_server_s=[
                    p0[ws[0]][1],p1[ws[0]][1]], window_server_identity=p0[ws[0]][0],
                    ps_app_s=[p0[pid][1],p1[pid][1]] if pid is not None else None,
                    app_identity=p0[pid][0] if pid is not None else None,
                    monotonic_s={k:[a[k][0],b[k][0]] for k in ("kernel","ps","host")}),
                boundary_widths_s=[[s[k][1] for k in ("kernel", "ps", "host")] for s in (a,b)])


def monitor(pid):
    harness = {os.getpid()}
    runner = os.environ.get("STAGE_P_RUNNER_PID")
    if runner is not None:
        parent = int(output("/bin/ps", "-p", str(pid), "-o", "ppid=").strip())
        if os.getppid() != pid or parent != int(runner):
            raise ValueError("benchmark runner is not the application parent")
        harness.add(parent)
    first = snapshot()
    print("READY", flush=True)
    message = sys.stdin.readline()
    if not message:
        return
    app, elapsed = map(float, message.split())
    last = snapshot(end=True)
    print(json.dumps(account(first, last, pid, app, elapsed, minimum=59, harness_pids=harness)))


if __name__ == "__main__":
    try:
        monitor(int(sys.argv[1]))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"invalid CPU sample: {error}")
