#!/usr/bin/env python3
"""Validate frozen native benchmarks A/A, then measure adjacent matched P1 pairs."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

from relative_cpu import account, output, snapshot

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from g0_latency import summarize_latency
from g5_budget import check_damage_allocations

SCENES = ("typing", "hover", "log", "drag", "idle", "f0-scroll", "f0-typing", "f0-idle", "f0-forced")
CEILING, BALANCE = 30, 5


class LoadError(Exception):
    pass


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def records(lines, prefix):
    return [json.loads(line.split(prefix, 1)[1]) for line in lines if prefix in line]


def distribution(values):
    return dict(values=values, median=statistics.median(values), minimum=min(values),
                maximum=max(values), spread=max(values)-min(values), n=len(values))


def verdict(values):
    if len(values) != 5:
        return "INCONCLUSIVE"
    if max(values) <= -3:
        return "GAIN"
    if min(values) > 3:
        return "REGRESSION"
    if min(values) >= -3 and max(values) <= 3:
        return "NEUTRAL"
    return "INCONCLUSIVE"


def neutral_control(changes):
    """All five qualified identical-binary changes must be within the inclusive band."""
    return len(changes) == 5 and all(math.isfinite(x) and -3 <= x <= 3 for x in changes)


def arm_load(value, stage):
    if not math.isfinite(value) or not 0 <= value <= CEILING:
        raise LoadError(f"{stage} background {value:.2f}% outside 0–{CEILING}% of one core")


def load_rule(first, second):
    if not all(math.isfinite(x) and x >= 0 for x in (first, second)):
        raise LoadError("invalid background load")
    if max(first, second) > CEILING or abs(first-second) > BALANCE:
        raise LoadError(f"background {first:.2f}/{second:.2f}% (difference {abs(first-second):.2f})")


def thermal():
    raw = output("/usr/bin/pmset", "-g", "therm").strip()
    limits = re.findall(r"(?im)\bCPU[ _]+Speed[ _]+Limit\s*[:=]\s*(\d+)", raw)
    if not limits and "No CPU power status has been recorded" not in raw:
        raise LoadError(f"unknown thermal reading: {raw}")
    if any(int(v) < 100 for v in limits):
        raise LoadError(f"thermal speed limit {limits}")
    return raw


def displays():
    data = json.loads(output("/usr/sbin/system_profiler", "SPDisplaysDataType", "-json"))
    modes = [(s.get("_spdisplays_displayID"), s["_spdisplays_pixels"], s["_spdisplays_resolution"],
              s.get("spdisplays_main"), s.get("spdisplays_mirror"))
             for gpu in data["SPDisplaysDataType"] for s in gpu.get("spdisplays_ndrvs", [])
             if s.get("spdisplays_online") == "spdisplays_yes"]
    if not modes:
        raise ValueError("missing display configuration")
    return modes


def frozen(path):
    metadata = {f:(path/f).read_text().strip() for f in ("compiler","revision","harness.sha256")}
    hashes = {name:sha for sha,name in (l.split() for l in (path/"binaries.sha256").read_text().splitlines())}
    for name in ("lab", "f0"):
        h = hashlib.sha256()
        with (path/name).open("rb") as binary:
            for chunk in iter(lambda: binary.read(1024*1024), b""):
                h.update(chunk)
        if h.hexdigest() != hashes[name]:
            raise ValueError(f"frozen binary changed: {path/name}")
    return dict(**metadata, binaries=hashes)


def lab_metrics(lines, scene):
    start, end = records(lines, "RUSTUI_G0_LOG ")
    if (start["event"],end["event"],start["scene"],end["scene"],end["valid"]) != ("start","end",scene,scene,True):
        raise ValueError("invalid G0 workload")
    n = end["ticks"]
    if n != start["input_hz"]*60 or end["elapsed_s"] < 60:
        raise ValueError(f"incomplete input schedule: {n} ticks in {end['elapsed_s']:.3f}s")
    idx = next(i for i,line in enumerate(lines) if line.startswith('RUSTUI_G0_LOG {"event":"end"'))
    if ("RUSTUI_G_R2_LOG_LOST 0" not in lines[idx+1:] or
            any(l.startswith("RUSTUI_FRAME_LOG_LOST ") for l in lines) or
            any(l.startswith(("RUSTUI_FRAME_LOG ", "RUSTUI_INPUT_LOG ")) for l in lines[:idx])):
        raise ValueError("timing log lost records or wrote during capture")
    events = [r for r in records(lines, "RUSTUI_FRAME_LOG ") if start["epoch_ms"]<=r["epoch_ms"]<=end["epoch_ms"]]
    frames = [r for r in events if r["event"] == "draw"]
    attempts = [r for r in events if r["event"] == "present"]
    gpu = [r for r in events if r["event"] == "gpu"]
    if not attempts or not gpu or any(r["mode"] not in ("direct", "full") for r in gpu):
        raise ValueError("missing frames or damage enabled")
    phase_ms = sum(r["cpu_ms"] for r in frames+attempts)/len(attempts)
    latency = summarize_latency(records(lines, "RUSTUI_INPUT_LOG "), scene,
                               start["epoch_ms"],end["epoch_ms"],True)
    return dict(operations=n, frames=len(frames), presents=len(gpu), attempts=len(attempts),
                elapsed_s=end["elapsed_s"], user_s=end["cpu_user_s"], system_s=end["cpu_sys_s"],
                draw_present_ms_per_attempt=phase_ms, display_latency=latency,
                workload=[scene,n,start["input_hz"],start["scale"],start["width"],start["height"],
                          end["log_lines_added"],end["drag_moves"]])


def arm_environment(headless, batches, calibration):
    env = {k:v for k,v in os.environ.items() if not k.startswith(("RUSTUI_","GPUI_","DYLD_"))}
    env.update(STAGE_P_RUNNER_PID=str(os.getpid()), SEED="0", RUSTUI_DAMAGE="0", RUSTUI_DAMAGE_SCROLL_SHIFT="0", RUSTUI_DAMAGE_SCROLL_DECLARED="0",
               RUSTUI_G5_PROFILE="1", RUSTUI_G_R2_LOAD="0" if calibration else "1",
               RUSTUI_FRAME_LOG="0" if headless else "buffered",
               RUSTUI_FRAME_PROFILE="0" if headless else "1", RUSTUI_G0_LATENCY="0" if headless else "1")
    if headless:
        env["RUSTUI_F0_BATCHES"] = str(batches)
    return env


def configuration(env):
    values = {k:v for k,v in env.items() if k.startswith(("RUSTUI_", "GPUI_FAST_"))}
    encoded = json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
    return dict(values=values, sha256=hashlib.sha256(encoded).hexdigest())


def require_matching_config(a, b):
    if a["config"] != b["config"]:
        raise ValueError("different arm configuration fingerprints or environment values")


def run_arm(binary, scene, log, batches=None, calibration=False, deadline=None):
    headless = scene.startswith("f0-")
    env = arm_environment(headless, batches, calibration)
    config = configuration(env)
    save(log.with_suffix(".config.json"), config)
    if headless:
        cmd = [binary/"f0",scene[3:],"--exact","--nocapture","--test-threads=1"]
    else:
        cmd = [binary/"lab","--g0-scene",scene,"--duration","60"]
    timeout = 180 if deadline is None else min(180, deadline-time.monotonic())
    if timeout <= 0:
        raise TimeoutError("measurement timebox")
    with log.open("xb") as stream:
        rc = subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout).returncode
    lines = log.read_text().splitlines()
    invalid = [l for l in lines if "invalid CPU sample:" in l]
    if invalid:
        raise LoadError(invalid[-1])
    if rc:
        raise RuntimeError(f"capture exited {rc}: {log}")
    check_damage_allocations(log)
    if headless:
        result, = records(lines,"RUSTUI_F0 ")
        if not any("1 passed; 0 failed" in l for l in lines):
            raise ValueError(f"F0 test did not complete: {log}")
        result.update(attempts=result["frames"], workload=[scene,result["operations"],result["warmup_operations"]])
        # Per-operation wall time includes any automatic draws during input dispatch.
        result["dispatch_draw_wall_ms_per_op"] = result["operation_mean_ms"]
    else:
        result = lab_metrics(lines,scene)
    cpu = result["user_s"]+result["system_s"]
    if not math.isfinite(cpu) or cpu <= 0 or result["attempts"] <= 0:
        raise ValueError("invalid app CPU or attempt count")
    result.update(config=config, process_s_per_attempt=cpu/result["attempts"],
                  process_s_per_op=cpu/result["operations"] if result["operations"] else None)
    if not calibration:
        if result["elapsed_s"] < 60:
            raise ValueError(f"short measurement window {result['elapsed_s']:.3f}s")
        result["load"], = records(lines, "RUSTUI_G_R2_LOAD ")
        if os.getpid() not in result["load"].get("harness_pids", ()):
            raise ValueError("frozen binary lacks runner CPU attribution; rebuild both arms")
    return result


def preflight():
    a = snapshot()
    time.sleep(10)
    b = snapshot(end=True)
    return account(a,b, harness_pids=(os.getpid(),))


def screen_load(record, label):
    try:
        check = preflight()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        raise LoadError(f"invalid preflight: {error}") from error
    record["preflight"].append(dict(check, arm=label))
    arm_load(check["one_core_percent"], f"{label} preflight")


def summarize(pairs):
    result = {"qualified":len(pairs)}
    for metric in ("process_s_per_attempt","process_s_per_op","draw_present_ms_per_attempt",
                   "dispatch_draw_wall_ms_per_op"):
        if pairs and all(p[a].get(metric) is not None for p in pairs for a in ("A","B")):
            a,b = ([p[arm][metric] for p in pairs] for arm in ("A","B"))
            changes = [100*(y-x)/x for x,y in zip(a,b)]
            result[metric] = dict(A=distribution(a), B=distribution(b), changes_pct=distribution(changes),
                                  verdict=verdict(changes))
    return result


def calibrate(scene, paths, out, deadline):
    # Size BOTH arms from the faster pilot. Never extend just one measured arm.
    # Idle has very fast operations. Use enough for a stable calibration.
    pilots = {"f0-idle":1500,"f0-forced":3,"f0-scroll":5,"f0-typing":12}
    n = pilots[scene]
    history = []
    # Verify the chosen count on both executables before freezing it. A short
    # prefix of the scroll workload costs less per draw than a sustained run.
    while True:
        index = len(history)
        times = [run_arm(path, scene, out/f"pilot-{index}-{arm}.log", n, True, deadline)["elapsed_s"]
                 for arm, path in enumerate(paths)]
        history.append(dict(batches=n, elapsed_s=times))
        save(out/"calibration.json", dict(pilots=history, batches=n))
        if min(times) >= 60:
            return n
        # Bound extrapolation as we approach the operating point. Pilot time
        # and result processing both count toward the original deadline.
        factor = min(4 if min(times) < 5 else 2, 68 / min(times))
        n = max(n+1, math.ceil(n*factor))



def experiment(stage, scene, paths, folder, deadline, baseline_display):
    folder.mkdir()
    pairs, history = [], []
    batches = None
    for slot in range(1,6):
        for attempt in range(4):
            record = dict(slot=slot, attempt=attempt+1, order="AB" if slot%2 else "BA",
                          qualified=False, arms={}, thermal=[], preflight=[])
            history.append(record)
            try:
                if time.monotonic()+145 > deadline:
                    raise TimeoutError("measurement timebox")
                record["thermal"].append(thermal())
                if scene.startswith("f0-") and batches is None:
                    screen_load(record, "calibration")
                    batches = calibrate(scene,paths,folder,deadline)
                for arm in record["order"]:
                    record["thermal"].append(thermal())
                    if displays()!=baseline_display:
                        raise LoadError("display configuration changed")
                    screen_load(record, arm)
                    record["arms"][arm] = run_arm(paths["AB".index(arm)],scene,
                                                 folder/f"{slot}-{attempt+1}-{arm}.log",batches,deadline=deadline)
                    arm_load(record["arms"][arm]["load"]["one_core_percent"], f"{arm} capture")
                record["thermal"].append(thermal())
                if displays()!=baseline_display:
                    raise LoadError("display configuration changed")
                a,b = (record["arms"][arm] for arm in "AB")
                require_matching_config(a, b)
                if a["workload"] != b["workload"]:
                    raise ValueError("mismatched inputs, display size, or completed operations")
                load_rule(*(r["one_core_percent"] for r in record["preflight"][-2:]))
                load_rule(*(r["load"]["one_core_percent"] for r in (a,b)))
                record["qualified"] = True
                pairs.append(record["arms"])
            except LoadError as error:
                record["reason"] = str(error)
            except (ValueError, OSError, subprocess.SubprocessError, AssertionError, RuntimeError) as error:
                record["reason"] = f"measurement invalid: {error}"
                raise
            finally:
                save(folder/"pairs.json",history)
                save(folder/"summary.json",summarize(pairs))
                print(stage, scene, slot, attempt+1, record.get("reason","qualified"), flush=True)
            if record["qualified"]:
                break
            if attempt < 3:
                if deadline-time.monotonic()<60:
                    raise TimeoutError("measurement timebox during retry backoff")
                time.sleep(60)
        else:
            raise LoadError(f"{stage} {scene}, slot {slot}: initial try and three retries exhausted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("before","after","new_results"):
        parser.add_argument(arg,type=Path)
    args = parser.parse_args()
    out = args.new_results
    out.mkdir()
    paths = [p.resolve() for p in (args.before,args.after)]
    identities = [frozen(p) for p in paths]
    for key in ("compiler","harness.sha256"):
        if identities[0][key] != identities[1][key]:
            raise ValueError(f"different {key}")
    display=displays()
    save(out/"experiment.json",dict(binaries=identities,display=display,scenes=SCENES,seed=0,
                                    os_version=output("/usr/bin/sw_vers").strip()))
    deadline=time.monotonic()+7200
    try:
        experiment("AA","f0-forced",[paths[0],paths[0]],out/"AA-f0-forced",deadline,display)
        aa=json.loads((out/"AA-f0-forced/summary.json").read_text())
        if not neutral_control(aa["process_s_per_attempt"]["changes_pct"]["values"]):
            raise LoadError("A/A control is not neutral across five qualified pairs")
        for scene in SCENES:
            experiment("AB",scene,paths,out/("AB-"+scene),deadline,display)
    finally:
        if [frozen(p) for p in paths]!=identities:
            raise ValueError("binary changed during measurement")


if __name__ == "__main__":
    main()
