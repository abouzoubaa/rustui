from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from p2_profile import tables
from run_p2_audit import LoadError, profile_label, profile_thermal


class FrameAttribution(unittest.TestCase):
    def test_profiling_load_boundaries(self):
        self.assertEqual(profile_label(10, 7, 2), "quiet")
        self.assertEqual(profile_label(9, 200, 11), "loaded")
        with self.assertRaises(LoadError):
            profile_label(5, 5, 200.01)
        with self.assertRaises(ValueError):
            profile_label(float("nan"))

    def test_profile_rejects_thermal_or_scheduler_throttling(self):
        for status in ("thermal warning level = 1", "Performance Warning Level: 2", "CPU_Scheduler_Limit = 80"):
            with self.subTest(status=status), patch("run_p2_audit.thermal", return_value=status), self.assertRaises(LoadError):
                profile_thermal()
        with patch("run_p2_audit.thermal", return_value="CPU_Available_CPUs = 5"), \
                patch("run_p2_audit.subprocess.check_output", return_value="10"), self.assertRaises(LoadError):
            profile_thermal()
        normal = "No thermal warning level has been recorded"
        with patch("run_p2_audit.thermal", return_value=normal):
            self.assertEqual(profile_thermal(), normal)

    def test_two_instructions_of_one_symbol_have_distinct_inline_leaves(self):
        thread = dict(pid=1, registerTime=0, stringArray=["caller"], resourceTable={"lib": [0]},
                      frameTable={"func": [0, 0], "address": [10, 12]},
                      funcTable={"resource": [0], "name": [0]},
                      stackTable={"frame": [0, 1], "prefix": [None, None]},
                      samples={"time": [1, 2], "stack": [0, 1], "threadCPUDelta": [1000, 1000]})
        image = dict(debugName="lab", codeId="123", path="/lab")
        profile = dict(meta={"startTime": 0}, threads=[thread], libs=[image])
        syms = dict(string_table=["caller"], data=[dict(debug_name="lab", code_id="123",
                    symbol_table=[{"symbol": 0}], known_addresses=[[10, 0], [12, 0]])])
        exact = ("123", {address: [(leaf, "inner.rs", 4), ("caller", "outer.rs", 5)]
                         for address, leaf in [(10, "left"), (12, "right")]})
        flat, inclusive, _ = tables(profile, syms, 0, 2, 1, exact=exact)
        self.assertEqual(flat, {("left", "inner.rs"): 1, ("right", "inner.rs"): 1})
        self.assertEqual(inclusive[("caller", "outer.rs")], 2)

    def test_excludes_warmup_other_process_and_duplicate_recursive_inclusive_frames(self):
        def thread(pid):
            return dict(pid=pid, registerTime=0, stringArray=["Window::prepaint"], resourceTable={},
                        frameTable={"func":[0], "address":[0]}, funcTable={"resource":[None], "name":[0]},
                        stackTable={"frame":[0,0], "prefix":[None,0]},
                        samples={"time":[1,3], "stack":[1,1], "threadCPUDelta":[1000,2000]})
        profile = dict(meta={"startTime":10}, threads=[thread(41),thread(42)])
        flat, inclusive, phases = tables(profile, {"string_table":[], "data":[]}, 12, 13, 41)
        self.assertEqual(dict(flat), {("Window::prepaint", None):1})
        self.assertEqual(flat, inclusive)
        self.assertEqual(dict(phases), {"prepaint":1})


if __name__ == "__main__":
    unittest.main()
