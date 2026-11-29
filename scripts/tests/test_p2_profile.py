from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from p2_profile import tables


class FrameAttribution(unittest.TestCase):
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
