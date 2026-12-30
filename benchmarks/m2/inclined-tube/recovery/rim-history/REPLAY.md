# Replay the two paired intervals

The [design](PROTOCOL.md) was frozen at `fd6479104`. The
[test observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones/rim.rs)
is from `706b83813`, the [reader](history.py) from `2454ab865`.
The [manifest](runs.json) records the source revisions, pinned
image digest, control and reduction commands and receipts.
The [two paired histories](measurements.json) contain the run
commands, input digests, receipts, full observer output and
independent per-frame summaries.

## Reproduce the signed comparison

Start at repository root with Python 3.9 or later. This calculation
uses only the standard library. The plot uses Matplotlib 3.9.4.
Use the same image as the original jobs to match library rounding.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/rim-history
mkdir -p results
work=$(mktemp -d "$PWD/results/rim-history.XXXXXX")
cp "$d/history.py" "$d/measurements.json" "$d/../face-zones/regions.py" \
   "$d/../reversal/bracket.py" "$d/../reversal/frames.py" \
   "$d/../reversal/records.py" "$d/../reciprocal/compare.py" \
   "$d/../same-state/measure.py" "$d/../phase/extract.py" "$work/"
cp "$d/../reversal/report.json" "$work/prior.json"
cp "$d/../reversal/measurements.json" "$work/ll.json"
(cd "$work" && python3 -B history.py > replay.json)
python3 -B - "$work/replay.json" "$d/report.json" <<'PY'
import json, sys
from pathlib import Path
assert json.loads(Path(sys.argv[1]).read_bytes()) == json.loads(Path(sys.argv[2]).read_bytes())
PY
python3 -B "$d/plot.py" "$work/response.png"
```

The reader verifies the two [earlier](../reversal/README.md)
archives by digest. It checks every accepted reference pair, both
control face rules evaluated on the earlier Local state, and
the opening fluxes at the common start. Every carried input and
output curl must match the independent paired frame digest.
The reader recomputes the original Local and Drift-face budgets
on LL exactly and matches the original DD field changes. The
calculation retains differences between the conditional and
carried results, the native raw rate and screened field, and
all checks on the independent curl projection.

## Verify the archived vectors

Keep the same shell and working directory. With a REANA account
that can read the original runs, download one file per grid.
These use the [earlier binary layout](../reversal/REPLAY.md).
The first magnetic record per cell is Drift, the second is the
carried field. After the seed, N = 16 contains steps 11–13 and
N = 32 contains steps 22–26.

```sh
for n in 16 32; do
    mkdir "$work/$n"
    reana-client download -w "om26-itrim706b8381s$n-n$n.1" \
      -o "$work/$n" carried.bin.xz
    xz -T1 -dc "$work/$n/carried.bin.xz" > "$work/$n/carried.bin"
    cp "$d/carried.py" "$work/frames.py" "$work/$n/"
    (cd "$work/$n" && python3 -B carried.py "$n" > check.txt)
done
python3 -B - "$work" <<'PY'
from hashlib import sha256
import json, sys
from pathlib import Path
work = Path(sys.argv[1])
for grid in json.loads((work / "replay.json").read_bytes())["grids"]:
    folder = work / str(grid["n"])
    assert sha256((folder / "carried.bin.xz").read_bytes()).hexdigest() == grid["digest"]
    assert json.loads((folder / "check.txt").read_text().split(" ", 1)[1]) == grid["frames"]
PY
```

## Generate new paired histories on REANA

At the solver revision above use the [frozen tube MUSL cross-build](../../frozen/REPLAY.md#rebuild-the-test-executable)
and strip the test executable with LLVM 22.1.7.

```sh
llvm-strip --strip-all -o solver "$test_binary"
chmod +x solver
```

The stripped binary's SHA-256 was
`3fa670835250d6a531bdbb85451008a8ace0612cd5f5a4edc322c18cca92114f`.
Use the recorded image and one thread each for the test harness,
OpenMP, OpenBLAS and MKL. Apply a 900 s command timeout.

Independently run the Rust paired control and each of the two
[reader controls](test_history.py) on one CPU and 3 GiB apiece.
Use the exact arguments in the manifest. Stage the eight Python
files from the first command above alongside the reader test.
Require all controls to pass before proceeding.

Use the [previous frame extraction](../face-zones/REPLAY.md#restore-the-incoming-states)
to recover N = 16 step 11 and N = 32 step 22. Stage each full row
as `input.bin` with `solver`, [carried.py](carried.py) and the
[frame reader](../reversal/frames.py) in its own job. Both jobs
run concurrently, each requesting four CPUs, four Rayon workers
and 16 GiB. Set n to the grid size and run

```sh
PAIR_N="$n" ./solver --ignored --exact \
  moving3::frozen_tube::faces::recovery::common::zones::rim::paired --nocapture
python3 -B carried.py "$n"
xz -T1 -2 -c carried.bin > carried.bin.xz
sha256sum carried.bin.xz
```

The RESET and CARRY sections each retain the [face comparison
records](../face-zones/REPLAY.md). In RESET the partial rule
changes the faces only, holding the Local predictor fixed. In
CARRY the partial rule also supplies its own predictor, raw
potential rate and accepted magnetic state for the next step.
RIM contains the four shared face counts and selection time in
nanoseconds. REPLAY_NS measures the original two-stage replay in
each section. REFERENCE is the hash of the accepted original
Drift and Local frame. CARRIED comes from the separate binary
reader. Keep standard output, receipts and hashes using the saved
measurement format. Verify all original reference frames before
running the signed comparison as a final independent workflow on
one CPU and 3 GiB.
