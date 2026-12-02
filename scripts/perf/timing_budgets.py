#!/usr/bin/env python3
"""Local P3b timing guard for the pinned headless Lab benchmark."""

from argparse import ArgumentParser
from collections import defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
from statistics import mean, median
import subprocess
import sys
import tempfile
import tomllib

from run_headless import freeze, percentile, summarize


ROOT = Path(__file__).resolve().parents[2]
BUDGET_FILE = ROOT / "perf/timing-budgets.toml"
METRICS = ("cpu_ms", "wall_p10_ms")
PAIRED_LIMIT_PERCENT = 3
REFERENCE_KEYS = {"system", "model", "chip", "host", "macos", "os_build", "toolchain",
                  "compiler", "power_source", "power_mode"}
TITLES = {
    "typing.immediate": "G5 and P4-3b borrowed text, warm editor frame",
    "typing.total": "G5-L9 and P4-3b borrowed text, warm editor plus worker completion",
    "newline-start": "P4-4 adopted cheap-first Enter, directly measured at this file position",
    "newline-middle": "P4-4 adopted cheap-first Enter, directly measured at this file position",
    "newline-end": "P4-4 adopted cheap-first Enter, directly measured at this file position",
    "block-close": "P4-3b closing a Rust block comment",
    "string-close": "P4-3b closing a Rust string",
    "scroll": "G5 and P5 pinned-toolchain headless list",
    "log": "G5 and P5 pinned-toolchain headless log append",
}
JOBS = (
    ("typing-warm", 2000, ("typing",)),
    ("typing-newline", 100, ("newline-start", "newline-middle", "newline-end")),
    ("typing-edit-matrix", 100, ("block-close", "string-close")),
    ("scroll", 2000, ("scroll",)),
    ("log", 2000, ("log",)),
)
WORKLOADS = {
    name if job in {"scroll", "log"} else f"{name}.{timer}"
    for job, _, names in JOBS
    for name in names
    for timer in ("immediate", "total")
}


def command(arguments):
    return subprocess.check_output(arguments, cwd=ROOT, text=True).strip()


