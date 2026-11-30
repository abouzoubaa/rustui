"""Decode measured-process proc_pid_rusage boundaries emitted by the native driver."""
import os


def block_counters(lines, pid, ticks, seconds_per_tick, operations, cpu_seconds):
    records = [line.split()[1:] for line in lines if line.startswith("P23_HW ")]
    if len(records) != 2 or operations <= 0:
        raise ValueError("proc_pid_rusage needs two boundaries and a positive operation count")
    boundaries = []
    for index, fields in enumerate(records):
        seq, owner, start, stop, flavor, error, v6_error, instructions, cycles, energy = map(int, fields)
        if error:
            raise RuntimeError(f"proc_pid_rusage V{flavor} for PID {owner} failed: {os.strerror(error)}")
        if seq != index or owner != pid or flavor not in (4, 6):
            raise ValueError("proc_pid_rusage boundary, PID or version mismatch")
        if stop < start or max(abs(start-ticks[index]), abs(stop-ticks[index])) * seconds_per_tick > .020:
            raise ValueError("proc_pid_rusage boundary outside 20 ms clock tolerance")
        if min(instructions, cycles) <= 0 or energy < 0:
            raise ValueError("invalid or unavailable proc_pid_rusage counter")
        boundaries.append(dict(pid=owner, start=start, stop=stop, flavor=flavor, v6_errno=v6_error,
                               instructions=instructions, cycles=cycles, energy_nj=energy if flavor == 6 else None))
    first, last = boundaries
    if first["flavor"] != last["flavor"]:
        raise ValueError("proc_pid_rusage version changed during capture")
    totals = {name: last[name] - first[name] for name in ("instructions", "cycles")}
    if totals["instructions"] <= 0 or totals["cycles"] <= 0:
        raise ValueError("proc_pid_rusage instructions or cycles unavailable or non-increasing")
    if first["flavor"] == 4:
        energy_status = f"unavailable: V6 unsupported (errno {first['v6_errno']}); used V4"
    elif first["energy_nj"] == last["energy_nj"] == 0:
        energy_status = "unavailable: both V6 energy counters were zero"
    elif last["energy_nj"] <= first["energy_nj"]:
        raise ValueError("non-increasing proc_pid_rusage energy counter")
    else:
        energy_status = "available"
    totals["energy_nj"] = last["energy_nj"] - first["energy_nj"] if energy_status == "available" else None
    per_op = {key: value / operations if value is not None else None for key, value in totals.items()}
    per_op["cpu_s"] = cpu_seconds / operations
    return dict(boundaries=boundaries, operations=operations, totals=totals, per_op=per_op,
                energy_status=energy_status)
