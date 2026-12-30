# Replaying the long-force comparison

The analytical projection and its tests use the Python standard
library only. Use source `744779848afa8f3921a1a7d98b8e6fb66d5c2b4d`
on this branch, registered at `c55c90727`. There is no new compiled
binary. The archived full-law simulation, build, source and binary
hashes are documented in the [original replay](../short/REPLAY.md)
and [measurements](../short/RESULTS.md).

First verify the downloaded parent evidence. From this directory,
using Python 3.9 or newer, run

```sh
(cd ../short && python3 -B audit.py | diff -u contrasts.json -)
```

For a new execution, use fresh names and cache-disabled serial REANA
workflows with the container pinned by `scripts/reana_cases.py`.
Use one requested and limited CPU, 1 GiB and one numerical thread.
Set OPENBLAS_NUM_THREADS, MKL_NUM_THREADS, OMP_NUM_THREADS,
RAYON_NUM_THREADS, RUST_TEST_THREADS and PYTHONDONTWRITEBYTECODE to
1. For each job copy `planar.py`, `long_work.py`, `../power.py`,
`../short/probe.py` and `../short/slab.py` into one directory by
basename. Verify the SHA-256 of every staged input in the container.
Run each recorded `args` vector separately. Capture combined stdout
and stderr, exit status, UTC start and end, CPU and memory records
and SHA-256 of the uncompressed output. Verify the downloaded bytes
against the workflow receipt before releasing dependent cases.

1. Also stage `test_long.py` for the [seven controls](controls/provenance.json).
   Launch them concurrently using the following command, setting
   METHOD to wave, wrap, uniform, rigid, shape, crossing or rejection.
   Require exactly one test and a passing result per job.
2. Launch the [four comparisons](rows/provenance.json) concurrently.
   N and D take all pairs from {3, 6} and {3, 15}, respectively.
   Stage `../short/sparse/nNd3.txt` or `../short/dense/nNd15.txt` as
   `trace.txt`, substituting N. At D = 3 also stage
   `../rows/tree-guide-N-4.txt` as `previous.txt`.

```sh
# One command per workflow
timeout 300 python3 -B test_long.py "Long.test_${METHOD}" -v
timeout 300 python3 -B long_work.py "$N" "$D"
```

For a read-only replay of the archived reductions from this directory
use the report commit, which also includes `verify.py`.

```sh
python3 -B verify.py | diff -u changes.json -
```

This checks input and output hashes including any removed terminal
LFs, commands, declared resources and workflow identities. It recomputes
the archived projections allowing 1e−14 absolute for floating-point
replay differences, then subtracts the d = 3 signed terms from the
d = 15 values in the REANA reductions. It does not submit workflows
or evolve the gas.

## Centroid follow-up

Use source `7632ad71dff13b1513ac02f26d95d158a50cdaa4`, registered at
`f9384c939`, after verifying the four parent projections. Keep the
same five source files, workflow settings and trace inputs. Add
`centroids.py` to every job. For the [two tests](motion-controls/provenance.json)
also stage `test_centroids.py` and run each method once. After both pass
add the preceding `rows/nNdD.txt` as `baseline.txt` to each of the
[four reductions](motion/provenance.json), with N and D substituted.
Use the following commands in separate concurrent jobs within each
group, with METHOD set to boost or harmonic for the tests.

```sh
timeout 300 python3 -B test_centroids.py "Motion.test_${METHOD}" -v
timeout 300 python3 -B centroids.py "$N" "$D"
```

The report version of `verify.py` also verifies this second set of
receipts and reproduces the four secondary measurements.
