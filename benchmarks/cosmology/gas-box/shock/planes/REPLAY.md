# Reproducing the plane controls

The benchmark uses two different planes. The spline sheet at a=0.25
uses the [material setup](../../../coupled-box/material/crossing/strain/PROTOCOL.md).
The much colder a=0.1 wave uses the [cold setup](COLD.md). Both are
periodic and unmagnetized. Neither has a magnetic divergence operator.

## Immutable builds

[provenance.json](provenance.json) gives the full source revisions,
source archive and ELF SHA-256, REANA workflow IDs including version,
arguments, environment image digest, requested and observed resources,
timestamps and checksums for inputs, command, receipt and stdout. Build
keys are `cross` (material), `cold` (first two pressure laws) and
`curve` (additional control). The solver revisions are c852de513,
8c1663760 and fd2a8a6fe respectively. The corresponding registrations
are 6413432e9, 6a834d00e and 736fdc518.

The builds used Rust 1.101.0 on Apple Silicon with the installed
x86_64-unknown-linux-gnu target, Zig 0.14.1 as linker and the locked
offline dependency cache. A separate duplicate build request 613868
was withdrawn while pending before it ran. No result depends on it.
The linker reported that it ignored a deprecated linker optimization
setting. Example Clippy passed with warnings denied. From the repository
root, supply a fresh temporary directory D, the full REV and EXAMPLE
(`sheet-force` or `plane-work`) for each build.

```sh
git archive --format=tar.gz "$REV" Cargo.toml Cargo.lock rust-toolchain.toml apps crates > "$D/src.tgz"
cd "$D"
sha256sum src.tgz
tar xzf src.tgz
printf '%s\n' '#!/bin/sh' 'exec zig cc -target x86_64-linux-gnu.2.28 "$@"' > linker
chmod +x linker
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER="$PWD/linker"
export CARGO_BUILD_JOBS=6 CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RUST_TEST_THREADS=1
cargo fmt --all -- --check
cargo clippy --locked --offline --target x86_64-unknown-linux-gnu -p cosmology --example "$EXAMPLE" --all-features -- -D warnings
cargo build --release --locked --offline --target x86_64-unknown-linux-gnu -p cosmology --example "$EXAMPLE"
cargo test --release --no-run --locked --offline --target x86_64-unknown-linux-gnu -p cosmology --example "$EXAMPLE" --message-format json > test.json
```

The example is in target/x86_64-unknown-linux-gnu/release/examples.
The test executable is the sole non-null executable in test.json.
The two cold builds reused the first build's target directory.
Use the retained binary for exact replay. Paths and toolchain details
may affect rebuilt binary hashes. Do not mix builds within a comparison.

The current branch also passed `cargo fmt --all -- --check` and
`cargo clippy --locked --offline --all-targets --all-features`.
The REANA controls below were targeted. No full workspace test
suite was run.

## REANA

Use the image pinned by `scripts/reana_cases.py`. Stage the executable
as `solver` with execute permission. For the five Python reader controls,
stage the 14 named modules flat from coupled-box/material, matching the
recorded digests. Verify each input before launch. Run the exact argument
array for each job in its own workflow with cache off, the thread variables
above plus PYTHONDONTWRITEBYTECODE=1, one CPU, 2 GiB for Rust and 1 GiB
for Python. Capture combined stdout and stderr as `progress`. Require zero
exit, one passing method for each test, and the historical hashes for each
reproduction. Launch ready peers together. Workflow prefixes begin with
`om26-c2b29` and end in the recorded per-case suffix.

| Build | Controls | Dependent group |
|---|---|---|
| cross | readera, rusta, olda | enda |
| cold | coldtestsa | coldrunsa |
| curve | curvetestsa, curvechecka | curverunsa |

Two interrupted uploads in rusta were completed on the original created
workflows after checking the inventory. No execution was replaced.
The old outputs and both shorter material prefixes are pinned to
the [strain controls](../../../coupled-box/material/crossing/strain/controls/provenance.json)
and [strain runs](../../../coupled-box/material/crossing/strain/rows/provenance.json).
The additional curve controls must reproduce local-64-1 and strain-64-1
from cold. Use the job IDs and output hashes for retrieval, as REANA
retention is external to this repository.

## Read-only reduction

From this directory use Python 3.12.13 and NumPy 2.6.0 with one BLAS
thread. For each run key save the verified unmodified progress file
as `$RAW/KEY.txt`. The 11 small cold outputs are included in [layers](layers).
All 75 outputs have uncompressed and gzip SHA-256 in provenance.json.
The local handoff also retains the other 64 compressed outputs outside
Git under `results/b/gzip` at the repository root. No external upload
was made. For a cold-only replay supply a fresh RAW directory and run

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
for source in layers/*.txt.gz; do
    gzip -dc "$source" > "$RAW/$(basename "$source" .gz)"
done
```

For the additional mixed replay decompress the three `mix-*.txt.gz`
outputs likewise. The original common-interval definition requires
the separate relaxed 64/384/192 output from
`om26-rxp27r192-relaxed-64-384-192.1` as `$RELAXED`, SHA-256
`9056de8e2c1dda65ab56911177bd4b50ea24fccb5e758e2a6e2fcb3066d4993d`.
The original [raw archive](../../../coupled-box/material/crossing/relaxed/rows/provenance.json)
also identifies the compressed copy. Use the full native bytes.

```sh
python3 -B mixed.py "$RAW" "$RELAXED" | cmp - mixed.json
python3 -B cold.py "$RAW" | cmp - cold.json
python3 -B cold.py "$RAW" curvature | cmp - curvature.json
python3 -B distance.py "$RAW" | cmp - distance.json
```

For the older 3D results, use 32-merge-0.5 from the 40463858 archive,
64-half and 64-half-finer from 690b86e4. The per-file hashes are in
[archive.json](archive.json). The finer profile file was read from the
original local Git object. Use paths to those three native folders in
the order shown. No 3D evolution is required.

```sh
git show 6943ebedf:benchmarks/cosmology/gas-box/shock/rows/64-half-finer.json > "$RAW/finer.json"
python3 -B archive.py "$LOW" "$MEDIUM" "$FINE" "$RAW/finer.json" | cmp - archive.json
```

The [epoch summaries](epochs.txt) retain the two 690b86e4 stdout logs
for the energy and momentum columns missing from the tables. From
the parent of the original archive folder, reproduce the excerpt with

```sh
for source in opus-shock-690b86e4/64-half-finer.log opus-shock-690b86e4/64-half.log; do
    echo "$source"
    grep '^a = ' "$source"
done
```

The SHA-256 of that combined excerpt is
`dfd59906a1972be66318df00f7c3ce52e3954590fc6bbda1430ebf790d94d001`.

The comparisons above check reproduction. Read the failure lists and
the scientific decisions in [RESULTS.md](RESULTS.md) separately.
