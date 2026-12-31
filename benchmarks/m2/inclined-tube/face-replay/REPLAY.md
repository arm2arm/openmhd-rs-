# Reproduce the inclined-tube face comparisons

Use the repository root. The [protocol](PROTOCOL.md) was fixed at
`55ae2243b`. The [observer](../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces.rs)
runs in the Rust test build only. The [run manifest](runs.json) records
the image, binary, solver and reader revisions, commands, workflow
names, thread and memory requests, script hashes, exit status, receipts
and SHA-256 digests of the compressed results.

## First controls and correction

In `7c9c20fd9` both within-method identity tests passed. The two
cross-method controls failed at the common stage checks. The observer
created and validated its second mesh separately. Identical coordinates
do not share a [geometry epoch](../../../../crates/moving-mesh/src/three_d/types.rs).
The original four [receipts](initial-controls.json) include both failures.
No trajectories ran on this binary. In `0b69e8c44` both sets of fits
use the very same validated geometry and retain the epoch check. All
four controls were rerun, including the deliberately corrupted face
test and comparison of the three opening Compact evaluations. The
additional three [reader controls](test_measure.py) exercise the
accepted-step budgets, bounds and prefix comparisons.

## Replay the archive

Regenerate the plot from the committed summaries with Python and
Matplotlib. Access to the original REANA workflows is needed only for
retrieving their raw files. The [reduction](measure.py) uses the
standard library. CPython 3.9.6 produced the stored numbers. Last digits
of floating-point norms may depend on the platform.

```sh
set -eu
d=benchmarks/m2/inclined-tube/face-replay
mkdir -p results
work=$(mktemp -d "$PWD/results/face-replay.XXXXXX")
python3 -B "$d/plot.py" "$work/faces.png"
python3 -B - "$d/runs.json" <<'PY' > "$work/workflows"
import json, sys
for case, run in json.load(open(sys.argv[1]))["runs"].items():
    if case.startswith(("short-", "full-")):
        print(case, run["workflow"])
PY
while read -r case name; do
    mkdir "$work/$case"
    reana-client download -w "$name" -o "$work/$case" \
        pairs.bin.xz stages.txt.xz flux.txt.xz
done < "$work/workflows"
python3 -B "$d/measure.py" "$work" --history "$work/history.csv" > "$work/report.json"
cmp "$work/report.json" "$d/report.json"
cmp "$work/history.csv" "$d/history.csv"
```

## Interpretation of the files

The [earlier paired layout](../frozen/REPLAY.md#file-layout) describes
`pairs.bin.xz` and `stages.txt.xz`. The first state is the live reference
and the second field is the Compact replay. The reference is Drift in
the shared and field cases, and Compact in the coupled identity check.
The local raw field in the stage file belongs to the reference.

Each row of `flux.txt.xz` has the step number, Heun stage (0 predictor,
1 corrector) and the Compact face digest over eight components, followed
by sixteen binary64 numbers written as decimal text.

* Three groups of three give mean squared field, mean absolute axial
  field and the norm of the mean field. The groups represent the
  reference induction target, Compact induction target and Compact raw
  potential curl, respectively.
* The remaining seven are the fraction of the allowed time step, maximum
  recovered pressure difference, largest scaled target mismatch, true
  solve residual, mean vector change from the starting field to the
  Compact target, mean vector gap from that target to the final curl,
  and the corresponding mean target-to-curl gap of the reference. The
  three mean vector norms and target mismatch use field scale 0.001.

The reader checks the full Drift histories against the earlier [weight
sweep](../weights/report.json), the three Compact openings against each
other, and the complete short prefixes of each extended run. Each saved
frame includes the three independent divergence estimators. In
[report.json](report.json) the change entries sum only accepted steps.
`face` plus `recovery` and `raw` plus `correction` each equal the same
net change. All energy entries use fractions of initial energy. The
[plot history](history.csv) samples every eighth accepted step of the
full N = 16 runs.

## New executions

At the solver revision in the manifest use the [release cross-build
commands](../frozen/REPLAY.md#rebuild-the-test-executable) and stage
that test executable as `solver`. For reader tests place `measure.py`,
`test_measure.py`, [audit.py](../weights/audit.py) and
[reduce.py](../frozen/reduce.py) together in an empty working directory.
Use the pinned image in `scripts/reana_cases.py` and the recorded argument
vectors and resources in the [registered order](PROTOCOL.md#order-and-checks).
Set the test harness and BLAS and OpenMP thread counts to one. Each
trajectory uses four Rayon workers. Follow the [REANA policy](../../../../docs/REANA.md)
and archive new outputs separately.
