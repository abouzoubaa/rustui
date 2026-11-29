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
from pathlib import Path

from p23_metal import metal_motion
from relative_cpu import account, snapshot
from run_p2_motion import distribution, summarize
from run_relative import LoadError, arm_load, load_rule, preflight, thermal, verdict


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def sleep_to(tick, scale):
    time.sleep(max(0, (tick - mach()) * scale))


mach = ctypes.CDLL("/usr/lib/libSystem.B.dylib").mach_absolute_time
mach.restype = ctypes.c_uint64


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


def capture(tools, folder, scene, driver, arm, seconds, legacy=False, observer=True):
    folder.mkdir()
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("RUSTUI_", "GPUI_FAST_", "DYLD_INSERT_"))}
    env.update(RUSTUI_P2_MOTION_DIR=str(folder), RUSTUI_P2_DRIVER=driver,
               RUSTUI_P2_SCENE=scene, RUSTUI_P2_SECONDS=str(seconds),
               RUSTUI_L1_NATIVE="1", RUSTUI_FRAME_LOG="buffered", RUSTUI_LATENCY_BREAKDOWN="1",
               RUSTUI_G5_PROFILE="1", RUSTUI_DAMAGE="0", GPUI_FAST_NO_DISPLAY_SYNC="0",
               RUSTUI_P23_MEASURE="1", GPUI_FAST_REFRESH_SLOT_COALESCE=str(int(arm == "B")),
               RUSTUI_P2_DISABLE_COALESCE=str(int(arm == "C")))
    if scene == "idle":
        # Also activates the existing focused-field fixture for both idle arms.
        env["RUSTUI_P2_1_SCK_DIR"] = str(folder)
    if legacy:
        env["GPUI_FAST_FORCE_LEGACY_LINK"] = "1"
    config = {k: v for k, v in env.items() if k.startswith(("RUSTUI_", "GPUI_FAST_"))}
    write(folder / "config.json", config)
    # The output path and experimental treatment are the only expected differences.
    common = {k:v for k,v in config.items()
              if k not in ("RUSTUI_P2_MOTION_DIR", "GPUI_FAST_REFRESH_SLOT_COALESCE", "RUSTUI_P2_DISABLE_COALESCE")}
    def digest(values):
        return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()

    with (folder / "pixels.log").open("w") as pixels, (folder / "app.log").open("w") as log:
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
                sleep_to(header[4] - int(.35 / scale), scale)
                if seconds == 60:
                    begin = snapshot()
                sleep_to(header[5], scale)
                if seconds == 60:
                    end = snapshot(end=True)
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
    if phase != (arm == "B" and not legacy) or unsupported != legacy:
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
    if scene != "idle":
        result["metal"] = metal_motion(events, (folder / "inputs.bin").read_bytes(), scene)
    marks = [line.split() for line in lines if line.startswith("P23_CPU ")]
    if len(marks) != 1:
        raise ValueError("missing process CPU boundaries")
    _, start, stop, user, system = marks[0]
    offsets = [(int(t) - h) * scale for t, h in zip((start, stop), header[4:6])]
    if max(map(abs, offsets)) > .020:
        raise ValueError(f"CPU boundary skew {offsets}")
    cpu = float(user) + float(system)
    result.update(arm=arm, scene=scene, driver=driver, config_sha256=digest(config),
                  common_sha256=digest(common), observed_phase=phase,
                  forced_legacy=legacy, counts=dict(counts), cpu_user_s=float(user),
                  cpu_sys_s=float(system), cpu_boundary_offsets_s=offsets,
                  cpu_per_attempt=cpu/counts["attempt"], cpu_s_s=cpu/seconds,
                  builds_s=counts["draw"]/seconds)
    if seconds == 60:
        try:
            result["load"] = account(begin, end, app.pid, cpu, seconds, minimum=59,
                                     harness_pids=(os.getpid(), obs.pid) if obs else (os.getpid(),), details=True)
        except ValueError as error:
            result["accounting_error"] = str(error)
    write(folder / "result.json", result)
    return result


