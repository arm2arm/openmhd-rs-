# Reproduce the two-pass sweep

The [protocol](PROTOCOL.md) was committed at `50a60d2c0`. The
[test observer](../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/weights.rs)
and [test-only screen constructor](../../../../crates/mhd-vector-pot/src/moving3/projection.rs)
are in `1a11c9842`. The [reader](audit.py) is in `c58fcd088`.
[runs.json](runs.json) records the exact source revisions, executable
and container digests, each REANA workflow name, argument vector,
resource limits, script digest, output and receipt. There is one shared
Rust test executable. The unit test harness and ancillary libraries
each use one thread. The Rust trajectory jobs each use four Rayon workers.

## Recover and check the measurements

From the repository root with access to the named REANA workflows,
download the three files for each of the 17 trajectories. The Python
reader needs only the standard library. The plot needs Matplotlib and
reads the committed report, so its regeneration needs no downloads.

```sh
set -eu
d=benchmarks/m2/inclined-tube/weights
mkdir -p results
work=$(mktemp -d "$PWD/results/weights.XXXXXX")
python3 -B "$d/plot.py" "$work/sweep.png"
python3 -B - "$d/runs.json" <<'PY' > "$work/workflows"
import json, sys
for case, run in json.load(open(sys.argv[1]))["runs"].items():
    if case.startswith(("short-", "full-")):
        print(case, run["workflow"])
PY
while read -r case name; do
    mkdir "$work/$case"
    reana-client download -w "$name" -o "$work/$case" \
        pairs.bin.xz stages.txt.xz weights.txt.xz
done < "$work/workflows"
python3 -B "$d/audit.py" "$work" > "$work/report.json"
cmp "$work/report.json" "$d/report.json"
python3 -B "$d/history.py" "$work" | cmp - "$d/history.csv"
```

The archive used CPython 3.9.6. Standard library sums and norms may
differ in their last digits across platforms. The SHA-256 values must
match exactly. The reader verifies each trajectory against the hashes
in its receipt and checks the progress logs for all controls.

* `pairs.bin.xz` and `stages.txt.xz` reuse the [paired layout](../frozen/REPLAY.md#file-layout).
  The shadow slots now hold the calculation with weight λ. The local
  raw field and the three magnetic transfers still belong to the
  **reference** trajectory. The new reader hashes the first 16 binary64
  entries of every owner at each saved time, and every stage column
  except the three shadow measures. This includes the shared face
  digest. It compares all of those hashes across weights.
* `weights.txt.xz` starts with `TUBE_WEIGHT_1 name lambda`. Each
  remaining row gives step, stage (0 predictor or 1 corrector),
  Euclidean norms of the first and second potential increments,
  maximum normal right-hand-side norm, largest true residual and total
  Krylov iterations. A direct Fourier solve adds zero iterations.
  The two reported increments solve one stage defect and its remainder.
  The Heun corrector combines half the opening correction with the
  correction for the predicted rates integrated over half a step.
* The reader checks the reference magnetic transfer identities at every
  stage against the last accepted field. It checks the accepted field
  and shadow against the full snapshots, including at the short prefix
  of each full trajectory. It also checks the entire prefix of the
  stage and solve logs byte for byte.
* In [report.json](report.json), `reference` holds the common gas
  and magnetic diagnostics in each group. The `mesh` shadow is the
  identity control. On the full interval the reference supplies that
  weight directly. Energy ratios are fractions, `translation` and
  `gap` are mean Euclidean field differences divided by 0.001 from the
  translated initial field and reference field respectively. Divergence
  entries are RMS in field per code length, ordered by linear
  least-squares trace, arithmetic faces and limited faces.
* The [plot history](history.csv) samples the accepted N = 16 correctors
  every eight steps, plus the first occurrence of every global minimum
  or maximum of any energy or axial curve. The markers in the upper
  panels show full snapshots. The lower panels plot signed differences
  from the published estimates for both grids at t = 1/16.

For an additional comparison with the earlier correction-off study,
retrieve its three sets of raw files using the [previous download
instructions](../frozen/REPLAY.md#replay-the-archive). In the command
below `$previous` is the directory containing those three case folders.
The [comparison](compare_archive.py) checks their archived file hashes
and compares only the common reference stages and reference cell data.

```sh
python3 -B "$d/compare_archive.py" "$previous" | cmp - "$d/archive.json"
```

The [first-increment supplement](passes/README.md) has its own source
revision, controls and receipts. Its two repeats must reproduce the
original two-pass files exactly.

## Regenerate the data

Use the [cross-build steps](../frozen/REPLAY.md#rebuild-the-test-executable)
at the solver revision above. The test target and build options are
unchanged. Stage the resulting binary as `solver` in a clean REANA
workflow for each Rust control or trajectory. For reader controls stage
`audit.py`, `test_audit.py` and [the paired reader](../frozen/reduce.py)
as `reduce.py` together in the working directory. Use the image pinned in
`scripts/reana_cases.py` and the arguments and thread counts from the
manifest. Set `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`
and `RUST_TEST_THREADS` to 1. Follow the [control and run order](PROTOCOL.md#gates-and-measurements)
and [REANA policy](../../../../docs/REANA.md). Preserve fresh receipts,
progress and trajectory files separately from this archive.
