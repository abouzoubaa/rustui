from __future__ import annotations

import importlib.util
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location(
    "check_kit09_family_stack", ROOT / "scripts/check_kit09_family_stack.py"
)
assert SPEC is not None and SPEC.loader is not None
STACK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STACK)


class Kit09FamilyStackTests(unittest.TestCase):
    def test_resolved_packages_must_match_fixture_lock_by_name_version_and_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            lock = workspace / "Cargo.lock"
            lock.write_text(
                '[[package]]\nname = "gpui-fast"\nversion = "0.1.14"\n'
                '[[package]]\nname = "helper"\nversion = "1.0.0"\nsource = "registry+test"\n',
                encoding="utf-8",
            )
            fast = dict(name="gpui-fast", version="0.1.14", source=None,
                        manifest_path=str(workspace / "sources/gpui-fast-0.1.14/Cargo.toml"))
            helper = dict(name="helper", version="1.0.0", source="registry+test")
            def verify(packages):
                return STACK.validate_resolved_packages(lock, {"packages": packages}, workspace)

            self.assertEqual(verify([fast, helper]), 2)

            for change in (dict(name="other"), dict(version="1.1.0"), dict(source="registry+other")):
                with self.subTest(change=change):
                    with self.assertRaisesRegex(STACK.FixtureError, "unexpected resolution"):
                        verify([fast, {**helper, **change}])
            with self.assertRaisesRegex(STACK.FixtureError, "missing from resolution"):
                verify([fast])
            with self.assertRaisesRegex(STACK.FixtureError, "resolved fixture path"):
                verify([{**fast, "manifest_path": str(workspace / "elsewhere/Cargo.toml")}, helper])

    def test_proof_runner_keeps_cargo_test_output_in_the_log(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            code, _ = STACK.report_proof_output(
                "popup teardown", 0,
                "running 1 test\ntest parent_close_only_dismisses_managed_grabbing_popups ... ok\n"
                "test result: ok. 1 passed; 0 failed; 0 ignored\n",
            )
        self.assertEqual(code, 0)
        self.assertIn("proof: popup teardown: PASS", output.getvalue())
        self.assertIn("running 1 test", output.getvalue())
        self.assertIn("parent_close_only_dismisses_managed_grabbing_popups ... ok", output.getvalue())
        self.assertIn("test result: ok. 1 passed; 0 failed; 0 ignored", output.getvalue())

    def test_proof_runner_rejects_zero_tests(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            code, _ = STACK.report_proof_output("stale filter", 0, "running 0 tests\ntest result: ok. 0 passed; 0 failed; 0 ignored\n")
        self.assertNotEqual(code, 0)
        self.assertIn("proof: stale filter: FAIL", output.getvalue())
        self.assertIn("without any passing tests", output.getvalue())

    def test_family_order_covers_each_candidate_once(self) -> None:
        family_files = {
            path.name
            for path in STACK.PATCH_DIR.glob("*.patch")
            if path.name not in STACK.CORE_ORDER
        }
        self.assertEqual(set(STACK.FAMILY_ORDER), family_files)
        self.assertEqual(len(STACK.FAMILY_ORDER), len(set(STACK.FAMILY_ORDER)))

    def test_slider_resize_family_follows_the_tree_grid_family(self) -> None:
        order = STACK.CORE_ORDER + STACK.FAMILY_ORDER
        self.assertLess(
            order.index("gpui-component-table-delegate-accessibility-v1-kit09.patch"),
            order.index("gpui-base-slider-endpoint-v1-kit09.patch"),
        )
        self.assertEqual(
            STACK.A3_4D_ORDER,
            (
                "gpui-base-slider-endpoint-v1-kit09.patch",
                "gpui-base-slider-first-move-v1.patch",
                "gpui-base-slider-set-value-v2-kit09.patch",
                "gpui-base-slider-zero-track-v1.patch",
                "gpui-base-resize-first-move-v1-kit08.patch",
                "gpui-base-resize-first-move-v3-kit08.patch",
            ),
        )

    def test_calendar_base_foundations_precede_date_picker_consumers(self) -> None:
        order = STACK.CORE_ORDER + STACK.FAMILY_ORDER
        base_limit = order.index("gpui-base-calendar-date-limits-v1-kit08.patch")
        self.assertLess(
            base_limit,
            order.index("gpui-component-date-picker-accessibility-v1.patch"),
        )
        self.assertLess(
            order.index("gpui-calendar-rtl-v1-kit08.patch"),
            order.index("gpui-calendar-multi-month-heading-v1-kit08.patch"),
        )
        self.assertLess(
            order.index("gpui-calendar-rtl-v1-kit08.patch"),
            order.index("gpui-component-date-picker-rtl-alignment-v1-kit08.patch"),
        )

    def test_input_accessibility_provider_and_placeholder_delta_are_stacked(self) -> None:
        order = STACK.CORE_ORDER + STACK.FAMILY_ORDER
        self.assertLess(
            order.index("gpui-base-input-validation-description-v1-kit09.patch"),
            order.index("gpui-input-placeholder-color-v1-kit09.patch"),
        )
        validation = (
            STACK.PATCH_DIR / "gpui-base-input-validation-description-v1-kit09.patch"
        ).read_text(encoding="utf-8")
        self.assertIn("aria_description", validation)
        self.assertNotIn("src/table/", validation)

    def test_toolbar_rtl_candidate_is_in_the_later_family_stack(self) -> None:
        self.assertEqual(STACK.A3_4G_ORDER, ("gpui-toolbar-rtl-v1-kit09.patch",))
        self.assertEqual(
            STACK.FAMILY_ORDER[-len(STACK.A3_4H_ORDER) - len(STACK.A3_4I_ORDER) - 1],
            "gpui-toolbar-rtl-v1-kit09.patch",
        )

    def test_syntax_dependency_provider_precedes_runtime_consumers(self) -> None:
        order = STACK.CORE_ORDER + STACK.FAMILY_ORDER
        provider = order.index("gpui-component-web-syntax-v1-kit09.patch")
        self.assertLess(
            provider, order.index("gpui-component-web-syntax-runtime-v1-kit08.patch")
        )
        self.assertLess(
            order.index("gpui-component-web-syntax-runtime-v1-kit08.patch"),
            order.index("gpui-component-web-syntax-runtime-v2-kit08.patch"),
        )
        self.assertLess(
            order.index("gpui-component-web-syntax-runtime-v2-kit08.patch"),
            order.index("gpui-component-web-syntax-runtime-v3-kit08.patch"),
        )

    def test_native_popup_provider_precedes_child_teardown(self) -> None:
        order = STACK.CORE_ORDER + STACK.FAMILY_ORDER
        self.assertLess(
            order.index("gpui-macos-anchored-popup-v1-kit09.patch"),
            order.index("gpui-macos-popup-child-teardown-v1-kit09.patch"),
        )
        self.assertEqual(
            STACK.FAMILY_ORDER[-len(STACK.A3_4I_ORDER):],
            STACK.A3_4I_ORDER,
        )
        runner = (ROOT / "scripts/check_kit09_family_stack.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("parent_close_only_dismisses_managed_grabbing_popups", runner)

    def test_inert_focus_provider_precedes_modal_focus_consumer(self) -> None:
        order = STACK.CORE_ORDER + STACK.FAMILY_ORDER
        self.assertLess(
            order.index("t17-inert-focus-scope-v1-kit08-kit09.patch"),
            order.index("t13-modal-focus-recovery-v1-kit09.patch"),
        )

    def test_menu_select_provider_order_is_preserved(self) -> None:
        order = STACK.CORE_ORDER + STACK.FAMILY_ORDER
        self.assertLess(order.index("gpui-component-popup-menu-disabled-confirm-v1-kit08.patch"), order.index("r15b-menu-item-disabled-v1-kit09.patch"))
        self.assertLess(order.index("r15b-menu-item-disabled-v1-kit09.patch"), order.index("r15b-popup-menu-recovery-v1-kit09.patch"))

    def test_tree_aria_provider_precedes_tree_component_consumers(self) -> None:
        order = STACK.CORE_ORDER + STACK.FAMILY_ORDER
        provider = order.index("gpui-tree-aria-disabled-v1-kit08.patch")
        self.assertLess(provider, order.index("gpui-tree-aria-disabled-row-v1-kit08.patch"))
        self.assertLess(provider, order.index("gpui-tree-disabled-keyboard-v2.patch"))

    def test_grid_debug_metadata_follows_disabled_tree_metadata(self) -> None:
        order = STACK.CORE_ORDER
        self.assertLess(
            order.index("r15-test-tree-disabled-v1-kit08.patch"),
            order.index("a11y-grid-readonly-sort-v1-kit09.patch"),
        )

    def test_sheet_patch_preserves_default_close_name_and_optional_override(self) -> None:
        patch = (
            STACK.PATCH_DIR / "gpui-component-sheet-close-accessibility-v1-kit09.patch"
        ).read_text(encoding="utf-8")
        self.assertIn('.accessibility_label("Close")', patch)
        self.assertIn("self.close_accessibility_label.clone()", patch)

    def test_historical_targets_for_one_source_share_stack_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            old = "vendor/gpui-pre-0.3.9/src/elements/div.rs"
            new = "vendor/gpui-pre-0.3.10/src/elements/div.rs"
            (stage / old).parent.mkdir(parents=True)
            (stage / new).parent.mkdir(parents=True)
            (stage / old).write_text("base\n", encoding="utf-8")
            (stage / new).write_text("base\n", encoding="utf-8")
            sources = {
                old: ("gpui-pre", "src/elements/div.rs"),
                new: ("gpui-pre", "src/elements/div.rs"),
            }

            (stage / old).write_text("base\nprimary change\n", encoding="utf-8")
            STACK.check_kit09_core_stack.sync_source_aliases(stage, sources, [old])
            self.assertEqual((stage / new).read_text(encoding="utf-8"), "base\nprimary change\n")

            (stage / new).write_text("base\nprimary change\naria disabled\n", encoding="utf-8")
            STACK.check_kit09_core_stack.sync_source_aliases(stage, sources, [new])
            expected = "base\nprimary change\naria disabled\n"
            self.assertEqual((stage / old).read_text(encoding="utf-8"), expected)
            self.assertEqual((stage / new).read_text(encoding="utf-8"), expected)


if __name__ == "__main__":
    unittest.main()
