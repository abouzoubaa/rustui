#!/usr/bin/env python3
"""For CPU-only Lab paths. Keep allocator counts separate from scored timings."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess

PATHS = ("typing", "highlight", "scroll", "log")
BATCH = 100
MIN_ITERATIONS = 2000


def percentile(values, fraction):
    return sorted(values)[math.ceil(len(values) * fraction) - 1]


def summarize(output, iterations, *, count):
    samples, batches = [], []
    for line in output.splitlines():
        fields = line.split()
        if fields and fields[0] == "HEADLESS_SAMPLE":
            _, wall, allocations, bytes_requested = fields
            costs = (int(allocations), int(bytes_requested)) if count else None
            if not count and (allocations, bytes_requested) != ("-", "-"):
                raise ValueError("the timed binary has a counting allocator")
            samples.append((int(wall), costs))
        if fields and fields[0] == "HEADLESS_BATCH":
            _, index, user, system = fields
            times = float(user), float(system)
            if int(index) != len(batches) + 1 or any(not math.isfinite(t) or t < 0 for t in times):
                raise ValueError("invalid or out-of-order process CPU batch")
            batches.append(times)
    if len(samples) != iterations or len(batches) != iterations // BATCH:
        raise ValueError("missing wall samples or CPU batches")
    if any(wall <= 0 or (costs is not None and min(costs) < 0) for wall, costs in samples):
        raise ValueError("invalid iteration measurements")
    walls = [wall for wall, _ in samples]
    cpu = [(user + system) / BATCH for user, system in batches]
    result = {
        "iterations": iterations,
        "wall_ns": dict(min=min(walls), p10=percentile(walls, .10),
                        median=statistics.median(walls), p95=percentile(walls, .95)),
        "cpu_s_per_op": dict(batches=cpu, median=statistics.median(cpu)),
    }
    if count:
        counts, sizes = zip(*(costs for _, costs in samples))
        result["allocations"] = dict(min=min(counts), median=statistics.median(counts), max=max(counts))
        result["bytes_requested"] = dict(min=min(sizes), median=statistics.median(sizes), max=max(sizes))
    return result


def change(before, after):
    pairs = ((before["cpu_s_per_op"]["median"], after["cpu_s_per_op"]["median"]),
             (before["wall_ns"]["p10"], after["wall_ns"]["p10"]))
    if any(a <= 0 or b <= 0 or not math.isfinite(a) or not math.isfinite(b)
           for a, b in pairs):
        raise ValueError("invalid comparison denominators")
    return tuple(100 * (b - a) / a for a, b in pairs)


def control_neutral(changes):
    return len(changes) == 2 and all(-3 <= value <= 3 for value in changes)


def verdict(runs):
    if len(runs) != 3 or any(len(run) != 2 or not all(map(math.isfinite, run)) for run in runs):
        return "INCONCLUSIVE"
    if all(value <= -3 for run in runs for value in run):
        return "GAIN"
    if all(-3 <= value <= 3 for run in runs for value in run):
        return "NEUTRAL"
    if all(value > 3 for run in runs for value in run):
        return "REGRESSION"
    return "INCONCLUSIVE"


def freeze(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def capture(binary, path, iterations, env, folder, *, count=False):
    folder.mkdir()
    proc = subprocess.run([binary, path, str(iterations)], env=env, capture_output=True, text=True)
    (folder / "samples.log").write_text(proc.stdout)
    (folder / "stderr.log").write_text(proc.stderr)
    if proc.returncode:
        raise RuntimeError(f"headless {path} exited {proc.returncode}: {folder}")
    result = summarize(proc.stdout, iterations, count=count)
    (folder / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--b", type=Path)
    parser.add_argument("--counter-a", type=Path)
    parser.add_argument("--counter-b", type=Path)
    parser.add_argument("--b-switch", help="enable one opt-in switch in arm B")
    parser.add_argument("--path", action="append", choices=PATHS)
    parser.add_argument("--iterations", type=int, default=MIN_ITERATIONS)
    args = parser.parse_args()
    if args.iterations < MIN_ITERATIONS or args.iterations % BATCH:
        parser.error("at least 2,000 iterations, in batches of 100")
    if args.b_switch and (not args.b_switch.startswith(("RUSTUI_", "GPUI_FAST_"))
                          or args.b_switch in ("RUSTUI_G5_PROFILE", "RUSTUI_DAMAGE",
                                               "GPUI_FAST_NO_DISPLAY_SYNC", "RUSTUI_P2_COUNTERS")):
        parser.error("arm B must preserve the fixed benchmark configuration")
    plain_a = args.a.resolve()
    plain_b = args.b.resolve() if args.b else plain_a
    count_a = args.counter_a.resolve() if args.counter_a else None
    count_b = args.counter_b.resolve() if args.counter_b else None
    comparing = args.b is not None or args.b_switch is not None
    if count_b and not comparing:
        parser.error("a B counter requires a B comparison")
    hashes = {path: freeze(path) for path in (plain_a, plain_b, count_a, count_b) if path is not None}
    fixed = {"RUSTUI_G5_PROFILE": "1", "RUSTUI_DAMAGE": "0", "GPUI_FAST_NO_DISPLAY_SYNC": "0"}
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("RUSTUI_", "GPUI_FAST_", "GPUI_VIEW_", "DYLD_"))}
    env.update(fixed)
    env_b = dict(env)
    if args.b_switch:
        env[args.b_switch] = "0"
        env_b[args.b_switch] = "1"
    args.out.mkdir()
    (args.out / "config.json").write_text(json.dumps({
        "sha256": {str(path): digest for path, digest in hashes.items()},
        "settings": fixed,
        "switch": args.b_switch,
    }, indent=2) + "\n")
    results = {}
    for path in args.path or PATHS:
        root = args.out / path
        root.mkdir()
        def run(binary, name, environment, *, count=False):
            return capture(binary, path, args.iterations, environment, root / name, count=count)

        first = run(plain_a, "aa-1", env)
        second = run(plain_a, "aa-2", env)
        control = change(first, second)
        row = {"control_changes_pct": control, "control": "NEUTRAL" if control_neutral(control) else "INCONCLUSIVE"}
        results[path] = row
        if count_a is not None:
            row["count_a"] = run(count_a, "counts-a", env, count=True)
        if comparing and control_neutral(control):
            runs = []
            for i, order in enumerate(("AB", "BA", "AB"), 1):
                arms = {label: run(plain_a if label == "A" else plain_b, f"ab-{i}-{label}",
                                   env if label == "A" else env_b) for label in order}
                runs.append(change(arms["A"], arms["B"]))
            row.update(changes_pct=runs, verdict=verdict(runs))
            if count_b is not None:
                row["count_b"] = run(count_b, "counts-b", env_b, count=True)
        (args.out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
        print(path, row["control"], row.get("verdict", "A/B not run"), flush=True)
    if any(freeze(path) != digest for path, digest in hashes.items()):
        raise ValueError("benchmark executable changed during the run")


if __name__ == "__main__":
    main()
