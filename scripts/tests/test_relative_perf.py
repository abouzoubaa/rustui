"""Regression tests for short-window aliasing, attribution, and paired decisions."""
import copy
import math
import os
import tempfile
import time
from unittest.mock import patch
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"perf"))
from relative_cpu import account, cpu_seconds
from run_relative import (LoadError, arm_environment, configuration, experiment, load_rule,
                          require_matching_config, summarize, verdict, neutral_control)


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

    def test_twenty_second_block_uses_explicit_window(self):
        a, b = sample(), sample(True)
        for kind in ("kernel", "ps", "host"):
            b[kind] = (a[kind][0] + 20, *b[kind][1:])
        b["host"] = (b["host"][0], .001, [7200, 7200, 9600, 0])
        with self.assertRaises(ValueError):
            account(a, b, 42, 15, 20)
        r = account(a, b, 42, 15, 20, minimum=19, expected_seconds=20)
        self.assertEqual(r["elapsed_s"], 20)
        with self.assertRaises(ValueError):
            account(a, b, 42, 15, 19, minimum=19, expected_seconds=20)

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
        load_rule(25,30)
        load_rule(30,25)
        load_rule(30,30)
        for pair in [(30.001,30), (30,30.001), (20,25.001), (25.001,20), (math.nan,1),(-1,0)]:
            with self.assertRaises(LoadError):
                load_rule(*pair)
        p={"A":{"process_s_per_op":.1},"B":{"process_s_per_op":.11}}
        r=summarize([copy.deepcopy(p) for _ in range(5)])
        self.assertAlmostEqual(r["process_s_per_op"]["changes_pct"]["median"],10)

    def test_control_requires_all_five_changes_in_band(self):
        for changes in ([-3]*5, [3]*5, [-3,-1,0,2,3]):
            self.assertTrue(neutral_control(changes))
        for changes in ([0]*4, [0]*6, [0,0,0,0,3.001], [-3.001,0,0,0,0], [0,0,0,0,math.nan]):
            self.assertFalse(neutral_control(changes))

    def test_harness_cpu_excluded_by_identity(self):
        a,b=sample(),sample(True)
        # Same command, two PIDs. Only the actual harness is excluded.
        for snap,seconds in ((a,0),(b,6)):
            snap["ps"][2][88]=(("start","/other"),seconds)
        b["ps"][2][57]=(("start","/other"),48)
        r=account(a,b,42,15,60,harness_pids=[88])
        self.assertEqual(r["one_core_percent"],30)
        self.assertEqual(r["top5"],[(30,57,"/other")])
        self.assertEqual(r["harness_one_core_percent"],10)
        for bad_pid in (42,624,0,999):
            with self.assertRaises(ValueError):
                account(a,b,42,15,60,harness_pids=[bad_pid])
        b["ps"][2][88]=(("later","/other"),6)
        with self.assertRaises(ValueError):
            account(a,b,42,15,60,harness_pids=[88])

    def test_codex_descendants_and_benchmark_processes_count_only_once(self):
        a,b=sample(),sample(True)
        for snap,factor in ((a,0),(b,1)):
            rows=snap["ps"][2]
            for pid,parent,path,cpu in [
                    (80,1,"/Applications/ChatGPT.app/Contents/MacOS/ChatGPT",3),
                    (81,80,"/bin/zsh",3), (82,81,"/opt/agent",3),
                    (83,1,"/Applications/Codex.app/Contents/MacOS/Codex",3),
                    (84,82,"/runner",3), (42,84,"/app",15),
                    (85,42,"/sampler",3), (57,1,"/bin/zsh",6)]:
                rows[pid]=((parent,"start",path),10+factor*cpu)
        r=account(a,b,42,15,60,harness_pids=[84,85])
        self.assertEqual(r["codex_pids"],[80,81,82,83])
        self.assertEqual(r["codex_one_core_percent"],20)
        self.assertEqual(r["one_core_percent"],10)
        self.assertEqual(r["top5"],[(10,57,"/bin/zsh")])
        self.assertEqual((r["window_server_one_core_percent"],r["kernel_task_one_core_percent"]),(10,5))

    def test_arm_config_fingerprints(self):
        with patch.dict(os.environ, {"RUSTUI_G5_PROFILE":"0","GPUI_FAST_AMBIENT":"1"}):
            env=arm_environment(False,None,False)
        self.assertEqual(env["RUSTUI_G5_PROFILE"],"1")
        self.assertNotIn("GPUI_FAST_AMBIENT",env)
        cfg=configuration(env)
        self.assertEqual(configuration(dict(reversed(list(env.items())))),cfg)
        self.assertEqual(configuration(dict(env,UNRELATED="x")),cfg)
        for modified in (dict(env,RUSTUI_G5_PROFILE="0"),dict(env,GPUI_FAST_EMPTY=""),
                         {k:v for k,v in env.items() if k!="RUSTUI_DAMAGE"}):
            changed=configuration(modified)
            self.assertNotEqual(cfg["sha256"],changed["sha256"])
            with self.assertRaisesRegex(ValueError,"configuration"):
                require_matching_config({"config":cfg},{"config":changed})

    def test_preflight_and_capture_limit_on_both_arms_including_first_control(self):
        for pre,loads,runs in [([31],[],0),([4,31],[3],1),([4],[31],1),
                               ([4,5],[3,31],2)]:
            checks=[{"one_core_percent":x} for x in pre]*4
            arms=[{"load":{"one_core_percent":x}} for x in loads]*4
            with self.subTest(pre=pre,loads=loads), tempfile.TemporaryDirectory() as folder, \
                    patch("run_relative.preflight",side_effect=checks), \
                    patch("run_relative.run_arm",side_effect=arms) as runner, \
                    patch("run_relative.thermal",return_value="ok"), \
                    patch("run_relative.displays",return_value=[]), patch("run_relative.time.sleep"):
                with self.assertRaisesRegex(LoadError,"three retries"):
                    experiment("AA","typing",[Path("."),Path(".")],Path(folder)/"pairs",
                               time.monotonic()+7200,[])
                self.assertEqual(runner.call_count,4*runs)
