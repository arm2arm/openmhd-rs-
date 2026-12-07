#!/bin/bash
set -euo pipefail
readonly trial="$1" tools="$2" inputs="$3" previous="$4"
cd "$trial"
set -o noclobber
exec >probe.log 2>&1
set -x
export PATH="$tools/toolchain/rust/bin:$PATH"
export LC_ALL=C CARGO_HOME="$tools/cargo" CARGO_NET_OFFLINE=true
export CARGO_BUILD_JOBS=2 CARGO_TARGET_DIR="$trial/target"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
rustc -Vv
sha256sum --strict -c inputs.sha256 --quiet
mkdir -m 700 "$CARGO_TARGET_DIR" "$trial/outputs"
mkdir "$CARGO_TARGET_DIR/release"
cp -a --reflink=auto "$previous/target/release/deps" "$previous/target/release/.fingerprint" \
    "$previous/target/release/build" "$CARGO_TARGET_DIR/release/"
cd "$trial/source"
timeout 60s cargo fmt --all -- --check
timeout 420s nice -n 8 cargo clippy --locked --release -p mhd-vector-pot \
    --features moving-mesh/large-geometry-budget --lib --example m2c-b01-induction-rates -- -D warnings
timeout 420s nice -n 8 cargo build --locked --release -p mhd-vector-pot \
    --features moving-mesh/large-geometry-budget --example m2c-b01-induction-rates
cd "$trial"
sha256sum --strict -c inputs.sha256 --quiet
timeout 100s python3 -B - "$inputs" "$trial" <<'PY'
import hashlib
import json
from pathlib import Path
import subprocess
import sys

def pin(path):
    body = path.read_bytes()
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())

inputs, stage = map(Path, sys.argv[1:])
binary = stage / "target/release/examples/m2c-b01-induction-rates"
identity = pin(binary)
receipts = []
for job in ("550", "551"):
    for location in ("initial", "final"):
        label = f"{job}-{location}"
        original = inputs / label
        receipt = json.loads((original/"observation.json").read_bytes())
        catalog, observation = original/"catalog.txt", original/"observation.txt"
        observed_pins = lambda: (pin(catalog), pin(observation))
        require_pins = (receipt["catalog"], receipt["observation"])
        if observed_pins() != require_pins:
            raise SystemExit("changed observation before read-only probe")
        destination = stage / "outputs"
        body = destination / (label + ".stdout")
        err = destination / (label + ".stderr")
        with body.open("xb") as out, err.open("xb") as stderr:
            result = subprocess.run([binary, catalog, observation, "4"], stdout=out, stderr=stderr, timeout=30)
        if pin(binary) != identity or observed_pins() != require_pins:
            raise SystemExit("changed probe binary or archived observation")
        receipt.update(binary=identity, returncode=result.returncode, stdout=pin(body), stderr=pin(err))
        with (destination / (label + ".json")).open("x") as f:
            json.dump(receipt, f, indent=2, sort_keys=True)
            f.write("\n")
        receipts.append(receipt)
with (stage / "outputs" / "execution.json").open("x") as f:
    json.dump(receipts, f, indent=2, sort_keys=True)
    f.write("\n")
if any(r["returncode"] for r in receipts):
    raise SystemExit("an observed volume/field replay or donor probe failed")
PY
cd "$trial/source"
timeout 420s nice -n 8 cargo test --locked --release -p mhd-vector-pot \
    --features moving-mesh/large-geometry-budget --lib directional_upwind_is_continuous_at_the_geometric_donor_switch -- --test-threads=1
cd "$trial"
sha256sum --strict -c inputs.sha256 --quiet
printf 'complete\n' >probe-complete.txt