def machine():
    system = platform.system()
    if system != "Darwin":
        return {"system": system}
    pin = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
    io = command(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"])
    uuid = re.search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', io)
    power = re.search(r"Now drawing from '([^']+)'", command(["/usr/bin/pmset", "-g", "batt"]))
    power_mode = re.search(r"(?m)^\s*(?:powermode|lowpowermode)\s+(\d+)",
                           command(["/usr/bin/pmset", "-g"]))
    if any(value is None for value in (uuid, power, power_mode)):
        raise ValueError("could not identify the reference host or active power state")
    try:
        compiler = command(["rustup", "run", pin, "rustc", "--version"])
    except (OSError, subprocess.CalledProcessError):
        compiler = "pinned compiler unavailable"
    return {
        "system": system,
        "model": command(["/usr/sbin/sysctl", "-n", "hw.model"]),
        "chip": command(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"]),
        "host": hashlib.sha256(("rustui-p3b:" + uuid[1]).encode()).hexdigest(),
        "macos": command(["/usr/bin/sw_vers", "-productVersion"]),
        "os_build": command(["/usr/bin/sw_vers", "-buildVersion"]),
        "toolchain": pin,
        "compiler": compiler,
        "power_source": power[1],
        "power_mode": power_mode[1],
    }


def validate_reference(reference):
    if (not isinstance(reference, dict) or reference.keys() != REFERENCE_KEYS
            or any(not isinstance(value, str) or not value for value in reference.values())
            or not re.fullmatch(r"[a-f0-9]{64}", reference["host"])):
        raise ValueError("incomplete reference-machine identity")


def differences(reference, observed):
    return [f"{key}: reference {value}, current {observed.get(key, 'unavailable')}"
            for key, value in reference.items() if observed.get(key) != value]


def timing(cpu_seconds, p10_ns):
    sample = {"cpu_ms": cpu_seconds * 1_000, "wall_p10_ms": p10_ns / 1_000_000}
    if any(not math.isfinite(value) or value <= 0 for value in sample.values()):
        raise ValueError(f"invalid timing sample {sample}")
    return sample


def parse(output, job, iterations, names):
    if job in {"scroll", "log"}:
        row = summarize(output, iterations, count=False)
        return {job: timing(row["cpu_s_per_op"]["median"], row["wall_ns"]["p10"])}
    warm = job == "typing-warm"
    marker = "HEADLESS_WARM_SAMPLE" if warm else "HEADLESS_EDIT_SAMPLE"
    batch = 200 if warm else 10
    rows = defaultdict(list)
    for line in output.splitlines():
        parts = line.split()
        if not parts or parts[0] != marker:
            continue
        _, first, index, iw, ic, tw, tc, requests, allocated = parts
        name = "typing" if warm else first
        if name not in names:
            continue
        position = len(rows[name])
        if int(index) != (position % batch if warm else position) + 1:
            raise ValueError(f"{job}/{name}: out-of-order sample {index}")
        if warm and int(first) != position // batch + 1:
            raise ValueError(f"{job}/{name}: out-of-order warm batch {first}")
        if (requests, allocated) != ("-", "-"):
            raise ValueError(f"{job}/{name}: counting allocator in timing run")
        sample = int(iw), float(ic), int(tw), float(tc)
        if (not 0 < sample[0] <= sample[2]
                or not all(map(math.isfinite, (sample[1], sample[3])))
                or not 0 <= sample[1] <= sample[3]):
            raise ValueError(f"{job}/{name}: invalid sample {sample}")
        rows[name].append(sample)

    result = {}
    for name in names:
        data = rows[name]
        if len(data) != iterations or iterations % batch:
            raise ValueError(f"{job}/{name}: expected {iterations} complete samples, got {len(data)}")
        for phase, index in (("immediate", 0), ("total", 2)):
            walls = [row[index] for row in data]
            costs = [row[index + 1] for row in data]
            cpu = median(mean(costs[i:i+batch]) for i in range(0, iterations, batch))
            result[f"{name}.{phase}"] = timing(cpu, percentile(walls, .10))
    return result


def control_changes(a, b):
    return {key: {metric: (b[key][metric] - values[metric]) / values[metric] * 100
                  for metric in METRICS}
            for key, values in a.items()}


def control_failures(changes):
    # Percent conversion can put an exactly 3% change just past the
    # inclusive boundary by a few floating-point representable values.
    epsilon = 32 * math.ulp(PAIRED_LIMIT_PERCENT)
    failures = {key: {metric: value for metric, value in values.items()
                      if abs(value) - PAIRED_LIMIT_PERCENT > epsilon}
                for key, values in changes.items()}
    return {key: values for key, values in failures.items() if values}


def midpoint(a, b):
    return {key: {metric: median((values[metric], b[key][metric])) for metric in METRICS}
            for key, values in a.items()}


def assessment(a, b, budgets):
    failures = control_failures(control_changes(a, b))
    if failures:
        return "INCONCLUSIVE", failures
    measured = midpoint(a, b)
    excess = {key: {metric: (value, budgets[key][metric]["limit"])
                    for metric, value in values.items()
                    if value > budgets[key][metric]["limit"]}
              for key, values in measured.items()}
    excess = {key: values for key, values in excess.items() if values}
    return ("REGRESSION", excess) if excess else ("PASS", {})


def make_budgets(pairs):
    selected = defaultdict(list)
    for a, b in pairs:
        failed = control_failures(control_changes(a, b))
        for key in a.keys() - failed.keys():
            selected[key].extend((a[key], b[key]))
    if missing := WORKLOADS - selected.keys():
        raise ValueError("no neutral calibration pair for " + ", ".join(sorted(missing)))
    budgets = {}
    for key, readings in sorted(selected.items()):
        budgets[key] = {}
        for metric in METRICS:
            values = [row[metric] for row in readings]
            base = median(values)
            spread = max(values) - min(values)
            # Round the allowance upward to the next microsecond.
            margin = math.ceil(spread * 2 * 1000) / 1000
            budgets[key][metric] = {
                "baseline": base, "aa_spread": spread, "margin": margin, "limit": base + margin,
            }
        budgets[key]["qualified_pairs"] = len(readings) // 2
    return budgets


def five_run_budgets(pairs, previous):
    """Each qualified launch contributes exactly one midpoint per metric."""
    if len(pairs) != 5:
        raise ValueError("calibration requires five complete, qualified runs")
    midpoints = []
    for a, b in pairs:
        if a.keys() != WORKLOADS or b.keys() != WORKLOADS:
            raise ValueError("incomplete calibration run")
        if control_failures(control_changes(a, b)):
            raise ValueError("unstable run cannot contribute to calibration")
        midpoints.append(midpoint(a, b))
    budgets = {}
    for key in sorted(WORKLOADS):
        budgets[key] = {"qualified_pairs": 5}
        for metric in METRICS:
            prior = previous[key][metric]
            values = [run[key][metric] for run in midpoints]
            low, high, center = min(values), max(values), median(values)
            floor = prior.get("aa_margin", prior["margin"])
            margin = max(floor, 1.5 * (high - low))
            budgets[key][metric] = dict(
                baseline=center, aa_spread=prior["aa_spread"], aa_margin=floor,
                run_min=low, run_max=high, margin=margin, limit=center + margin)
    return budgets


def calibration_launch(binary, reference, out):
    """Invoked in a separate interpreter for each complete A/A launch."""
    digest = freeze(binary)
    if differences(reference, machine()):
        raise ValueError("reference changed before the calibration run")
    a, b = capture_pair(binary)
    print_pair(a, b)
    if freeze(binary) != digest or differences(reference, machine()):
        raise ValueError("reference or executable changed during the calibration run")
    out.write_text(json.dumps({"binary": digest, "a": a, "b": b}, allow_nan=False))


def collect_five(binary, reference):
    digest = freeze(binary)
    pairs = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        identity = root / "reference.json"
        identity.write_text(json.dumps(reference))
        for slot in range(1, 6):
            for attempt in (1, 2):
                print(f"Calibration run {slot}/5, A/A attempt {attempt}/2", flush=True)
                result = root / f"{slot}-{attempt}.json"
                subprocess.run([sys.executable, __file__, "--calibration-launch",
                                str(binary), str(identity), str(result)], check=True)
                data = json.loads(result.read_text())
                if data["binary"] != digest:
                    raise ValueError("calibration binary identity changed")
                a, b = data["a"], data["b"]
                unstable = control_failures(control_changes(a, b))
                if not unstable:
                    pairs.append((a, b))
                    print(f"Calibration run {slot}, attempt {attempt}: QUALIFIED", flush=True)
                    break
                print(f"Calibration run {slot}, attempt {attempt}: UNQUALIFIED {unstable}", flush=True)
    return pairs


def write_budgets(path, reference, budgets):
    lines = ["# P3b reference calibration. All timing values are milliseconds per operation.",
             "# Margin = max(A/A-derived allowance, 1.5 × range of five qualified run midpoints).", "",
             "[reference]"]
    lines.extend(f"{key} = {json.dumps(value)}" for key, value in reference.items())
    for key, values in budgets.items():
        ticket = TITLES.get(key) or TITLES[key.rsplit(".", 1)[0]]
        lines.extend(("", f"# {ticket}.", f'[workload."{key}"]',
                      f"qualified_pairs = {values['qualified_pairs']}"))
        for metric in METRICS:
            fields = ", ".join(f"{name} = {value:.9f}" for name, value in values[metric].items())
            lines.append(f"{metric} = {{ {fields} }}")
    if path.exists():
        lines.extend(("", "# Previous calibration (historical reference only)"))
        lines.extend(("# " + line).rstrip() for line in path.read_text().splitlines())
    path.write_text("\n".join(lines) + "\n")


def validate_budgets(budgets):
    if not isinstance(budgets, dict) or budgets.keys() != WORKLOADS:
        raise ValueError("timing budget table and workload names differ")
    for key, workload in budgets.items():
        if (not isinstance(workload, dict) or type(workload.get("qualified_pairs")) is not int
                or workload["qualified_pairs"] < 1):
            raise ValueError(f"{key}: missing qualified calibration")
        for metric in METRICS:
            values = workload[metric]
            expected_fields = {"baseline", "aa_spread", "margin", "limit"}
            launch_fields = {"aa_margin", "run_min", "run_max"}
            if not isinstance(values, dict) or values.keys() not in (
                expected_fields, expected_fields | launch_fields
            ) or any(
                type(value) not in (int, float) or not math.isfinite(value) or value < 0
                for value in values.values()
            ):
                raise ValueError(f"{key} {metric}: invalid calibrated metrics")
            if (values["baseline"] <= 0
                    or not math.isclose(values["limit"], values["baseline"] + values["margin"],
                                        rel_tol=0, abs_tol=2e-9)
                    or values["margin"] < 2 * values["aa_spread"] - 2e-9):
                raise ValueError(f"{key} {metric}: limit differs from the calibration")
            if launch_fields <= values.keys():
                low, high = values["run_min"], values["run_max"]
                expected = max(values["aa_margin"], 1.5 * (high - low))
                if (workload["qualified_pairs"] != 5 or not 0 < low <= values["baseline"] <= high
                        or values["aa_margin"] < 2 * values["aa_spread"] - 2e-9
                        or not math.isclose(values["margin"], expected, rel_tol=0, abs_tol=3e-9)):
                    raise ValueError(f"{key} {metric}: inconsistent between-run calibration")


def build():
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("CARGO_PROFILE_RELEASE_", "CARGO_PROFILE_BENCH_"))
           and key not in {"RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS"}}
    command = (
        '. scripts/pinned-toolchain.sh && '
        'export PATH="$(dirname "$RUSTC"):$PATH" CARGO_TARGET_DIR="$HOME/.cache/rustui-target" && '
        'pinned_cargo bench --no-run -p rustui-lab --bench headless --features headless-bench '
        '--locked --offline --message-format=json-render-diagnostics'
    )
    output = subprocess.check_output(["bash", "-c", command], cwd=ROOT, env=env, text=True)
    executables = [row["executable"] for line in output.splitlines()
                   if (row := json.loads(line)).get("executable")
                   and row.get("target", {}).get("name") == "headless"]
    if len(executables) != 1:
        raise ValueError("Cargo did not identify exactly one plain headless bench")
    return Path(executables[0])


