#!/usr/bin/env python3
"""Record six native workloads with the frozen, diagnostic-only Lab executable."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import tempfile
import time

from run_relative import LoadError, arm_load, configuration, records, save, screen_load, thermal
from run_g5_budget import native_key_source

SCENES = ("typing", "scroll", "hover", "drag", "log", "idle")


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
        if scene == "typing":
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
    start, end = records(lines, "RUSTUI_G0_LOG ")
    if (start["scene"] != scene or not end["valid"] or end["elapsed_s"] < 60 or
            scene == "log" and end["log_lines_added"] != 600):
        raise ValueError(f"invalid workload: {start}, {end}")
    if not records(lines, "P2_WORK ") or not (folder / "profile.json.gz").is_file():
        raise ValueError("missing counters or profile")
    if any(line.startswith("RUSTUI_FRAME_LOG_LOST ") for line in lines):
        raise ValueError("buffered logger overflow")
    load, = records(lines, "RUSTUI_G_R2_LOAD ")
    return load


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    history = []
    for scene in SCENES:
        for attempt in range(1, 5):
            row = dict(scene=scene, attempt=attempt, preflight=[], qualified=False)
            history.append(row)
            try:
                row["thermal"] = thermal()
                screen_load(row, scene)
                row["capture_load"] = capture(binary, out / f"{scene}-{attempt}", scene)
                arm_load(row["capture_load"]["one_core_percent"], "capture")
                row["qualified"] = True
            except LoadError as err:
                row["reason"] = str(err)
            finally:
                save(out / "attempts.json", history)
            if row["qualified"]:
                break
            if attempt < 4:
                time.sleep(60)
        else:
            raise SystemExit(f"{scene}: initial try and three retries exhausted")

if __name__ == "__main__":
    main()
