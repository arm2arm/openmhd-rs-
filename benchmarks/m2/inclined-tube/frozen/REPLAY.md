# Reproduce the frozen tube comparison

The [protocol](PROTOCOL.md) was recorded at `25f31ad58`. The observer is
test-only. It uses private access to the already accepted Heun stages,
without modifying the production step. The [run manifest](runs.json)
contains the solver and reader revisions, one binary digest, the image
digest, resource requests, command arguments, workflow names, output
and receipts. The three pairs ran on four Rayon workers each. The six
controls used one worker each. The test harness, BLAS and OpenMP each
used one thread. The receipt includes the container's `nproc` response,
which is distinct from the explicit pool size.

## Replay the archive

Use the repository root as the working directory. Plotting needs
Matplotlib. The raw reduction uses only the Python standard library.
The following commands require a REANA client with access to the
original workflows for the downloads. Every trajectory is a paired
experiment with one gas solution and two magnetic histories.

```sh
set -eu
d=benchmarks/m2/inclined-tube/frozen
mkdir -p results
work=$(mktemp -d "$PWD/results/frozen.XXXXXX")
python3 -B "$d/plot.py" "$work/comparison.png"
python3 -B - "$d/runs.json" <<'PY' > "$work/workflows"
import json, sys
for key, data in json.load(open(sys.argv[1]))["runs"].items():
    if key.startswith(("short-", "full-")):
        print(key, data["workflow"])
PY
while read -r key name; do
    mkdir "$work/$key"
    reana-client download -w "$name" -o "$work/$key" pairs.bin.xz stages.txt.xz
done < "$work/workflows"
python3 -B "$d/reduce.py" "$work" > "$work/report.json"
cmp "$work/report.json" "$d/report.json"
```

The [reader](reduce.py) verifies the receipt hashes and stage counts,
checks each aggregate energy identity, compares each saved field to
its stage, and requires identical short and extended prefixes. Its
numeric output was generated with CPython 3.9.6. Norms may round
differently under other Python math libraries. The raw file hashes
and the stage-prefix and cell-frame digests should always match.

The supplementary [cell comparison](compare_cells.py) requires the
older [raw archive](../../../RAW_OUTPUTS.md). It compares gas integrals
per volume, pressure, potential, field and three divergence operators.
The old files omit the cleaning scalar. The older N = 16 full trajectory
used the iterative projection.

```sh
python3 -B benchmarks/raw_outputs.py fetch benchmarks/m2/inclined-tube/crossing \
    benchmarks/m2/inclined-tube/rectangular/rows
python3 -B "$d/compare_cells.py" "$work" > "$work/cells.json"
cmp "$work/cells.json" "$d/cells.json"
```

## File layout

* `pairs.bin.xz` decompresses to the ASCII line `PAIRED_TUBE_1 N`, then
  one little-endian uint64 step number per frame and 26 little-endian
  binary64 numbers per cell. Owner order is x fastest, then y, then z.
  The first six numbers are the five conserved gas integrals and
  pressure. Two sets of ten follow in corrected and uncorrected order.
  Each stores A, the cleaning scalar, B and three divergence values
  (linear least-squares trace, arithmetic faces and limited faces).
* `stages.txt.xz` has a row for each predictor (0) and corrector (1).
  Columns are step number, stage number and SHA-256 of the eight
  oriented flux components per face in mesh order, as little-endian
  binary64. For each of the corrected, local raw and uncorrected fields,
  the next three entries give mean squared field, mean absolute axial
  field and the norm of the mean field. The remaining entries give
  geometry, raw and correction energy changes, minimum density, minimum
  pressure, geometric conservation defect, projection residual and
  iteration count. All are in code units. Volume is two, so total
  magnetic energy equals mean squared field.
* The `stages.samples` entries of [report.json](report.json) retain the
  first accepted step and every 1/64 of the run. Each row gives the step
  number followed by energy ratio and axial ratio for the corrected,
  local raw and uncorrected fields in that order. The figure uses only
  the two complete trajectories.

## Rebuild the test executable

At the solver revision listed in the manifest, use Rust 1.101.0 on
Apple Silicon with the Linux musl target and cached dependencies.
These commands compile the tests without executing them.

```sh
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
export CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_BUILD_JOBS=6
mkdir -p results
set -- --offline --locked --release --target x86_64-unknown-linux-musl \
    -p mhd-vector-pot --features moving-mesh/large-geometry-budget
cargo fmt --all -- --check
cargo clippy "$@" --lib --tests -- -D warnings
cargo test "$@" --lib --no-run --message-format=json > results/frozen-build.jsonl
```

Stage the executable named by Cargo's `executable` field as `solver`
for each Rust workflow. For reader controls use `reduce.py` and
`test_reduce.py` from the reader revision. Follow the [REANA
policy](../../../../docs/REANA.md) and [registered order](PROTOCOL.md#execution-and-checks).
Run the recorded arguments in a clean directory for each case using
the pinned image from `scripts/reana_cases.py`. Retain the output as
`progress`, the status and input/output hashes as `receipt` and, for
each trajectory, both XZ files. No output stream is a solver restart.
