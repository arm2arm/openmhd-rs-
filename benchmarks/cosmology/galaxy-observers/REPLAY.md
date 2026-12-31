# Verify the measurements

Run from this directory, preserving the sibling benchmarks in the clone.
The archive reduction used CPython 3.12.13 and the standard library.
It does not submit workflows or execute the unit tests.

```sh
set -eu
shasum -a 256 -c SHA256SUMS
python3.12 -B replay.py | cmp - report.json
git show 5c024897d:crates/galaxy-sim/examples/cosmic-box.rs | shasum -a 256
```

The last hash must equal the driver entry in [checks.json](../k08/checks.json).
The gas histories, original checks, K08 checks and source test files, and
parent catalogue are the tracked archives at 34762b2a8. The replay hashes
all inputs in the report, checks the two test source hashes against the K08
record, and verifies the four archived progress files, receipt exit codes,
solver hashes and exact method names. It compares all three coupled rows
with the printed [K08 table](../k08/README.md), reports the gas drift and
mass inside the archived peak spheres, and runs the aperture observer on
the actual coarse parent catalogue without any baryon files. To independently
recover its DM particle inputs use the [parent replay](../parent-halo/REPLAY.md).

To compare the archived logs with their REANA originals use an authenticated
client and an empty download directory.

```sh
set -eu
D=$(mktemp -d)
for f in archive/*.progress.txt; do
    w=${f#archive/}
    w=${w%.progress.txt}
    mkdir "$D/$w"
    reana-client download -w "$w" -o "$D/$w" progress receipt
    cmp "$D/$w/progress" "$f"
    cmp "$D/$w/receipt" "archive/$w.receipt.txt"
done
```

## Control campaign

The [compile](controls/obsbuild02.json) and [test records](controls/obstests02.json)
include exact input hashes, command arguments, workflow IDs, image and
shell hashes, resource declarations and readings, UTC timestamps and output
hashes. The replay verifies the final inventory against the current sources
and the stored combined stdout/stderr. [First campaign](controls/decimal/)
records use the same commands with the integer fixtures at dafcb31e9,
superseded by the [native identity amendment](PROTOCOL.md).

To repeat, use the image named by IMAGE in scripts/reana_cases.py at
f9f670a61. Verify its digest against the records. Use a fresh name and one
Kubernetes serial step for each workflow with CPU request and limit 1,
memory limit 1Gi, cache off. Upload ../parent-halo/parent_halo.py,
observers.py and test_observers.py under their basenames to every workspace,
and verify each input SHA-256 on the worker. Set
`OMP_NUM_THREADS=OPENBLAS_NUM_THREADS=MKL_NUM_THREADS=RAYON_NUM_THREADS=RUST_TEST_THREADS=1`
(each variable individually), and `PYTHONDONTWRITEBYTECODE=1`.
Run only the preflight first.

```sh
python3 -m py_compile parent_halo.py observers.py test_observers.py
```

Require finished status, matching inputs, success exit and matching
output hash in the downloaded receipt. Then concurrently submit one
workflow per entry in obstests02.json using its exact `args` array.
Each runs `python3 -B test_observers.py Observers.test_METHOD -v`,
where METHOD is the individual test name without its test_ prefix.
Capture merged stdout/stderr as progress. Record the input and progress
SHA-256 digests, dates, nproc, cgroup cpu.max and memory.max, and exit
code. Require a finished workflow, matching hashes within that run, exit
zero, the requested method and one test with OK. Timing text can differ
between runs. No solver build, solver evolution or local test is involved.
