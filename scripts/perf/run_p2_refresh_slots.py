#!/usr/bin/env python3
"""Measure synchronized Lab drawables; run the screen correctness oracle separately."""
import argparse
import ctypes
import hashlib
import json
import os
import struct
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path
from statistics import median

from paired_blocks import BLOCK_SECONDS, paired_blocks
from p23_counters import block_counters
from p23_metal import ClockMismatch, metal_motion
from relative_cpu import account, snapshot
from run_p2_motion import distribution, summarize
from run_relative import BALANCE, CEILING, LoadError, load_rule, preflight, thermal


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def sleep_to(tick, scale):
    read_ticks = mach_clock()
    time.sleep(max(0, (tick - read_ticks()) * scale))


@cache
def mach_clock():
    clock = ctypes.CDLL("/usr/lib/libSystem.B.dylib").mach_absolute_time
    clock.restype = ctypes.c_uint64
    return clock


def screen_input(folder, header):
    raw = (folder / "inputs.bin").read_bytes()
    rows = []
    last = 0
    for line in (folder / "pixels.log").read_text().splitlines():
        fields = line.split()
        if len(fields) != 5 or not fields[0].isdigit():
            continue
        stamp, seq = map(int, fields[:2])
        if fields[4] != "ok" or not header[4] <= stamp < header[5] or seq <= 0 or last == seq:
            continue
        last = seq
        posted = struct.unpack_from("<Q", raw, (12 + seq * 5 + 1) * 8)[0]
        if not posted or stamp < posted:
            raise ValueError(f"invalid screen/input join at frame {stamp}, input {seq}")
        rows.append((stamp - posted) * header[2] / header[3] / 1e6)
    if not rows:
        raise ValueError("no screen changes with a native input timestamp")
    return distribution(rows)


def motion_feeder(lines, begin, end, app_pid, executable):
    pids = [int(line.split()[1]) for line in lines if line.startswith("P2_FEEDER ")]
    if len(pids) != 1 or pids[0] == app_pid:
        raise ValueError("missing or ambiguous external motion feeder")
    pid = pids[0]
    snapshots = [s["ps"][2].get(pid) for s in (begin, end)]
    if any(row is None for row in snapshots):
        raise ValueError("motion feeder missing at a process boundary")
    (identity, cpu_start), (last_identity, cpu_end) = snapshots
    if (identity != last_identity or identity[0] != app_pid
            or Path(identity[-1]).resolve() != executable.resolve() or cpu_end < cpu_start):
        raise ValueError("invalid motion feeder identity or CPU boundaries")
    return {"pid": pid, "cpu_s": cpu_end - cpu_start}


