"""Account for each observed on-CPU interval once. Reconcile raw weights to getrusage."""

from collections import Counter, defaultdict
import argparse
import gzip
import json
from pathlib import Path

from p2_profile import lab_locations, phase, tables
from run_relative import records

CATEGORIES = (
    "AppKit",
    "QuartzCore/CoreAnimation",
    "Metal/AGX",
    "CoreFoundation/run loop",
    "libdispatch",
    "objc runtime",
    "malloc",
    "kernel/syscalls",
    "GPUI Fast",
    "GPUI Kit",
    "RustUI",
    "Lab",
    "tree-sitter",
    "Rust std/core",
    "other static library",
    "other system library",
    "unresolved",
)
CLASSES = ("REMOVABLE-RustUI", "REMOVABLE-GPUI", "REDUCIBLE-by-doing-less", "OS/driver-fixed")


def category(node, image, binary):
    name, source = node
    path = (source or "").lower()
    lib = (image or "").lower()
    if lib and lib != str(binary.resolve()).lower():
        if "libg5native" in lib:
            return "Lab"
        for tag, group in (
            ("/appkit.", "AppKit"),
            ("quartzcore", "QuartzCore/CoreAnimation"),
            ("metal", "Metal/AGX"),
            ("agx", "Metal/AGX"),
            ("iogpu", "Metal/AGX"),
            ("corefoundation", "CoreFoundation/run loop"),
            ("libdispatch", "libdispatch"),
            ("libobjc", "objc runtime"),
            ("libsystem_malloc", "malloc"),
            ("libsystem_kernel", "kernel/syscalls"),
        ):
            if tag in lib:
                return group
        return "other system library"
    if "tree-sitter" in path or name.startswith(("ts_", "tree_sitter")):
        return "tree-sitter"
    if "/rustui-gpui-fast" in path or name.startswith(("gpui::", "gpui_macos::", "gpui_apple::")):
        return "GPUI Fast"
    if any(
        x in path for x in ("/rustui-gpui-base", "/rustui-gpui-component", "/rustui-gpui-kit")
    ) or name.startswith(("gpui_base::", "gpui_component::")):
        return "GPUI Kit"
    if "/apps/" in path or name.startswith(("rustui_lab::", "p2_minimal::")):
        return "Lab"
    if (
        "/crates/rustui/" in path
        or "/crates/rustui-core/" in path
        or name.startswith(("rustui::", "rustui_core::"))
    ):
        return "RustUI"
    if "/library/" in path and ("/rustc/" in path or "/rustlib/" in path):
        return "Rust std/core"
    if (
        name == "unattributed"
        or (not lib and not path)
        or (name.startswith("0x") and (not path or path == lib))
    ):
        return "unresolved"
    return "other static library"


def role(t, path):
    if t.get("isMainThread"):
        return "main"
    stack = " ".join(n for n, _ in path).lower()
    if any(
        n in stack
        for n in ("draw_first_background", "syntaxhighlighter", "tree_sitter", "ts_parser")
    ):
        return "highlighter/parse"
    if any(n in stack for n in ("agx", "iogpu", "mtlcommand", "metal::", "metal_renderer", "_mtl")):
        return "Metal/AGX"
    if any(n in stack for n in ("timer", "delayuntil", "dispatch_after")):
        return "timers"
    if "nseventthread" in t["name"].lower():
        return "AppKit event thread"
    if any(n in stack for n in ("_dispatch_", "_pthread_wqthread", "__workq_kernreturn")):
        return "libdispatch/workqueue"
    return "other"


def cost_class(lib, path):
    # This class holds cadence/output fixed. A system leaf below an identified
    # submission, wake or draw could instead be avoided by eliminating that demand.
    if lib == "unresolved":
        return "REDUCIBLE-by-doing-less"
    if lib in (
        "RustUI",
        "GPUI Fast",
        "GPUI Kit",
        "Lab",
        "tree-sitter",
        "Rust std/core",
        "other static library",
        "malloc",
    ):
        return "REDUCIBLE-by-doing-less"
    if any(
        any(
            tag in name
            for tag in (
                "metal_renderer::",
                "presentDrawable",
                "nextDrawable",
                "Window::draw",
                "Window::present",
                "schedule_frame",
                "dispatch_after",
            )
        )
        for name, _ in path
    ):
        return "REDUCIBLE-by-doing-less"
    return "OS/driver-fixed"


