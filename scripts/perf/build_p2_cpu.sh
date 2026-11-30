#!/usr/bin/env bash
# Build once. Never call this script inside a capture.
set -eo pipefail
cd "$(dirname "$0")/../.."
out="$(mkdir -p "$1" && cd "$1" && pwd)"
. scripts/pinned-toolchain.sh
export CARGO_TARGET_DIR="$HOME/.cache/rustui-target"
export CARGO_PROFILE_RELEASE_DEBUG=line-tables-only CARGO_PROFILE_RELEASE_STRIP=none
helper="$out/libG5Native.dylib"
source_args=()
if [[ -n "$P2_CARGO_SOURCE" ]]; then
    source_args=(--config "source.vendored-sources.directory=\"$P2_CARGO_SOURCE\"")
fi
arms=(plain diagnostic)
objc_flags=()
lab_features=()
if [[ "${2:-}" == --wakes ]]; then
    arms=(plain)
    objc_flags=(-DP2_MOTION_DRIVER)
    lab_features=(--features p2-motion-diagnostics,rustui/p2-counters)
    export RUSTUI_P2_BUILD_MOTION_CONTROL=1
    xcrun swiftc -O -parse-as-library -target arm64-apple-macos14.0 apps/latency-ref/p2_motion_pixels.swift -o "$out/pixels"
    xcrun clang -O2 -fobjc-arc -Wall -Werror -dynamiclib apps/latency-ref/p24_wakes.m \
        -framework AppKit -framework QuartzCore -framework Metal -o "$out/libP24Wakes.dylib"
    xcrun clang -Wall -Wextra -Werror -O2 apps/latency-ref/p24_thread_states.c -o "$out/p24-thread-states"
    xcrun clang -Wall -Wextra -Werror -O2 apps/latency-ref/p2_motion_feeder.c -o "$out/p2-motion-feeder"
fi
xcrun clang "${objc_flags[@]}" -O2 -fobjc-arc -dynamiclib apps/latency-ref/native_input.m -framework AppKit -framework QuartzCore -framework CoreGraphics -o "$helper"
xcrun swiftc -O -parse-as-library -target arm64-apple-macos14.0 apps/latency-ref/p2_pixels.swift -o "$out/p2-pixels"
for arm in "${arms[@]}"; do
    features=("${lab_features[@]}")
    if [[ "$arm" == diagnostic ]]; then features=(--features p2-counters); fi
    pinned_cargo "${source_args[@]}" rustc -p rustui-lab --bin rustui-lab --release --offline --locked "${features[@]}" --message-format=json-render-diagnostics -- -C "link-arg=-Wl,-needed_library,$helper" > "$out/$arm.build"
    cp "$CARGO_TARGET_DIR/release/rustui-lab" "$out/$arm"
    xcrun dsymutil "$out/$arm" -o "$out/$arm.dSYM"
done
python3 - "$out" <<'PY'
from pathlib import Path
import json, os, subprocess, sys
out = Path(sys.argv[1])
rows = [json.loads(line) for line in (out / "plain.build").read_text().splitlines()]
args = []
for name in ("gpui", "gpui_platform", "libc", "rustui"):
    path, = [p for r in rows if r.get("reason") == "compiler-artifact"
             and r["target"]["name"] == name and r["profile"]["opt_level"] == "3"
             for p in r["filenames"] if p.endswith(".rlib")]
    args.extend(["--extern", name+"="+path])
subprocess.run([os.environ["RUSTC"], "--edition=2024", "-C", "opt-level=3",
                "-C", "save-temps=yes", "-C", "debuginfo=line-tables-only", "-C", "lto=thin", "-C", "codegen-units=1",
                "-L", "dependency="+os.environ["CARGO_TARGET_DIR"]+"/release/deps",
                "-C", "link-arg=-Wl,-needed_library,"+str(out/"libG5Native.dylib"),
                *args, "apps/rustui-lab/measurements/p2_minimal.rs", "-o", str(out/"minimal")], check=True)
PY
xcrun dsymutil "$out/minimal" -o "$out/minimal.dSYM"
