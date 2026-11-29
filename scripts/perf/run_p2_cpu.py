#!/usr/bin/env python3
"""Measure overhead and the empty-host control. Never builds or changes the desktop."""

import argparse
from bisect import bisect_left
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from run_p2_audit import (
    LoadError,
    environment,
    native_key_source,
    preflight,
    profile_label,
    profile_thermal,
    records,
    save,
)

# Rotate the three positions so every build/profiler condition occurs first and last.
ORDER = {
    "typing": ("plain", "sampled", "diagnostic"),
    "idle": ("sampled", "diagnostic", "plain"),
    "drag": ("diagnostic", "plain", "sampled"),
    "minimal": ("bare", "host"),
}


def observe(resources, tools, folder, scene):
    stream = resources.enter_context((folder / "pixels.log").open("w"))
    child = subprocess.Popen([tools / "p2-pixels", folder, scene], stdout=stream, stderr=stream)

    def stop():
        (folder / "stop").touch()
        try:
            code = child.wait(timeout=6)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            if sys.exc_info()[0] is None:
                raise
            return
        if code and sys.exc_info()[0] is None:
            raise ValueError(f"pixel observer exited {code}, see {folder}")

    resources.callback(stop)


def measured_rows(folder, scene, arm):
    lines = (folder / "capture.log").read_text().splitlines()
    start, end = records(lines, "RUSTUI_G0_LOG ")
    if not end["valid"] or (start["width"], start["height"], start["scale"]) != (1200, 800, 2):
        raise ValueError(f"invalid scene or viewport in {folder}")
    if any(row.startswith("RUSTUI_FRAME_LOG_LOST ") for row in lines):
        raise ValueError("overflow in buffered records")
    lo, hi = start["mach"], end["mach"]
    timeline = records(lines, "RUSTUI_FRAME_LOG ")
    frames = [r for r in timeline if start["epoch_ms"] <= r["epoch_ms"] <= end["epoch_ms"]]
    draws = sum(r["event"] == "draw" for r in frames)
    submits = sum(r["event"] == "gpu" for r in frames)
    native = records(lines, "L1_NATIVE ")
    extra = {}
    if scene in ("idle", "minimal"):
        pixels = (folder / "pixels.log").read_text().splitlines()
        (meta,) = [s.split() for s in pixels if s.startswith("OBSERVER ")]
        region_pid = int((folder / "region").read_text().split()[0])
        loads = records(lines, "RUSTUI_G_R2_LOAD ")
        if (
            int(meta[1]) != region_pid
            or int(meta[2]) != 0
            or loads
            and loads[0]["app_pid"] != region_pid
        ):
            raise ValueError(f"invalid pixel capture {meta}")
        p = [list(map(int, s.split()[1:])) for s in pixels if s.startswith("PIXEL ")]
        p = [r for r in p if lo <= r[0] <= hi]
        complete = sum(lo <= int(s.split()[1]) <= hi for s in pixels if s.startswith("SCK_FRAME "))
        if scene == "idle":
            boundaries = [row for row in records(lines, "G5_L8_CPU ") if row["event"] == "boundary"]
            if [row["phase"] for row in boundaries] != [0, 1] or not all(
                row["key"] and row["active"] for row in boundaries
            ):
                raise ValueError("caret window was not focused at both measurement boundaries")
            if any(r["event"] == "native" and lo <= r["handler_mach"] < hi for r in native):
                raise ValueError("input arrived during the idle window")
            if any(w < 1 or w > 9 or h < 10 or h > 64 for _, _, w, h in p):
                raise ValueError(f"changed region contains more than a caret: {p[:15]}")
        else:
            changes = [int(s.split()[1]) for s in lines if s.startswith("P2_CHANGE ")]
            stamps = records(lines, "RUSTUI_PX4_LOG ")
            committed = [
                row for row in stamps if row["event"] == "committed" and lo <= row["mach"] < hi
            ]
            ids = {row["drawable"] for row in committed}
            callbacks = [
                row for row in stamps if row["event"] == "displayed" and row["drawable"] in ids
            ]
            if len(ids) != len(committed) or len(committed) != submits:
                raise ValueError("draw-buffer completions differ from unique drawable commits")
            submit_ticks = sorted(row["mach"] for row in committed)
            commit_hist = dict(
                Counter(
                    bisect_left(submit_ticks, b) - bisect_left(submit_ticks, a)
                    for a, b in zip(changes, changes[1:] + [hi])
                )
            )

            hits = sum(
                any(a <= tick < b and state == (1 - index % 2) for tick, state, _, _ in p)
                for index, (a, b) in enumerate(zip(changes, changes[1:] + [hi]))
            )

            def histogram(kind):
                times = sorted(r["epoch_ms"] for r in frames if r["event"] == kind)
                scale = (end["epoch_ms"] - start["epoch_ms"]) / (hi - lo)
                edges = [start["epoch_ms"] + (tick - lo) * scale for tick in [*changes, hi]]
                counts = Counter(
                    bisect_left(times, b) - bisect_left(times, a) for a, b in zip(edges, edges[1:])
                )
                return dict(counts)

            extra = dict(
                changes=len(changes),
                displayed=hits,
                missed=len(changes) - hits,
                sck_complete=complete,
                gpu_per_change=commit_hist,
                drawable_callbacks=len(callbacks),
                positive_display_times=sum(row["presented_host"] > 0 for row in callbacks),
                draws_per_change=histogram("draw"),
                coalesced_or_unbuilt=max(0, len(changes) - draws),
            )
            if hits != len(p):
                raise ValueError("SCK transitions did not match individual toggle intervals")
        count = len(p)
    else:
        if scene == "drag":
            count = end["drag_moves"]
        else:
            count = len(
                {
                    r["version"]
                    for r in native
                    if r["event"] == "native" and r["kind"] == 0 and lo <= r["handler_mach"] <= hi
                }
            )
    if not count:
        raise ValueError(f"no verified operations in {folder}")
    sec = end["cpu_user_s"] + end["cpu_sys_s"]
    return dict(
        operations=count,
        process_ms_op=1000 * sec / count,
        user_s=end["cpu_user_s"],
        sys_s=end["cpu_sys_s"],
        elapsed_s=(end["epoch_ms"] - start["epoch_ms"]) / 1000,
        draws=draws,
        gpu_submissions=submits,
        **extra,
    )


