#!/usr/bin/env python3
"""Check RustUI workspace dependency metadata for forbidden boundaries."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_PACKAGE = "allui"
MAX_CARGO_METADATA_OUTPUT_BYTES = 32 * 1024 * 1024
_OUTPUT_READ_CHUNK_BYTES = 64 * 1024


def _capture_cargo_metadata(command: list[str]) -> tuple[int, bytearray, bytearray]:
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout = bytearray()
    stderr = bytearray()
    total_bytes = 0
    lock = threading.Lock()
    exceeded_limit = threading.Event()

    def drain(stream, destination: bytearray) -> None:
        nonlocal total_bytes
        while chunk := stream.read(_OUTPUT_READ_CHUNK_BYTES):
            with lock:
                available = MAX_CARGO_METADATA_OUTPUT_BYTES - total_bytes
                destination.extend(chunk[:available])
                total_bytes += min(len(chunk), available)
                exceeded = len(chunk) > available
                if exceeded:
                    exceeded_limit.set()
            if exceeded:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass

    readers = [
        threading.Thread(target=drain, args=(process.stdout, stdout)),
        threading.Thread(target=drain, args=(process.stderr, stderr)),
    ]
    for reader in readers:
        reader.start()
    returncode = process.wait()
    for reader in readers:
        reader.join()
    process.stdout.close()
    process.stderr.close()
    if exceeded_limit.is_set():
        raise RuntimeError(
            f"cargo metadata stdout and stderr exceeded the {MAX_CARGO_METADATA_OUTPUT_BYTES}-byte limit"
        )
    return returncode, stdout, stderr


def cargo_metadata(no_deps: bool) -> dict:
    command = [str(ROOT / "scripts/with-pinned-toolchain"), "cargo", "metadata", "--locked", "--offline", "--format-version", "1"]
    if no_deps:
        command.append("--no-deps")
    returncode, stdout, stderr = _capture_cargo_metadata(command)
    if returncode:
        raise RuntimeError(stderr.decode("utf-8", errors="replace").strip() or f"cargo metadata exited {returncode}")
    return json.loads(stdout)


def diagnostic_metrics_declaration(package: dict, dep: dict) -> bool:
    """Recognize the Lab's pinned counter instrumentation, including its activating feature."""
    return (
        package["name"] == "rustui-lab"
        and dep["name"] == "gpui-pre-bench-metrics"
        and dep.get("rename") == "bench_metrics"
        and dep.get("source") == "registry+https://github.com/rust-lang/crates.io-index"
        and dep.get("req") == "=0.3.12"
        and dep.get("optional") is True
        and dep.get("kind") is None
        and "dep:bench_metrics" in package.get("features", {}).get("p2-counters", [])
        and all(not any(member == "dep:bench_metrics" or member == "p2-counters"
                        or member.split("/")[0].rstrip("?") == "bench_metrics"
                        for member in members)
                for name, members in package["features"].items() if name != "p2-counters")
    )


def metrics_graph_errors() -> list[str]:
    # Workspace metadata unifies test features. Select the actual build roots
    # separately, without dev edges, to check the shipping and diagnostic graphs.
    errors = []
    for manifest, package, counters in (
        ("Cargo.toml", "rustui-playground", False),
        ("Cargo.toml", "rustui-lab", False),
        ("Cargo.toml", "rustui", False),
        ("examples/external-consumer/Cargo.toml", "rustui-external-consumer-example", False),
        ("Cargo.toml", "rustui-lab", True),
    ):
        command = [str(ROOT / "scripts/with-pinned-toolchain"), "cargo", "tree", "--locked", "--offline",
                   "--manifest-path", manifest, "-p", package, "--target", "aarch64-apple-darwin",
                   "--edges", "normal,build", "--prefix", "none", "--format", "{p}"]
        if counters:
            command.extend(["--features", "p2-counters"])
        code, out, err = _capture_cargo_metadata(command)
        if code:
            raise RuntimeError(err.decode(errors="replace"))
        nodes = {line.removesuffix(" (*)") for line in out.decode().splitlines()
                 if line.startswith("gpui-pre-bench-metrics ")}
        expected = {"gpui-pre-bench-metrics v0.3.12"} if counters else set()
        if nodes != expected:
            errors.append(f"{package} (p2-counters={counters}): expected {expected}, resolved {nodes}")
    return errors


def check() -> list[str]:
    workspace = cargo_metadata(no_deps=True)
    resolved = cargo_metadata(no_deps=False)
    root = Path(workspace["workspace_root"]).resolve()
    member_ids = set(workspace["workspace_members"])
    declared = [p for p in workspace["packages"] if p["id"] in member_ids]
    packages = {p["id"]: p for p in resolved["packages"]}
    errors: list[str] = []

    for package in declared:
        if package["name"] == "rustui-lab":
            if sum(diagnostic_metrics_declaration(package, dep) for dep in package["dependencies"]) != 1:
                errors.append("rustui-lab: expected the pinned p2-counters instrumentation declaration")
            errors.extend(metrics_graph_errors())
        for dep in package["dependencies"]:
            dependency_name = dep["name"].casefold()
            if not diagnostic_metrics_declaration(package, dep) and package["name"] in {"rustui-playground", "rustui-lab"} and (
                dependency_name == "gpui" or dependency_name.startswith(("gpui-", "gpui_"))
            ):
                errors.append(
                    f"{package['name']}: upstream UI dependency must be behind RustUI's public API: {dep['name']}"
                )
            if dep["name"].casefold() == FORBIDDEN_PACKAGE:
                errors.append(f"{package['name']}: declared dependency on Allui ({dep['name']})")
            if dep.get("path"):
                path = Path(dep["path"]).resolve()
                if not path.is_relative_to(root):
                    errors.append(f"{package['name']}: path dependency outside workspace: {dep['name']} -> {path}")

    nodes = {node["id"]: node for node in resolved["resolve"]["nodes"]}
    pending = list(resolved["workspace_members"])
    visited: set[str] = set()
    while pending:
        package_id = pending.pop()
        if package_id in visited:
            continue
        visited.add(package_id)
        package = packages[package_id]
        for dep in package["dependencies"]:
            dep_name = dep.get("name")
            if dep_name and dep_name.casefold() == FORBIDDEN_PACKAGE:
                errors.append(f"{package['name']}: declared dependency on Allui ({dep_name})")
            if dep.get("path"):
                path = Path(dep["path"]).resolve()
                if not path.is_relative_to(root):
                    errors.append(f"{package['name']}: declared path dependency outside workspace: {dep['name']} -> {path}")
        for dep in nodes[package_id]["deps"]:
            target = packages.get(dep["pkg"])
            if target is None:
                continue
            if target["name"].casefold() == FORBIDDEN_PACKAGE:
                errors.append(f"{package['name']}: resolved dependency on Allui ({target['name']})")
            if target.get("source") is None:
                path = Path(target["manifest_path"]).resolve().parent
                if not path.is_relative_to(root):
                    errors.append(f"{package['name']}: resolved local dependency outside workspace: {target['name']} -> {path}")
            pending.append(target["id"])
    return errors


def main() -> int:
    try:
        errors = check()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f"Dependency boundary check could not complete: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("RustUI dependency boundary violations:", file=sys.stderr)
        for error in sorted(set(errors)):
            print(f"- {error}", file=sys.stderr)
        return 1
    print("RustUI dependency boundary check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
