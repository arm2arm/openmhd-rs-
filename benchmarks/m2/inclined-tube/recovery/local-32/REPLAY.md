# Reproduce the short N = 32 Local comparison

The [protocol](PROTOCOL.md) was committed at `3823cbee0`. Use the
solver at `abd3c972c` and the [reader](compare32.py) at `afed0f139`.
The [dispatch record](dispatch.json) lists the preflight controls,
executable, image and archive hashes, trajectory arguments and
REANA workflow. Its status records the dispatch check only.

## Monitor or collect the existing run

From the repository root with access to the named REANA workflow,
use the existing job before considering a rerun.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/local-32
w=om26-itl32-abd3c972-s32-short-32-local.1
reana-client status -w "$w" --json
```

Once the workflow finishes, download into a fresh directory.

```sh
mkdir -p results
work=$(mktemp -d "$PWD/results/local32.XXXXXX")
mkdir -p "$work/raw/short-32-local"
reana-client download -w "$w" -o "$work/raw/short-32-local" \
    progress receipt pairs.bin.xz stages.txt.xz flux.txt.xz recovery.txt.xz
(
    cd "$work/raw/short-32-local"
    grep -Fx 'status 0' receipt
    grep -Fx '2f3338e01b61b223cfb995562edd0d2af4cc48401d7574e8ed5966e5ae5f5d45  solver' receipt
    tail -1 receipt | shasum -a 256 -c -
    grep -Fx 'test moving3::frozen_tube::faces::local_32 ... ok' progress
    tail -4 progress | shasum -a 256 -c -
)
```

A new reduction needs the four compressed files in
`raw/short-32-local` and these files staged relative to
`benchmarks/m2/inclined-tube` in the same REANA job.

* `recovery/analyze.py`, `recovery/report.json`, `recovery/local-32/compare32.py`
* `magnetic-traces/short-32.json`, `face-replay/measure.py`
* `weights/audit.py`, `weights/report.json` and `frozen/reduce.py`

Run `python3 -B recovery/local-32/compare32.py raw` with the
registered image. Check all hashes in `run.files` against the
trajectory's `progress`. The output is the JSON report.

## New executions

Use the [release cross-build instructions](../../frozen/REPLAY.md#rebuild-the-test-executable)
at the solver revision and the pinned image in
[scripts/reana_cases.py](../../../../../scripts/reana_cases.py).
The seven Rust controls must pass first on the same executable.
Stage the four reader and test scripts from `recovery` and
`recovery/local-32` with `measure.py`, `reduce.py` and `audit.py`
in one directory for the five reader controls. Run the exact
argument vectors from the dispatch record on REANA, one workflow
per case, submitting the ready controls concurrently. Use four
CPUs and Rayon threads with 16 GiB for the trajectory, one CPU
and 3 GiB per control or reduction. Set test harness, BLAS, OpenMP
and MKL threads to one. The outputs are diagnostics only. A
failed evolution requires a fresh run from the initial state.

## Regenerate the plot

The [plot script](plot.py) reads the stored N = 16 and N = 32 JSON
reports. Use Python 3 and Matplotlib 3.9.4 from the repository root.

```sh
mkdir -p results
python3 -B benchmarks/m2/inclined-tube/recovery/local-32/plot.py results/local.png
```
