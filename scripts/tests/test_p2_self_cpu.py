import json
from pathlib import Path
import sys
import unittest
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from p2_profile import tables
from p2_self_cpu import category, inverse_windows
from run_p2_cpu import equivalent_controls


class SelfAttributionTests(unittest.TestCase):
    def test_inline_self_and_thread_are_charged_once(self):
        thread = dict(
            pid=7,
            tid=2,
            registerTime=0,
            stringArray=["caller", "leaf"],
            resourceTable={},
            frameTable={"func": [0, 1]},
            funcTable={"resource": [None, None], "name": [0, 1]},
            stackTable={"frame": [0, 1], "prefix": [None, 0]},
            samples={"time": [1, 2], "threadCPUDelta": [1000, 1000], "stack": [1, 1]},
        )
        profile = dict(meta={"startTime": 0}, threads=[thread, dict(thread, pid=8)], libs=[])
        self_time = Counter()

        def visit(t, path, image, ms, sites):
            self_time[(t["tid"], path[0][0])] += ms

        tables(profile, dict(string_table=[], data=[]), 0.5, 2, 7, visit_self=visit)
        self.assertEqual(self_time, {(2, "leaf"): 1.5})

        self_time.clear()
        tables(
            profile,
            dict(string_table=[], data=[]),
            0.5,
            2,
            7,
            visit_self=visit,
            intervals=[(0.6, 0.8), (1.2, 1.65)],
        )
        self.assertAlmostEqual(self_time[(2, "leaf")], 0.65)

    def test_inverse_requires_prior_result_and_one_unambiguous_edit(self):
        lines = []
        for version in range(1, 6):
            tick = version * 10
            size = 100 + version % 2
            lines.append(
                "L1_NATIVE "
                + json.dumps(dict(event="native", kind=0, handler_mach=tick, version=version))
            )
            for kind, offset in [("g53_kit_text_applied", 1), ("g53_highlight_applied", 3)]:
                lines.append(
                    "RUSTUI_PX4_LOG "
                    + json.dumps(dict(kind=kind, mach=tick + offset, values=[size]))
                )
        start = dict(mach=0, epoch_ms=1000)
        end = dict(mach=60, epoch_ms=1060)
        self.assertEqual(inverse_windows(lines, start, end), [(1041.0, 1043.0)])
        missing_earlier_result = [line for line in lines if '"mach": 23' not in line]
        self.assertEqual(inverse_windows(missing_earlier_result, start, end), [])
        two_edits = [*lines, lines[10]]
        self.assertEqual(inverse_windows(two_edits, start, end), [])

    def test_system_image_takes_precedence_over_static_symbol_name(self):
        self.assertEqual(
            category(("clone", None), "/usr/lib/system/libsystem_malloc.dylib", Path("plain")),
            "malloc",
        )
        self.assertEqual(
            category(("f", "/repo/crates/rustui-gpui-fast/src/app.rs"), None, Path("plain")),
            "GPUI Fast",
        )

    def test_equal_totals_cannot_hide_a_double_submission_and_a_missed_toggle(self):
        good = dict(
            changes=120,
            draws=120,
            gpu_submissions=120,
            displayed=120,
            gpu_per_change={"1": 120},
            draws_per_change={"1": 120},
        )
        self.assertTrue(equivalent_controls(good, good))
        self.assertFalse(
            equivalent_controls(good, dict(good, gpu_per_change={"0": 1, "1": 118, "2": 1}))
        )
        self.assertFalse(equivalent_controls(good, dict(good, displayed=119)))
