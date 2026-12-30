# Replay of the one-interval comparison

From the repository root, follow the [parent build block](../REPLAY.md)
with `rev=34a8f04ba61a372ee2c0833e9513d6086a26cdb3` in a fresh directory.
This is a local cross-build only. Select the sole non-null executable in
each Cargo JSON stream. Verify the source archive, example and test binary
SHA-256 against the [example](sparse/provenance.json) and
[test](tests/provenance.json) receipts. Toolchain, absolute source paths
and git archive compression can affect those digests. Preserve any new
build identity. Use the readers at
`ed788ac72a6b9caeedb95c3e63d25a54029dc66b`.

Run every receipt's `args` vector on REANA in its own fresh cache-disabled
serial workflow. Use unique names, one CPU requested and limited, the image
pinned by digest in `scripts/reana_cases.py`, 2 GiB for Rust, 1 GiB for
Python. Set RAYON_NUM_THREADS, RUST_TEST_THREADS, OMP_NUM_THREADS,
OPENBLAS_NUM_THREADS, MKL_NUM_THREADS and PYTHONDONTWRITEBYTECODE to 1.
Check SHA-256 inside the job before execution. Use `chmod +x solver` for
Rust jobs. Capture combined stdout and stderr in `progress`, the status,
timestamps, architecture, CPU count and cgroup limits, and hashes of
unpacked inputs and output. Verify the downloaded bytes against the job's
hashes and the exit code against the workflow status. Each archive stores
one terminal LF. Restore any removed LFs using `trailing_lfs_removed`
before comparing `output_sha256`.

Submit each ready group concurrently. Follow the [registration](PROTOCOL.md).

1. Run each of the [19 Rust tests](tests/provenance.json) on the test
   binary as `solver`. Stage `probe.py`, `slab.py`, `../power.py` and
   `test_slab.py` by basename for the [six Python tests](controls/provenance.json).
   Verify exactly one test passed per workflow.
2. Stage the example binary as `solver` in the [sparse runs](sparse/provenance.json).
   Execute `timeout 900 ./solver short-probe N 3` for N in 3, 6.
   For [each reduction](sparse-analysis/provenance.json), stage
   `sparse/nNd3.txt` as `trace.txt`, the same three reader modules,
   and `../rows/tree-guide-N-4.txt` by basename, substituting N.
   Execute `timeout 900 python3 -B probe.py N 3`. Require both archive
   comparisons and arithmetic checks to succeed.
3. Repeat with D = 15 in the [denser runs](dense/provenance.json) and
   [reductions](dense-analysis/provenance.json), omitting the prior trace.
   Both frozen loads are computed for each gas path.

Read-only replay of downloaded results from this directory, Python 3.9+
with no extra packages, takes no simulation steps.

```sh
python3 -B audit.py | diff -u contrasts.json -
```

The audit checks recorded input and output hashes and resource declarations,
recomputes the reductions from the traces with the registered arithmetic
tolerance for platform math differences, checks the common initial gas
digests and reports the signed changes from the REANA reductions. It
does not rebuild executables or query remote workflow status. Timing,
RSS and run IDs are specific to this execution.
