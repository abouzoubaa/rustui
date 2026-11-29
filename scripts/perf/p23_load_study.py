"""Counterbalanced 60-second no-Lab, idle Lab and regular drag load measurements."""
import json
import os
import time

from relative_cpu import snapshot, account
from run_relative import CEILING, thermal


def idle_decision(samples):
    if len(samples) != 5:
        raise ValueError("five valid idle windows required")
    return {"idle": samples, "over": sum(x > CEILING for x in samples),
            "stop_B": sum(x > CEILING for x in samples) >= 3}


def mac_idle():
    before = snapshot()
    time.sleep(60)
    after = snapshot(end=True)
    for endpoint in (before, after):
        if any(os.path.basename(row[0][-1]) in {"lab", "rustui-lab", "pixels"}
               for row in endpoint["ps"][2].values()):
            raise ValueError("Lab or motion observer present during a no-Lab window")
    return {"load": account(before, after, minimum=59, harness_pids=(os.getpid(),), details=True)}


def study(tools, out, capture, write):
    # Reverse both observer order and activity order on alternate rounds.
    # Five independent no-Lab anchors bracket the four complete blocks.
    idle = []
    forward = ("idle-off", "idle-on", "drag-off", "drag-on")
    for block in range(5):
        seq = ["mac-idle"]
        if block < 4:
            seq.extend(forward if block % 2 == 0 else reversed(forward))
        for label in seq:
            folder = out / f"load-{block+1}-{label}"
            if (folder / "result.json").is_file():
                result = json.loads((folder / "result.json").read_text())
            else:
                start_thermal = thermal()
                if label == "mac-idle":
                    folder.mkdir()
                    result = mac_idle()
                else:
                    scene, observer = label.split("-")
                    result = capture(tools, folder, scene, "regular", "A", 60, observer=observer == "on")
                result["thermal"] = [start_thermal, thermal()]
                write(folder / "result.json", result)
            if "load" not in result:
                raise ValueError(f"{folder}: {result.get('accounting_error','missing load')}")
            background = result["load"]["one_core_percent"]
            print(folder.name, f"{background:.2f}%", flush=True)
            if label == "mac-idle":
                idle.append(background)
    write(out / "idle-decision.json", idle_decision(idle))
