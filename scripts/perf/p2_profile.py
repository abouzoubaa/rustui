"""Summarize a P2-0 Samply capture. Only measured-window on-CPU samples count."""
from bisect import bisect_left
from collections import Counter
import gzip
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from statistics import median

from run_relative import records


def phase(path):
    # Innermost identifiable phase wins; disjoint buckets sum to sampled CPU.
    for name, _ in path:
        if any(tag in name for tag in ("presentDrawable", "Window::present", "Window>::present", "nextDrawable")):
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


def lab_locations(profile, pid, binary):
    """Resolve sampled instruction addresses against this executable's UUID-matched dSYM."""
    image, = (lib for lib in profile["libs"] if lib["path"] == str(binary.resolve()))
    dwarf = Path(str(binary) + ".dSYM") / "Contents/Resources/DWARF" / binary.name
    for obj in (binary, dwarf):
        uuids = subprocess.check_output(["dwarfdump", "--uuid", obj], text=True)
        if image["codeId"].upper() not in uuids.replace("-", "").upper():
            raise ValueError(f"symbol UUID differs: {obj}")
    headers = subprocess.check_output(["otool", "-l", binary], text=True)
    preferred = int(re.search(r"segname __TEXT\s+vmaddr (0x[0-9a-fA-F]+)", headers).group(1), 16)
    addrs = set()
    for t in profile["threads"]:
        if int(t["pid"]) != pid:
            continue
        for f, func in enumerate(t["frameTable"]["func"]):
            resource = t["funcTable"]["resource"][func]
            if resource is None or resource < 0:
                continue
            lib = t["resourceTable"]["lib"][resource]
            if lib is not None and lib >= 0 and profile["libs"][lib] == image:
                addrs.add(t["frameTable"]["address"][f])
    resolver = os.environ.get("LLVM_SYMBOLIZER") or shutil.which("llvm-symbolizer")
    if not resolver:
        raise ValueError("set LLVM_SYMBOLIZER to an installed llvm-symbolizer")
    reply = subprocess.run([resolver, "--output-style=JSON", f"--obj={dwarf}"],
                           input="".join(f"{preferred+a:#x}\n" for a in sorted(addrs)),
                           text=True, capture_output=True, check=True)
    output = {}
    for line in reply.stdout.splitlines():
        r = json.loads(line)
        output[int(r["Address"],16) - preferred] = [(v["FunctionName"],v["FileName"],v["Line"])
                                                    for v in r["Symbol"] if v["FunctionName"]]
    if set(output) != addrs:
        raise ValueError("incomplete instruction address resolution")
    return image["codeId"], output


