# Replay the frozen-target study

The [protocol](PROTOCOL.md) was registered at `8f22741ba` against
`29169752d`. The [observer](../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery.rs)
and [field rule](../../../../crates/mhd-vector-pot/src/moving3/stage/tube/moments.rs)
at `f64985df8` compile in the Rust test build only. The
[reader](analyze.py) at `de9f35422` requires the original compressed
file hashes, complete Drift history and measured control frames.
The [manifest](runs.json) records the source revisions, image digest,
executable, commands, workflow names, job resources and receipts.
Use the `IMAGE` setting in [reana_cases.py](../../../../scripts/reana_cases.py)
at the solver revision.

## Initial reader controls

On `de9f35422` all three reader controls stopped at import. Their
synthetic scoring fixture used Python's reserved `global` as a
keyword argument. The [first receipts](initial-controls.json)
keep the workflow identities, inputs, status and raw output hashes
with the final three error lines. At `038f8a14a` the fixture inserts
the same data with a string key. The analysis source and solver
are unchanged. Use this corrected reader revision for new tests.

## Read the archive

From the repository root, with access to the named REANA workflows,
collect each of the five trajectories in a separate directory.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery
mkdir -p results
work=$(mktemp -d "$PWD/results/recovery.XXXXXX")
python3 -B - "$d/runs.json" <<'PY' > "$work/workflows"
import json, sys
for name, entry in json.load(open(sys.argv[1]))["runs"].items():
    if name.startswith("short-16-"):
        print(name, entry["workflow"])
PY
while read -r name workflow; do
    mkdir "$work/$name"
    reana-client download -w "$workflow" -o "$work/$name" \
        pairs.bin.xz stages.txt.xz flux.txt.xz recovery.txt.xz
done < "$work/workflows"
```

For a new reduction stage the downloaded tree under `raw` and
the following files in their original relative layout in a separate
REANA workflow.

* `recovery/analyze.py` and `face-replay/measure.py`
* `weights/audit.py`, `weights/report.json` and `frozen/reduce.py`
* `magnetic-traces/short-16.json` and `magnetic-traces/axis/report.json`

Run `python3 -B recovery/analyze.py raw` with the recorded image.
The resulting `progress` file is [report.json](report.json).
Floating-point norms can differ in their last digits on other Python
versions. The archived bytes and references must match exactly.

## What was saved

The [paired face layout](../face-replay/REPLAY.md#interpretation-of-the-files)
defines the first three files. The coupled reference is always Drift.
The second history advances its own potential, scalar and B. The
additional `recovery.txt.xz` contains one header and 64 accepted rows.
The header gives the format tag, N, null mode count, threshold on
the squared derivative symbol and the screen divided by cell volume.

Each row starts with the accepted step and SHA-256 digests of the
target, raw curl and final field, each in cell order as three
little-endian binary64 values per cell. Seven triples follow, each
giving mean squared field, mean absolute axial component and the norm
of the mean field. These represent T, R, N, P, the first correction,
both corrections and the actual accepted F as defined in the protocol.
The last six entries give the maximum vector errors divided by 0.001
for the raw range check, first and second Fourier predictions, the
two-pass solution versus F and the Fourier prediction versus F, then
the true residual of the frozen solve.

## Rebuild

Use the [release cross-build commands](../frozen/REPLAY.md#rebuild-the-test-executable)
at the registered solver revision. The archived executable SHA-256 was
`f4251a65247225620536106e1a62e443b8c76e0431a03865254380001644a87b`.
Stage the executable as `solver`. Reader controls use `analyze.py`,
`test_analyze.py`, `measure.py`, `audit.py` and `reduce.py` together
in one directory. Follow the [registered order](PROTOCOL.md) on REANA,
one workflow per case with ready cases submitted concurrently. Use the
argument vectors and thread and memory settings in the manifest. Set
harness, BLAS, OpenMP and MKL threads to one. Retain all new outputs
separately.

## Regenerate the plot

The [plot script](plot.py) reads only the stored JSON. From the
repository root using Python 3 and Matplotlib 3.9.4, write the
figure to a new file.

```sh
d=benchmarks/m2/inclined-tube/recovery
mkdir -p results
python3 -B "$d/plot.py" results/recovery.png
```
