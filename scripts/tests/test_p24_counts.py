import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from p24_counts import thread_resumes


class WakeMeasurementTest(unittest.TestCase):
    def test_wait_to_execution_observations_use_two_boundaries_and_thread_lifetimes(self):
        rows = [
            "THREAD 0 1a (unnamed)", "THREAD 1 2b worker", "THREAD 2 2b worker",
            "RESUME 9 0", "RESUME 10 0", "RESUME 19 2", "RESUME 20 2", "SAMPLES 20 1",
        ]
        result = thread_resumes(rows, 10, 20, 0x1A)
        self.assertEqual(result["threads"], [
            ["0", "1a", "main", 1], ["1", "2b", "worker", 0], ["2", "2b", "worker", 1],
        ])
        self.assertEqual((result["passes"], result["enumeration_races"]), (20, 1))
        with self.assertRaisesRegex(ValueError, "unknown thread lifetime"):
            thread_resumes(["RESUME 10 9"], 10, 20, 0x1A)
        with self.assertRaisesRegex(ValueError, "missing thread samples"):
            thread_resumes(rows[:-1], 10, 20, 0x1A)