def tables(profile, symbols, low, high, app_pid, work_cpu=None, owned_lines=None, exact=None, visit_self=None, intervals=None):
    names = symbols["string_table"]
    libraries = {(lib["debug_name"], lib.get("code_id", "").upper()):
                 (lib["symbol_table"], dict(lib["known_addresses"])) for lib in symbols["data"]}
    flat, inclusive, phases = Counter(), Counter(), Counter()
    for thread in profile["threads"]:
        if int(thread["pid"]) != app_pid:
            continue
        frames, funcs = thread["frameTable"], thread["funcTable"]
        stacks, samples = thread["stackTable"], thread["samples"]
        symbols_by_frame, sites_by_frame = {}, {}
        def symbol(frame):
            if frame in symbols_by_frame:
                return symbols_by_frame[frame]
            func = frames["func"][frame]
            name = thread["stringArray"][funcs["name"][func]]
            resource = funcs["resource"][func]
            location = None
            chain, sites = [], []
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
                    if exact and lib["codeId"] == exact[0]:
                        for func_name, file, line in exact[1].get(address, []):
                            chain.append((func_name,file or location))
                            if file and line and file.endswith(("/g0.rs", "/data/list.rs", "/component_host.rs", "/code_editor.rs", "/draw_first_background.rs", "/draw_first_folds.rs")):
                                sites.append((file,line))
                        if chain and name != chain[-1][0] and not name.startswith("0x"):
                            # Keep the linkage symbol for phase identification. Rankings
                            # use the DWARF function names, without counting aliases twice.
                            chain[-1] = (name,chain[-1][1])
            result = tuple(chain) or ((name, location),)
            sites_by_frame[frame] = sites
            symbols_by_frame[frame] = result
            return result

        prev = profile["meta"]["startTime"] + (thread.get("registerTime") or 0)
        weights = Counter()
        for i, timestamp in enumerate(samples["time"]):
            right = profile["meta"]["startTime"] + timestamp
            left, prev = prev, right
            overlap = min(high, right) - max(low, left)
            if overlap <= 0 or right <= left:
                continue
            if intervals is not None:
                # Sorted non-overlapping intervals on the profile's epoch-ms clock.
                idx = bisect_left(intervals, (left,)) - 1
                overlap = 0.0
                for j in range(max(0, idx), len(intervals)):
                    begin, end = intervals[j]
                    if begin >= right:
                        break
                    overlap += max(0, min(high, right, end) - max(low, left, begin))
                if not overlap:
                    continue
            key = samples["stack"][i]
            weight = (samples["threadCPUDelta"][i] or 0) / 1000 * overlap / (right-left)
            if weight <= 0:
                continue
            weights[key] += weight

        for key, weight in weights.items():
            path, sites, cursor = [], set(), key
            while cursor is not None:
                frame = stacks["frame"][cursor]
                path.extend(symbol(frame))
                if owned_lines is not None or visit_self is not None:
                    sites.update(sites_by_frame[frame])
                cursor = stacks["prefix"][cursor]
            if not path:
                path.append(("unattributed", None))
            if owned_lines is not None:
                for site in sites:
                    owned_lines[site] += weight
            if work_cpu is not None:
                # Charge each stack once per condition, including inlined copies.
                labels = [f for f, _ in path]
                native_list = any("NativeSurface" in f and "render" in f for f in labels)
                cloning = any("::clone" in f for f in labels)
                if native_list and cloning:
                    work_cpu["list_render_clone_stack"] += weight
                if any("StringListDelegate" in f and "render_item" in f for f in labels):
                    work_cpu["string_list_row_stack"] += weight
                if any("ListView" in f and ("::new" in f or "into_element" in f) for f in labels):
                    work_cpu["list_model_stack"] += weight
                if any("g0::Benchmark" in f and "body" in f for f in labels):
                    work_cpu["lab_body_stack"] += weight
                if any("draw_first_folds" in f for f in labels):
                    work_cpu["draw_first_folds"] += weight
            if visit_self is not None:
                library = None
                if key is not None:
                    frame = stacks["frame"][key]
                    resource = funcs["resource"][frames["func"][frame]]
                    if resource is not None and resource >= 0:
                        index = thread["resourceTable"]["lib"][resource]
                        if index is not None and index >= 0:
                            library = profile["libs"][index]["path"]
                visit_self(thread, path, library, weight, sites)
            phases[phase(path)] += weight
            flat[path[0]] += weight
            for node in dict.fromkeys(path):
                inclusive[node] += weight
    if not flat:
        raise ValueError("no measured-app on-CPU samples in capture window")
    return flat, inclusive, phases


