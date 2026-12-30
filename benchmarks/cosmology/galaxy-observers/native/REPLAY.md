# Replay the native dense packets

The archive reduction uses Python 3.11+ and the standard library. The
stored audits used REANA Python 3.11.6. Local read-only replay used
CPython 3.12.13. Keep the parent and sibling tools in place. From this
directory, run

```sh
set -eu
shasum -a 256 -c SHA256SUMS
D=$(mktemp -d)
python3.12 -B replay.py --keep "$D" > "$D/report.json"
cmp "$D/report.json" report.json
for k in dense seed active launch; do
    python3.12 -B ../observers.py "$D/$k/manifest.json" | cmp - "$D/$k/observed.json"
done
```

[replay.py](replay.py) checks the source, progress and archive digests
recorded in the control receipts. It extracts regular files into a
new directory, checks payload checksums, rebuilds the DM groups, compares
all coeval carriers and source steps, and repeats the observer with both
the final tables and overlapping restart prefixes. It requires the
result to match the REANA CLI output and the stored packet audit. The
report records each extracted file's SHA-256. It is intentionally exact.
Differences in platform math libraries may affect the final digits.
No local solver is needed for this replay.

Each packet includes the following files.

* `box/` holds all the native tab-separated files, initial and requested
  endpoint binaries, and the final restart. Only the modes that were
  enabled have wind or BH tables. Use `sources.tsv` for full precision
  time rather than the rounded progress in `history.tsv`.
* `commands.json` holds complete driver arguments and terminal output for
  each invocation. `part-N/` preserves table prefixes immediately after
  invocation N, including all earlier rows.
* `live-A.tsv` holds the checkpoint epoch, step, elapsed seconds and
  retry count on the first line and a carrier table on subsequent
  lines. It includes the dark matter and gas centroids. Epoch-tagged
  JSON files pair DM FoF groups with live baryons for the observer.
  `manifest.json`, `observed.json` and `audit.json` are the CLI
  inputs, actual CLI outputs and independent accounting reduction.

The [run records](controls/densecases01.json) and
[supplement](controls/densecases02.json) identify REANA workflows. To
compare an archive to the remote bytes with an authenticated client,

```sh
for k in dense seed active launch; do
    group=densecases01
    if test "$k" = launch; then group=densecases02; fi
    mkdir "$D/job-$k"
    reana-client download -w "c1a30-$group-$k.1" -o "$D/job-$k" snapshots receipt progress
    cmp "controls/$k.tar.gz" "$D/job-$k/snapshots"
    cmp "controls/$k.txt" "$D/job-$k/progress"
    (cd "$D/job-$k" && grep -E '  (progress|snapshots)$' receipt | shasum -a 256 -c -)
done
```

## Building a fresh control executable

Use the paired commits below in the same repository. No copied file is
needed in a worktree. The exporter is staged only in an isolated Linux
build archive. The private build jobs used 8 CPUs and 16 GiB. Formatting,
Clippy and locked release builds completed under rustc 1.101.0
(4fe83d837 2026-12-22). No solver execution took place on the builder.

| Controls | Build source | Python source | Build job |
| --- | --- | --- | --- |
| dense, seed, active | b411d96fb | e6356ba28 | 613879 |
| launch | 6fc59aa60 | 1c6eefb99 | 613880 |

From repository root, set REV and PYREV to one row. On an x86-64 build
host with the locked dependencies already cached, run

```sh
set -eu
B=$(mktemp -d)
P=benchmarks/cosmology/galaxy-observers/native
git archive --format=tar.gz "$REV" Cargo.toml Cargo.lock rust-toolchain.toml apps crates \
    "$P/observer-dense.rs" > "$B/src.tgz"
mkdir "$B/job"
for s in "$P/run.py" "$P/measure.py" benchmarks/cosmology/galaxy-observers/observers.py \
    benchmarks/cosmology/parent-halo/parent_halo.py; do
    git show "$PYREV:$s" > "$B/job/${s##*/}"
done
(
    cd "$B"
    shasum -a 256 src.tgz
    tar xzf src.tgz
    cp "$P/observer-dense.rs" crates/galaxy-sim/examples/
    export CARGO_BUILD_JOBS=8 CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
    export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
    cargo fmt --all -- --check
    cargo clippy --locked --offline --all-features -p galaxy-sim --example observer-dense -- -D warnings
    cargo build --release --locked --offline -p galaxy-sim --example observer-dense
    cp target/release/examples/observer-dense job/solver
    shasum -a 256 job/*
)
```

Source tarball SHA-256 values in table order are
`b5a03ae70c5e694d8f24bf152b55d5650ceb6ecba412e8960059649625fba408`
and `4d81e251bdb9620923e8e920421d3d49a900483a1fbbdbac15c311c02a67a8f6`.
The corresponding ELF and script hashes are under inputs in the
[original preflight](controls/densepre01.json) and
[launch preflight](controls/densepre02.json). The exporter invokes
`driver::run` from the unchanged cosmic-box example and separately calls
`Universe::from_source_checkpoint`. Build paths and toolchain differences
can change rebuilt executable hashes. Record fresh digests.

## REANA only for any fresh execution

Use unique new names and the image in scripts/reana_cases.py at
f9f670a61, verifying its SHA-256 against the records. Use one serial
Kubernetes step per workflow, CPU request and limit 1, memory 4Gi,
cache off. Stage the five files in job/ at the workspace root, verify
all five hashes, make solver executable and set the five thread variables
above plus PYTHONDONTWRITEBYTECODE=1. Capture the merged stdout and
stderr as progress. The preflight is a separate workflow per build.

```sh
set -eu
python3 -V
python3 -m py_compile parent_halo.py observers.py measure.py run.py
./solver format
```

Require finished status, exit 0, the input and progress hashes verified
from the receipt and `dense observer v1` before submitting that build's
cases. For each eligible case K, submit `python3 -B run.py K snapshots`
with K replaced by its name. Submit independent ready cases concurrently.
Each restart depends on its predecessor inside one job. Require successful
exit and the named verified step count in progress. Preserve progress,
receipt and snapshots, checking their hashes. Repeated run packets can
differ in wall timings and archive metadata. Keep the original measured
results and compare physical fields separately.
