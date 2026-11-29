"""Map positive MTLDrawable presentation times to the positions in submitted draws."""
from collections import Counter
from math import isfinite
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


def metal_motion(events, ledger, scene):
    words = struct.unpack(f"<{len(ledger)//8}Q", ledger)
    _, _, numer, denom, start, end, posted_count, hz, *_ = words[:12]
    scale = numer / denom / 1e9
    marker = "g53_list_paint_offset" if scene == "scroll" else "p23_card_position"
    active, positions, commits, displayed = {}, {}, {}, {}
    for e in events:
        w = e.get("window")
        if e["event"] == "draw":
            # A replayed view keeps the previous geometry until a new paint supplies it.
            previous = positions.get((w, active.get(w)))
            active[w] = e["draw"]
            positions[(w, e["draw"])] = previous
        elif e.get("kind") == marker:
            positions[(w, active[w])] = position_id(scene, e["values"])
        elif e["event"] == "committed":
            key = w, e["drawable"]
            if key in commits:
                raise ValueError("duplicate drawable commit")
            commits[key] = e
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
        seq = positions[(key[0], commit["draw"])]
        if seq is None or not 0 <= seq <= posted_count:
            raise ValueError("presented geometry lacks a matching scripted position")
        ordered.append((t, seq))
    changes, latencies = [], []
    previous = 0
    sorted_frames = sorted(ordered)
    for i, (t, seq) in enumerate(sorted_frames):
        if i and sorted_frames[i-1][0] == t:
            raise ValueError("ambiguous presentation timestamp")
        if seq < previous:
            raise ValueError("presented position went backwards")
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
    return dict(presented=len(ordered), changed=len(changes), unshown=unshown,
                intervals=len(gaps), one_refresh=slots[1], one_refresh_pct=100*slots[1]/len(gaps),
                motion_ms=distribution(gaps), input_to_metal_ms=distribution(latencies))
