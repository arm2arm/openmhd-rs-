#!/bin/bash
set -euo pipefail

trial=$1
tools=$2
prior=$3
cd "$trial"
set -o noclobber
exec >controls.log 2>&1
set -x
export PATH="$tools/toolchain/rust/bin:$PATH"
export LC_ALL=C CARGO_HOME="$tools/cargo" CARGO_NET_OFFLINE=true
export CARGO_BUILD_JOBS=2 CARGO_TARGET_DIR="$trial/target"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
sha256sum --strict -c inputs.sha256 --quiet
mkdir -m 700 "$CARGO_TARGET_DIR" "$CARGO_TARGET_DIR/release" "$trial/controls"
cp -a --reflink=auto "$prior/target/release/deps" "$prior/target/release/.fingerprint" \
    "$prior/target/release/build" "$CARGO_TARGET_DIR/release/"
cd "$trial/source"
timeout 60s cargo fmt --all -- --check
timeout 420s nice -n 8 cargo clippy --locked --release -p mhd-vector-pot \
    --features moving-mesh/large-geometry-budget --lib --example m2c-alfven -- -D warnings
timeout 420s nice -n 8 cargo build --locked --release -p mhd-vector-pot \
    --features moving-mesh/large-geometry-budget --example m2c-alfven

cd "$trial/controls"
export PYTHONPATH="$trial/source/scripts:$trial/source/benchmarks/m2/alfven:$trial/source/benchmarks/m2/events"
python3 -BS -m unittest -v test_boost_pair test_review_b01_period test_split_boost_step \
    test_checkpoint_window.WindowReviewTests.test_split_checkpoint_binds_translation_and_wave_case \
    test_checkpoint_window.WindowReviewTests.test_resolved_face_continuation_keeps_parent_profile_boost_and_level \
    >reader-tests.log 2>&1

python3 -BS - <<'PY' >catalog.txt
from itertools import product

print("domain periodic 0 0 0 1 1 1")
for i, (z, y, x) in enumerate(product((.125, .375, .75), repeat=3)):
    print(f"cell {73:016x}{i:016x} {x} {y} {z} 0 0 0 {x/64} {-y/64} {z/64} 0")
PY
bin="$CARGO_TARGET_DIR/release/examples/m2c-alfven"
timeout 180s "$bin" metric-event-split-resolved-limiters-checkpoint \
    travelling catalog.txt 2 4096 8 2 first.bin >first.raw 2>first.stderr
timeout 180s "$bin" metric-event-split-resolved-limiters-resume \
    travelling catalog.txt 2 4096 8 2 first.bin second.bin >second.raw 2>second.stderr

for mode in metric-event-split-resolved-face-resume metric-event-split-resolved-limiters-resume; do
    boost=2
    [[ $mode == metric-event-split-resolved-face-resume ]] || boost=1
    rc=0
    timeout 10s "$bin" "$mode" travelling catalog.txt 2 4096 8 "$boost" first.bin refused.bin \
        >"$mode.stdout" 2>"$mode.stderr" || rc=$?
    test "$rc" -eq 1
    test ! -e refused.bin
    test ! -s "$mode.stdout"
    grep -q 'checkpoint belongs to a different metric wave case' "$mode.stderr"
done

python3 -BS - <<'PY' >window-control.json
import hashlib
import json
from pathlib import Path
import struct

def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())

def scientific_snapshot(rows, start, end):
    i = next(i for i, row in enumerate(rows) if row.startswith(start))
    j = next(j for j, row in enumerate(rows[i+1:], i+1) if row == end)
    return rows[i].split()[-1], rows[i+1:j]

def window(i, stem):
    checkpoint = Path(stem + ".bin").read_bytes()
    assert checkpoint[:16] == b"OPENMHD-RESTART\0"
    assert struct.unpack_from("<Q", checkpoint, 16)[0] == 0x4D3243330000000E
    assert hashlib.sha256(checkpoint[:-32]).digest() == checkpoint[-32:]
    rows = Path(stem + ".raw").read_bytes().splitlines()
    identity = pin(checkpoint)
    assert rows[0] == b"m2c-oblique-metric-split-resolved-limiters-checkpoint-v1 Travelling 27 2 4096 8"
    assert rows[-1] == f"EVENT_CHECKPOINT {i} {identity['bytes']} {identity['sha256']}".encode()
    steps = int(rows[-2].split()[1])
    assert rows[-2].startswith(b"EVENT_WINDOW_END ") and steps >= 256
    seal = dict(checkpoint=identity, steps=steps, trace=pin(Path(stem + ".raw").read_bytes()))
    return seal, rows

first, left = window(1, "first")
second, right = window(2, "second")
assert any(row == f"EVENT_WINDOW_BEGIN 2 {first['checkpoint']['sha256']}".encode() for row in right)
n = first["steps"]
old = scientific_snapshot(left, f"SNAPSHOT {n} ".encode(), f"END_SNAPSHOT {n}".encode())
new = scientific_snapshot(right, b"SNAPSHOT 0 ", b"END_SNAPSHOT 0")
assert old == new
assert sum(row.startswith(b"CELL ") for row in new[1]) == 27
print(json.dumps(dict(profile="resolved-limiters", geometry_cells=27, cap_count=4096,
                      event_level=8, windows=[first,second],
                      identical_checkpoint_snapshot=True,
                      handoff=pin(b"\n".join(old[1])+b"\n"),
                      rejects_legacy_profile=True, rejects_different_boost=True), indent=2, sort_keys=True))
PY
sha256sum first.bin second.bin first.raw second.raw reader-tests.log window-control.json >controls.sha256
sha256sum --strict -c controls.sha256 --quiet
cd "$trial"
sha256sum --strict -c inputs.sha256 --quiet
printf 'complete\n' >controls-complete.txt
