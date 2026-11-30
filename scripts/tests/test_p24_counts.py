import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from p24_counts import preceding_callback_delays, summarize


class WakeMeasurementTest(unittest.TestCase):
    def test_blink_timing_requires_a_distinct_callback_for_each_displayed_draw(self):
        times = preceding_callback_delays({1: 101, 2: 202, 3: 300}, {1: .124, 2: .226, 3: .325},
                                          [100, 200], .001, 100, 300)
        self.assertEqual(times["matched"], 2)
        self.assertAlmostEqual(times["to_presentation_ms"]["median"], 25)
        with self.assertRaisesRegex(ValueError, "unique preceding callback"):
            preceding_callback_delays({1: 101, 2: 110}, {1: .124, 2: .126}, [100], .001, 100, 300)

    def test_delayed_submission_and_actual_firing_are_counted_separately_within_window(self):
        rows = []
        def emit(prefix, **fields):
            rows.append(f"{prefix} {json.dumps(fields)}")

        for tick in (10, 20):
            emit("RUSTUI_G0_LOG", mach=tick)
        emit("RUSTUI_PX4_LOG", event="clock", numer=1, denom=1)
        emit("RUSTUI_PX4_LOG", event="draw", mach=15)
        for kind, tick in (("foreground", 10), ("timer_submit", 18), ("timer_submit", 20)):
            emit("RUSTUI_PX4_LOG", event="p24_wake", kind=kind, mach=tick, file="test.rs", line=42)
        rows += ["P24_SITE 1 0x45 0x40 test-lib\tcallback", "P24_OS 17 8 2",
                 "P24_CALL 9 dispatch_after_f 1", "P24_CALL 10 dispatch_after_f_fired 1",
                 "P24_CALL 12 dispatch_after_f 1", "P24_CALL 16 dispatch_after_f 1",
                 "P24_CALL 20 dispatch_after_f_fired 1"]
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            log = folder / "capture.log"
            log.write_text("\n".join(rows))
            result = summarize(folder)
            counts = result["counts"]
            self.assertEqual((counts["timer_submit"], counts["dispatch_after_f"], counts["dispatch_after_f_fired"]),
                             (1, 2, 1))
            self.assertEqual(result["os"], [17, 8, 2])
            self.assertIn(["dispatch_after_f_fired", "test-lib+0x5 callback", 1], result["native"])
            log.write_text("\n".join(rows + ["P24_OVERFLOW 10"]))
            with self.assertRaisesRegex(ValueError, "buffer overflow"):
                summarize(folder)
