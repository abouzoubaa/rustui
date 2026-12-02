"""Reconstruct an archived recorder for its standalone tests, outside release sources."""
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]


def recorder_source(filename):
    if filename not in {"input_latency.rs", "latency_breakdown.rs"}:
        raise ValueError(f"unknown recorder: {filename}")
    name = "vendor/gpui-fast-0.1.14/src/fast/" + filename
    stack = ROOT / "patches/candidate-fast-latency/latency-stack.json"
    with TemporaryDirectory() as directory:
        file = Path(directory) / name
        previous = None
        for entry in json.loads(stack.read_bytes())["patches"]:
            path = stack.parent / entry
            manifest = json.loads(path.read_bytes())
            if name not in manifest["files"]:
                continue
            image = manifest["files"][name]
            patch = (path.parent / manifest["patch"]).resolve()
            if hashlib.sha256(patch.read_bytes()).hexdigest() != manifest["patch_sha256"]:
                raise ValueError(f"recorder patch differs: {entry}")
            if image["pre_sha256"] != previous:
                raise ValueError(f"broken recorder chain: {entry}")
            subprocess.run(["git", "apply", "--whitespace=nowarn", "--include", name, patch],
                           cwd=directory, check=True, capture_output=True)
            previous = hashlib.sha256(file.read_bytes()).hexdigest()
            if previous != image["post_sha256"]:
                raise ValueError(f"recorder source differs: {entry}")
        return file.read_text()