def capture(tools, folder, scene, driver, arm, seconds, legacy=False, observer=True, build_setting=False, key_script=None):
    folder.mkdir()
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("RUSTUI_", "GPUI_FAST_", "DYLD_INSERT_"))}
    env.update(RUSTUI_P2_MOTION_DIR=str(folder), RUSTUI_P2_DRIVER=driver,
               RUSTUI_P2_SCENE=scene, RUSTUI_P2_SECONDS=str(seconds),
               RUSTUI_L1_NATIVE="1", RUSTUI_FRAME_LOG="buffered", RUSTUI_LATENCY_BREAKDOWN="1",
               RUSTUI_G5_PROFILE="1", RUSTUI_DAMAGE="0", GPUI_FAST_NO_DISPLAY_SYNC="0",
               RUSTUI_P23_MEASURE="1", GPUI_FAST_REFRESH_SLOT_COALESCE=str(int(arm == "B" and not build_setting)),
               RUSTUI_P2_DISABLE_COALESCE=str(int(arm == "C")))
    hardware = seconds == BLOCK_SECONDS and not observer
    if hardware:
        env["RUSTUI_P23_INSTRUCTIONS"] = "1"
    if build_setting and scene in ("typing", "log"):
        env["RUSTUI_G0_LATENCY"] = "1"
    if scene == "idle":
        # Also activates the existing focused-field fixture for both idle arms.
        env["RUSTUI_P2_1_SCK_DIR"] = str(folder)
    if legacy:
        env["GPUI_FAST_FORCE_LEGACY_LINK"] = "1"
    config = {k: v for k, v in env.items() if k.startswith(("RUSTUI_", "GPUI_FAST_"))}
    write(folder / "config.json", config)
    # The output path and experimental treatment are the only expected differences.
    paths = {"RUSTUI_P2_MOTION_DIR", "RUSTUI_P2_1_SCK_DIR"}
    if not build_setting:
        paths.update(("GPUI_FAST_REFRESH_SLOT_COALESCE", "RUSTUI_P2_DISABLE_COALESCE"))
    common = {k: v for k, v in config.items() if k not in paths}
    def digest(values):
        return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()

    with (folder / "pixels.log").open("w") as pixels, (folder / "app.log").open("w") as log, ThreadPoolExecutor(max_workers=1) as runner:
        if observer:
            obs = subprocess.Popen([tools / "pixels", folder], env=env, stdout=pixels, stderr=pixels)
        else:
            obs = None
            (folder / "ready").touch()
        try:
            app = subprocess.Popen([tools / "lab", "--g0-scene", scene], env=env, stdout=log, stderr=log)
            try:
                ready = time.monotonic() + 35
                while True:
                    sample = folder / "inputs.bin"
                    if sample.exists():
                        with sample.open("rb") as f:
                            data = f.read(96)
                        if len(data) == 96:
                            header = struct.unpack("<12Q", data)
                            if header[5] > header[4] > 0:
                                break
                    if time.monotonic() > ready or app.poll() is not None or (obs and obs.poll() is not None):
                        raise RuntimeError(f"native clock or SCK failed to start: {folder}")
                    time.sleep(0.04)
                if header[0] != 0x503232 or header[1] != app.pid or header[7] != 120 or header[11] != 2:
                    raise ValueError(f"unexpected process/display configuration {header}")
                scale = header[2] / header[3] / 1e9
                typing = None
                if scene == "typing" and key_script is not None:
                    from p4_keys import post_keys
                    typing = runner.submit(post_keys, app.pid, key_script[:seconds * 10], header[4], scale)
                if build_setting and scene == "log":
                    from p4_keys import publish_log_appends
                    typing = runner.submit(publish_log_appends, folder / "inputs.bin", seconds * 10, header[4], scale)
                sleep_to(header[4] - int(.35 / scale), scale)
                if seconds in (BLOCK_SECONDS, 60):
                    begin = snapshot()
                sleep_to(header[5], scale)
                if seconds in (BLOCK_SECONDS, 60):
                    end = snapshot(end=True)
                external_events = typing.result(timeout=3) if typing is not None else None
                (folder / "sampled").touch()
                if app.wait(timeout=20):
                    raise RuntimeError(f"Lab exited unsuccessfully: {folder}")
            finally:
                if app.poll() is None:
                    app.kill()
                    app.wait()
        finally:
            if obs is not None:
                (folder / "stop").touch()
                try:
                    if obs.wait(timeout=10):
                        raise RuntimeError(f"SCK observer failed: {folder}")
                except subprocess.TimeoutExpired:
                    obs.kill()
                    obs.wait()
                    raise
    result = {"observer":observer}
    if observer and scene != "idle":
        result.update(summarize(folder))
        result["input_to_sck_ms"] = screen_input(folder, header)
    if scene == "idle":
        ledger = (folder / "inputs.bin").read_bytes()
        if struct.unpack_from("<Q", ledger, 6*8)[0]:
            raise ValueError("unexpected native input in idle capture")
        if observer and "STATUS 0 " not in (folder / "pixels.log").read_text():
            raise ValueError("idle observer did not receive any complete measured frames")
    lines = (folder / "app.log").read_text().splitlines()
    expected = "false" if arm == "C" else "true"
    if f"P2_CONFIG profile=true coalesce={expected} viewport=1200x800@2" not in lines:
        raise ValueError("effective Lab configuration mismatch")
    phase = any("p23_refresh_phase" in line for line in lines)
    unsupported = any("GPUI_FAST_REFRESH_SLOT_COALESCE unsupported" in line for line in lines)
    if phase != (arm == "B" and not legacy and not build_setting) or unsupported != legacy:
        raise ValueError(f"unexpected phase source: phase={phase}, unsupported={unsupported}")
    events = []
    counts = Counter()
    for line in lines:
        if line.startswith("RUSTUI_PX4_LOG "):
            event = json.loads(line.split(" ", 1)[1])
            events.append(event)
            if header[4] <= event.get("mach", -1) < header[5]:
                counts[event["event"]] += 1
    sync = [e["values"][1] for e in events if e.get("kind") == "metal_layer"]
    if not sync or any(value != 1 for value in sync):
        raise ValueError("Metal display sync was not continuously enabled")
    if not counts["draw"] or not counts["attempt"]:
        raise ValueError("missing timed draws/present attempts")
    if scene in ("drag", "scroll"):
        ledger = (folder / "inputs.bin").read_bytes()
        result["input_posts"] = struct.unpack_from("<12Q", ledger)[6]
        try:
            result["metal"] = metal_motion(events, ledger, scene)
        except ClockMismatch as error:
            if observer or seconds != BLOCK_SECONDS:
                raise
            result["clock_error"] = str(error)
    marks = [line.split() for line in lines if line.startswith("P23_CPU ")]
    if len(marks) != 1:
        raise ValueError("missing process CPU boundaries")
    _, start, stop, user, system = marks[0]
    offsets = [(int(t) - h) * scale for t, h in zip((start, stop), header[4:6])]
    if max(map(abs, offsets)) > .020:
        raise ValueError(f"CPU boundary skew {offsets}")
    cpu = float(user) + float(system)
    elapsed = (int(stop) - int(start)) * scale if build_setting else seconds
    if not elapsed > 0:
        raise ValueError("invalid process CPU interval")
    if build_setting:
        from p4_keys import latency_metrics
        if scene in ("typing", "log"):
            result.update(latency_metrics(lines, scene, seconds, header, scale, distribution,
                                          external_events, (int(start), int(stop))))
        elif scene == "idle":
            # Cadence is measured independently of input in the focused idle scene.
            result["input_posts"] = counts["committed"]
        result["cpu_ms_per_build"] = 1000 * cpu / counts["draw"]
    if hardware:
        result["hardware"] = block_counters(lines, app.pid, header[4:6], scale, result["input_posts"], cpu)
        if result["hardware"]["energy_status"] != "available":
            print(folder.name, result["hardware"]["energy_status"], flush=True)
    result.update(arm=arm, scene=scene, driver=driver, config_sha256=digest(config),
                  common_sha256=digest(common), observed_phase=phase,
                  forced_legacy=legacy, counts=dict(counts), cpu_user_s=float(user),
                  cpu_sys_s=float(system), cpu_boundary_offsets_s=offsets,
                  cpu_per_attempt=cpu/counts["attempt"], cpu_s_s=cpu/elapsed, elapsed_s=elapsed,
                  builds_s=counts["draw"]/seconds)
    if seconds in (BLOCK_SECONDS, 60):
        try:
            harness = [os.getpid()]
            if obs:
                harness.append(obs.pid)
            if scene in ("drag", "scroll") and driver == "regular":
                feeder = motion_feeder(lines, begin, end, app.pid, tools / "p2-motion-feeder")
                harness.append(feeder["pid"])
                result["input_driver"] = feeder
            result["load"] = account(begin, end, app.pid, cpu, seconds, minimum=seconds - 1, expected_seconds=seconds,
                                     harness_pids=harness, details=True)
        except ValueError as error:
            result["accounting_error"] = str(error)
    write(folder / "result.json", result)
    return result