def inverse_windows(lines, start, end):
    """Only completed Cocoa x/backspace inverses with an earlier applied result."""
    inputs = sorted(
        (r["handler_mach"], r["version"])
        for r in records(lines, "L1_NATIVE ")
        if r["event"] == "native"
        and r["kind"] == 0
        and start["mach"] <= r["handler_mach"] < end["mach"]
    )
    configs = records(lines, "RUSTUI_PX4_LOG ")
    markers = {
        tag: sorted((r["mach"], int(r["values"][0])) for r in configs if r.get("kind") == tag)
        for tag in ("g53_kit_text_applied", "g53_highlight_applied")
    }
    completed = {}
    windows = []

    def epoch(mach):
        return start["epoch_ms"] + (mach - start["mach"]) * (
            end["epoch_ms"] - start["epoch_ms"]
        ) / (end["mach"] - start["mach"])

    for (begin, version), (stop, _) in zip(inputs, inputs[1:]):
        edit = [(ts, n) for ts, n in markers["g53_kit_text_applied"] if begin <= ts < stop]
        applied = [(ts, n) for ts, n in markers["g53_highlight_applied"] if begin <= ts < stop]
        if (
            len(edit) != 1
            or len(applied) != 1
            or edit[0][1] != applied[0][1]
            or edit[0][0] >= applied[0][0]
        ):
            continue
        size = edit[0][1]
        completed[version] = size
        if (
            version % 2 == 0
            and completed.get(version - 2) == size
            and completed.get(version - 1) == size + 1
        ):
            windows.append((epoch(edit[0][0]), epoch(applied[0][0])))
    return windows


# Native tree-sitter is statically linked. Identify private C helpers only when
# their definition is unique in the resolved version's source, never by address.
def tree_sources(binary):
    build = binary.parent / "plain.build"
    manifests = set()
    for line in build.read_text().splitlines():
        obj = json.loads(line)
        if (
            obj.get("target", {}).get("name") == "tree_sitter"
            and obj.get("reason") == "compiler-artifact"
        ):
            manifests.add(Path(obj["manifest_path"]))
    if len(manifests) != 1:
        return {}
    # Cargo may use a prepared but hash-identical offline source directory.
    src = Path("vendor") / manifests.pop().parent.name / "src"
    result = {}
    functions = (
        "ts_subtree_get_changed_ranges",
        "iterator_descend",
        "iterator_advance",
        "ts_query_cursor__advance",
        "ts_tree_cursor_child_iterator_next",
        "ts_subtree_summarize_children",
        "ts_tree_cursor_current_status",
        "ts_parser_parse",
        "ts_tree_cursor_goto_first_child_internal",
    )
    for path in src.glob("*.c"):
        for ln, line in enumerate(path.read_text().splitlines(), 1):
            if not line or line[0].isspace():
                continue
            for name in functions:
                if name + "(" in line:
                    result.setdefault(name, []).append(f"{path}:{ln}")
    return {name: fs[0] for name, fs in result.items() if len(fs) == 1}