def capture(tools, folder, scene, arm, seconds):
    minimal = scene == "minimal"
    binary = tools / ("minimal" if minimal else "diagnostic" if arm == "diagnostic" else "plain")
    sampled = arm in ("sampled", "bare", "host")
    env = environment(scene)
    if arm != "diagnostic":
        env.pop("RUSTUI_P2_COUNTERS")
    if seconds < 60:
        env.pop("RUSTUI_G_R2_LOAD")
    args = (
        [str(binary), arm, str(seconds)]
        if minimal
        else [str(binary), "--g0-scene", scene, "--duration", str(seconds)]
    )
    if sampled:
        args = [
            "/bin/sh",
            "-c",
            'export STAGE_P_RUNNER_PID=$$; exec "$@"',
            "p2",
            "samply",
            "record",
            "--save-only",
            "--unstable-presymbolicate",
            "--rate",
            "2000",
            "--output",
            str(folder / "profile.json.gz"),
            *args,
        ]
    else:
        env["STAGE_P_RUNNER_PID"] = str(os.getpid())
    with ExitStack() as res:
        if scene in ("idle", "minimal"):
            env["RUSTUI_P2_1_SCK_DIR"] = str(folder)
            observe(res, tools, folder, scene)
        if scene in ("typing", "idle"):
            tmp = Path(res.enter_context(tempfile.TemporaryDirectory(dir="/tmp", prefix="p2keys-")))
            res.enter_context(native_key_source(tmp / "keys", binary))
            env["RUSTUI_L1_KEY_SOCKET"] = str(tmp / "keys")
        save(
            folder / "config.json",
            {k: v for k, v in env.items() if k.startswith(("RUSTUI_", "GPUI_FAST_"))},
        )
        with (folder / "capture.log").open("w") as log:
            subprocess.run(args, env=env, stdout=log, stderr=log, check=True, timeout=seconds + 95)
    lines = (folder / "capture.log").read_text().splitlines()
    if seconds < 60:
        return {}, measured_rows(folder, scene, arm)
    (load,) = records(lines, "RUSTUI_G_R2_LOAD ")
    metrics = measured_rows(folder, scene, arm)
    if metrics["elapsed_s"] < seconds:
        raise ValueError("capture ended before the full measurement window")
    return load, metrics


