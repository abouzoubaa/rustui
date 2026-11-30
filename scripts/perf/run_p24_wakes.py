#!/usr/bin/env python3
"""Count work in the opt-in native wake diagnostic; build first with build_p2_cpu.sh --wakes."""
import argparse
from contextlib import ExitStack
import ctypes
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import time

from run_p2_audit import environment, profile_label, profile_thermal
from run_p2_cpu import measured_rows, observe
from run_relative import preflight, save
from run_g5_budget import native_key_source
from p24_counts import summarize


def external_typing(app, log, seconds):
    # Physical-input mode lets the Lab receive untagged keys. This source is
    # automated and targets only the child launched for the current capture.
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    cg.CGEventPostToPid.argtypes = [ctypes.c_int, ctypes.c_void_p]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    if not cg.CGPreflightPostEventAccess():
        raise RuntimeError("native keyboard event posting unavailable")
    until = time.monotonic() + 40
    with log.open() as stream:
        while True:
            line = stream.readline()
            if 'RUSTUI_G0_LOG {"event":"start"' in line:
                break
            if time.monotonic() > until or app.poll() is not None:
                raise RuntimeError("no measured keyboard window")
            if not line:
                time.sleep(.005)
    start = time.monotonic()
    for i in range(seconds * 10):
        time.sleep(max(0, start + (i + .25) / 10 - time.monotonic()))
        if app.poll() is not None:
            raise RuntimeError("keyboard target exited early")
        for down in (True, False):
            ev = cg.CGEventCreateKeyboardEvent(None, 7 if i % 2 == 0 else 51, down)
            if not ev:
                raise RuntimeError("could not create a keyboard event")
            cg.CGEventPostToPid(app.pid, ev)
            cf.CFRelease(ev)


def capture(tools, folder, workload, seconds, direct_timer=False, screen=False, threads=False):
    folder.mkdir()
    minimal = workload in ("bare", "host")
    scene = "minimal" if minimal else workload
    binary = tools / ("minimal" if minimal else "plain")
    env = environment(scene)
    env.pop("RUSTUI_P2_COUNTERS")
    # Two independent host samples around the window. Never spawn the paired
    # sampler inside the measured process for this profiling-only ticket.
    env.pop("RUSTUI_G_R2_LOAD")
    env.update(RUSTUI_P24_WAKES="1", DYLD_INSERT_LIBRARIES=str(tools / "libP24Wakes.dylib"))
    if direct_timer:
        env["RUSTUI_P24_DIRECT_DRAG_TIMER"] = "1"
    args = [binary, workload, str(seconds)] if minimal else [binary, "--g0-scene", scene, "--duration", str(seconds)]
    log = folder / "capture.log"
    with ExitStack() as resources:
        if workload in ("idle", "bare", "host"):
            env["RUSTUI_P2_1_SCK_DIR"] = str(folder)
            observe(resources, tools, folder, scene)
        if scene in ("idle", "typing"):
            sock = Path(resources.enter_context(tempfile.TemporaryDirectory(dir="/tmp"))) / "keys"
            resources.enter_context(native_key_source(sock, binary))
            env["RUSTUI_L1_KEY_SOCKET"] = str(sock)
        if scene == "typing":
            env["RUSTUI_L1_PHYSICAL"] = "1"
        if scene == "drag":
            env.update(RUSTUI_P2_MOTION_DIR=str(folder), RUSTUI_P2_DRIVER="regular",
                       RUSTUI_P2_SCENE="drag", RUSTUI_P2_SECONDS=str(seconds), RUSTUI_P23_MEASURE="1")
            if screen:
                stream = resources.enter_context((folder / "pixels.log").open("w"))
                observer = subprocess.Popen([tools / "pixels", folder], stdout=stream, stderr=stream)
                def stop_observer():
                    (folder / "stop").touch()
                    try:
                        rc = observer.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        observer.kill()
                        observer.wait()
                        raise
                    if rc:
                        raise RuntimeError(f"screen observer exited {rc}")
                resources.callback(stop_observer)
            else:
                (folder / "ready").touch()
            (folder / "sampled").touch()
        save(folder / "config.json", {k:v for k,v in env.items() if k.startswith(("RUSTUI_", "GPUI_FAST_"))})
        with log.open("w") as stream:
            app = subprocess.Popen(args, env=env, stdout=stream, stderr=stream)
            observer = None
            try:
                if threads:
                    thread_log = resources.enter_context((folder / "thread-states.txt").open("w"))
                    observer = subprocess.Popen([tools / "p24-thread-states", str(app.pid)], stdout=thread_log)
                if scene == "typing":
                    external_typing(app, log, seconds)
                if app.wait(timeout=seconds+65):
                    raise RuntimeError(f"app failed: {log}")
            finally:
                if app.poll() is None:
                    app.kill()
                    app.wait()
                if observer is not None and observer.wait(timeout=6):
                    raise RuntimeError("thread state sampler failed")
    if scene != "drag":
        metrics = measured_rows(folder, scene, workload)
        if scene == "typing" and metrics["operations"] != seconds * 10:
            raise ValueError("missing or extra delivered native keys")
        return metrics
    ledger = (folder / "inputs.bin").read_bytes()
    header = struct.unpack_from("<12Q", ledger)
    moves = sum(header[4] <= struct.unpack_from("<Q", ledger, (12+5*i+2)*8)[0] < header[5]
                for i in range(1, header[6]+1))
    if header[6] != seconds*120 or not moves:
        raise ValueError("incomplete external drag schedule")
    metrics = {"operations": moves, "posts": header[6]}
    if screen:
        from run_p2_motion import summarize as screen_oracle
        (folder / "app.log").symlink_to("capture.log")
        metrics["screen"] = screen_oracle(folder)
        if metrics["screen"]["failures"]:
            raise ValueError(f"incorrect displayed position: {folder}")
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tools", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("workload", nargs="+", choices=["typing","idle","drag","bare","host"])
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--direct-drag-timer", action="store_true")
    parser.add_argument("--thread-states", action="store_true")
    parser.add_argument("--drag-screen", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.seconds <= 60:
        parser.error("--seconds must be in the range 1–60")
    if (args.direct_drag_timer or args.drag_screen) and args.workload != ["drag"]:
        parser.error("the drag timer and screen trial require a single drag workload")
    tools, out = args.tools.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for workload in args.workload:
        folder = out / workload
        minimal = workload in ("bare", "host")
        probe = [tools / "minimal", "--probe"] if minimal else [tools / "plain", "--g0-scene", "p2-first-launch"]
        if subprocess.run(probe, capture_output=True).returncode != (0 if minimal else 1):
            raise ValueError("first-launch probe failed")
        time.sleep(60)
        load = {"thermal_before": profile_thermal(), "before": preflight()}
        profile_label(load["before"]["one_core_percent"])
        metrics = capture(tools, folder, workload, args.seconds, args.direct_drag_timer, args.drag_screen, args.thread_states)
        load.update(thermal_after=profile_thermal(), after=preflight())
        load["label"] = profile_label(load["before"]["one_core_percent"], load["after"]["one_core_percent"])
        save(folder / "result.json", {"workload": workload, "metrics":metrics, "load":load})
        save(folder / "counts.json", summarize(folder))
        print(workload, metrics["operations"], load["label"], flush=True)


if __name__ == "__main__":
    main()