def frozen_tools(tools):
    build = {}
    for name in ("lab", "pixels", "libG5Native.dylib", "p2-motion-feeder"):
        with (tools / name).open("rb") as f:
            build[name] = hashlib.file_digest(f, "sha256").hexdigest()
    return build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tools", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("stage", choices=("functional", "reference", "pairs", "control", "load-study", "oracle"))
    parser.add_argument("--stop-epoch", type=float, default=float("inf"))
    args = parser.parse_args()
    out, tools = args.out.resolve(), args.tools.resolve()
    out.mkdir(parents=True, exist_ok=True)
    build = frozen_tools(tools)
    manifest = out / "build.json"
    if manifest.exists() and json.loads(manifest.read_text()) != build:
        raise ValueError("frozen executables changed")
    write(manifest, build)
    if args.stage == "load-study":
        from p23_load_study import study
        study(tools, out, capture, write)
        return
    if args.stage == "oracle":
        failed = []
        for scene, arms in (("drag", "AB"), ("scroll", "BA")):
            for arm in arms:
                folder = out / f"oracle-{scene}-{arm}"
                if not (folder / "result.json").is_file():
                    capture(tools, folder, scene, "regular", arm, 60)
                r = json.loads((folder / "result.json").read_text())
                print(folder.name, r["displayed"], "images,", len(r["failures"]), "failures", flush=True)
                if r["failures"]:
                    failed.append(folder.name)
        if failed:
            raise ValueError(f"screen oracle failures in {', '.join(failed)}")
        return
    if args.stage in ("pairs", "control"):
        try:
            if args.stage == "control":
                compare_blocks(tools, out / "AA-drag", "drag", True, args.stop_epoch)
            else:
                run_pairs(tools, out, args.stop_epoch)
        finally:
            if frozen_tools(tools) != build:
                raise ValueError("frozen executables changed during measurement")
        return
    for driver in ("regular", "posted"):
        for scene in ("drag", "scroll"):
            base = f"{scene}-{driver}"
            arms = ("B", "legacy") if args.stage == "functional" and base == "drag-regular" else (
                ("B",) if args.stage == "functional" else ("C",))
            for arm in arms:
                folder = out / f"{args.stage}-{base}-{arm}"
                if (folder / "result.json").exists():
                    continue
                if args.stage == "reference":
                    probe = {"thermal":thermal()}
                    try:
                        probe["load"] = preflight()
                    except ValueError as error:
                        probe["accounting_error"] = str(error)
                    write(out / f"{folder.name}-preflight.json", probe)
                result = capture(tools, folder, scene, driver, "B" if arm == "legacy" else arm,
                                 6 if args.stage == "functional" else 60, arm == "legacy")
                print(folder.name, "oracle failures", len(result["failures"]), flush=True)


