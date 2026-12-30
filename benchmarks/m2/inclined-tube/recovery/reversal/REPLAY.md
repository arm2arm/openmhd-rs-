# Replay the intermediate magnetic states

The [design](PROTOCOL.md) was registered at `376c695f0`. The
[test-only observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/reversal.rs)
is from `e4e813f96`. The [reader](bracket.py) and [independent
checkpoint calculations](frames.py) are from `a1631e0e7`. The
[run manifest](runs.json) identifies the control and comparison
workflows. The [eight measurements](measurements.json) include
commands, output, input hashes, receipts and the individual frame
digests.

## Get the paired vectors and render the figures

Run from the repository root with a REANA account that has access
to the recorded workflows. The DD, DL, LD and LL jobs each saved
the same paired frames on a given grid. Only one download per grid
is necessary. The plotting commands use NumPy 2.0.2 and Matplotlib
3.9.4. The measurement readers only require the Python standard
library.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/reversal
mkdir -p results
work=$(mktemp -d "$PWD/results/reversal.XXXXXX")
for n in 16 32; do
    mkdir "$work/$n"
    reana-client download -w "om26-itreve4e813f9s$n-n$n-dd.1" \
      -o "$work/$n" frames.bin.xz
    xz -T1 -dc "$work/$n/frames.bin.xz" > "$work/$n/frames.bin"
    cp "$d/frames.py" "$work/$n/"
    (cd "$work/$n" && python3 -B frames.py "$n" > check.txt)
done
python3 -B - "$work" "$d/report.json" <<'PY'
import hashlib, json, sys
from pathlib import Path
for g in json.loads(Path(sys.argv[2]).read_bytes())["grids"]:
    folder = Path(sys.argv[1]) / str(g["n"])
    assert hashlib.sha256((folder / "frames.bin.xz").read_bytes()).hexdigest() == g["frames_xz"]
    checked = json.loads((folder / "check.txt").read_text().split(" ", 1)[1])
    assert checked == {key: g[key] for key in ("n", "initial_b2", "counts", "frames")}
PY
python3 -B "$d/plot_cells.py" "$work/16/frames.bin.xz" "$work/32/frames.bin.xz" "$work/cells.png"
python3 -B "$d/plot.py" "$work/budget.png"
```

The snapshots use the original `PAIRED_TUBE_1 N` header and row
layout. There are now five records for N = 16, at steps 0 and
10–13, and eight for N = 32, at steps 0 and 20–26. Each starts
with an unsigned little-endian 64-bit step index. There are 2N³
cells per frame, x increasing first. Each cell has 26 little-endian
binary64 values. The first six store Drift's five conserved gas
integrals and pressure. The next ten hold Drift's vector potential,
cleaning scalar, magnetic vector and three divergence estimates.
The final ten hold the same quantities for Local. The divergence
estimators are the trace of the independent linear least-squares
fit, the shared arithmetic face sum and the limited face sum.
These files omit auxiliary continuation state.

## Repeat the signed comparison

Keep the same shell and working directory. Fetch the original
two Local histories and stage the same files as in the comparison
workflow. The hashes in the [original reader](../phase/extract.py)
bind the two reports. Those reports bind all eight compressed
historical inputs. The intermediate frame summaries and probes in
the new measurement file supply the remaining comparison inputs.

```sh
cp "$d/bracket.py" "$d/records.py" "$d/frames.py" "$d/measurements.json" \
  "$d/../reciprocal/compare.py" "$d/../same-state/measure.py" \
  "$d/../phase/extract.py" "$work/"
cp "$d/../report.json" "$work/report16.json"
cp "$d/../local-32/report.json" "$work/report32.json"
for n in 16 32; do
    case "$n" in
      16) run=om26-itrc30-f64985df-s16-short-16-local.1 ;;
      32) run=om26-itl32-abd3c972-s32-short-32-local.1 ;;
    esac
    reana-client download -w "$run" -o "$work/$n" \
      pairs.bin.xz stages.txt.xz flux.txt.xz recovery.txt.xz
    cp "$work/$n/pairs.bin.xz" "$work/pairs$n.xz"
    for series in flux stages recovery; do
        cp "$work/$n/$series.txt.xz" "$work/$series$n.xz"
    done
