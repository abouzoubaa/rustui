import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from p23_metal import metal_motion, position_id
from p23_load_study import idle_decision


class P23MetalTest(unittest.TestCase):
    def test_presented_position_changes_follow_committed_draw_and_actual_display_time(self):
        # Two visible changes one refresh apart. Replayed geometry is held;
        # one intervening drawable is never shown. Callbacks arrive out of order.
        words = [0x503232, 1, 1, 1, 1_000_000_000, 2_000_000_000, 3, 120, 0, 1, 1, 2] + [0]*20
        for seq in (1, 2, 3):
            words[12+seq*5+1] = 1_000_000_000 + seq*1_000_000
        events = []
        stamps = [1.010, 1.014, 0., 1.010+1/120]
        for i, seq in enumerate((1, None, 2, 3), start=1):
            events.append(dict(event="draw", window="w", draw=i))
            if seq is not None:
                events.append(dict(event="config", window="w", kind="g53_list_paint_offset", values=[0,-seq]))
            events.append(dict(event="committed", window="w", draw=i, drawable=i, mach=1_000_000_000+i))
        for i in (4, 2, 3, 1):
            events.append(dict(event="displayed", window="w", drawable=i, presented_host=stamps[i-1],
                               callback_mach=1_100_000_000, callback_host=1.1))
        result = metal_motion(events, struct.pack(f"<{len(words)}Q", *words), "scroll")
        self.assertEqual((result["presented"],result["changed"],result["unshown"],result["one_refresh"]), (3,2,1,1))
        self.assertAlmostEqual(result["motion_ms"]["p95"], 1000/120)
        self.assertAlmostEqual(result["input_to_metal_ms"]["p95"], (1.010+1/120-1.003)*1000)

    def test_card_turn_and_invalid_geometry(self):
        for n in (0,1,239,240,241,479,480,7199,7200):
            step = min(n%480,480-n%480)
            self.assertEqual(position_id("drag",[80+3*step,80+1.5*step+2*(n//240)]), n)
        with self.assertRaises(ValueError):
            position_id("drag",[81.,80.])
        with self.assertRaises(ValueError):
            position_id("scroll",[0.,-1.5])

    def test_idle_stop_uses_strict_majority_and_inclusive_ceiling(self):
        self.assertFalse(idle_decision([10,10,9,11,11])["stop_B"])
        self.assertTrue(idle_decision([10,10,10.01,11,11])["stop_B"])
        with self.assertRaises(ValueError):
            idle_decision([11,11])
