#!/usr/bin/env python3
"""Capture the same native mouse/wheel trajectory in RustUI Lab and AppKit."""

import argparse
import hashlib
import json
import os
import struct
import subprocess
import time
from pathlib import Path
from statistics import median
from math import hypot
from collections import Counter

from run_p2_audit import LoadError, preflight, profile_label, profile_thermal


def distribution(xs):
    if not xs:
        return None
    a = sorted(xs)
    return dict(median=median(a), p95=a[(95 * len(a) + 99) // 100 - 1], max=a[-1])


def summarize(folder):
    blob = (folder / "inputs.bin").read_bytes()
    words = struct.unpack(f"<{len(blob) // 8}Q", blob)
    if words[0] != 0x503232 or not words[4] < words[5]:
        raise ValueError("invalid native measurement interval")
    _, _, num, den, start, end, count, hz, *_ = words[:12]
    if not num or not den or not 0 < count < (len(words) - 12) // 5:
        raise ValueError("invalid sample count or native time base")
    to_ms = num / den / 1.0e6
    samples = [words[12 + 5 * i : 17 + 5 * i] for i in range(1, count + 1)]
    posted = [s[1] for s in samples if start <= s[1] < end]
    native = [
        line.split()
        for line in (folder / "app.log").read_text().splitlines()
        if line.startswith("P2_EVENT ")
    ]
    native = [row for row in native if start <= int(row[1]) < end]
    arrivals = [int(row[1]) for row in native]
    lines = (folder / "pixels.log").read_text().splitlines()
    frames = []
    for line in lines:
        fields = line.split()
        if len(fields) == 5 and fields[0].isdigit():
            frames.append(
                (int(fields[0]), int(fields[1]), int(fields[2]), int(fields[3]), fields[4])
            )
    if (
        len(frames) < 2
        or not posted
        or not arrivals
        or not any(l.startswith("SCK ") for l in lines)
    ):
        raise ValueError(f"missing screen or native input evidence in {folder}")
    if any(a[0] >= b[0] for a, b in zip(frames, frames[1:])):
        raise ValueError("SCK displayTime repeated or reversed")
    if any(a >= b for a, b in zip(posted, posted[1:])):
        raise ValueError("posted input samples have invalid time ordering")
    if not hz:
        raise ValueError("screen supplied no refresh rate")

    def spans(ticks):
        return [(b - a) * to_ms for a, b in zip(ticks, ticks[1:])]

    def gaps(xs):
        counts = Counter(min(3, max(0, int(v * hz / 1000 + 0.5))) for v in xs)
        return dict(counts={str(i): counts[i] for i in range(4)}, ms=distribution(xs))

    changes = ([frames[0]] if frames[0][1] > 0 else []) + [
        b for a, b in zip(frames, frames[1:]) if a[1] != b[1]
    ]
    screen_steps = [b[1] - a[1] for a, b in zip(frames, frames[1:])]
    physical = [hypot(b[2] - a[2], b[3] - a[3]) for a, b in zip(frames, frames[1:])]
    ids = [int(row[3]) for row in native if int(row[3]) > 0]
    native_steps = (
        [float(row[4]) for row in native] if words[9] else [b - a for a, b in zip(ids, ids[1:])]
    )
    records = Counter()
    for line in (folder / "app.log").read_text().splitlines():
        if line.startswith("RUSTUI_PX4_LOG "):
            record = json.loads(line.split(" ", 1)[1])
            if start <= record.get("mach", -1) < end and "kind" in record:
                records[record["kind"]] += 1
    steps = [b[1] - a[1] for a, b in zip(changes, changes[1:])]
    problems = [(r[0], r[-1]) for r in frames if r[-1] != "ok"]
    complete = next((int(l.split()[2]) for l in lines if l.startswith("STATUS 0 ")), 0)
    if complete != len(frames):
        raise ValueError("some complete SCK images lack position checks")
    if len(changes) < 2 and not problems:
        raise ValueError("no visible progression through the input script")
    for stamp, _ in problems:
        if not (folder / f"failure-{stamp}.png").is_file():
            raise ValueError("missing failure image")
    return dict(
        inputs=count,
        handled=len(arrivals),
        displayed=len(frames),
        changed=len(changes),
        start_lag_ms=(frames[0][0] - start) * to_ms,
        end_gap_ms=(end - frames[-1][0]) * to_ms,
        seconds=(end - start) * to_ms / 1000,
        hz=hz,
        refresh=gaps(spans([f[0] for f in frames])),
        motion=gaps(spans([f[0] for f in changes])),
        post_ms=distribution(spans(posted)),
        event_ms=distribution(spans(arrivals)),
        step=distribution(steps),
        step_counts=dict(Counter(steps)),
        event_gaps=gaps(spans(arrivals)),
        post_gaps=gaps(spans(posted)),
        posting_late_ms=distribution([(s[1] - s[0]) * to_ms for s in samples]),
        repeats=screen_steps.count(0),
        failures=problems,
        identified_inputs=len(ids),
        native_steps=distribution(native_steps),
        screen_steps=dict(Counter(screen_steps)),
        physical_px=distribution(physical),
        deferred_builds=records["g53_cpu_build_deferred"],
        surface_coalesced=records["g53_surface_coalesced"],
        statuses={
            line.split()[1]: int(line.split()[2]) for line in lines if line.startswith("STATUS ")
        },
        status=next(l for l in lines if l.startswith("SCK ")),
    )


def capture(tools, folder, app, scene, driver, coal, seconds, qualify, build):
    folder.mkdir(parents=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("RUSTUI_", "GPUI_FAST_", "DYLD_INSERT_"))
    }
    env.update(
        RUSTUI_P2_MOTION_DIR=str(folder),
        RUSTUI_P2_DRIVER=driver,
        RUSTUI_P2_SCENE=scene,
        RUSTUI_P2_SECONDS=str(seconds),
        RUSTUI_L1_NATIVE="1",
        RUSTUI_FRAME_LOG="buffered",
        RUSTUI_LATENCY_BREAKDOWN="1",
        RUSTUI_G5_PROFILE="1",
        RUSTUI_DAMAGE="0",
        GPUI_FAST_NO_DISPLAY_SYNC="0",
    )
    if coal == "off":
        env["RUSTUI_P2_DISABLE_COALESCE"] = "1"
    args = [tools / app]
    if app == "lab":
        args += ["--g0-scene", scene]
    (folder / "config.json").write_text(
        json.dumps(
            {k: v for k, v in env.items() if k.startswith(("RUSTUI_", "GPUI_FAST_"))}, indent=2
        )
    )
    result = dict(app=app, scene=scene, driver=driver, coalesce=coal, build=build)
    if qualify:
        probe = (
            [tools / "appkit", "--probe"]
            if app == "appkit"
            else [tools / "lab", "--g0-scene", "p2-first-launch"]
        )
        if subprocess.run(probe, capture_output=True).returncode != (0 if app == "appkit" else 1):
            raise RuntimeError("first launch failed")
        time.sleep(60)
        result["thermal_start"] = profile_thermal()
        result["start"] = preflight()
        profile_label(result["start"]["one_core_percent"])
    with (folder / "pixels.log").open("w") as log, (folder / "app.log").open("w") as app_log:
        observer = subprocess.Popen([tools / "pixels", folder], stdout=log, stderr=log)
        try:
            subprocess.run(
                args, env=env, stdout=app_log, stderr=app_log, check=True, timeout=seconds + 40
            )
        finally:
            (folder / "stop").touch()
            try:
                rc = observer.wait(timeout=8)
            except subprocess.TimeoutExpired:
                observer.kill()
                observer.wait()
                raise
            if rc:
                raise ValueError(f"SCK observer exited {rc} in {folder}")
    if qualify:
        result["thermal_end"] = profile_thermal()
        result["end"] = preflight()
        result["label"] = profile_label(
            result["start"]["one_core_percent"], result["end"]["one_core_percent"]
        )
    if app == "lab":
        expected = "coalesce=" + ("true" if coal == "on" else "false")
        if (
            f"P2_CONFIG profile=true {expected} viewport=1200x800@2"
            not in (folder / "app.log").read_text()
        ):
            raise ValueError("effective settings differ from requested arm")
    result.update(summarize(folder))
    (folder / "result.json").write_text(json.dumps(result, indent=2))
    print(folder.name, result["handled"], result["displayed"], len(result["failures"]), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tools", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--app", choices=["lab", "appkit"], action="append")
    p.add_argument("--scene", choices=["scroll", "drag"], action="append")
    p.add_argument("--driver", choices=["posted", "regular"], action="append")
    p.add_argument("--coalesce", choices=["on", "off"], action="append")
    args = p.parse_args()
    if not 1 <= args.seconds <= 60:
        p.error("--seconds must be between 1 and 60")
    build = {}
    for name in ("lab", "appkit", "pixels", "libG5Native.dylib", "p2-motion-feeder"):
        with (args.tools / name).open("rb") as binary:
            build[name] = hashlib.file_digest(binary, "sha256").hexdigest()
    for scene in args.scene or ["drag", "scroll"]:
        for driver in args.driver or ["posted", "regular"]:
            for app in args.app or ["lab", "appkit"]:
                for coal in (args.coalesce or ["on", "off"]) if app == "lab" else ["na"]:
                    folder = args.out.resolve() / f"{app}-{scene}-{driver}-{coal}"
                    if (folder / "result.json").is_file():
                        previous = json.loads((folder / "result.json").read_text())
                        if (
                            previous.get("build") != build
                            or previous["seconds"] != args.seconds
                            or (args.seconds == 60 and "label" not in previous)
                        ):
                            raise ValueError(f"incompatible capture in {folder}; use a fresh output directory")
                        continue
                    for retry in range(4):
                        try:
                            capture(
                                args.tools.resolve(),
                                folder,
                                app,
                                scene,
                                driver,
                                coal,
                                args.seconds,
                                args.seconds == 60,
                                build,
                            )
                            break
                        except LoadError as error:
                            (folder / "rejection.txt").write_text(str(error))
                            folder.rename(folder.with_name(f"{folder.name}-rejected-{retry + 1}"))
                            if retry == 3:
                                raise


if __name__ == "__main__":
    main()
