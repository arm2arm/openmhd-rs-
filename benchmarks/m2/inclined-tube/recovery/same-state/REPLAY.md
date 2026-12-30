# Replay the common-state probes

The [protocol](PROTOCOL.md) was registered at `fc3e8a3b5` and
[amended](PROTOCOL.md#first-control-stop-and-independent-common-curl)
at `9cf10ddbb` after the [initial controls](initial-controls.json).
At solver `390a3d360`, reader `411363e5c`, one control failed
and nine passed. The [failed output](initial-failure.txt.gz)
contains the two unequal raw fields. The only omitted progress
text in that initial JSON is recoverable by uncompressing this file.
The
[native observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common.rs)
is test-only. It uses the parent reconstruction, replay and
[discrete curl symbol](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery.rs).
No runtime configuration selects this observer.

## Build and stage

Use the [frozen tube cross-build](../../frozen/REPLAY.md#rebuild-the-test-executable)
at the solver revision in [runs.json](runs.json). The local preflight
initially reported a strict Clippy diagnostic on constant-size chunks.
Using `as_chunks` resolved it before the first REANA jobs. Stage
the resulting test executable after stripping it with LLVM 22.1.7.

```sh
llvm-strip --strip-all -o solver "$test_binary"
chmod +x solver
```

The recorded digest after stripping was
`e04ae2ad11b89db9239e971c7e4a3fbbcc7a8f79b7bdd397c33aa4499caaaee0`.
Use the recorded image and one thread each for BLAS, OpenMP, MKL
and the Rust test harness. Submit each Rust control independently
using the argument vectors in [runs.json](runs.json). Stage
[measure.py](measure.py), [test_measure.py](test_measure.py) and
[extract.py](../phase/extract.py) as flat files for the five separate
reader controls. Each control requests one CPU and 3 GiB.

## Native probes

The prior REANA workflows are
`om26-itrc30-f64985df-s16-short-16-local.1` and
`om26-itl32-abd3c972-s32-short-32-local.1`.
Obtain `pairs.bin.xz` and `recovery.txt.xz` for each, checking
the [earlier manifests](../phase/runs.json). Use the same binary for
every probe. Stage `solver` and that grid's `pairs.bin.xz` in
each workspace. Submit all four probes concurrently after controls
with four CPUs, four Rayon threads and 16 GiB each.

Use the commands in [measurements.json](measurements.json).
For example, after uncompressing `pairs.bin.xz` to `pairs.bin`,
the last N = 32 probe uses

```sh
PAIR_N=32 PAIR_STEP=128 ./solver --ignored --exact \
  moving3::frozen_tube::faces::recovery::common::shared --nocapture
```

Preserve each `progress` file from standard output and error, the
input and output hashes and the REANA receipts. Each state line
records N, time, interval, the Local field SHA-256, mean squared B,
mean absolute axial component, mean field norm and translation error.
Each rule line gives the name, two flux hashes and three field hashes
(target, raw curl and final). The [reader](measure.py) checks the
following values in order.

* Five RMS vector differences for the target increment, unsupported
  part, null modes, longitudinal part and projected increment.
* Two Fourier errors, two exchange errors, two solve residuals,
  two pressure errors and two CFL fractions.
* Three RMS divergences of the final field, in order of linear
  least-squares trace, arithmetic faces and limited faces.
* Four sets of the same four scalars as the state line, for the
  target, target without null modes, projection and final field.

Each native line supplies the treatment name, native raw and
final field hashes, maximum vector differences between native
and common-raw fields before and after the solve, Fourier agreement
and raw range error in units of field scale, and the common-raw
solve residual. The native Local final field is used for the
first-step archive check. Every rule line reports the common-raw
solution.

The two gas lines retain minimum density, minimum pressure and solve
residual at the Drift predictor and corrector. All arguments,
workflows and hashes of these four runs are in the measurement file.

## Independent comparison

In a fresh REANA workflow with one CPU and 3 GiB, stage
`measure.py`, `extract.py` and `measurements.json` alongside
the following files. The [N = 16](../report.json) and
[N = 32](../local-32/report.json) earlier reports supply the
independently checked initial scales and endpoint controls.

| Grid | Prior report | Compressed pair | Compressed recovery |
| --- | --- | --- | --- |
| 16 | report16.json | pairs16.xz | recovery16.xz |
| 32 | report32.json | pairs32.xz | recovery32.xz |

Run `timeout 600 python3 -B measure.py`. The full standard output
is [report.json](report.json). The reader recomputes the original
two-frame checks, requires the original digests and verifies the
energy identities independently from the RMS discrepancies. The
listed rates all divide changes by that mesh's own interval.

## Figure

From this directory use Python with Matplotlib 3.9.4 for a fresh
render from the stored report.

```sh
python3 -B plot.py /path/to/figure.png
```
