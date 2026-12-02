"""Deterministic tests for the local timing gate. Never launches a benchmark in CI."""
import json
from pathlib import Path
import sys
import tomllib
import unittest
from copy import deepcopy
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/perf"))
from timing_budgets import (  # noqa: E402
    METRICS,
    WORKLOADS,
    assessment,
    collect_five,
    five_run_budgets,
    run_gate,
    control_changes,
    control_failures,
    differences,
    main,
    make_budgets,
    validate_budgets,
    validate_reference,
    parse,
)


class TimingBudgetTests(unittest.TestCase):
    def setUp(self):
        config = tomllib.loads((ROOT / "perf/timing-budgets.toml").read_text())
        self.budgets = config["workload"]
        self.reference = config["reference"]
        validate_budgets(self.budgets)
        validate_reference(self.reference)
        self.baseline = {key: {metric: limits[metric]["baseline"] for metric in METRICS}
                         for key, limits in self.budgets.items()}

    def test_reference_baseline_passes(self):
        self.assertEqual(set(self.budgets), WORKLOADS)
        self.assertEqual(assessment(self.baseline, self.baseline, self.budgets), ("PASS", {}))

    def test_every_limit_fails_on_stable_extra_work(self):
        for key, limits in self.budgets.items():
            for metric in METRICS:
                with self.subTest(workload=key, metric=metric):
                    arm = deepcopy(self.baseline)
                    artificial_ms = limits[metric]["margin"] + 1
                    arm[key][metric] += artificial_ms
                    # Both identical arms do the same extra work, so A/A
                    # remains neutral. Only the calibrated ceiling can fail.
                    self.assertEqual(control_failures(control_changes(arm, arm)), {})
                    result, excess = assessment(arm, arm, self.budgets)
                    self.assertEqual(result, "REGRESSION")
                    self.assertEqual(list(excess), [key])
                    self.assertEqual(list(excess[key]), [metric])

    def test_control_threshold_includes_exactly_three_percent(self):
        base = {"sample": {"cpu_ms": 1.0, "wall_p10_ms": 0.1}}
        boundary = {"sample": {"cpu_ms": 1.03, "wall_p10_ms": 0.097}}
        self.assertEqual(control_failures(control_changes(base, boundary)), {})
        boundary["sample"]["cpu_ms"] = 1.030001
        self.assertIn("cpu_ms", control_failures(control_changes(base, boundary))["sample"])

    def test_unstable_control_takes_precedence_over_exceeding_the_ceiling(self):
        arm = deepcopy(self.baseline)
        arm["string-close.total"]["cpu_ms"] += 100
        result, reason = assessment(self.baseline, arm, self.budgets)
        self.assertEqual(result, "INCONCLUSIVE")
        self.assertGreater(reason["string-close.total"]["cpu_ms"], 3)

    def exercise_gate(self, pairs, keys):
        with (
            patch("timing_budgets.capture_pair", side_effect=pairs) as capture,
            patch("timing_budgets.machine", return_value=self.reference),
            redirect_stdout(StringIO()) as output,
        ):
            code = run_gate(Path("bench"), self.reference, {k: self.budgets[k] for k in keys})
        return code, [set(call.args[1]) for call in capture.call_args_list], output.getvalue()

    def test_retries_only_unstable_rows_once_and_reports_both(self):
        keys = {"scroll", "log"}
        a = {k: self.baseline[k] for k in keys}
        noisy = deepcopy(a)
        noisy["scroll"]["cpu_ms"] *= 2
        stable = {"scroll": a["scroll"]}
        for retry, outcome in [(stable, 0), ({"scroll": noisy["scroll"]}, 2)]:
            code, calls, output = self.exercise_gate([(a, noisy), (stable, retry)], keys)
            self.assertEqual(code, outcome)
            self.assertEqual(calls, [keys, {"scroll"}])
            self.assertIn("attempt 1/2", output)
            self.assertIn("attempt 2/2", output)
            if outcome:
                self.assertIn("INCONCLUSIVE", output)
                self.assertNotIn("PASS", output)

    def test_qualified_regression_is_never_retried_even_with_unstable_neighbor(self):
        keys = {"scroll", "log"}
        a = {k: dict(self.baseline[k]) for k in keys}
        a["log"]["cpu_ms"] = self.budgets["log"]["cpu_ms"]["limit"] + 1
        b = deepcopy(a)
        b["scroll"]["cpu_ms"] *= 2
        code, calls, output = self.exercise_gate([(a, b)], keys)
        self.assertEqual((code, calls), (1, [keys]))
        self.assertIn("REGRESSION", output)

    def test_machine_and_toolchain_mismatches(self):
        self.assertEqual(differences(self.reference, self.reference), [])
        for key in ("host", "model", "macos", "toolchain", "power_source"):
            with self.subTest(key=key):
                observed = {**self.reference, key: "different"}
                self.assertEqual(len(differences(self.reference, observed)), 1)

    def test_mismatch_exits_before_building_or_measuring(self):
        output = StringIO()
        with (
            patch.object(sys, "argv", ["timing_budgets.py"]),
            patch("timing_budgets.machine", return_value={"system": "Linux"}),
            patch("timing_budgets.build") as build,
            redirect_stdout(output),
        ):
            self.assertEqual(main(), 0)
        build.assert_not_called()
        self.assertIn("uncalibrated", output.getvalue())

    def test_invalid_calibrated_limit_fails_validation(self):
        config = deepcopy(self.budgets)
        config["scroll"]["cpu_ms"]["limit"] = float("nan")
        with self.assertRaisesRegex(ValueError, "invalid calibrated metrics"):
            validate_budgets(config)

    def test_calibration_uses_only_neutral_rows_and_doubles_spread(self):
        base = {key: dict.fromkeys(METRICS, 10.0) for key in WORKLOADS}
        close = {key: dict.fromkeys(METRICS, 10.2) for key in WORKLOADS}
        outside = {key: dict.fromkeys(METRICS, 20.0) for key in WORKLOADS}
        fit = make_budgets([(base, close), (base, outside)])
        item = fit["typing.total"]["cpu_ms"]
        self.assertEqual(fit["typing.total"]["qualified_pairs"], 1)
        self.assertAlmostEqual(item["baseline"], 10.1)
        self.assertAlmostEqual(item["aa_spread"], .2)
        self.assertAlmostEqual(item["limit"], 10.5)

    def test_five_launches_calibrate_from_midpoints_and_preserve_aa_floor(self):
        base = {key: dict.fromkeys(METRICS, 10.0) for key in WORKLOADS}
        floors = make_budgets([(base, base)])
        for row in floors.values():
            row["wall_p10_ms"]["margin"] = 5
            row["wall_p10_ms"]["limit"] += 5
        launches = []
        for center in (10.0, 13.0, 11.0, 14.0, 12.0):
            a = {key: dict(cpu_ms=center - 0.05, wall_p10_ms=10) for key in WORKLOADS}
            b = {key: dict(cpu_ms=center + 0.05, wall_p10_ms=10) for key in WORKLOADS}
            launches.append((a, b))
        calibrated = five_run_budgets(launches, floors)
        validate_budgets(calibrated)
        for key in WORKLOADS:
            cpu = calibrated[key]["cpu_ms"]
            self.assertEqual((cpu["run_min"], cpu["baseline"], cpu["run_max"]), (10, 12, 14))
            self.assertEqual((cpu["margin"], cpu["limit"]), (6, 18))
            self.assertEqual(calibrated[key]["wall_p10_ms"]["margin"], 5)
        # Recalibration retains the A/A floor, not an earlier between-launch allowance.
        stable = five_run_budgets([(base, base)] * 5, calibrated)
        self.assertEqual(stable["scroll"]["cpu_ms"]["margin"], 0)

    def test_calibration_rejects_missing_or_unstable_full_launch(self):
        base = self.baseline
        for invalid in ([(base, base)] * 4, [(base, base)] * 4 + [({}, {})]):
            with self.assertRaises(ValueError):
                five_run_budgets(invalid, self.budgets)
        noisy = deepcopy(base)
        noisy["scroll"]["cpu_ms"] *= 2
        with self.assertRaisesRegex(ValueError, "unstable run"):
            five_run_budgets([(base, base)] * 4 + [(base, noisy)], self.budgets)

    def test_calibration_replaces_whole_launch_once_without_reusing_its_good_rows(self):
        attempts = []

        def worker(command, check):
            self.assertTrue(check)
            path = Path(command[-1])
            attempts.append(path.stem)
            a = deepcopy(self.baseline)
            b = deepcopy(a)
            if path.stem in {"1-1", "4-1", "4-2"}:
                b["scroll"]["cpu_ms"] *= 2
            else:
                a["log"]["cpu_ms"] = b["log"]["cpu_ms"] = 123.0
            path.write_text(json.dumps({"a": a, "b": b, "binary": "frozen"}))

        with (patch("timing_budgets.freeze", return_value="frozen"),
              patch("timing_budgets.subprocess.run", side_effect=worker),
              redirect_stdout(StringIO()) as output):
            pairs = collect_five(Path("bench"), self.reference)
        self.assertEqual(attempts, ["1-1", "1-2", "2-1", "3-1", "4-1", "4-2", "5-1"])
        self.assertEqual(len(pairs), 4)
        self.assertTrue(all(a["log"]["cpu_ms"] == 123.0 for a, _ in pairs))
        self.assertIn("run 4, attempt 2: UNQUALIFIED", output.getvalue())

    def test_rare_samples_score_cpu_and_wall_separately(self):
        rows = "\n".join(f"HEADLESS_EDIT_SAMPLE string-close {i} {i * 1000} 0.001 "
                         f"{i * 2000} 0.002 - -" for i in range(1, 11))
        result = parse(rows, "typing-edit-matrix", 10, ("string-close",))
        self.assertEqual(result["string-close.immediate"], {"cpu_ms": 1.0, "wall_p10_ms": .001})
        self.assertEqual(result["string-close.total"], {"cpu_ms": 2.0, "wall_p10_ms": .002})
        with self.assertRaisesRegex(ValueError, "complete samples"):
            parse("\n".join(rows.splitlines()[:-1]), "typing-edit-matrix", 10, ("string-close",))
        with self.assertRaisesRegex(ValueError, "counting allocator"):
            parse(rows.replace("- -", "1 8"), "typing-edit-matrix", 10, ("string-close",))


if __name__ == "__main__":
    unittest.main()