def analyze(folder, binary):
    report = json.loads((folder / "result.json").read_text())
    if not report["qualified"]:
        raise ValueError("unqualified run")
    lines = (folder / "capture.log").read_text().splitlines()
    start, end = records(lines, "RUSTUI_G0_LOG ")
    process = (end["cpu_user_s"] + end["cpu_sys_s"]) * 1000
    units = report["metrics"]["operations"]
    pid = report["window"]["app_pid"]
    with gzip.open(folder / "profile.json.gz", "rt") as f:
        profile = json.load(f)
    syms = json.loads((folder / "profile.json.syms.json").read_text())
    exact = lab_locations(profile, pid, binary)
    c_sources = tree_sources(binary)
    libs = Counter()
    classes = Counter()
    role_classes = defaultdict(Counter)
    thread_cpu = Counter()
    thread_roles = defaultdict(Counter)
    library_roles = defaultdict(Counter)
    other = Counter()
    state = Counter()
    paths = defaultdict(Counter)
    category_classes = defaultdict(Counter)
    groups = Counter()
    highlighter = Counter()
    diff_calls = Counter()
    thread_names = {}

    def visit(t, path, image, ms, sites):
        leaf = path[0]
        if leaf[0] in c_sources and (leaf[1] is None or leaf[1] == str(binary.resolve())):
            leaf = (leaf[0], c_sources[leaf[0]])
        lib = category(leaf, image, binary)
        klass = cost_class(lib, path)
        libs[lib] += ms
        classes[klass] += ms
        category_classes[lib][klass] += ms
        tid = int(t["tid"])
        name = t["name"]
        thread_cpu[tid] += ms
        thread_names[tid] = name
        label = role(t, path)
        thread_roles[tid][label] += ms
        groups[label] += ms
        library_roles[lib][label] += ms
        role_classes[label][klass] += ms
        ph = phase(path)
        if ph == "state update":
            state[leaf] += ms
        if ph == "unattributed/other":
            other[leaf] += ms
            # Store the heaviest observed path for this leaf; do not charge its ancestors.
            paths[leaf][tuple(n for n, _ in path)] += ms
        if any("draw_first_background" in n for n, _ in path):
            for tag in (
                "ts_tree_get_changed_ranges",
                "ts_query_cursor_next_capture",
                "ts_parser_parse",
                "draw_first_folds",
            ):
                if any(tag in n for n, _ in path):
                    highlighter[tag] += ms
                    break
        if any(
            "ts_tree_get_changed_ranges" in n or "ts_subtree_get_changed_ranges" in n
            for n, _ in path
        ):
            # The nearest actual call site wins. A fold call can also have its outer parse frame.
            if any(f.endswith("/draw_first_folds.rs") and 99 <= line <= 107 for f, line in sites):
                site = "fold ranges"
            elif any(
                f.endswith("/draw_first_background.rs") and 80 <= line <= 99 for f, line in sites
            ):
                site = "injection ranges"
            elif any(
                f.endswith("/draw_first_background.rs") and 181 <= line <= 198 for f, line in sites
            ):
                site = "visible highlight range"
            else:
                site = "other/unresolved call site"
            diff_calls[site] += ms

    tables(profile, syms, start["epoch_ms"], end["epoch_ms"], pid, exact=exact, visit_self=visit)
    windows = inverse_windows(lines, start, end) if report["scene"] == "typing" else []
    inverse = Counter()

    def returning(t, path, image, ms, sites):
        # Limit to actual background compute, excluding waits, the main thread,
        # context switching and the UI work required to install a restored result.
        if not t.get("isMainThread") and any(
            "draw_first_background" in n or (f and f.endswith("/draw_first_background.rs"))
            for n, f in path
        ):
            leaf = path[0]
            if leaf[0] in c_sources and (not leaf[1] or leaf[1] == str(binary.resolve())):
                leaf = (leaf[0], c_sources[leaf[0]])
            lib = category(leaf, image, binary)
            if lib not in ("kernel/syscalls", "unresolved"):
                inverse[lib, role(t, path), cost_class(lib, path)] += ms

    if windows:
        tables(
            profile,
            syms,
            start["epoch_ms"],
            end["epoch_ms"],
            pid,
            exact=exact,
            visit_self=returning,
            intervals=windows,
        )
        for (lib, label, orig), amount in inverse.items():
            role_classes[label][orig] -= amount
            role_classes[label]["REMOVABLE-GPUI"] += amount
            classes[orig] -= amount
            classes["REMOVABLE-GPUI"] += amount
            category_classes[lib][orig] -= amount
            category_classes[lib]["REMOVABLE-GPUI"] += amount
    total = sum(libs.values())

    def top(counter, n):
        return [dict(symbol=k[0], file=k[1], ms=v / units) for k, v in counter.most_common(n)]

    ranked_other = other.most_common()

    def named(node):
        return node[0] != "unattributed" and not node[0].startswith("0x")

    top_other = top(Counter({node: ms for node, ms in ranked_other if named(node)}), 15)
    opaque = [
        dict(symbol=node[0], file=node[1], ms=ms / units, rank=rank)
        for rank, (node, ms) in enumerate(ranked_other[:15], 1)
        if not named(node)
    ]
    for entry in [*top_other, *opaque]:
        stack, weight = paths[(entry["symbol"], entry["file"])].most_common(1)[0]
        # Retain the whole path in the analysis artifact. The report abbreviates long paths.
        entry.update(path=list(stack), representative_ms=weight / units)

    def per(counter):
        return {k: v / units for k, v in counter.items()}

    inverse_by_lib = Counter()
    for (lib, _, _), amount in inverse.items():
        inverse_by_lib[lib] += amount
    return dict(
        role_classes={k: per(v) for k, v in role_classes.items()},
        inverse_windows=len(windows),
        inverse_cpu=per(inverse_by_lib),
        process=process / units,
        sampled=total / units,
        residual=(process - total) / units,
        residual_pct=100 * (process - total) / process,
        libs=per(libs),
        classes=per(classes),
        category_classes={k: per(v) for k, v in category_classes.items()},
        roles=per(groups),
        library_roles={k: per(v) for k, v in library_roles.items()},
        threads=[
            dict(tid=tid, name=thread_names[tid], cpu=v / units, roles=per(thread_roles[tid]))
            for tid, v in thread_cpu.most_common()
        ],
        state=top(state, 10),
        state_total=sum(state.values()) / units,
        other=top_other,
        other_opaque=opaque,
        other_total=sum(other.values()) / units,
        unknown=libs["unresolved"] / units,
        highlighter=per(highlighter),
        diff_calls=per(diff_calls),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("binary", type=Path)
    a = p.parse_args()
    print(json.dumps(analyze(a.folder, a.binary), allow_nan=False, indent=2))
