#!/usr/bin/env python3
"""Record six native workloads with the frozen, diagnostic-only Lab executable."""
import argparse
from contextlib import ExitStack
import math
import re
import os
from pathlib import Path
import subprocess
import tempfile
import time

from run_relative import LoadError, configuration, preflight, records, save, thermal
from run_g5_budget import native_key_source

SCENES = ("typing", "scroll", "hover", "drag", "log", "idle")


def profile_label(*readings):
    if any(not math.isfinite(value) or value < 0 for value in readings):
        raise ValueError("invalid background CPU reading")
    peak = max(readings)
    if peak > 200:
        raise LoadError(f"background {peak:.2f}% exceeds 200% of one core")
    return "loaded" if peak > 10 else "quiet"


def profile_thermal():
    raw = thermal()
    for level in re.findall(r"(?im)(?:thermal|performance)[ _]+warning[ _]+level\s*[:=]\s*(\d+)", raw):
        if int(level) > 0:
            raise LoadError(raw)
    for limit in re.findall(r"(?im)CPU[ _]+Scheduler[ _]+Limit\s*[:=]\s*(\d+)", raw):
        if int(limit) < 100:
            raise LoadError(raw)
    available = re.search(r"(?im)CPU[ _]+Available[ _]+CPUs\s*[:=]\s*(\d+)", raw)
    if available:
        maximum = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.logicalcpu_max"], text=True))
        if int(available[1]) < maximum:
            raise LoadError(raw)
    return raw


def environment(scene):
    # Previous fixture or scheduler overrides must not leak into this profile.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("RUSTUI_", "GPUI_FAST_", "STAGE_P_", "DYLD_INSERT_"))}
    env.update(RUSTUI_P2_COUNTERS="1", RUSTUI_LATENCY_BREAKDOWN="1", RUSTUI_FRAME_LOG="buffered", RUSTUI_FRAME_PROFILE="1",
               RUSTUI_G_R2_LOAD="1", RUSTUI_G5_L8_CPU="1", RUSTUI_L1_NATIVE="1",
               RUSTUI_L1_LAB="1", RUSTUI_L1_TARGET_HOVER="1", RUSTUI_G5_SCENE=scene,
               RUSTUI_G5_PROFILE="1", RUSTUI_DAMAGE="0", GPUI_FAST_NO_DISPLAY_SYNC="0", RUSTUI_G0_LATENCY="1")
    return env


def capture(binary, folder, scene):
    env = environment(scene)
    folder.mkdir()
    with ExitStack() as resources:
        if scene in ("typing", "idle"):
            tmp = resources.enter_context(tempfile.TemporaryDirectory(prefix="p2-key-", dir="/tmp"))
            socket = Path(tmp) / "keys"
            resources.enter_context(native_key_source(socket, binary))
            env["RUSTUI_L1_KEY_SOCKET"] = str(socket)
        save(folder / "configuration.json", configuration(env))
        command = ["samply", "record", "--save-only", "--unstable-presymbolicate",
                   "--rate", "2000", "--output", str(folder / "profile.json.gz"),
                   str(binary), "--g0-scene", scene, "--duration", "60"]
        # The shell immediately execs Samply. Preserve its PID for the app's
        # sampler to verify the measured app's actual parent.
        with (folder / "capture.log").open("w") as log:
            subprocess.run(["/bin/sh", "-c", 'export STAGE_P_RUNNER_PID=$$; exec "$@"', "p2", *command],
                           env=env, stdout=log, stderr=log, timeout=200, check=True)
    lines = (folder / "capture.log").read_text().splitlines()
    markers = records(lines, "RUSTUI_G0_LOG ")
    if len(markers) != 2:
        raise ValueError(f"{scene}: missing capture boundaries; inspect {folder / 'capture.log'}")
    start, end = markers
    if (start["scene"] != scene or not end["valid"] or end["elapsed_s"] < 60 or
            scene == "log" and end["log_lines_added"] != 600):
        raise ValueError(f"invalid workload: {start}, {end}")
    if scene == "idle":
        caret, = records(lines, "P2_CARET ")
        if not caret["transitions"] or caret["unfocused_or_missing"]:
            raise ValueError(f"idle caret not verified: {caret}")
    if not records(lines, "P2_WORK ") or not (folder / "profile.json.gz").is_file():
        raise ValueError("missing counters or profile")
    if any(line.startswith("RUSTUI_FRAME_LOG_LOST ") for line in lines):
        raise ValueError("buffered logger overflow")
    load, = records(lines, "RUSTUI_G_R2_LOAD ")
    return load


def settle(binary):
    # Launch the actual binary before the settling interval. This exercises
    # Gatekeeper without posting input or warming any measured workload.
    probe = subprocess.run([str(binary), "--g0-scene", "p2-first-launch"], capture_output=True)
    if probe.returncode != 1 or b"expected --g0-scene" not in probe.stderr:
        raise RuntimeError("unexpected first-launch response")
    time.sleep(60)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scenes", choices=SCENES, nargs="+", default=SCENES)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    history = []
    for scene in args.scenes:
        for attempt in range(1, 5):
            row = dict(scene=scene, attempt=attempt, qualified=False)
            history.append(row)
            try:
                settle(binary)
                row["thermal_start"] = profile_thermal()
                row["start"] = preflight()
                profile_label(row["start"]["one_core_percent"])
                row["capture_load"] = capture(binary, out / f"{scene}-{attempt}", scene)
                row["thermal_end"] = profile_thermal()
                row["end"] = preflight()
                row["label"] = profile_label(*(row[k]["one_core_percent"] for k in ("start","capture_load","end")))
                row["qualified"] = True
            except LoadError as err:
                row["reason"] = str(err)
            except (OSError, ValueError, subprocess.SubprocessError) as err:
                row["reason"] = str(err)
                raise
            finally:
                save(out / "attempts.json", history)
            if row["qualified"]:
                break
        else:
            raise SystemExit(f"{scene}: initial try and three retries exhausted")

if __name__ == "__main__":
    main()
