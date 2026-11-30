"""Script the Lab's Rust text from the benchmark runner, outside the measured PID."""
import ctypes
import json
import math
import mmap
import struct

from run_p2_refresh_slots import mach_clock, sleep_to

LEFT, RIGHT, BACKSPACE = 0xF702, 0xF703, 127
KEY_CODES = {LEFT: 123, RIGHT: 124, BACKSPACE: 51, 10: 36, 32: 49}


def post_keys(pid, keys, start, scale):
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cg.CGPreflightPostEventAccess.restype = ctypes.c_bool
    cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    cg.CGEventKeyboardSetUnicodeString.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint16)]
    cg.CGEventSetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int64]
    cg.CGEventPostToPid.argtypes = [ctypes.c_int, ctypes.c_void_p]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    if not cg.CGPreflightPostEventAccess():
        raise RuntimeError("benchmark runner lacks permission to post native keys")
    for index, code in enumerate(keys, 1):
        sleep_to(start + round((index - .5) / 10 / scale), scale)
        for down in (True, False):
            event = cg.CGEventCreateKeyboardEvent(None, KEY_CODES.get(code, 0), down)
            if not event:
                raise RuntimeError("could not create native keyboard event")
            try:
                if code not in (LEFT, RIGHT, BACKSPACE, 10):
                    char = ctypes.c_uint16(code)
                    cg.CGEventKeyboardSetUnicodeString(event, 1, ctypes.byref(char))
                if down:
                    cg.CGEventSetIntegerValueField(event, 42, 0x4C31000000000000 | index)
                cg.CGEventPostToPid(pid, event)
            finally:
                cf.CFRelease(event)


def publish_log_appends(ledger, count, start, scale):
    """Publish the same positions as the native ledger's motion driver."""
    posted = {}
    clock = mach_clock()
    with ledger.open("r+b") as file, mmap.mmap(file.fileno(), 96) as header:
        for index in range(1, count + 1):
            sleep_to(start + round((index - .5) / 10 / scale), scale)
            posted[index] = clock()
            struct.pack_into("<Q", header, 6 * 8, index)
    return posted


def latency_metrics(lines, scene, seconds, header, scale, distribution, external_events, cpu_window):
    def rows(prefix):
        return (json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix))

    count = seconds * 10
    events = list(rows("RUSTUI_INPUT_LOG "))
    if scene == "typing":
        if f"P4_TYPING_FINAL {count} true" not in lines:
            raise ValueError("the editor did not reach the scheduled reference text")
        keys = {event["version"]: event["handler_mach"] * scale for event in rows("L1_NATIVE ")
                if event["event"] == "native" and event["kind"] == 0 and event["consumed"]
                and header[4] <= event["handler_mach"] < header[5]}
        if set(keys) != set(range(1, count + 1)):
            raise ValueError("lost, unconsumed, or late native typing events")
        begin = keys
        scene = "native"
    else:
        if f"P4_LOG_APPENDS {count}" not in lines:
            raise ValueError("incomplete log appends")
        handled = [(e["version"], e["mach"]) for e in rows("RUSTUI_PX4_LOG ")
                   if e["event"] == "handled" and e.get("scene") == scene]
        if [version for version, _ in handled] != list(range(1, count + 1)):
            raise ValueError("missing or repeated log append timestamps")
        start, stop = cpu_window
        for version, tick in handled:
            if not start <= external_events[version] <= tick < stop:
                raise ValueError(f"log append {version} was outside its measured CPU window")
        begin = {index: tick * scale for index, tick in external_events.items()}
    shown = {}
    for frame in events:
        if frame["scene"] != scene or frame["event"] != "presented" or not frame["valid"]:
            continue
        stamp = frame["presented_time"]
        if math.isfinite(stamp) and stamp > 0:
            for version in range(frame["first_visible"], frame["version"] + 1):
                shown[version] = min(shown.get(version, stamp), stamp)
    durations = [1000 * (shown[k] - start) for k, start in begin.items() if k in shown]
    if not durations or min(durations) < 0:
        raise ValueError("no valid display timestamps after input")
    return {"input_posts": count, "latency_samples": len(durations), "latency_ms": distribution(durations)}
