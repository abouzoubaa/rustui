from __future__ import annotations

import json
import os
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "scripts" / "pinned-toolchain.sh"
SCRIPTS = (
    ROOT / "scripts" / "check.sh",
    ROOT / "scripts" / "smoke-playground.sh",
    ROOT / "scripts" / "perf-baseline.sh",
    ROOT / "scripts" / "verify-release.sh",
)


class PinnedToolchainTests(unittest.TestCase):
    def test_scripts_source_pinned_helper_and_use_its_rust_tools(self) -> None:
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                content = script.read_text(encoding="utf-8")
                self.assertIn("pinned-toolchain.sh", content)
                self.assertNotRegex(content, r"rustup run [0-9]+\.[0-9]+\.[0-9]+")
                if script.name == "perf-baseline.sh":
                    self.assertIn("pinned_cargo", content)
                    self.assertIn("pinned_rustc", content)
                elif script.name == "verify-release.sh":
                    self.assertIn("pinned_cargo", content)
                    self.assertIn("pinned_rustc", content)
                else:
                    self.assertIn("pinned_cargo", content)

    def test_poisoned_compiler_environment_uses_rust_toolchain_channel(self) -> None:
        pin = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
        env = dict(os.environ, RUSTC="/wrong/rustc", RUSTDOC="/wrong/rustdoc", CARGO="/wrong/cargo")
        result = subprocess.run(
            ["sh", "-ec", '. scripts/pinned-toolchain.sh; pinned_rustc --version; pinned_cargo --version'],
            cwd=ROOT, env=env, text=True, capture_output=True, check=True)
        self.assertEqual([line.split()[:2] for line in result.stdout.splitlines()],
                         [["rustc", pin], ["cargo", pin]])

    def test_preflight_rejects_a_wrong_version_for_each_tool(self) -> None:
        pin = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
        with tempfile.TemporaryDirectory(prefix="pinned rustup ") as tmp:
            root = Path(tmp)
            (root / "bin").mkdir()
            rustup = root / "rustup"
            rustup.write_text('#!/bin/sh\n[ "$1" = which ] || exit 1\nprintf "%s/bin/%s\\n" "$FAKE_ROOT" "$2"\n')
            rustup.chmod(0o755)
            for tool in ("rustc", "rustdoc", "cargo"):
                exe = root / "bin" / tool
                exe.write_text(f'#!/bin/sh\nif [ "$WRONG" = "{tool}" ]; then echo "{tool} 0.0.1"; '
                               f'else echo "{tool} {pin} (fixture)"; fi\n')
                exe.chmod(0o755)
            env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}", FAKE_ROOT=tmp,
                       RUSTC="/wrong/rustc", CARGO="/wrong/cargo", RUSTDOC="/wrong/rustdoc")
            for wrong in ("rustc", "rustdoc", "cargo", ""):
                with self.subTest(wrong=wrong):
                    check = subprocess.run(
                        [str(ROOT / "scripts/with-pinned-toolchain"), "sh", "-ec",
                         'test "$(command -v rustc)" = "$RUSTC"; test "$(command -v cargo)" = "$CARGO"; '
                         'test "$(command -v rustdoc)" = "$RUSTDOC"; echo ready'],
                        env=dict(env, WRONG=wrong), cwd=root, capture_output=True, text=True)
                    if wrong:
                        self.assertNotEqual(check.returncode, 0)
                        self.assertIn(f"expected {wrong} {pin}", check.stderr)
                        self.assertNotIn("ready", check.stdout)
                    else:
                        self.assertEqual(check.returncode, 0, check.stderr)
                        self.assertEqual(check.stdout.strip(), "ready")
                        for name in ("rustc", "rustdoc", "cargo"):
                            self.assertIn(f"{root}/bin/{name}", check.stderr)

    def test_build_script_and_doctest_children_use_pinned_tools(self) -> None:
        pin = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
        with tempfile.TemporaryDirectory(prefix="rustui-toolchain-probe-") as tmp:
            root = Path(tmp)
            poison = root / "wrong-bin"
            poison.mkdir()
            for tool in ("cargo", "rustc", "rustdoc"):
                exe = poison / tool
                exe.write_text("#!/bin/sh\necho wrong-tool-selected >&2; exit 17\n")
                exe.chmod(0o755)
            (root / "Cargo.toml").write_text(
                '[package]\nname="toolchain-probe"\nversion="0.1.0"\nedition="2021"\n[lib]\npath="lib.rs"\n')
            probe = r'''for (tool, var) in [("rustc","RUSTC"), ("rustdoc","RUSTDOC"), ("cargo","CARGO")] {
    for cmd in [tool.to_owned(), std::env::var(var).unwrap()] {
        let out = std::process::Command::new(cmd).arg("--version").output().unwrap();
        assert!(out.status.success());
        let line = String::from_utf8(out.stdout).unwrap();
        assert_eq!(line.split_whitespace().take(2).collect::<Vec<_>>(), [tool, "PIN"]);
    }
}'''.replace('"PIN"', json.dumps(pin))
            (root / "build.rs").write_text("fn main() {\n" + probe + "\n}")
            (root / "lib.rs").write_text("/// ```\n" + "".join(
                "/// " + line + "\n" for line in probe.splitlines()) + "/// ```\npub struct Probe;\n")
            env = dict(os.environ, PATH=f"{poison}:{os.environ['PATH']}",
                       RUSTC=str(poison/"rustc"), RUSTDOC=str(poison/"rustdoc"), CARGO=str(poison/"cargo"))
            env.setdefault("CARGO_TARGET_DIR", str(Path.home() / ".cache" / "rustui-target"))
            result = subprocess.run(
                [str(ROOT / "scripts/with-pinned-toolchain"), "cargo", "test", "--doc", "--offline"],
                env=env, cwd=root, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn("1 passed; 0 failed", result.stdout)


if __name__ == "__main__":
    unittest.main()
