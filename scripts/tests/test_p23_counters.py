import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from p23_counters import block_counters


class HardwareCountersTest(unittest.TestCase):
    def read(self, rows):
        return block_counters(["P23_HW " + " ".join(map(str, row)) for row in rows],
                              43, [100, 20100], .001, 100, .2)

    def rows(self):
        # Large cumulative counters must be subtracted as integers.
        n = 2**58
        return [[0, 43, 100, 101, 6, 0, 0, n, n, n],
                [1, 43, 20100, 20102, 6, 0, 0, n+300, n+700, n+500]]

    def test_boundaries_deltas_and_common_denominator(self):
        result = self.read(self.rows())
        self.assertEqual(result["totals"], {"instructions": 300, "cycles": 700, "energy_nj": 500})
        self.assertEqual(result["per_op"], {"instructions": 3, "cycles": 7, "energy_nj": 5, "cpu_s": .002})
        self.assertEqual(result["energy_status"], "available")

    def test_energy_unavailable_is_explicit(self):
        for flavor in (4, 6):
            rows = self.rows()
            for row in rows:
                row[4], row[9] = flavor, 0
            if flavor == 4:
                rows[0][6] = 22
            result = self.read(rows)
            self.assertIsNone(result["per_op"]["energy_nj"])
            if flavor == 4:
                self.assertIsNone(result["boundaries"][0]["energy_nj"])
            self.assertIn("unavailable", result["energy_status"])
            self.assertEqual(result["per_op"]["instructions"], 3)

    def test_no_substitution_for_failed_or_missing_reads(self):
        with self.assertRaisesRegex(ValueError, "two boundaries"):
            self.read([])
        for col, value in [(0, 0), (1, 44), (2, 20060), (3, 20130), (4, 4),
                           (7, 2**58), (8, 0), (9, 2**58-1)]:
            rows = self.rows()
            rows[1][col] = value
            with self.subTest(col=col), self.assertRaises(ValueError):
                self.read(rows)
        rows = self.rows()
        rows[1][5] = 1
        with self.assertRaisesRegex(RuntimeError, "proc_pid_rusage V6 for PID 43 failed"):
            self.read(rows)