def capture_pair(binary, wanted=None):
    a, b = {}, {}
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("RUSTUI_", "GPUI_FAST_", "GPUI_VIEW_", "DYLD_"))}
    env.update(RUSTUI_G5_PROFILE="1", RUSTUI_DAMAGE="0", GPUI_FAST_NO_DISPLAY_SYNC="0")
    digest = freeze(binary)
    for job, count, names in JOBS:
        rows = {row for row in WORKLOADS if row.split(".")[0] in names}
        if wanted is not None and rows.isdisjoint(wanted):
            continue
        print(f"A/A {job}, {count} samples per arm", flush=True)
        for arm in (a, b):
            result = subprocess.run([binary, job, str(count)], cwd=ROOT, env=env,
                                    text=True, stdout=subprocess.PIPE, check=True)
            values = parse(result.stdout, job, count, names)
            arm.update({key: row for key, row in values.items() if wanted is None or key in wanted})
        if freeze(binary) != digest:
            raise ValueError("headless binary changed during A/A")
    expected = WORKLOADS if wanted is None else wanted
    if a.keys() != expected or b.keys() != expected:
        raise ValueError("incomplete timing workloads")
    return a, b


def print_pair(a, b):
    changes = control_changes(a, b)
    for key, values in midpoint(a, b).items():
        print(f"{key}  CPU {values['cpu_ms']:.4f} ms  "
              f"p10 wall {values['wall_p10_ms']:.4f} ms  "
              f"A/A {changes[key]['cpu_ms']:+.2f}% / {changes[key]['wall_p10_ms']:+.2f}%")


