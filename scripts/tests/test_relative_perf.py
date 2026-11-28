"""Regression tests for short-window aliasing, attribution, and paired decisions."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"perf"))
from relative_cpu import account, cpu_seconds
from run_relative import LoadError, load_rule, summarize, verdict


def sample(end=False):
    t = 66 if end else 6
    ps = {624: (("start","/System/WindowServer"), 36 if end else 30),
          42: (("start","/app"), 25 if end else 10),
          57: (("start","/other"), 54 if end else 30)}
    # Four CPUs, 20% busy = 80% of one core. WindowServer 10%, app 25%,
    # kernel 5%, background 40% (including other captured processes).
    return dict(boot="boot-a", cores=4, kernel=(t,.1,23 if end else 20),
                host=(t,.001,[2400,2400,19200,0] if end else [0,0,0,0]),
                ps=(t,.015,ps))


class RelativePerf(unittest.TestCase):
    def test_validated_accounting(self):
        r=account(sample(),sample(True),42,15,60)
        self.assertEqual((r["one_core_percent"],r["window_server_one_core_percent"],
                          r["kernel_task_one_core_percent"]), (40,10,5))
        self.assertEqual(r["top5"][0],(40,57,"/other"))

    def test_missing_or_reused_required_pid(self):
        for pid in (42,624):
            for remove in (True,False):
                end=sample(True)
                if remove:
                    del end["ps"][2][pid]
                else:
                    end["ps"][2][pid]=(("new",end["ps"][2][pid][0][-1]),40)
                with self.assertRaises(ValueError):
                    account(sample(),end,42,15,60)

    def test_subsecond_or_negative_cannot_be_a_quiet_machine(self):
        for kind in ("short","backward","overdraw","reset","missing","wide","capacity"):
            a,b=sample(),sample(True)
            if kind=="short": b["kernel"]=(6.02,.01,21)
            if kind=="backward": b["kernel"]=(66,.01,0)
            if kind=="overdraw": b["kernel"]=(66,.01,60)
            if kind=="reset": b["host"]=(66,.001,[0,0,0,0])
            if kind=="missing": b["boot"]=""
            if kind=="wide": b["ps"]=(66,5,b["ps"][2])
            if kind=="capacity": b["cores"]=8
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                account(a,b,42,15,60)

    def test_disappearing_process_is_not_assigned_zero_cpu(self):
        b=sample(True)
        del b["ps"][2][57]
        r=account(sample(),b,42,15,60)
        self.assertEqual(r["disappeared"],1)
        self.assertEqual(r["one_core_percent"],40)

    def test_wrong_app_usage_or_pid_sum_is_rejected(self):
        a,b=sample(),sample(True)
        with self.assertRaises(ValueError):
            account(a,b,42,1,60)
        b["ps"][2][57]=(("start","/other"),130)
        with self.assertRaises(ValueError):
            account(a,b,42,15,60)

    def test_cpu_time_units(self):
        self.assertEqual(cpu_seconds("1736:24.58"),104184.58)
        self.assertEqual(cpu_seconds("16:49:15"),60555)
        for text in ("", "1:75", "NaN", "-1:00"):
            with self.assertRaises(ValueError):
                cpu_seconds(text)

    def test_five_pairs_and_load_boundaries(self):
        self.assertEqual(verdict([-10]*4),"INCONCLUSIVE")
        self.assertEqual(verdict([-3]*5),"GAIN")
        self.assertEqual(verdict([3]*5),"NEUTRAL")
        self.assertEqual(verdict([3.01]*5),"REGRESSION")
        load_rule(150,135)
        for pair in [(150.1,150), (90,105.01), (math.nan,1),(-1,0)]:
            with self.assertRaises(LoadError):
                load_rule(*pair)
        p={"A":{"process_s_per_op":.1},"B":{"process_s_per_op":.11}}
        r=summarize([copy.deepcopy(p) for _ in range(5)])
        self.assertAlmostEqual(r["process_s_per_op"]["changes_pct"]["median"],10)
