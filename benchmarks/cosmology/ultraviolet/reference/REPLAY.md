# Replay the public UV controls on REANA

The [protocol](PROTOCOL.md) was fixed at `907988f30`, with
the second CMB sign control at `91d62f136` before execution.
The group uses **only** the two public backgrounds. Do not
stage a table or private configuration. The source and hardware
policies are in [SOURCES.md](SOURCES.md) and
[REANA.md](../../../../docs/REANA.md).

## Build

Use an unmodified checkout with the solver object
`798447dc40f4033c042206c1ff606581ae4f1fc2` and the example
object `91d62f136e72bf4517e306c03fed4408bd3d2392` available.
The [staging helper](prepare.py) uses the repository's raw
[Linux input builder](../../../../scripts/prepare_linux_build.py).
It reads only the build allowlist, the example and authenticated
dependency archives. The temporary example path is
`crates/galaxy-ism/examples/uv-zone.rs` in the worker's copy.
One extra remote step formats this file. The result is the
[checked-in harness](zone.rs). Both example hashes are in the
[build receipt](runs.json). The solver tree stays unchanged.

In the repository root, using an already configured REANA client
and a fresh workflow name, stage the build and submit it.

```sh
d=benchmarks/cosmology/ultraviolet/reference
mkdir -p results
work=$(mktemp -d "$PWD/results/uv-source.XXXXXX")
python3.11 -B "$d/prepare.py" "$work/build"
(
  cd "$work/build" || exit 1
  printf '%s\n' "$name" >intent
  reana-client run -w "$name" -o CACHE=off
)
```

Recover the exact ID before retrying an interrupted submission.
Download `build.json`, `formatted.rs` and `solver` from the
finished workflow. Check the input, both example hashes, all
four exit codes, revision and generated binary SHA-256 against
the receipt before using that binary. Retain independent
provenance for any rebuild. The original build used Rust 1.101.0
and requested four CPUs and 16 GiB. Formatting and Clippy ran on
the main workspace, followed by a release build of this example.
The example uses the full registered decimal input for the Mpc
length. Clippy warned about excess digits in this binary64
literal and printed one summary line. Its exit code was zero.

## Case inputs

Each entry in `runs.json` records the exact argument vector,
input names and digests, pinned image digest, requested resources,
actual cgroup readings, workflow ID and receipt. The source
[reference.py](reference.py) came from `91d62f136` and
[compare.py](compare.py) and [test_reference.py](test_reference.py)
from `e28d22b82`. The output of the final comparison is the
[unmodified report](report.json). The [plot receipt](figure.json)
gives the exact output digests and plotting revision.

Use one independent REANA workflow per case with caching off.
Split each input into uncompressed 1,600,000-byte pieces in
zero-based order and concatenate the pieces on the worker.
Check the recorded whole-file SHA-256. Make the solver
executable there. Use the same image as the build for all
steps. Use one CPU, one thread and 3 GiB per workflow, with
a 900 s command limit. Set each of `RUST_TEST_THREADS`,
`RAYON_NUM_THREADS`, `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`
and `MKL_NUM_THREADS` to 1. Keep standard output and error
together in `progress`. Require status 0 and verify its
SHA-256 before using a result in the next stage.

| Group | Separate jobs | Prerequisite |
| --- | ---: | --- |
| c | 3 Python checks of clock, charge and reader | Committed reference |
| o | 2 histories × 2 RK4 resolutions | All c checks |
| a | 1 independent reference comparison | All o histories |
| p | 1 limiter and 2 cold probes | Verified Rust build |
| d | 9 dense comparisons | All p controls |
| r | 2 histories × 5 backward Euler resolutions | All p controls |
| comparison | 1 joint score | a, d and r complete, verified p outputs |
| figure | 1 CSV and PNG export | Verified comparison output |

Submit all ready cases concurrently. The archives for c, p, a
and d include all three Python source files. The o jobs use
only the independent reference, r only the solver. All p and d
jobs also include the solver. Each runs the Rust case and
checks the compact record independently before exporting it.
The a and comparison jobs receive one `NAME.txt` per required
trajectory or probe. Each file contains the exact progress
bytes from its own job. No human transcription is required.

## Replay the scores and plot without evolving gas

For a standalone joint reduction under the same resource policy,
copy the three Python source files above. Prepare input files
from the small recorded observations, without running the
comparison locally.

```sh
python3.11 -B - "$work" "$d" <<'PY'
from hashlib import sha256
import json, sys
from pathlib import Path
out, d = map(Path, sys.argv[1:])
out /= "reduction"
out.mkdir()
runs = json.loads((d/"runs.json").read_bytes())
files = {name:(d/name).read_bytes() for name in
         ("reference.py", "compare.py", "test_reference.py")}
for group in "oprd":
    for name, job in runs["cases"][group].items():
        body = job["progress"].encode()
        assert sha256(body).hexdigest() == job["output_sha256"]
        files[name+".txt"] = body
assert {k:sha256(v).hexdigest() for k,v in files.items()} == runs["comparison"]["inputs"]
for name, data in files.items():
    (out/name).write_bytes(data)
PY
```

The worker runs `python3 -B compare.py score`. Verify its
output hash against the comparison receipt. Archive physical
gate results separately from execution status. In another
workflow stage that output as `report.json`, together with
[plot.py](plot.py). Use `python3 -B plot.py REPORT_SHA256`
and retain `history.csv` and `history.png`. The figure receipt
records the Matplotlib version. A different rendering library
can change the PNG without changing the observation table.

## Locate the maxima

After the comparison, a separate diagnostic used the same
one-CPU workflow settings and inputs `runs.json`, `report.json`,
`epochs.py`, `compare.py` and `reference.py`. Run
`python3 -B epochs.py` on the worker. Compare the output
[epochs.json](epochs.json) against the [receipt](epochs-receipt.json).
This step retains the original integrated losses, initial
normalization and state history across the switch. It checks
that taking the larger of the two interval maxima exactly
recovers each whole-history maximum. No new threshold applies.
