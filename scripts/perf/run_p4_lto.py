#!/usr/bin/env python3
"""Run the bounded Stage P build-setting comparison with the shared short-block rules."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
from statistics import median

from paired_blocks import BLOCK_SECONDS, paired_blocks
from run_p2_refresh_slots import capture, write
from run_relative import LoadError, displays, load_rule, thermal

SCENES = ("typing", "scroll", "drag", "log", "idle")
FILES = ("lab", "libG5Native.dylib", "p2-motion-feeder")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_binaries(tools):
    initial = {}
    for label, folder in tools.items():
        hashes = json.loads((folder / "frozen.json").read_text())["sha256"]
        if set(hashes) != set(FILES) or any(digest(folder / f) != hashes[f] for f in FILES):
            raise ValueError(f"the frozen {label} artifacts changed")
        initial[label] = hashes
    shared_library = tools["A"].parent / "native" / "libG5Native.dylib"
    if tools["A"].parent != tools["B"].parent or digest(shared_library) != initial["A"]["libG5Native.dylib"]:
        raise ValueError("the linked native input library changed")
    for shared in FILES[1:]:
        if initial["A"][shared] != initial["B"][shared]:
            raise ValueError(f"the binaries use different native helpers: {shared}")


def first_latency(arm):
    if arm.get("metal"):
        return arm["metal"]["input_to_metal_ms"]
    return arm.get("latency_ms")


def metrics(arm):
    hardware = arm["hardware"]["per_op"]
    latency = first_latency(arm)
    total = arm["hardware"]["totals"]
    return {
        "cpu_s_s": arm["cpu_s_s"],
        "cpu_ms_per_build": arm["cpu_ms_per_build"],
        "instructions_per_op": hardware["instructions"],
        "cycles_per_op": hardware["cycles"],
        "energy_nj_per_op": hardware["energy_nj"],
        "energy_j_s": None if total["energy_nj"] is None else total["energy_nj"] / arm["elapsed_s"] / 1e9,
        "latency_median_ms": None if latency is None else latency["median"],
        "latency_p95_ms": None if latency is None else latency["p95"],
        "latency_samples": arm.get("latency_samples", arm.get("metal", {}).get("changed")),
    }


def block(tools, out, scene, label, control, keys, deadline):
    if time.monotonic() + BLOCK_SECONDS + 12 > deadline:
        raise TimeoutError("P4-1 measurement timebox")
    result = capture(tools["A" if control else label], out, scene, "regular", label, BLOCK_SECONDS,
                     observer=False, build_setting=True, key_script=keys if scene == "typing" else None)
    if scene in ("scroll", "drag") and result["input_posts"] != 120 * BLOCK_SECONDS:
        raise ValueError("motion input schedule was incomplete")
    return result


def compare(tools, out, scene, control, keys, deadline):
    out.mkdir()
    for label in "A" if control else "AB":
        block(tools, out / f"warmup-{label}", scene, label, control, keys, deadline)
    accepted = {}

    def measure(slot, order, attempt):
        folder = out / f"slot-{slot:02d}-try-{attempt}"
        folder.mkdir()
        rec = {"slot": slot, "order": order, "attempt": attempt, "thermal": {}}
        arms, reasons = {}, []
        for label in order:
            try:
                rec["thermal"][label] = [thermal()]
                arm = block(tools, folder / label, scene, label, control, keys, deadline)
                arms[label] = arm
                rec["thermal"][label].append(thermal())
                for key in ("clock_error", "accounting_error"):
                    if key in arm:
                        reasons.append(f"{label}: {arm[key]}")
            except LoadError as exc:
                reasons.append(f"{label}: {exc}")
        if not reasons:
            before, after = (arms[label] for label in "AB")
            if before["common_sha256"] != after["common_sha256"]:
                raise ValueError("arm configuration differs")
            rec["background_pct"] = [a["load"]["one_core_percent"] for a in (before, after)]
            try:
                load_rule(*rec["background_pct"])
            except LoadError as exc:
                reasons.append(str(exc))
        if reasons:
            rec["rejected"] = reasons
        else:
            rec["metrics"] = {label: metrics(arms[label]) for label in "AB"}
            old, new = [rec["metrics"][label]["cpu_s_s"] for label in "AB"]
            rec["change_pct"] = (new - old) / old * 100
            accepted[slot] = rec
        write(folder / "pair.json", rec)
        print(scene, out.name, folder.name, reasons or f"{rec['change_pct']:+.4f}%", flush=True)
        return rec.get("change_pct")

    result = paired_blocks(measure, control=control)
    result["pairs"] = [accepted[i] for i in result["qualified_slots"]]
    result["arm_medians"] = {}
    for label in "AB":
        rows = [p["metrics"][label] for p in result["pairs"]]
        result["arm_medians"][label] = {
            k: median(values) if (values := [r[k] for r in rows if r[k] is not None]) else None
            for k in (rows[0] if rows else ())
        }
    write(out / "summary.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--minutes", type=float, default=120)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    tools = {"A": args.a.resolve(), "B": args.b.resolve()}
    verify_binaries(tools)
    schedule = [subprocess.check_output([path / "lab", "--p4-key-script"]) for path in tools.values()]
    if schedule[0] != schedule[1]:
        raise ValueError("the frozen binaries produced different key sequences")
    keys = list(map(int, schedule[0].splitlines()))
    out = args.out.resolve()
    out.mkdir()
    display = displays()
    write(out / "display.json", display)
    if args.smoke:
        for scene in SCENES:
            capture(tools["A"], out / scene, scene, "regular", "A", 3, observer=False,
                    build_setting=True, key_script=keys if scene == "typing" else None)
        return 0
    deadline = time.monotonic() + args.minutes * 60
    summary = {}
    for scene in SCENES:
        try:
            if displays() != display:
                raise ValueError("display mode changed")
            control = compare(tools, out / f"{scene}-AA", scene, True, keys, deadline)
            summary[scene] = {"control": control["verdict"], "qualified_control": len(control["qualified_slots"])}
            if control["verdict"] == "NEUTRAL":
                result = compare(tools, out / f"{scene}-AB", scene, False, keys, deadline)
                summary[scene]["verdict"] = result["verdict"]
            else:
                summary[scene]["verdict"] = "INCONCLUSIVE"
            if displays() != display:
                raise ValueError("display mode changed")
        finally:
            write(out / "summary.json", summary)
    verify_binaries(tools)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
