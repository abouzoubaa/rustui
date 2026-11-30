"""Map positive MTLDrawable presentation times to the positions in submitted draws."""
from collections import Counter
from math import hypot, isfinite
import struct

from run_p2_motion import distribution


class ClockMismatch(ValueError):
    """The callback and the input ledger disagree on the host clock."""


def position_id(scene, values):
    x, y = values[:2]
    if scene == "scroll":
        n = round(-y)
        if abs(n + y) > .001 or n < 0:
            raise ValueError(f"off-script scroll offset {y}")
        return n
    step = round((x - 80) / 3)
    lane = round((y - 80 - 1.5 * step) / 2)
    if (not 0 <= step <= 240 or lane < 0 or abs(x - 80 - 3*step) > .001
            or abs(y - 80 - 1.5*step - 2*lane) > .001):
        raise ValueError(f"off-script card position {x}, {y}")
    return lane*240 + (240-step if lane%2 else step)


def metal_motion(events, ledger, scene, *, include_samples=False):
    words = struct.unpack(f"<{len(ledger)//8}Q", ledger)
    _, _, numer, denom, start, end, posted_count, hz, *_ = words[:12]
    pixels_per_point = words[11]
    scale = numer / denom / 1e9
    marker = "g53_list_paint_offset" if scene == "scroll" else "p23_card_position"
    active, positions, commits, displayed = {}, {}, {}, {}
    unused = set()
    for e in events:
        w = e.get("window")
        if e["event"] == "draw":
            # A replayed view keeps the previous geometry until a new paint supplies it.
            previous = positions.get((w, active.get(w)))
            active[w] = e["draw"]
            positions[(w, e["draw"])] = previous
        elif e.get("kind") == marker:
            x, y = e["values"][:2]
            positions[(w, active[w])] = (position_id(scene, (x, y)), x, y)
        elif e["event"] == "committed":
            key = w, e["drawable"]
            if key in commits:
                raise ValueError("duplicate drawable commit")
            commits[key] = e
        elif e["event"] == "released" and e.get("reason") == "unused":
            unused.add((w, e["drawable"]))
        elif e["event"] == "displayed":
            key = w, e["drawable"]
            if key in displayed:
                raise ValueError("duplicate drawable callback")
            displayed[key] = e
    if any(start <= e["mach"] < end and k not in displayed for k, e in commits.items()):
        raise ValueError("missing presented callbacks for measured commits")
    ordered = []
    unshown = 0
    for key, e in displayed.items():
        t = e["presented_host"]
        if key not in commits:
            if key in unused and t == 0:
                continue  # An unused pool drawable never carried a submitted frame.
            raise ValueError(f"presentation callback without a matching commit: {key}")
        commit = commits[key]
        if not isfinite(t) or t < 0:
            raise ValueError("invalid presentation timestamp")
        if t == 0:
            unshown += start <= commit["mach"] < end
            continue
        if abs(e["callback_mach"] * scale - e["callback_host"]) > .001:
            raise ClockMismatch("Metal host and native input clocks disagree")
        if not start*scale <= t < end*scale:
            continue
        position = positions[(key[0], commit["draw"])]
        if position is None or not 0 <= position[0] <= posted_count:
            raise ValueError("presented geometry lacks a matching scripted position")
        ordered.append((t, *position))
    changes, latencies = [], []
    previous = 0
    sorted_frames = sorted(ordered)
    steps_px = []
    single_steps = 0
    for i, (t, seq, x, y) in enumerate(sorted_frames):
        if i and sorted_frames[i-1][0] == t:
            raise ValueError("ambiguous presentation timestamp")
        if seq < previous:
            raise ValueError("presented position went backwards")
        if i:
            _, last_seq, last_x, last_y = sorted_frames[i-1]
            steps_px.append(hypot(x - last_x, y - last_y) * pixels_per_point)
            single_steps += seq - last_seq == 1
        if seq != previous:
            posted = words[12+seq*5+1]
            if not posted or t < posted*scale:
                raise ValueError("presented position predates its input")
            changes.append(t)
            latencies.append((t-posted*scale)*1000)
        previous = seq
    if len(changes) < 2:
        raise ValueError("missing presented position changes")
    gaps = [(b-a)*1000 for a,b in zip(changes, changes[1:])]
    slots = Counter(int(g*hz/1000+.5) for g in gaps)
    result = dict(presented=len(ordered), changed=len(changes), unshown=unshown,
                intervals=len(gaps), one_refresh=slots[1], one_refresh_pct=100*slots[1]/len(gaps),
                missed_refreshes=sum((periods - 1) * count for periods, count in slots.items() if periods > 1),
                screen_step_px=distribution(steps_px), single_step_pct=100 * single_steps / len(steps_px),
                motion_ms=distribution(gaps), input_to_metal_ms=distribution(latencies))
    if include_samples:
        result["samples"] = {"motion_ms": gaps, "input_to_metal_ms": latencies, "screen_step_px": steps_px}
    return result
