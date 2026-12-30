# Replay the face interventions

The [design](PROTOCOL.md) was frozen at `e563f10f3`. The
[test observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones.rs)
is from `0039db762` with the [preflight amendment](PROTOCOL.md#auxiliary-origin-before-releasing-cases)
at `74a8788cd` and the auxiliary replay at `217b5cbf6`. The
[reader](regions.py) is from `20e01b7a1`.
The [manifest](runs.json) records the source revisions, image
digest, workflow requests and receipts. The [measurements](measurements.json)
record the commands, input hashes, receipts and full output of
each masked interval.

## Repeat the reduction from the saved evidence

Run at repository root with Python 3. The reader needs only the
standard library. The plot uses Matplotlib 3.9.4 and NumPy 2.0.2.
The reader checks hashes for the [earlier paired
report](../reversal/report.json) and [earlier interval
records](../reversal/measurements.json), both control rules,
the frame identities, canonical face counts and the signed
budgets. The numerical observers and controls ran on REANA.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/face-zones
mkdir -p results
work=$(mktemp -d "$PWD/results/face-zones.XXXXXX")
cp "$d/regions.py" "$d/measurements.json" "$d/../reversal/bracket.py" \
   "$d/../reversal/frames.py" "$d/../reversal/records.py" \
   "$d/../reciprocal/compare.py" "$d/../same-state/measure.py" \
   "$d/../phase/extract.py" "$work/"
cp "$d/../reversal/report.json" "$work/prior.json"
cp "$d/../reversal/measurements.json" "$work/ll.json"
(cd "$work" && python3 -B regions.py > replay.json)
python3 -B - "$work/replay.json" "$d/report.json" <<'PY'
import json, sys
from pathlib import Path
assert json.loads(Path(sys.argv[1]).read_bytes()) == json.loads(Path(sys.argv[2]).read_bytes())
PY
python3 -B "$d/plot.py" "$work/effects.png"
```

## Restore the incoming states

Use an account with access to the [earlier archived vectors](../reversal/REPLAY.md).
Keep the same shell and working directory as above. Each file
below is one original 64-bit step number and its 2N³ cell records.
No interpolation or averaging enters this extraction.

```sh
for n in 16 32; do
    mkdir "$work/$n"
    reana-client download -w "om26-itreve4e813f9s$n-n$n-dd.1" \
      -o "$work/$n" frames.bin.xz
done
python3 -B - "$work" <<'PY'
from hashlib import sha256
import json, lzma, sys
from pathlib import Path
work = Path(sys.argv[1])
for grid in json.loads((work / "prior.json").read_bytes())["grids"]:
    n = grid["n"]
    payload = (work / str(n) / "frames.bin.xz").read_bytes()
    assert sha256(payload).hexdigest() == grid["frames_xz"]
    data = lzma.decompress(payload)
    head = f"PAIRED_TUBE_1 {n}\n".encode()
    width = 8+208*2*n**3
    assert data.startswith(head) and len(data) == len(head)+width*len(grid["frames"])
    for i, frame in enumerate(grid["frames"]):
        k = frame["step"]
        if 11*n//16 <= k < 12*n//16:
            start = len(head)+width*i
            row = data[start:start+width]
            assert sha256(row).hexdigest() == frame["sha256"]
            (work / f"n{n}-s{k}.bin").write_bytes(row)
PY
```

The three incoming rows have these SHA-256 digests.

| Grid | Step | SHA-256 |
| ---: | ---: | --- |
| 16 | 11 | `87ff4cf0a49cea118db742844785a4ca3f3ff49301dccb6eea9e7589e03ba347` |
| 32 | 22 | `974530ec4b527cbb6709d921ebcc7ba5b6c6db0f759d14906fa7229f22183c34` |
| 32 | 23 | `7a4dd6b836e9e14c8345331d515fa86f7bf4569ca7f37671f1bee7cb6a9bba78` |

## Run new measurements

Use the [frozen tube MUSL build](../../frozen/REPLAY.md#rebuild-the-test-executable)
and strip the test executable with LLVM 22.1.7. The two binaries
have the following SHA-256 digests after stripping.

| Source | Workflows | SHA-256 |
| --- | --- | --- |
| `0039db762` | First 13 Rust controls | `aa6b7074edc2a64357a122ba7120ad84eb5eef0ff666c2bca8b3b4dc6249d8d2` |
| `217b5cbf6` | Auxiliary control and twelve masked cases | `57b5b55ac474371293290d41f3dd7081d597af92fe9b11c49ec7a971867b79f8` |

```sh
llvm-strip --strip-all -o solver "$test_binary"
chmod +x solver
```

Use the recorded image and one thread each for the test harness,
OpenMP, MKL and OpenBLAS. Run each Rust and reader control in a
separate REANA workflow with one CPU and 3 GiB. Use the recorded
argument vectors from the manifest. Stage the seven Python files
above alongside [test_regions.py](test_regions.py),
[test_bracket.py](../reversal/test_bracket.py),
[test_compare.py](../reciprocal/test_compare.py) and
[test_measure.py](../same-state/test_measure.py) as flat files.

After controls pass submit one independent workflow per combination
of interval and mask. The three intervals start at N = 16 step 11,
N = 32 step 22 and N = 32 step 23. The four masks are `core`,
`rim`, `exterior` and `outer` (rim and exterior). Stage the
appropriate row as `input.bin` with the solver in each workflow.
Use four CPUs, four Rayon threads and 16 GiB. For example, the
second fine interval with Drift restored only on the rim uses

```sh
PAIR_N=32 PAIR_STEP=23 FACE_ZONE=rim ./solver --ignored --exact \
  moving3::frozen_tube::faces::recovery::common::zones::archived_faces --nocapture
```

Keep progress, status and hashes in the measurement format above.
The ORIGIN row contains the nominal displacement and the
actual grid position from the original Drift prefix. The FACES
row contains counts on the axis, interior, rim and exterior,
then the total selected. Per-stage DISTINCT counts
include only faces where Drift and Local produced different
eight-component fluxes, first unselected, then selected. The
partial rule gives the measured response of that intervention.
Use the [previous interpretation](../reversal/REPLAY.md) for all
other magnetic diagnostics. Repeat the reduction with the new
measurements in its own REANA workflow using one CPU and 3 GiB.
Use a 600 s timeout per command.

## Interrupted submissions

Nine Rust control uploads needed recovery before execution. Seven
transfers returned HTTP 400 for a single part each, affecting
`altered_exchange`, `changed_weights`, `crossed`, `damaged_field`,
`damaged_prefix`, `material_identity` and `reciprocal_identity`.
The original clients for `zone_flux` and `zone_selection` timed
out on partial uploads. After confirming that each workflow was
still unstarted, only missing or incomplete files were sent and
the existing workflow was started. Each command checked its
reassembled inputs against the original digests.
