#!/usr/bin/env python3
"""Compare all vendored files to checksum-pinned crates.io archives plus approved patches."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import tomllib

from apply_gpui_kit_09_stack import load_stack, STACK as KIT
from check_fast_patch_stack import load_manifests, DAMAGE_STACK


ROOT = Path(__file__).resolve().parents[1]
PINS = ROOT / "scripts/data/v060-vendor-catalogs.tsv"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def approved_patches():
    """Return the reviewed streams in release order, partitioned by vendor root."""
    kit = load_stack()
    # These two pre-existing normalized manifests were already bound by the
    # Kit catalog. Replay their upstream-to-vendor diff for the origin audit.
    origin = ROOT / "patches/approved/v060-kit/release-kit-vendor-manifest-origin.json"
    proof = json.loads(origin.read_bytes())
    items = [(origin.parent / proof["patch"], proof["patch_sha256"], proof["files"])]
    for name in kit["preexisting_patches"]:
        path = ROOT / "patches/approved" / name
        manifest = json.loads(path.with_suffix(".json").read_bytes())
        items.append((path, manifest["patch_sha256"], manifest["files"]))
    items.extend((KIT.parent / item["patch"], item["patch_sha256"], item["files"])
                 for item in kit["patches"])
    for manifest, data, files in load_manifests(DAMAGE_STACK)[0]:
        parent = ROOT if "source" in data else manifest.parent
        items.append((parent / data["patch"], data["patch_sha256"], files))
    packages = defaultdict(list)
    seen = set()
    for path, checksum, files in items:
        if digest(path.read_bytes()) != checksum:
            raise ValueError(f"approved patch hash mismatch: {path}")
        if checksum in seen:
            continue
        seen.add(checksum)
        by_root = defaultdict(dict)
        for name, images in files.items():
            if name.startswith("vendor/"):
                _, crate, relative = name.split("/", 2)
                by_root["vendor/" + crate][relative] = images
        for folder, images in by_root.items():
            packages[folder].append((path, images))
    return packages


def get_archive(pin, cache):
    name, version = pin["name"], pin["version"]
    filename = f"{name}-{version}.crate"
    cargo_home = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    paths = [*sorted((cargo_home / "registry/cache").glob(f"index.crates.io-*/{filename}")),
             cache / filename]
    path = next((p for p in paths if p.is_file()), None)
    if path is None:
        path = cache / filename
        url = f"https://static.crates.io/crates/{name}/{filename}"
        with TemporaryDirectory(dir=cache) as tmp:
            download = Path(tmp) / filename
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "2",
                            "--proto", "=https", "--proto-redir", "=https", url, "-o", download], check=True)
            if digest(download.read_bytes()) != pin["crates_io_sha256"]:
                raise ValueError("download differs from registry checksum")
            download.replace(path)
    if digest(path.read_bytes()) != pin["crates_io_sha256"]:
        raise ValueError(f"archive differs from registry checksum: {path}")
    return path


def file_tree(directory):
    result = {}
    for path in directory.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"unexpected symlink {path}")
        if path.is_file():
            result[path.relative_to(directory).as_posix()] = digest(path.read_bytes())
    return result


def check_package(pin, patches, cache):
    directory = pin["vendored_path"]
    errors = []
    archive = get_archive(pin, cache)
    package = tomllib.loads((ROOT / directory / "Cargo.toml").read_text())["package"]
    if (package["name"], package["version"]) != (pin["name"], pin["version"]):
        raise ValueError("vendor manifest identity mismatch")
    catalog_path = ROOT / directory / ".cargo-checksum.json"
    if digest(catalog_path.read_bytes()) != pin["vendored_catalog_sha256"]:
        errors.append("vendored catalog hash mismatch")
    catalog = json.loads(catalog_path.read_bytes())
    if catalog["package"] != pin["crates_io_sha256"]:
        errors.append("catalog package checksum differs from registry")
    with TemporaryDirectory(prefix="rustui-origin-") as temp:
        stage = Path(temp)
        expected = {}
        prefix = f"{pin['name']}-{pin['version']}/"
        with tarfile.open(archive) as crate:
            for entry in crate:
                if entry.isdir():
                    continue
                if not entry.isfile() or not entry.name.startswith(prefix):
                    raise ValueError(f"unexpected archive member {entry.name}")
                key = entry.name[len(prefix):]
                if not key or key.startswith("/") or ".." in Path(key).parts or key in expected:
                    raise ValueError(f"invalid archive path {entry.name}")
                data = crate.extractfile(entry).read()
                expected[key] = digest(data)
                if patches:
                    target = stage / directory / key
                    target.parent.mkdir(exist_ok=True, parents=True)
                    target.write_bytes(data)
        # Catalogs can intentionally carry the pristine digest of a patched file.
        # Only an actual exact replay can justify an additional file image.
        possible = {key: {value} for key, value in expected.items()}
        for patch, images in patches:
            selected = []
            for key, image in images.items():
                if key == ".cargo-checksum.json":
                    continue  # Generated by vendoring. Checked separately, bytewise and semantically.
                before, after = image["pre_sha256"], image["post_sha256"]
                if expected.get(key) == after:
                    continue
                if expected.get(key) != before:
                    errors.append(f"{patch.name}: unexpected preimage for {key}")
                    continue
                selected.append(key)
            if not selected:
                continue
            command = ["git", "apply", "--whitespace=nowarn",
                       *[f"--include={directory}/{key}" for key in selected], str(patch)]
            replay = subprocess.run(command, cwd=stage, capture_output=True, text=True)
            if replay.returncode:
                errors.append(f"{patch.name}: {replay.stderr.strip()}")
                continue
            for key in selected:
                target = stage / directory / key
                actual = digest(target.read_bytes()) if target.is_file() else None
                if actual != images[key]["post_sha256"]:
                    errors.append(f"{patch.name}: unexpected postimage for {key}")
                    continue
                possible.setdefault(key, {None}).add(actual)
                if actual is None:
                    expected.pop(key, None)
                else:
                    expected[key] = actual
        omissions = pin.get("cargo_vcs_omissions", "-")
        if omissions != "-":
            for key in omissions.split(";"):
                if (Path(key).name not in {".gitignore", ".gitattributes"}
                        or key not in expected or any(key in images for _, images in patches)
                        or key in catalog["files"]):
                    raise ValueError(f"invalid Cargo VCS metadata omission: {key}")
                del expected[key]
                del possible[key]
        files = file_tree(ROOT / directory)
        del files[".cargo-checksum.json"]
        for key in sorted(files.keys() | expected.keys()):
            if files.get(key) != expected.get(key):
                errors.append(f"file {key}: expected {expected.get(key)}, found {files.get(key)}")
        for key in sorted(possible.keys() | catalog["files"].keys()):
            if catalog["files"].get(key) not in possible.get(key, set()):
                errors.append(f"catalog entry {key} differs from upstream and approved patch images")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "target/headstart/registry-proof-cache")
    args = parser.parse_args()
    with PINS.open() as stream:
        pins = list(csv.DictReader(stream, delimiter="\t"))
    lock = tomllib.loads((ROOT / "Cargo.lock").read_text())
    checksums = {(p["name"], p["version"]): p["checksum"] for p in lock["package"]
                 if p.get("source") == "registry+https://github.com/rust-lang/crates.io-index"}
    for pin in pins:
        key = pin["name"], pin["version"]
        if pin["vendored_path"] != f"vendor/{key[0]}-{key[1]}":
            raise ValueError(f"unexpected vendored path: {key}")
        if checksums.get(key, pin["crates_io_sha256"]) != pin["crates_io_sha256"]:
            raise ValueError(f"registry checksum disagrees with Cargo.lock: {key}")
    paths = {p["vendored_path"] for p in pins}
    actual = {p.parent.relative_to(ROOT).as_posix() for p in (ROOT / "vendor").glob("*/Cargo.toml")}
    if paths != actual or len(paths) != len(pins):
        raise ValueError(f"vendor inventory differs: {sorted(paths ^ actual)}")
    patches = approved_patches()
    for pin in pins:
        listed = pin["approved_vendor_patches"]
        active = ";".join(path.relative_to(ROOT).as_posix()
                          for path, _ in patches.get(pin["vendored_path"], [])) or "-"
        if listed != active:
            raise ValueError(f"vendor inventory patch order differs: {pin['vendored_path']}")
    args.cache.mkdir(parents=True, exist_ok=True)
    def audit(pin):
        try:
            return check_package(pin, patches.get(pin["vendored_path"], []), args.cache)
        except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.CalledProcessError) as exc:
            return [str(exc)]
    failures = 0
    with ThreadPoolExecutor(max_workers=6) as workers:
        for pin, problems in zip(pins, workers.map(audit, pins)):
            if problems:
                failures += 1
                for problem in problems:
                    print(f"{pin['vendored_path']}: {problem}", flush=True)
    print(f"Origin audit: {len(pins)-failures} passed, {failures} failed, {len(pins)} total")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
