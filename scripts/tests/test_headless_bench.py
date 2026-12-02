import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from run_headless import change, control_neutral, summarize, verdict


class HeadlessBenchTests(unittest.TestCase):
    def test_batch_cpu_and_wall_percentiles(self):
        output = ["HEADLESS_BATCH 1 0.1 0.2"]
        output.extend(f"HEADLESS_SAMPLE {n} - -" for n in range(1, 101))
        summary = summarize("\n".join(output), 100, count=False)
        self.assertEqual(summary["wall_ns"], {"min": 1, "p10": 10, "median": 50.5, "p95": 95})
        self.assertAlmostEqual(summary["cpu_s_per_op"]["median"], .003)

    def test_rejects_incomplete_and_instrumented_timed_samples(self):
        with self.assertRaises(ValueError):
            summarize("HEADLESS_BATCH 1 0.1 0.2", 100, count=False)
        with self.assertRaises(ValueError):
            summarize("HEADLESS_SAMPLE 1000 8 800", 100, count=False)

    def test_exact_allocation_totals(self):
        output = "HEADLESS_BATCH 1 0.1 0.2\n" + ("HEADLESS_SAMPLE 1000 8 800\n" * 100)
        result = summarize(output, 100, count=True)
        self.assertEqual(result["allocations"], {"min": 8, "median": 8, "max": 8})
        self.assertEqual(result["bytes_requested"], {"min": 800, "median": 800, "max": 800})

    def test_control_and_gain_require_both_metrics_in_each_run(self):
        self.assertTrue(control_neutral((3, -3)))
        self.assertFalse(control_neutral((1, 3.001)))
        baseline = {"cpu_s_per_op": {"median": 100}, "wall_ns": {"p10": 100}}
        improved = {"cpu_s_per_op": {"median": 97}, "wall_ns": {"p10": 96}}
        self.assertEqual(change(baseline, improved), (-3, -4))
        self.assertEqual(verdict([(-3, -4)] * 3), "GAIN")
        self.assertEqual(verdict([(-3, -4), (-4, -5), (-8, -2)]), "INCONCLUSIVE")
        self.assertEqual(verdict([(-3, -4)] * 2), "INCONCLUSIVE")
        self.assertEqual(verdict([(-1, 2)] * 3), "NEUTRAL")
        self.assertEqual(verdict([(4, 4)] * 3), "REGRESSION")