def quiet(deadline, record, path):
    while time.monotonic() < deadline:
        try:
            sample = preflight()
            record.append(sample)
            write(path, record)
            sample["thermal"] = thermal()
            write(path, record)
            arm_load(sample["one_core_percent"], "preflight")
            return True
        except (ValueError, LoadError) as e:
            record.append({"rejection": str(e)})
            write(path, record)
            time.sleep(min(40, max(0, deadline-time.monotonic()-10)))
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tools", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("stage", choices=("functional", "reference", "pairs", "load-study", "oracle"))
    parser.add_argument("--stop-epoch", type=float, default=float("inf"))
    args = parser.parse_args()
    out, tools = args.out.resolve(), args.tools.resolve()
    out.mkdir(parents=True, exist_ok=True)
    build = {}
    for name in ("lab", "pixels", "libG5Native.dylib"):
        with (tools / name).open("rb") as f:
            build[name] = hashlib.file_digest(f, "sha256").hexdigest()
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
    if args.stage == "pairs":
        study = json.loads((out / "idle-decision.json").read_text())
        if study["stop_B"]:
            print("D: idle exceeds the ceiling in most samples; B stopped", flush=True)
            return
    for driver in ("regular", "posted"):
        for scene in ("drag", "scroll"):
            base = f"{scene}-{driver}"
            if args.stage != "pairs":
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
                continue

    if args.stage != "pairs":
        return
    # Visit each workload before retrying later pair numbers. A noisy first
    # workload should not consume the other three workloads' entire timebox.
    for n in range(1, 6):
        for driver in ("regular",):
            for scene in ("drag", "scroll"):
                if time.time() + 160 > args.stop_epoch:
                    print("measurement timebox", flush=True)
                    return
                base = f"{scene}-{driver}"
                pair = out / f"{base}-pair{n}"
                pair.mkdir(exist_ok=True)
                qualified = pair / "qualified.json"
                if qualified.exists():
                    continue
                deadline = min(time.monotonic()+1200, time.monotonic()+args.stop_epoch-time.time()-150)
                for retry in range(4):
                    if time.monotonic() >= deadline:
                        break
                    attempt = pair / f"try{retry+1}"
                    if attempt.exists():
                        continue
                    attempt.mkdir()
                    arms = {}
                    control = out / "aa-control.json"
                    sequence = "AB" if n % 2 else "BA"
                    if not control.exists():
                        sequence = ("XY" if sequence == "BA" else "X") + sequence
                    for arm in sequence:
                        arm_deadline = min(deadline, time.monotonic()+25) if arms else deadline
                        if not quiet(arm_deadline, [], attempt/f"preflight-{arm}.json"):
                            break
                        try:
                            actual = "A" if arm in "XY" else arm
                            r = capture(tools, attempt/arm, scene, driver, actual, 60, observer=False)
                            if "accounting_error" in r:
                                raise LoadError(r["accounting_error"])
                            arm_load(r["load"]["one_core_percent"], arm)
                            thermal()
                            arms[arm] = r
                            if arm in "AY" and "X" in arms and not control.exists():
                                load_rule(*(arms[x]["load"]["one_core_percent"] for x in ("X", arm)))
                                write(control, {"path":str(attempt.relative_to(out)),
                                                "change_pct":100*(r["cpu_per_attempt"]/arms["X"]["cpu_per_attempt"]-1)})
                        except LoadError as error:
                            (attempt / "rejection.txt").write_text(str(error))
                            break
                    if "A" in arms and "B" in arms and control.exists():
                        if arms["A"]["common_sha256"] != arms["B"]["common_sha256"]:
                            raise ValueError("configuration drift across adjacent arms")
                        load_rule(*(arms[a]["load"]["one_core_percent"] for a in "AB"))
                        change = 100*(arms["B"]["cpu_per_attempt"]/arms["A"]["cpu_per_attempt"]-1)
                        write(qualified, {"attempt":attempt.name, "cpu_change_pct":change})
                        break
                status = "qualified" if qualified.exists() else "unqualified"
                changes = [json.loads(q.read_text())["cpu_change_pct"]
                           for q in out.glob(f"{base}-pair*/qualified.json")]
                print(base, "pair", n, status, len(changes), verdict(changes), flush=True)


if __name__ == "__main__":
    main()
