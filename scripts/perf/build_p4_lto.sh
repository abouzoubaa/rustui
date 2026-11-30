#!/usr/bin/env bash
# Build the same Lab twice from empty Cargo targets and keep each clean build frozen.
set -euo pipefail
cd "$(dirname "$0")/../.."
. scripts/pinned-toolchain.sh
export PATH="$(dirname "$RUSTC"):$PATH"
[[ "$(uname -s):$(uname -m)" == Darwin:arm64 ]]
out="$1"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
mkdir "$out/A" "$out/B" "$out/native"
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS
cache="$HOME/.cache/rustui-target"
mkdir -p "$cache"
scratch="$(mktemp -d "$cache/p4-lto.XXXXXXXX")"
trap 'rm -rf -- "$scratch"' EXIT
xcrun clang -O2 -fobjc-arc -DP2_MOTION_DRIVER -dynamiclib apps/latency-ref/native_input.m \
  -framework AppKit -framework QuartzCore -framework CoreGraphics -o "$out/native/libG5Native.dylib"
xcrun clang -O2 -Wall -Wextra -Werror apps/latency-ref/p2_motion_feeder.c -o "$out/native/p2-motion-feeder"

for label in A B; do
  arm="$out/$label"
  lto=thin
  if [[ "$label" == B ]]; then lto=fat; fi
  export CARGO_PROFILE_RELEASE_LTO="$lto" CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1
  # Disable environmental differences other than the declared two release settings.
  export CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_PROFILE_RELEASE_INCREMENTAL=false
  export CARGO_TARGET_DIR="$scratch/$label"
  mkdir "$CARGO_TARGET_DIR"
  cp "$out/native/libG5Native.dylib" "$out/native/p2-motion-feeder" "$arm/"
  flags=(--locked --offline --release --target aarch64-apple-darwin -p rustui-lab --features p2-motion-diagnostics --bin rustui-lab)
  link="-Wl,-needed_library,$out/native/libG5Native.dylib"
  { time -p pinned_cargo rustc "${flags[@]}" --verbose -- -C "link-arg=$link"; } > "$arm/clean.log" 2>&1
  cp "$CARGO_TARGET_DIR/aarch64-apple-darwin/release/rustui-lab" "$arm/lab"
  # Rebuild just the Lab crate against warm dependencies. An unused cfg changes
  # the final rustc invocation without changing code or the frozen binary.
  { time -p pinned_cargo rustc "${flags[@]}" --verbose -- -C "link-arg=$link" --cfg p4_relink; } > "$arm/rebuild.log" 2>&1
  revision="$(git rev-parse HEAD)"
  python3 - "$arm" "$lto" "$revision" <<'PY'
import hashlib
import json
from pathlib import Path
import re
import sys

folder, lto, revision = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
names = ("lab", "libG5Native.dylib", "p2-motion-feeder")
def elapsed(name):
    text = (folder / name).read_text()
    return float(re.findall(r"^real\s+(\d+\.\d+)$", text, re.M)[-1])

with (folder / "frozen.json").open("w") as stream:
    json.dump(dict(lto=lto, codegen_units=1, revision=revision,
                   sha256={name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in names},
                   binary_bytes=(folder / "lab").stat().st_size,
                   clean_seconds=elapsed("clean.log"), warm_rebuild_seconds=elapsed("rebuild.log")), stream, indent=2)
PY
done
