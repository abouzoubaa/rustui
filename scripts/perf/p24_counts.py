"""Summarize diagnostic events inside the application’s Mach interval."""
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import struct

from run_p2_motion import distribution


def restrict(rows, lo, hi):
    return [r for r in rows if lo <= r.get("mach", -1) < hi]


def preceding_callback_delays(draws, presented, callbacks, scale, start, end):
    """Join by draw, then select the closest preceding observed delayed callback."""
    fired = sorted(callbacks)
    delays = []
    draw_lags = []
    used = set()
    for draw, display_time in presented.items():
        tick = draws.get(draw)
        if tick is None or not start <= tick < end:
            continue
        index = bisect_right(fired, tick) - 1
        if index < 0 or index in used:
            raise ValueError("missing unique preceding callback for visible blink")
        used.add(index)
        draw_lags.append((tick - fired[index]) * scale * 1000)
        delays.append((display_time - fired[index] * scale) * 1000)
    if not delays or min(delays) < 0:
        raise ValueError("invalid blink presentation time")
    return dict(matched=len(delays), before_draw_ms=distribution(draw_lags),
                to_presentation_ms=distribution(delays))


def summarize(folder):
    lines = (folder / "capture.log").read_text().splitlines()
    if any(line.startswith(("P24_OVERFLOW", "RUSTUI_FRAME_LOG_LOST")) for line in lines):
        raise ValueError("diagnostic event buffer overflow")

    def json_rows(prefix):
        return [json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix)]

    all_events = json_rows("RUSTUI_PX4_LOG ")
    if (folder / "inputs.bin").exists():
        ledger = (folder / "inputs.bin").read_bytes()
        lo, hi = struct.unpack_from("<QQ", ledger, 4 * 8)
    else:
        start, end = json_rows("RUSTUI_G0_LOG ")
        lo, hi = start["mach"], end["mach"]
    if lo >= hi:
        raise ValueError("invalid measurement interval")
    events = restrict(all_events, lo, hi)
    totals = Counter(r["event"] for r in events)
    gpui = Counter((r["kind"], r["file"], r["line"]) for r in events if r["event"] == "p24_wake")
    sites = {}
    for line in lines:
        if line.startswith("P24_SITE "):
            _, i, addr, base, source = line.split(" ", 4)
            path, symbol = source.split("\t", 1)
            sites[i] = f"{Path(path).name}+0x{int(addr, 16) - int(base, 16):x} {symbol}"
    calls = Counter()
    callbacks = []
    for line in lines:
        if line.startswith("P24_CALL "):
            _, when, kind, site = line.split()
            stamp = int(when)
            if kind == "dispatch_after_f_fired":
                callbacks.append(stamp)
            if lo <= stamp < hi:
                calls[kind, sites[site]] += 1
    for kind in ("foreground", "timer_submit"):
        if not any(row[0] == kind for row in gpui):
            raise ValueError(f"missing {kind} probe")
    if not any(kind == "dispatch_after_f_fired" for kind, _ in calls):
        raise ValueError("no native delayed callback observed")
    if not calls or not totals["draw"]:
        raise ValueError("no active native probe or measured draws")
    os_counts, = [list(map(int, line.split()[1:])) for line in lines if line.startswith("P24_OS ")]
    counters = dict(totals)
    for name in ("foreground", "background", "timer_submit"):
        counters[name] = sum(n for (kind, *_), n in gpui.items() if kind == name)
    for (kind, _), n in calls.items():
        counters[kind] = counters.get(kind, 0) + n
    result = dict(counts=counters, os=os_counts,
                  gpui=[[*key, n] for key, n in gpui.most_common()],
                  native=[[*key, n] for key, n in calls.most_common()])
    if (folder / "inputs.bin").exists():
        from p23_metal import metal_motion
        result["motion"] = metal_motion(all_events, ledger, "drag")
    else:
        # Associate each painted version with the first positive display time
        # of the exact draw. Both the native input and presentation use Mach time.
        clock, = [e for e in all_events if e["event"] == "clock"]
        scale = clock["numer"] / clock["denom"] / 1e9
        times = {(e["window"], e["drawable"]): e["presented_host"] for e in all_events
                 if e["event"] == "displayed" and e["presented_host"] > 0}
        draws = {}
        for e in all_events:
            if e["event"] == "committed" and (e["window"], e["drawable"]) in times:
                stamp = times[e["window"], e["drawable"]]
                key = (e["window"], e["draw"])
                draws[key] = min(draws.get(key, stamp), stamp)
        if start.get("scene") == "idle":
            draw_start = {(e["window"], e["draw"]): e["mach"] for e in all_events if e["event"] == "draw"}
            result["blink"] = preceding_callback_delays(draw_start, draws, callbacks, scale, lo, hi)
        shown = sorted(t for t in draws.values() if lo * scale <= t < hi * scale)
        result["present_gaps_ms"] = distribution([(b - a) * 1000 for a, b in zip(shown, shown[1:])])
        keys = {e["version"]: e["handler_mach"] for e in json_rows("L1_NATIVE ")
                if e["event"] == "native" and e["kind"] == 0 and lo <= e["handler_mach"] < hi}
        if keys:
            displays = {}
            for row in json_rows("RUSTUI_INPUT_LOG "):
                if row["event"] == "presented" and row["valid"]:
                    v = row["version"]
                    displays[v] = min(displays.get(v, row["presented_time"]), row["presented_time"])
            visible = sorted(keys.keys() & displays.keys())
            delays = [(displays[v] - keys[v] * scale) * 1000 for v in visible]
            if any(ms < 0 for ms in delays):
                raise ValueError("presentation predates its native key")
            result["typing"] = dict(delivered=len(keys), shown=len(visible),
                                    handler_to_metal_ms=distribution(delays))
    return result
