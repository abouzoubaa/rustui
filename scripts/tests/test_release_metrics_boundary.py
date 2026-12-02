from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import verify_dependency_boundary as boundary


class DiagnosticMetricsBoundaryTests(unittest.TestCase):
    def test_only_the_exact_optional_lab_declaration_can_enter_the_graph_check(self):
        package = dict(name="rustui-lab", features={"p2-counters": ["dep:bench_metrics"]})
        dep = dict(name="gpui-pre-bench-metrics", rename="bench_metrics", req="=0.3.12",
                   optional=True, kind=None, source="registry+https://github.com/rust-lang/crates.io-index")
        self.assertTrue(boundary.diagnostic_metrics_declaration(package, dep))
        for change in [dict(optional=False), dict(req="0.3"), dict(source=None), dict(name="gpui-base")]:
            self.assertFalse(boundary.diagnostic_metrics_declaration(package, dep | change))
        self.assertFalse(boundary.diagnostic_metrics_declaration(package | {"name": "rustui-playground"}, dep))

    def test_counter_in_shipping_or_missing_in_diagnostic_is_rejected(self):
        counters = b"gpui-pre-bench-metrics v0.3.12\n"
        for leaked, missing, expected in [(False, False, 0), (True, False, 1), (False, True, 1)]:
            def graph(command):
                diagnostic = "--features" in command
                present = (diagnostic and not missing) or (leaked and not diagnostic and "rustui-lab" in command)
                return 0, counters if present else b"", b""
            with patch.object(boundary, "_capture_cargo_metadata", side_effect=graph):
                self.assertEqual(len(boundary.metrics_graph_errors()), expected)
