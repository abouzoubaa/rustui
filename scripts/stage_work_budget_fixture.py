#!/usr/bin/env python3
"""Stage the work-count instrumentation in an isolated copy of release sources."""
import argparse
import json
from pathlib import Path
import shutil

from apply_f0_fast_candidate_patch import run
from check_work_budgets import prepare_allocator_sources

ROOT = Path(__file__).resolve().parents[1]
PROBES = ROOT / "patches/proposed/v060-r-isolated-work-counts.json"


def stage(root, destination, manifest):
    targets = {Path(name) for name in json.loads(manifest.read_bytes())["files"]}
    # Real package directories keep relative Cargo path dependencies in the fixture.
    packages = {path.parent.relative_to(root)
                for group in ("apps", "crates")
                for path in (root / group).glob("*/Cargo.toml")}
    packages.update(Path(*path.parts[:2]) for path in targets)
    copies = targets | {path / "Cargo.toml" for path in packages} | {Path("Cargo.toml"), Path("Cargo.lock")}
    directories = {parent for path in copies for parent in path.parents}
    for directory in sorted(directories, key=lambda p: len(p.parts)):
        dest = destination / directory
        dest.mkdir(exist_ok=True)
        for entry in (root / directory).iterdir():
            name = entry.relative_to(root)
            if name in directories or name.parts[0] in {"target", ".git"}:
                continue
            if name in copies:
                shutil.copy2(entry, dest / entry.name)
            elif not name.parts[0].startswith(".") or name.parts[0] == ".cargo":
                (dest / entry.name).symlink_to(entry, target_is_directory=entry.is_dir())
    for target in targets:
        if not (destination / target).resolve().is_relative_to(destination):
            raise ValueError(f"probe would modify the source checkout: {target}")
    run(manifest, "--apply", destination)
    prepare_allocator_sources(destination / "budget-vendor", destination / "vendor")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    dest = parser.parse_args().destination.resolve()
    if not dest.is_dir() or any(dest.iterdir()):
        parser.error("destination must be a new empty directory")
    stage(ROOT, dest, PROBES)
