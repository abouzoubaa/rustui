#!/usr/bin/env python3
"""Run each work budget in an isolated process with a fixed test configuration."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
TEST = "g0::budgets::scripted_work_counts"
TYPING = (200, "frames frame_min frame_max views layout_nodes layout_leaves layout_dirty prepaints injections_full highlight_full allocations allocated_bytes")
WORKLOADS = {
    "typing": TYPING,
    "typing_copy_text": TYPING,
    "idle": (20, "frames frame_min frame_max views"),
    "hover": (100, "rows"),
    "scroll_off": (200, "frames frame_min frame_max primitives primitive_max backwards"),
    "scroll_on": (200, "frames frame_min frame_max primitives primitive_max backwards"),
    "drag_off": (300, "frames frame_min frame_max primitives primitive_max backwards"),
    "drag_on": (300, "frames frame_min frame_max primitives primitive_max backwards"),
    "log": (100, "rows"),
}


def violations(workload, budgets, measurements):
    errors = []
    if budgets.keys() != measurements.keys():
        raise ValueError(f"{workload}: metric mismatch between stored budgets and measured work")
    for metric, baseline in budgets.items():
        maximum = metric in {"allocations", "allocated_bytes"}
        limit = baseline * 115 // 100 if maximum else baseline
        value = measurements[metric]
        if (maximum and value > limit) or (not maximum and value != limit):
            errors.append(f"{workload}: {metric}, budget {'≤ ' if maximum else ''}{limit}, measured {value}")
    return errors


def capture(binary, workload, operations, fields, extra=False):
    mode = workload.endswith("_on")
    scene = workload.split("_")[0]
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("RUSTUI_", "GPUI_FAST_", "GPUI_VIEW_"))}
    env.update(RUSTUI_P2_COUNTERS="1", GPUI_FAST_REFRESH_SLOT_COALESCE=str(int(mode)),
               RUSTUI_P3_WORKLOAD=scene)
    if workload == "typing_copy_text":
        env["RUSTUI_P4_EDITOR_BORROW_TEXT"] = "0"
    if extra:
        env["RUSTUI_P3_EXTRA_WORK"] = "1"
    result = subprocess.run([binary, "--exact", TEST, "--ignored", "--nocapture"], env=env,
                            capture_output=True, text=True, timeout=180)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    rows = re.findall(r"^P3A (\w+) (\w+) (\d+)$", result.stdout, flags=re.M)
    label = "typing" if workload == "typing_copy_text" else workload
    measured = {key: int(value) for name, key, value in rows if name == label}
    if len(rows) != len(measured) or measured.pop("steps", None) != operations:
        raise ValueError(f"{workload}: incomplete or duplicated capture\n{result.stdout}")
    if measured.keys() != set(fields.split()):
        raise ValueError(f"{workload}: unexpected measurements {measured}")
    return measured


def prepare_allocator_sources(out, vendor=None):
    """Fill the two Git-ignored upstream lockfiles required by Cargo offline."""
    vendor = ROOT / "vendor" if vendor is None else vendor
    fixtures = ROOT / "perf" / "allocator-fixtures"
    out.mkdir(parents=True, exist_ok=True)
    for package in sorted(vendor.iterdir()):
        if not (package / ".cargo-checksum.json").is_file():
            continue
        destination = out / package.name
        fixture = fixtures / package.name / "Cargo.lock"
        if fixture.is_file():
            checksum = json.loads((package / ".cargo-checksum.json").read_bytes())
            if hashlib.sha256(fixture.read_bytes()).hexdigest() != checksum["files"]["Cargo.lock"]:
                raise ValueError(f"{fixture} differs from the existing vendor checksum")
            destination.mkdir(exist_ok=True)
            for source in package.iterdir():
                link = destination / source.name
                if source.name != "Cargo.lock" and not link.exists() and not link.is_symlink():
                    link.symlink_to(source)
            shutil.copyfile(fixture, destination / "Cargo.lock")
        elif not destination.is_symlink():
            destination.symlink_to(package, target_is_directory=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-allocator-sources", type=Path)
    parser.add_argument("test_binary", type=Path, nargs="?")
    parser.add_argument("--cargo-artifacts", action="store_true", help="read the Lab test binary from Cargo JSON on stdin")
    parser.add_argument("--observe", action="store_true", help="print baseline candidates without updating the budgets")
    args = parser.parse_args()
    if args.prepare_allocator_sources is not None:
        prepare_allocator_sources(args.prepare_allocator_sources.resolve())
        return 0
    if args.cargo_artifacts == (args.test_binary is not None):
        parser.error("provide either the test binary or --cargo-artifacts")
    if args.cargo_artifacts:
        artifacts = (json.loads(line) for line in sys.stdin)
        candidates = [Path(row["executable"]) for row in artifacts
                      if row["reason"] == "compiler-artifact" and row.get("executable")
                      and row["target"]["name"] == "rustui_lab" and row["profile"]["test"]]
        if len(candidates) != 1:
            raise ValueError(f"expected one Lab test executable, found {len(candidates)}")
        binary, = candidates
    else:
        binary = args.test_binary.resolve()
    if not args.observe:
        with (ROOT / "perf/budgets.toml").open("rb") as stream:
            budgets = tomllib.load(stream)
        if budgets.keys() != WORKLOADS.keys():
            raise ValueError("budget workloads do not match the fixtures")
    errors = []
    for workload, (operations, fields) in WORKLOADS.items():
        measured = capture(binary, workload, operations, fields)
        print(f"{workload}: {measured}", flush=True)
        if not args.observe:
            errors += violations(workload, budgets[workload], measured)
            over_budget = violations(workload, budgets[workload], capture(binary, workload, operations, fields, extra=True))
            if not over_budget:
                errors.append(f"{workload}: an additional scripted operation bypassed the work budget")
            else:
                print(f"expected rejection: {over_budget[0]}", flush=True)
            # Prove the stored comparison fails for every metric, including
            # any zero limit and both tolerated allocation limits.
            for metric, baseline in budgets[workload].items():
                bound = baseline * 115 // 100 if metric in {"allocations", "allocated_bytes"} else baseline
                forced = dict(budgets[workload], **{metric: bound + 1})
                if len(violations(workload, budgets[workload], forced)) != 1:
                    errors.append(f"{workload}: {metric} accepted extra work")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
