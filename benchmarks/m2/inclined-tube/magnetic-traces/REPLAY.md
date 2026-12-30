# Replay the magnetic trace comparison

[The protocol](PROTOCOL.md) was fixed at `b95751d2e` on top of
`7cd7f603b`. The [observer](../../../../crates/mhd-vector-pot/src/moving3/stage/tube.rs)
at `b154c7384` exists only in Rust test builds. It recovers the two
gas primitives from Drift's own averages, including its original
magnetic energy, before replacing the magnetic components. Even at
fixed cell thermal pressure, interpolating a different magnetic energy
can otherwise alter the recovered face pressure. The magnetic line reconstruction uses Compact fits
on both sides of the face and the existing Cartesian stencil. No equation or threshold for ordinary
runs changes.

The [manifest](runs.json) records the source revisions, Linux image,
executable SHA-256, inputs, commands, workflow names, resources and
receipts. Each reduction's `progress` file is the corresponding
short-grid JSON report. Each trajectory saves its compressed file
hashes in `progress`. All stages use the [existing face archive
layout](../face-replay/REPLAY.md#interpretation-of-the-files), with
Drift as reference and the selected magnetic treatment as replay.

## Read the archived runs

From the repository root, with access to the named REANA workflows,
download the six triples. Each grid can be read independently using
the Python standard library. The reader also pins and checks the
earlier Field and Drift records. Different Python builds can differ
in the last digits of vector norms.

```sh
set -eu
d=benchmarks/m2/inclined-tube/magnetic-traces
mkdir -p results
work=$(mktemp -d "$PWD/results/magnetic-traces.XXXXXX")
python3 -B - "$d/runs.json" <<'PY' > "$work/workflows"
import json, sys
for case, run in json.load(open(sys.argv[1]))["runs"].items():
    if case.startswith("short-") and case.count("-") == 2:
        print(case, run["workflow"])
PY
while read -r case name; do
    mkdir "$work/$case"
    reana-client download -w "$name" -o "$work/$case" \
        pairs.bin.xz stages.txt.xz flux.txt.xz
done < "$work/workflows"
```

To reproduce a reduction, stage the downloaded tree under `raw`
and the following directories in the original relative layout in a
separate REANA workflow for each grid.

* `magnetic-traces/analyze.py` from `765c2d7bf`
* `face-replay/measure.py` and `face-replay/report.json`
* `weights/audit.py` and `weights/report.json`
* `frozen/reduce.py`

Run `python3 -B magnetic-traces/analyze.py raw short-16` or
`python3 -B magnetic-traces/analyze.py raw short-32`. Compare the
resulting JSON and its SHA-256 to the recorded output, using the
same image for byte comparisons. The stage and frame hashes cover
the common seed, conserved material, pressure, reference A, scalar,
B, independent divergence and the complete reference stage history.

## Rebuild and rerun

Use the [release cross-build commands](../frozen/REPLAY.md#rebuild-the-test-executable)
at the solver revision above. The executable SHA-256 for the archived
jobs was `22a872aa4905cc173e64e0eae296a5f82628ece7338ff57efea9a5ab6ce50edb`.
Stage this executable as `solver`. Reader controls use `analyze.py`,
`test_analyze.py`, `measure.py`, `audit.py` and `reduce.py` in one
directory. Follow [the registered order](PROTOCOL.md) on REANA.
Use the command vectors and memory and CPU settings in [runs.json](runs.json).
Set harness, OpenMP, BLAS and MKL threads to one and Rayon threads
to the workflow CPU count. Retain the output from each new run separately.

## Split the interactions

The [supplement](INTERACTION.md) at `ddabdbd27` reuses the saved pairs.
Stage `interaction.py` from `0e7616af8`, each corresponding short-grid JSON
report and the three pairs in their existing subdirectories under `raw`.
For example, the N = 16 reduction runs
`python3 -B interaction.py raw short-16.json`. This reader checks
the compressed files against the hashes from the first reduction before
reading the fields independently. Its two unit controls use only
`interaction.py` and `test_interaction.py`.

## Plot the measured endpoints

From the repository root, with Matplotlib installed, run
`python3 -B benchmarks/m2/inclined-tube/magnetic-traces/plot.py results/traces.png`.
The two short-grid reports and the [directional comparison](axis/report.json) contain all plotted quantities.
