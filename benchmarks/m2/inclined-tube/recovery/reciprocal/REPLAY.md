# Replay the reciprocal Figure 15 probes

[Registration](PROTOCOL.md) was at `8440e1cca`. The [Rust
observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common.rs)
at `c64eda5a5` is test-only. The [comparison reader](compare.py)
at `9c00cc9e4` reuses the [Local checks](../same-state/measure.py)
and [pair reader](../phase/extract.py). The manifest contains the
[controls and comparison](runs.json) and the [eight paired
measurements](measurements.json), including commands and receipts.

## Replay the archive

From the repository root, use a REANA client with access to the
two prior paired archives. This command re-reads both snapshots
and compares the first Drift stages with the historical time
series. It requires the complete Local report to reproduce exactly.
The Python comparison uses only the standard library. Use the
recorded image for identical math-library rounding.

```sh
set -eu
d=benchmarks/m2/inclined-tube/recovery/reciprocal
mkdir -p results
work=$(mktemp -d "$PWD/results/reciprocal.XXXXXX")
cp "$d/compare.py" "$d/measurements.json" "$d/../same-state/measure.py" \
   "$d/../phase/extract.py" "$work/"
cp "$d/../report.json" "$work/report16.json"
cp "$d/../local-32/report.json" "$work/report32.json"
cp "$d/../same-state/measurements.json" "$work/previous.json"
cp "$d/../same-state/report.json" "$work/accepted.json"
for n in 16 32; do
    case "$n" in
      16) run=om26-itrc30-f64985df-s16-short-16-local.1 ;;
      32) run=om26-itl32-abd3c972-s32-short-32-local.1 ;;
    esac
    mkdir "$work/$n"
    reana-client download -w "$run" -o "$work/$n" \
      pairs.bin.xz stages.txt.xz flux.txt.xz recovery.txt.xz
    cp "$work/$n/pairs.bin.xz" "$work/pairs$n.xz"
    for series in flux stages recovery; do
        cp "$work/$n/$series.txt.xz" "$work/$series$n.xz"
    done
done
(cd "$work" && python3 -B compare.py > replay.json)
python3 -B - "$work/replay.json" "$d/report.json" <<'PY'
import json, sys
from pathlib import Path
assert json.loads(Path(sys.argv[1]).read_bytes()) == json.loads(Path(sys.argv[2]).read_bytes())
PY
```

## Generate new native records

Use the [frozen tube MUSL compilation
instructions](../../frozen/REPLAY.md#rebuild-the-test-executable)
at the solver revision above. Strip the executable named by Cargo
with LLVM 22.1.7.

```sh
llvm-strip --strip-all -o solver "$test_binary"
chmod +x solver
```

The measured SHA-256 after stripping was
`1861dbe9866243aa9172764e039f129153309bf95330097ae9ef44d31e81f669`.
Use the recorded image and one thread for the Rust harness, OpenMP,
OpenBLAS and MKL. On REANA run the eight Rust controls with this
binary and the ten Python controls with the three reader scripts and
[test_compare.py](test_compare.py) and [test_measure.py](../same-state/test_measure.py)
staged as flat files. Use the argument vectors in the manifest, one CPU
and 3 GiB per control in separate concurrent workflows.

After verifying controls, concurrently submit the eight measurements.
Each workflow stages the solver and that mesh's original
`pairs.bin.xz`. Use four CPUs, four Rayon workers and 16 GiB,
with a 600 s command limit. For example, on the fine grid with the
Drift state and Local predictor, the payload after decompression is

```sh
PAIR_N=32 PAIR_STEP=128 PAIR_RULE=dl ./solver --ignored --exact \
  moving3::frozen_tube::faces::recovery::common::reciprocal --nocapture
```

Retain standard output and error as `progress`, the status and
hashes as `receipt` and the command and input digests. The
[previous format](../same-state/REPLAY.md#native-probes) now has
two additional records. PAIR identifies the incoming state and
predictor, in that order. Each EMF row contains the treatment name
and four values each for its own raw curl and final field. These
are mean squared field, mean absolute axial component, mean field
norm and translation error. The RULE row still uses a common raw
curl, now supplied by the designated predictor rule.

Use the same files as for the replay and substitute the newly
collected measurements in one independent REANA workflow with one
CPU and 3 GiB. Store the standard output from
`timeout 600 python3 -B compare.py` as the report.

## Interrupted transfers

Three controls (`material_identity`, `altered_exchange` and
`changed_weights`) and four probes (`n16-s0-dd`, `n16-s64-ld`,
`n32-s0-dd` and `n32-s128-ld`) had an incomplete upload of a
compressed executable part. The server returned HTTP 400 for six
uploads. The stalled local `changed_weights` upload was interrupted
after verifying that its remote part was 32,768 of 3,400,000 bytes
and the workflow was still unstarted. For each of the seven, check
the remote file sizes, complete the affected part and start the same
workflow. Each job verifies the full reconstructed executable and
the input archives against their original hashes before running.
These transfers did not change any code or measured input.

## Figure

From this directory render the rates from the stored report using
Matplotlib 3.9.4.

```sh
python3 -B plot.py /path/to/reciprocal.png
```
