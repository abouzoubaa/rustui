"""Summarize diagnostic events inside the application’s Mach interval."""
from collections import Counter
import json
from pathlib import Path
import struct

from run_p2_motion import distribution


def restrict(rows, lo, hi):
    return [r for r in rows if lo <= r.get("mach", -1) < hi]


def thread_resumes(lines, start, end, main_handle):
    names = {}
    counts = Counter()
    samples = None
    for line in lines:
        if line.startswith("THREAD "):
            _, index, handle, name = line.split(" ", 3)
            names[index] = (handle, "main" if int(handle, 16) == main_handle else name)
        elif line.startswith("RESUME "):
            _, stamp, index = line.split()
            if start <= int(stamp) < end:
                if index not in names:
                    raise ValueError("resume from unknown thread lifetime")
                counts[index] += 1
        elif line.startswith("SAMPLES "):
            samples = [int(value) for value in line.split()[1:]]
    if not samples or not samples[0] or not any(name == "main" for _, name in names.values()):
        raise ValueError("missing thread samples or main thread")
    return {"passes": samples[0], "enumeration_races": samples[1],
            "threads": [[index, *identity, counts[index]] for index, identity in names.items()]}


def summarize(folder):
    lines = (folder / "capture.log").read_text().splitlines()
    if any(line.startswith(("P24_OVERFLOW", "RUSTUI_FRAME_LOG_LOST")) for line in lines):
        raise ValueError("diagnostic event buffer overflow")
    def json_rows(prefix):
        return [json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix)]
    all_events = json_rows("RUSTUI_PX4_LOG ")
    if (folder / "inputs.bin").exists():
        ledger = (folder / "inputs.bin").read_bytes()
        lo, hi = struct.unpack_from("<QQ", ledger, 4*8)
    else:
        start, end = json_rows("RUSTUI_G0_LOG ")
        lo, hi = start["mach"], end["mach"]
    if lo >= hi:
        raise ValueError("invalid measurement interval")
    events = restrict(all_events, lo, hi)
    totals = Counter(r["event"] for r in events)
    gpui = Counter((r["kind"],r["file"],r["line"]) for r in events if r["event"] == "p24_wake")
    sites = {}
    for line in lines:
        if line.startswith("P24_SITE "):
            _, i, addr, base, source = line.split(" ", 4)
            path, symbol = source.split("\t", 1)
            sites[i] = f"{Path(path).name}+0x{int(addr,16)-int(base,16):x} {symbol}"
    calls = Counter()
    for line in lines:
        if line.startswith("P24_CALL "):
            _, when, kind, site = line.split()
            if lo <= int(when) < hi:
                calls[kind,sites[site]] += 1
    for kind in ["foreground","timer_submit"]:
        if not any(row[0]==kind for row in gpui):
            raise ValueError(f"missing {kind} probe")
    if not any(kind == "dispatch_after_f_fired" for kind, _ in calls):
        raise ValueError("no native delayed callback observed")
    if not calls or not totals["draw"]:
        raise ValueError("no active native probe or measured draws")
    os_counts, = [list(map(int,line.split()[1:])) for line in lines if line.startswith("P24_OS ")]
    counters = dict(totals)
    for name in ("foreground","background","timer_submit"):
        counters[name] = sum(n for (kind,*_),n in gpui.items() if kind == name)
    for (kind,_),n in calls.items():
        counters[kind] = counters.get(kind,0) + n
    result = dict(counts=counters, os=os_counts,
                  gpui=[[*key,n] for key,n in gpui.most_common()],
                  native=[[*key,n] for key,n in calls.most_common()])
    thread_file = folder / "thread-states.txt"
    if thread_file.is_file():
        handle, = [int(line.split()[1], 16) for line in lines if line.startswith("P24_MAIN_PTHREAD ")]
        result["thread_states"] = thread_resumes(thread_file.read_text().splitlines(), lo, hi, handle)
    if (folder / "inputs.bin").exists():
        from p23_metal import metal_motion
        result["motion"] = metal_motion(all_events, ledger, "drag")
    else:
        # Associate each painted version with the first positive display time
        # of the exact draw. Both the native input and presentation use Mach time.
        clock, = [e for e in all_events if e["event"]=="clock"]
        scale = clock["numer"]/clock["denom"]/1e9
        times = {(e["window"],e["drawable"]):e["presented_host"] for e in all_events
                 if e["event"]=="displayed" and e["presented_host"]>0}
        draws = {}
        for e in all_events:
            if e["event"] == "committed" and (e["window"],e["drawable"]) in times:
                stamp=times[e["window"],e["drawable"]]
                key=(e["window"],e["draw"])
                draws[key]=min(draws.get(key,stamp),stamp)
        result["present_gaps_ms"] = distribution([(b-a)*1000 for a,b in zip(
            sorted(t for t in draws.values() if lo*scale<=t<hi*scale),
            sorted(t for t in draws.values() if lo*scale<=t<hi*scale)[1:])])
    return result