def motion_block(tools, path, scene, label, control, stop_epoch):
    if time.time() + BLOCK_SECONDS + 8 > stop_epoch:
        raise TimeoutError("measurement timebox")
    arm = "A" if control else label
    result = capture(tools, path, scene, "regular", arm, BLOCK_SECONDS, observer=False)
    if result["input_posts"] != BLOCK_SECONDS * 120:
        raise ValueError("incomplete regular 120 Hz input schedule")
    return result


def measure_pair(tools, folder, scene, control, stop_epoch, slot, order, attempt):
    path = folder / f"slot-{slot:02d}-try-{attempt}"
    path.mkdir()
    arms = {}
    failures = []
    thermals = {}
    for label in order:
        try:
            thermals[label] = [thermal()]
            arms[label] = motion_block(tools, path / label, scene, label, control, stop_epoch)
            for key in ("clock_error", "accounting_error"):
                if key in arms[label]:
                    failures.append(f"{label}: {arms[label][key]}")
            thermals[label].append(thermal())
        except LoadError as error:
            failures.append(f"{label}: {error}")
    record = {"slot": slot, "order": order, "attempt": attempt, "thermal": thermals}
    if not failures:
        a, b = (arms[label] for label in "AB")
        if a["common_sha256"] != b["common_sha256"]:
            raise ValueError("configuration drift")
        loads = [r["load"]["one_core_percent"] for r in (a, b)]
        record["background_pct"] = loads
        try:
            load_rule(*loads)
        except LoadError as error:
            failures.append(str(error))
    if failures:
        record["rejected"] = failures
    else:
        before, after = (r["hardware"]["per_op"] for r in (a, b))
        record["changes_per_op_pct"] = {
            metric: 100 * (after[metric] - value) / value
            if value is not None and after[metric] is not None else None
            for metric, value in before.items()
        }
        record["change_pct"] = record["changes_per_op_pct"]["instructions"]
    write(path / "pair.json", record)
    print(folder.name, path.name, failures or f"{record['change_pct']:+.3f}%", flush=True)
    return record.get("change_pct")


def compare_blocks(tools, folder, scene, control, stop_epoch):
    folder.mkdir()

    # Both A/A labels use the same binary and configuration.
    warmup_labels = "A" if control else "AB"
    for label in warmup_labels:
        motion_block(tools, folder / f"warmup-{label}", scene, label, control, stop_epoch)

    qualified = {}

    def measure(slot, order, attempt):
        change = measure_pair(tools, folder, scene, control, stop_epoch, slot, order, attempt)
        if change is not None:
            qualified[slot] = folder / f"slot-{slot:02d}-try-{attempt}"
        return change

    result = paired_blocks(measure, control=control)
    pairs = [json.loads((qualified[slot] / "pair.json").read_text()) for slot in result["qualified_slots"]]
    result["paired_metric_changes"] = {}
    for metric in ("instructions", "cycles", "energy_nj", "cpu_s"):
        values = [p["changes_per_op_pct"][metric] for p in pairs if p["changes_per_op_pct"][metric] is not None]
        result["paired_metric_changes"][metric] = {
            "measured_pairs": len(values), "median_pct": median(values) if values else None,
            "min_pct": min(values) if values else None, "max_pct": max(values) if values else None,
            "spread_pp": max(values) - min(values) if values else None,
        }
    write(folder / "comparison.json", result)
    return result


def run_pairs(tools, out, stop_epoch):
    folder = out / "short-blocks"
    folder.mkdir()
    summary = {"deciding_metric": "retired instructions per native input operation", "ceiling": CEILING, "balance": BALANCE, "seconds": BLOCK_SECONDS, "AB": {}}
    try:
        summary["AA"] = compare_blocks(tools, folder / "AA-drag", "drag", True, stop_epoch)
        if summary["AA"]["verdict"] != "NEUTRAL":
            summary["stop_reason"] = "identical-binary A/A control did not qualify as NEUTRAL"
            return
        for scene in ("drag", "scroll"):
            summary["AB"][scene] = compare_blocks(tools, folder / f"AB-{scene}", scene, False, stop_epoch)
    finally:
        write(folder / "summary.json", summary)


if __name__ == "__main__":
    main()
