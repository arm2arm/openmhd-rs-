# Reproduce the two-epoch slowdown experiment

The [scope](PROTOCOL.md) was fixed at `b4bdfbbfc`. This study reuses
the [sparse trajectory reader](../link-traces/REPLAY.md) and
[isolated midpoint experiment](../midpoint/REPLAY.md). It changes
only a disposable Cargo tree exported from `522fb0e2a`.

## Read the archive

Use CPython 3.12.13 in this directory. The standard library suffices
for the retained files. The [roster reader](roster.py) starts from
the two original refresh receipts, sparse traces and midpoint records.
It repeats the sample selection without looking at endpoint residuals.

```sh
set -eu
D=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
python3.12 -B roster.py | cmp - selection.json
python3.12 -B score.py --table | cmp - scores.tsv
python3.12 -B chart.py | cmp - approaches.svg
python3.12 -B score.py > "$D/summary.json"
gzip -dc summary.json.gz | cmp - "$D/summary.json"
```

The [table](scores.tsv) reports RMS norms of minimum-image position
differences in comoving pc/h and specific canonical momentum differences
in km/s. Ratios divide by the ordinary refresh result on the same
particles. The reference is η/64. Each pair gets equal weight.
[selection.json](selection.json) includes earlier diagnostic IDs,
already used IDs and nearby pairs with the reason for exclusion.
The compressed summary includes all pair scores, including those
outside the disjoint set. The smaller archive of
[endpoints](endpoints.json.gz) holds all six numbers per crossing
participant and the whole-box squared-error reductions expressed as
RMS. It does not contain all 262,144 particles.

## Recover the full endpoints

Use an authenticated REANA client. For each run in
[baselines.json](baselines.json) and [interventions.json](interventions.json),
download `end.bin` from its `name` into `$D/end/KEY/`, where KEY is
the JSON key. For each of `finer` and `finest` in the
[earlier interventions](../midpoint/interventions.json), download
`native/particles-0001.csv` into `$D/native/KEY/native/`. The REANA
client preserves the relative `native/` path when given the parent as
the output directory. Only authenticated hashes establish complete
downloads. The reader checks all of them.

The new binary packet holds one common binary64 mass, then x and q
as six little-endian binary64 values per ID in ascending order.
The REANA wrapper verifies that the reconstructed CSV, including every
ID and peculiar velocity, is byte-identical to the ordinary endpoint.
Use NumPy 2.6.0 for the full-box reduction.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3.12 -B score.py --native "$D" > "$D/endpoints.json"
gzip -dc endpoints.json.gz | cmp - "$D/endpoints.json"
```

## Generate the solver and run fresh cases

The [build script](prepare.py) at `0f99f16c8` creates a new scratch
directory. It reuses the [private bin substitution](../midpoint/prepare.py)
and replaces the whole single-neighbour experiment with
[geometry.rs](geometry.rs). No hardcoded trajectory IDs enter the
schedule. The same 19 historical IDs are requested only for the
output checks. The release build used rustc 1.101.0 for x86-64 Linux.

```sh
python3.12 -B prepare.py "$D/source"
(
  cd "$D/source"
  export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
  cargo fmt -p cosmology --check
  cargo clippy --locked -p cosmology --all-targets --all-features
  cargo build --locked --release -p cosmology --example cosmology-box
  cargo test --locked --release -p cosmology --lib --example cosmology-box --no-run
)
python3.12 -B recipes.py "$D/plans"
```

Use the [previous input restoration commands](../link-traces/REPLAY.md)
to rebuild `a1-coarse.bin` and `a2-coarse.bin`. The two epochs are
labelled s1 and s2. Use the image digest in each receipt and one
concurrent workflow per independent ready case on REANA. Run the
[six control methods](controls.json) first, with one CPU and thread
and 2 GiB. Keep the release harness as `solver` and use the exact
method and timeout in each receipt. Require every control to pass.

For each trajectory place the release example at `solver` with execute
permission. Stage the wrapper files from `51330b3a0`,
[crossing.py](crossing.py), [case.py](../link-traces/case.py),
[packet.py](../link-traces/packet.py) and
[adaptive_run.py](../../../adaptive_run.py) at their base names.
Use `$D/plans/KEY.json` as `plan.json` and the indicated packet as
`packed.bin`. Request eight CPUs, eight Rayon workers and 20 GiB.
Limit OpenMP, BLAS and test threads to one. Run
`timeout 960 python3 -B crossing.py`. The wrapper limits the solver
to 900 seconds. Retain all job receipts, stdout, `trace.json.gz`
and `end.bin` in fresh workspaces.

The two refresh jobs must reproduce all native file and trace hashes
before the remaining jobs run. The independent Python search uses
periodic buckets of side ε on previously fastest slowing particles.
The Rust traversal uses the solver's much larger short-range buckets.
Both enumerate the qualifying pairs at both endpoints. Five full bin
arrays, ordered by ID, record opening, proposed, inward, outward and
applied bins. The retained sparse coordinates are at the midpoint.
Require exact agreement on masks and first-half particle file hashes.
Run only the cases listed in the frozen selection, with separate
receipts and paths for a new build.

The pair selection was committed at `74db6043d` before the conditional
runs. The later η/16 and η/64 references both came from their original
REANA files. Early downloads of these large CSVs ended short even though
the transfer command reported success. Sequential downloads reproduced
both expected hashes. Interrupted control uploads resumed on the
original unstarted workflows. Every run number is one. The one-thread
OpenMP environment produced an `nproc` reading of one with a
`max 100000` CPU quota record. These resources give no timing
comparison across core counts.
