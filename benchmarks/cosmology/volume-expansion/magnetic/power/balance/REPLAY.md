# Reproduce the full energy comparison

Use the [parent build block](../REPLAY.md) from the repository root in
a fresh scratch directory with
`rev=98340d096b818d2c06995f91af3d33407fcf3a83`. This is a locked
offline musl cross-build using Rust 1.101.0, LTO off and 16 codegen
units. Select the sole non-null executable in each Cargo JSON stream.
The [test receipts](tests/provenance.json) and
[history receipts](rows/provenance.json) identify the source archive,
executables and commands. Absolute compilation paths, toolchain or git
archive compression can affect hashes. Preserve the actual new build
identity if different. Use readers at
`5d64ac4f1627732107b4cae0a9bedcef5b522a34`.

## Independent execution

Use separate fresh cache-disabled REANA workflows with the container
pinned by digest in `scripts/reana_cases.py`. Each has one requested
and limited CPU, 2 GiB for Rust or 1 GiB for Python. Set
RAYON_NUM_THREADS, RUST_TEST_THREADS, OMP_NUM_THREADS, MKL_NUM_THREADS,
OPENBLAS_NUM_THREADS and PYTHONDONTWRITEBYTECODE to 1. Use unique
names. Unpack inputs and verify their SHA-256 inside each job. Capture
combined stdout and stderr, host architecture, CPU count and cgroup
limits, UTC start and end, exit status, and SHA-256 of every unpacked
input and output. Verify the downloaded bytes against the job receipt
and workflow status before release. Submit each ready set concurrently.
Use the exact `args` vectors in the manifests.

* Stage each Rust executable as `solver` and chmod +x. Require a
  passing result for each of the 20 exact example methods on the test
  binary before running the five histories on the release binary.
* For every Python job stage by basename `balance.py`, `layers.py`,
  `../power.py`, `../short/probe.py`, `../short/slab.py`,
  `../long/planar.py`, `../long/centroids.py` and `../long/long_work.py`.
  Include `test_balance.py` for the [six manufactured controls](controls/provenance.json).
  Require one passing test per workflow.
* After both dependencies pass, for the initial cross-build attempt stage
  the new history named
  `rows/SEED-N-COUNT.txt` as `trace.txt` and the matching parent
  `../rows/tree-SEED-N-COUNT.txt` as `original.txt` for each
  [cross-build check](attempt.json). The tuples
  (SEED, N, COUNT) are (guide, 3, 2), (guide, 3, 4), (guide, 6, 2),
  (guide, 6, 4) and (zero, 3, 4). This release is expected to reject
  the archive comparison before reduction because the checkpoint
  includes the executable fingerprint.
* For the [paired control](PAIR.md), run the same five cases again
  under the same release executable with the `power` subcommand,
  using the [unlogged receipts](unlogged/provenance.json). Verify
  physical rows against the historical files and both modes against
  each other, including every saved checkpoint digest. Stage the
  logged traces as before and the corresponding `unlogged/SEED-N-COUNT.txt`
  as `original.txt` for the [paired reductions](analysis/provenance.json).
  Use the identical reader and CPU, memory and time limits.

```sh
# Each line runs in a separate workflow with the corresponding inputs
./solver "$RUST_METHOD" --exact --nocapture
python3 -B test_balance.py "Balance.test_${METHOD}" -v
timeout 900 ./solver balance tree "$SEED" "$N" "$COUNT"
timeout 900 ./solver power tree "$SEED" "$N" "$COUNT"
timeout 300 python3 -B balance.py "$SEED" "$N" "$COUNT"
```

Successful execution does not imply the partial predictions pass.
Inspect the individual `passes` fields and `reconstruction_ok` as
specified by the [protocol](PROTOCOL.md).

## Archived data only

From this directory at the report commit use Python 3.9 or newer.

```sh
python3 -B review.py | diff -u summary.json -
```

This checks local receipts, reconstructing stripped trailing LFs,
verifies staged input hashes and replays the analyses on archived
bytes without starting a simulation. The reader also reuses
`../long/verify.py` for receipt and replay checks. Output uses the
REANA measurements after a local comparison within 1e−14 absolute.
Final native checkpoints are compared by digest. Resource readings
and times are specific to this execution.