done
(cd "$work" && python3 -B bracket.py > replay.json)
python3 -B - "$work/replay.json" "$d/report.json" <<'PY'
import json, sys
from pathlib import Path
a, b = [json.loads(Path(p).read_bytes()) for p in sys.argv[1:]]
assert a == b
PY
```

Use the recorded image for matching library rounding. The reader
checks the seed, all three historical prefixes, both native
trajectories and the paired snapshot hashes. Every native
observation retains the [earlier diagnostics](../reciprocal/REPLAY.md#generate-new-native-records).
Within each INTERVAL block there are four ZONE records per face
rule. Their values are the shell index, cell count and the
whole-grid contributions to mean absolute axial field in code
units for the entering field, face target, orthogonal projection,
common-raw result and native result. The independent CHECK record
comes from decoding the new paired vectors and recomputing shell
membership using integer cell indices.

## Generate new native records

Use the [frozen tube MUSL cross-build](../../frozen/REPLAY.md#rebuild-the-test-executable)
at the solver revision above. Strip the executable named by Cargo
with LLVM 22.1.7 and stage it as `solver`. The digest after stripping
was `7b76ad9bb68683c478bcfa54b4636d497b8d53d4d34b2b61768e1ec7ea10df77`.

```sh
llvm-strip --strip-all -o solver "$test_binary"
chmod +x solver
```

Use the image from the manifest, a single test thread, and one
thread for each of OpenMP, BLAS and MKL. On REANA run each of
the ten Rust and fifteen Python controls in its own workflow.
Use their recorded argument vectors, one CPU and 3 GiB apiece.
Stage the binary for Rust and the six Python scripts above
plus [test_bracket.py](test_bracket.py), [test_compare.py](../reciprocal/test_compare.py)
and [test_measure.py](../same-state/test_measure.py) as flat files
for reader controls.

For each grid prepare the three uncompressed archives and the
SHA-256 of the historical initial frame. This recipe uses the
earlier downloads.

```sh
for n in 16 32; do
    for series in flux stages recovery; do
        xz -T1 -dc "$work/$series$n.xz" > "$work/$n/prior-$series"
    done
    python3 -B - "$n" "$work/pairs$n.xz" <<'PY' > "$work/$n/seed.sha"
import hashlib, lzma, sys
n = int(sys.argv[1])
with lzma.open(sys.argv[2]) as stream:
    assert stream.readline() == f"PAIRED_TUBE_1 {n}\n".encode()
    print(hashlib.sha256(stream.read(8+208*2*n**3)).hexdigest())
PY
done
```

After controls pass submit all eight histories concurrently, one
workflow per grid and pairing. Each needs its grid's `prior-stages`,
`prior-flux`, `prior-recovery`, `seed.sha`, `frames.py` and the
same solver. Use four CPUs, four Rayon workers, 16 GiB and a
1200 s command timeout. For example, the N = 32 Local state with
Drift predictor uses

```sh
PAIR_N=32 PAIR_RULE=ld ./solver --ignored --exact \
  moving3::frozen_tube::faces::recovery::common::reversal::bracket --nocapture
python3 -B frames.py 32
xz -T1 -2 -c frames.bin > frames.bin.xz
sha256sum frames.bin.xz
```

Retain standard output and error as `progress`, the status and
hashes as `receipt` and the paired archives. Require success,
identical snapshots across pairings and matching prefix hashes
before submitting the comparison with the new measurements in a
separate REANA workflow. Use one CPU, 3 GiB and a 600 s timeout.

## Control uploads

Five control submissions required repairs before execution. The
initial client lost the upload for `damaged_field` and reported
HTTP 400 for one part in each of `shell_membership` and
`reciprocal_identity`. Local transfers for `damaged_prefix` and
`altered_exchange` stalled on a partial file. After checking that
each remote workflow was still unstarted, only missing or
incomplete inputs were uploaded and the original workflow was
started. Every command verified its reconstructed inputs against
the original digests.