def run_gate(binary, reference, budgets):
    pending = set(budgets)
    for attempt in (1, 2):
        print(f"Identical-binary A/A attempt {attempt}/2", flush=True)
        a, b = capture_pair(binary, pending)
        print_pair(a, b)
        if changed := differences(reference, machine()):
            print("INCONCLUSIVE: machine configuration changed during the measurements")
            print("\n".join(changed))
            return 2
        unstable = control_failures(control_changes(a, b))
        qualified = pending - unstable.keys()
        outcome, excess = assessment({k: a[k] for k in qualified}, {k: b[k] for k in qualified}, budgets)
        for key, values in unstable.items():
            for metric, value in values.items():
                print(f"Attempt {attempt}: {key} {metric} A/A {value:+.2f}% outside ±{PAIRED_LIMIT_PERCENT}%")
        if outcome == "REGRESSION":
            for key, values in excess.items():
                for metric, (value, limit) in values.items():
                    print(f"{key} {metric}: measured {value:.4f} ms exceeds {limit:.4f} ms")
            print("REGRESSION")
            return 1
        if not unstable:
            print("PASS")
            return 0
        pending = set(unstable)
    print("INCONCLUSIVE: identical-binary A/A still unstable after one retry")
    return 2


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--calibrate", type=Path, help="measure five independently qualified launches and write their budgets")
    parser.add_argument("--calibration-launch", nargs=3, type=Path, help="internal: capture one full A/A run")
    args = parser.parse_args()
    try:
        if args.calibration_launch:
            binary, identity, out = args.calibration_launch
            calibration_launch(binary, json.loads(identity.read_text()), out)
            return 0
        observed = machine()
        if args.calibrate:
            if observed.get("system") != "Darwin" or not observed.get("compiler", "").startswith("rustc "):
                raise ValueError("calibration needs the pinned macOS toolchain")
        else:
            config = tomllib.loads(BUDGET_FILE.read_text())
            validate_reference(config["reference"])
            if different := differences(config["reference"], observed):
                print("uncalibrated")
                print("\n".join(different))
                return 0
            budgets = config["workload"]
            validate_budgets(budgets)

        binary = build()
        print(f"Plain release binary SHA-256 {freeze(binary)}", flush=True)
        if not args.calibrate:
            return run_gate(binary, observed, budgets)
        config = tomllib.loads(BUDGET_FILE.read_text())
        validate_reference(config["reference"])
        validate_budgets(config["workload"])
        pairs = collect_five(binary, observed)
        if len(pairs) != 5:
            print(f"INCONCLUSIVE: {len(pairs)} of 5 calibration runs qualified; ceilings not written")
            return 2
        if differences(config["reference"], observed):
            # Preserve the initial two-pair A/A floor on a newly calibrated host.
            floors = make_budgets(pairs[:2])
        else:
            floors = config["workload"]
        write_budgets(args.calibrate, observed, five_run_budgets(pairs, floors))
        return 0
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"INVALID: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