def summarize(folder, binary=None):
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
    if scene == "idle":
        caret = records(lines, "P2_CARET ")
        if caret:
            record, = caret
            if record["unfocused_or_missing"] or not record["samples"] or not record["transitions"]:
                raise ValueError(f"invalid caret observation: {record}")
            operations = record["transitions"]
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
    framework = records(lines, "P2_FRAME ")
    if framework:
        if [(r["draws"],r["tick"]) for r in framework] != [(r["draws"],r["tick"]) for r in work]:
            raise ValueError("framework and Lab observations disagree")
        for row in framework:
            if row["replayed"] > row["inserted"]:
                raise ValueError("replay exceeds primitive insertions")
            row["fresh_primitives"] = row["inserted"] - row["replayed"]
        individual = [r for r in framework if r["draws"] == 1]
        if individual:
            per_draw.update({k: median(r[k] for r in individual) for k in individual[0] if k not in ("tick", "draws")})
    render_types = {}
    for line in lines:
        if line.startswith("P2_RENDER_TYPE "):
            _, count, typename = line.split(" ", 2)
            render_types[typename] = int(count)
    phase_events = [r for r in records(lines,"RUSTUI_FRAME_LOG ") if low<=r["epoch_ms"]<=high]
    phases = Counter()
    for r in phase_events:
        if "cpu_ms" in r and r["event"] != "gpu":
            phases[r["event"]] += r["cpu_ms"]
    with gzip.open(folder / "profile.json.gz", "rt") as stream:
        profile = json.load(stream)
    symbols = json.loads((folder / "profile.json.syms.json").read_text())
    load, = records(lines, "RUSTUI_G_R2_LOAD ")
    work_cpu, owned_lines = Counter(), Counter()
    exact = lab_locations(profile, load["app_pid"], binary) if binary else None
    flat, inclusive, sampled_phases = tables(profile, symbols, low, high, load["app_pid"], work_cpu, owned_lines, exact)
    def top(values, named_only=False):
        ordered = sorted(values.items(), key=lambda e: (-e[1], e[0][0], e[0][1] or ""))
        if named_only:
            ordered = [(node, v) for node, v in ordered if not node[0].startswith("0x") and node[0] != "unattributed"]
        return [dict(function=f, source=s, ms_per_unit=v/divisor) for (f,s),v in ordered[:10]]
    configs = [r for r in records(lines, "RUSTUI_PX4_LOG ") if r.get("event") == "config" and before["mach"] <= r["mach"] <= after["mach"]]
    caches = [r["values"][0] for r in configs if r["kind"] == "g53_fold_cache"]
    intervals = {}
    if scene in ("typing", "scroll", "hover"):
        draws = sorted((r["mach"], int(r["values"][0])) for r in configs if r["kind"] == "g53_frame_cause")
        keys = sorted((r["handler_mach"], r["version"]) for r in events)
        counts, secondary = Counter(), Counter()
        for (start_t,_), (end_t,_) in zip(keys, keys[1:]):
            lo, hi = bisect_left(draws, (start_t,-1)), bisect_left(draws, (end_t,-1))
            counts[hi-lo] += 1
            secondary.update(mask for _,mask in draws[lo+1:hi])
        intervals = dict(counts=counts, secondary_cause_masks=secondary, draw_markers=len(draws))
        if scene == "hover":
            def target(version):
                t = version % 42
                return min(t, 42-t)
            intervals["target_row_changes_after_first"] = sum(target(v0) != target(v1)
                for (_,v0),(_,v1) in zip(keys,keys[1:]))
    work_totals = {k:sum(r[k] for r in work) for k in
                   ("root_bodies","host_renders","hover_rows","list_renders","cloned_line_handles","rows_built")}
    sites = {f"{file}:{line}": v/divisor for (file,line),v in owned_lines.most_common()}
    return dict(scene=scene, input_intervals=intervals, rendered_types=render_types, sampled_owned_sites=sites, work_cpu_ms_per_unit={k:v/divisor for k,v in work_cpu.items()}, fold_walks=dict(observations=len(caches), zero_visits=caches.count(0),
                max_visited=max(caches, default=None)), observed_work_totals=work_totals, operations=operations, posted=end["ticks"], unit=unit, process_ms_per_unit=total_ms/divisor,
                main_ms_per_unit=main_ms/divisor, other_threads_ms_per_unit=(total_ms-main_ms)/divisor,
                single_frame_samples=len(singles), observed_draws=sum(r["draws"] for r in work),
                logged_draws=sum(r["event"]=="draw" for r in phase_events), single_frame_medians=per_draw,
                recorded_elapsed_ms_per_unit={k:v/divisor for k,v in phases.items()},
                sampled_phase_cpu_ms_per_unit={k:v/divisor for k,v in sampled_phases.items()},
                top_self=top(flat), top_inclusive=top(inclusive),
                named_self=top(flat, True), named_inclusive=top(inclusive, True))

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--binary", type=Path, help="frozen Lab executable with adjacent dSYM for source-level attribution")
    args = parser.parse_args()
    print(json.dumps(summarize(args.folder, args.binary), indent=2, allow_nan=False))