def equivalent_controls(first, second):
    """Every toggle must build, submit, and reach the observed WindowServer image once."""
    for metrics in (first, second):
        count = metrics["changes"]
        if not count or any(metrics[k] != count for k in ("draws", "gpu_submissions", "displayed")):
            return False
        for name in ("gpu_per_change", "draws_per_change"):
            if {str(k): v for k, v in metrics[name].items()} != {"1": count}:
                return False
    return first["changes"] == second["changes"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tools", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--scene", choices=ORDER, action="append")
    p.add_argument("--arm", action="append")
    p.add_argument("--smoke", action="store_true")
    a = p.parse_args()
    tools = a.tools.resolve()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for scene in a.scene or ORDER:
        for arm in ORDER[scene]:
            if a.arm and arm not in a.arm:
                continue
            for attempt in range(1, 5):
                folder = out / f"{scene}-{arm}-{attempt}"
                if folder.exists():
                    r = json.loads((folder / "result.json").read_text())
                    if r.get("qualified"):
                        if ("label" in r) == a.smoke:
                            raise ValueError("use separate directories for smoke and full captures")
                        break
                    continue
                folder.mkdir()
                r = dict(scene=scene, arm=arm, attempt=attempt, qualified=False)
                try:
                    if not a.smoke:
                        binary = tools / (
                            "minimal"
                            if scene == "minimal"
                            else "diagnostic"
                            if arm == "diagnostic"
                            else "plain"
                        )
                        probe = (
                            [binary, "--probe"]
                            if scene == "minimal"
                            else [binary, "--g0-scene", "p2-first-launch"]
                        )
                        expect = 0 if scene == "minimal" else 1
                        if subprocess.run(probe, capture_output=True).returncode != expect:
                            raise ValueError("first launch failed")
                        time.sleep(60)
                        r["thermal_start"] = profile_thermal()
                        r["start"] = preflight()
                        profile_label(r["start"]["one_core_percent"])
                    r["window"], r["metrics"] = capture(
                        tools, folder, scene, arm, 5 if a.smoke else 60
                    )
                    if not a.smoke:
                        r["thermal_end"] = profile_thermal()
                        r["end"] = preflight()
                        r["label"] = profile_label(
                            *(r[k]["one_core_percent"] for k in ("start", "window", "end"))
                        )
                    r["qualified"] = True
                except LoadError as error:
                    r["rejection"] = str(error)
                finally:
                    save(folder / "result.json", r)
                print(
                    scene,
                    arm,
                    attempt,
                    r.get("label", ""),
                    r.get("metrics", {}),
                    r.get("rejection", ""),
                    flush=True,
                )
                if r["qualified"]:
                    break
            else:
                raise SystemExit(f"{scene}/{arm}: retries exhausted")
    controls = []
    for arm in ("bare", "host"):
        for item in sorted(out.glob(f"minimal-{arm}-*/result.json")):
            row = json.loads(item.read_text())
            if row.get("qualified"):
                controls.append(row["metrics"])
                break
    if len(controls) == 2 and not equivalent_controls(*controls):
        raise SystemExit(
            "Minimal arms are not equivalent. See per-change submission and presentation counts."
        )


if __name__ == "__main__":
    main()
