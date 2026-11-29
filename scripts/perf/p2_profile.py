"""Summarize a P2-0 Samply capture. Only measured-window on-CPU samples count."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

from run_relative import records


def phase(path):
    # Innermost identifiable phase wins; disjoint buckets sum to sampled CPU.
    for name, _ in path:
        if any(tag in name for tag in ("presentDrawable", "Window::present", "nextDrawable")):
            return "present/acquire"
        if any(tag in name for tag in ("metal_renderer::", "MetalRenderer::", "InstanceBufferWriter::")):
            return "renderer"
        if any(tag in name for tag in ("compute_layout", "request_layout", "taffy::compute")):
            return "layout"
        if "::prepaint" in name:
            return "prepaint"
        if any(tag in name for tag in ("::paint", "Window::draw_roots", "Scene::insert", "::request_layout_roots")):
            return "paint/scene build"
        if any(tag in name for tag in ("replace_text_in_range", "Binding<", "draw_first_background::", "SyntaxHighlighter::")):
            return "state update"
        if any(tag in name for tag in ("sendEvent:", "::dispatch_event", "keyDown:", "insertText:", "mouseMoved:")):
            return "event handling"
    return "unattributed/other"


def tables(profile, symbols, low, high, app_pid):
    names = symbols["string_table"]
    libraries = {(lib["debug_name"], lib.get("code_id", "").upper()):
                 (lib["symbol_table"], dict(lib["known_addresses"])) for lib in symbols["data"]}
    flat, inclusive, phases = Counter(), Counter(), Counter()
    for thread in profile["threads"]:
        if int(thread["pid"]) != app_pid:
            continue
        frames, funcs = thread["frameTable"], thread["funcTable"]
        stacks, samples = thread["stackTable"], thread["samples"]
        symbols_by_frame, chains = {}, {}
        def symbol(frame):
            if frame in symbols_by_frame:
                return symbols_by_frame[frame]
            func = frames["func"][frame]
            name = thread["stringArray"][funcs["name"][func]]
            resource = funcs["resource"][func]
            location = None
            if resource is not None and resource >= 0:
                lib_index = thread["resourceTable"]["lib"][resource]
                if lib_index is not None and lib_index >= 0:
                    lib = profile["libs"][lib_index]
                    table, index = libraries.get((lib["debugName"], lib.get("codeId", "").upper()), ([], {}))
                    address = frames["address"][frame]
                    location = lib.get("path")
                    if address in index:
                        row = table[index[address]]
                        name = names[row["symbol"]]
                        for inline in reversed(row.get("frames") or []):
                            if inline.get("file") is not None:
                                location = f'{names[inline["file"]]}:{inline.get("line", "?")}'
                                break
            result = (name, location)
            symbols_by_frame[frame] = result
            return result

        prev = profile["meta"]["startTime"] + (thread.get("registerTime") or 0)
        for i, timestamp in enumerate(samples["time"]):
            right = profile["meta"]["startTime"] + timestamp
            left, prev = prev, right
            overlap = min(high, right) - max(low, left)
            if overlap <= 0 or right <= left:
                continue
            key = samples["stack"][i]
            weight = (samples["threadCPUDelta"][i] or 0) / 1000 * overlap / (right-left)
            if weight <= 0:
                continue
            if key not in chains:
                path, cursor = [], key
                while cursor is not None:
                    path.append(symbol(stacks["frame"][cursor]))
                    cursor = stacks["prefix"][cursor]
                chains[key] = tuple(path) or (("unattributed", None),)
            path = chains[key]
            phases[phase(path)] += weight
            flat[path[0]] += weight
            for node in set(path):
                inclusive[node] += weight
    if not flat:
        raise ValueError("no measured-app on-CPU samples in capture window")
    return flat, inclusive, phases


def summarize(folder):
    lines = (folder / "capture.log").read_text().splitlines()
    start, end = records(lines, "RUSTUI_G0_LOG ")
    low, high = start["epoch_ms"], end["epoch_ms"]
    ticks = records(lines, "G5_L8_CPU ")
    bounds = sorted((r for r in ticks if r["event"] == "boundary"), key=lambda r:r["phase"])
    if len(bounds) != 2 or any(r["unread"] for r in bounds):
        raise ValueError("incomplete Mach thread accounting")
    before, after = bounds
    main, = (r for r in ticks if r["event"] == "main")
    threads = [r for r in ticks if r["event"] == "thread" and r["tid"] == main["tid"]]
    main0, main1 = sorted(threads, key=lambda r: r["phase"])
    main_ms = sum(main1[k]-main0[k] for k in ("user_us", "sys_us"))/1000
    total_ms = (end["cpu_user_s"]+end["cpu_sys_s"])*1000
    scene = start["scene"]
    if scene in ("log", "drag", "idle"):
        operations = {"log": end["log_lines_added"], "drag": end["drag_moves"],
                      "idle": after["caret_ticks"]-before["caret_ticks"]}[scene]
    else:
        kind = {"typing":0, "hover":1, "scroll":5}[scene]
        events = [r for r in records(lines,"L1_NATIVE ") if r["event"]=="native" and
                  r["kind"]==kind and before["mach"]<=r["handler_mach"]<=after["mach"]]
        operations = len({r["version"] for r in events})
    if operations <= 0 and scene != "idle":
        raise ValueError("missing completed operations")
    # Some builds do not expose the caret transition counter. Retain focused
    # idle second-based CPU in that case, without inferring blinks from draws.
    unit = "operation" if operations else "focused second"
    if scene == "idle" and not all(r["key"] and r["active"] for r in bounds):
        raise ValueError("idle window lost focus")
    divisor = operations or end["elapsed_s"]
    work = records(lines, "P2_WORK ")
    # A playback wake can cover multiple draws. Never distribute a batch evenly.
    singles = [r for r in work if r["draws"] == 1]
    per_draw = {k:median(r[k] for r in singles) for k in singles[0] if k not in ("tick","draws")} if singles else {}
    phase_events = [r for r in records(lines,"RUSTUI_FRAME_LOG ") if low<=r["epoch_ms"]<=high]
    phases = Counter()
    for r in phase_events:
        if "cpu_ms" in r and r["event"] != "gpu":
            phases[r["event"]] += r["cpu_ms"]
    with gzip.open(folder / "profile.json.gz", "rt") as stream:
        profile = json.load(stream)
    symbols = json.loads((folder / "profile.json.syms.json").read_text())
    load, = records(lines, "RUSTUI_G_R2_LOAD ")
    flat, inclusive, sampled_phases = tables(profile, symbols, low, high, load["app_pid"])
    def top(values):
        return [dict(function=f,source=s,ms_per_unit=v/divisor) for (f,s),v in values.most_common(10)]
    caches = [r["values"][0] for r in records(lines, "RUSTUI_PX4_LOG ")
              if r.get("kind")=="g53_fold_cache" and before["mach"]<=r["mach"]<=after["mach"]]
    work_totals = {k:sum(r[k] for r in work) for k in
                   ("root_bodies","host_renders","hover_rows","list_renders","cloned_line_handles","rows_built")}
    return dict(scene=scene, fold_walks=dict(observations=len(caches), zero_visits=caches.count(0),
                max_visited=max(caches, default=None)), observed_work_totals=work_totals, operations=operations, posted=end["ticks"], unit=unit, process_ms_per_unit=total_ms/divisor,
                main_ms_per_unit=main_ms/divisor, other_threads_ms_per_unit=(total_ms-main_ms)/divisor,
                single_frame_samples=len(singles), observed_draws=sum(r["draws"] for r in work),
                logged_draws=sum(r["event"]=="draw" for r in phase_events), single_frame_medians=per_draw,
                recorded_elapsed_ms_per_unit={k:v/divisor for k,v in phases.items()},
                sampled_phase_cpu_ms_per_unit={k:v/divisor for k,v in sampled_phases.items()},
                top_self=top(flat), top_inclusive=top(inclusive))

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(summarize(parser.parse_args().folder), indent=2, allow_nan=False))
