# Cross-runtime one-step comparison

15 December 2026 UTC. [Protocol](../../../../benchmarks/m2/alfven/PORTABLE_NORM.md) · [Test and build records](builds.json)

The pinned `portable-wave` executable produced identical complete
one-step streams on nnewl2 (glibc 2.34) and REANA (glibc 2.35) for
both waves and both boosts. Total compared per host was 29,160,546
bytes. Solver defaults and historical wave chains are unchanged.

| Release configuration | Native job | Tests per arithmetic mode | REANA workspace | M01 cases run separately | Matching streams |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Norm only](portable-norm.json) | 3561 | 335 | 956 | 10 | 3/4 |
| [Norm and phase](portable-wave.json) | 3574 | 351 | 957 | 10 | 4/4 |

The two native jobs selected different test suites. Each compared the
default arithmetic with the opt-in path in its own suite. The workspace
counts exclude ten explicitly ignored geometry tests. Each revision
also ran all ten in separate release workflows, including both rigid
wrap tests. The bounded and periodic volume-rate errors fell by a
factor of four at each refinement. Both builds passed formatting
and strict workspace Clippy with all features.

For the first trial only, the unboosted travelling wave had
[four unequal analytic reference values](reference-difference.json).
The other state and ledger values matched. This configuration stopped
before the restart gate. Including the same phase implementation
in the reference calculation resolved this particular discrepancy.
The comparisons use uncompressed SHA-256 and length. Compression
hashes alone can differ across hosts.

## Difference from the original build

The [baseline reruns](baseline.json) reproduced the four historical
step digests on REANA with the original executable at
`1b0d2733ec5b81f881d4d03d7c879a5015585cd0`. All initial cell states
matched the second trial. The trial changed some last digits in
exchanges and evolved states. Maximum absolute differences at the
endpoint relative to those original runs were below 1.324e−23 for
integrated gas components, 4.337e−19 for potential, 1.203e−24 for
the cleaning scalar and 5.552e−17 for the magnetic field. The latter
difference occurred in one component on the boosted standing wave.
The independent divergence diagnostics differed by up to 8.882e−16.
The two trial executables have distinct restart identities.

## Reproduction

Run from the root with Python 3.10+ to verify the archived digests,
workflow independence, release orders and decisions. These compact
receipts do not include the full one-step output streams.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/runtime_archive.py"
python3 -B "$d/test_runtime_archive.py"
```

For fresh comparisons, build at the revision in [builds.json](builds.json)
with Rust 1.85.1. Use the same executable bytes on both hosts.
The command below selects the second trial. Use `portable-norm` for
the first. Compare every output file by size and SHA-256.

```sh
set -eu
export RAYON_NUM_THREADS=4 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo build --locked --release -p mhd-vector-pot --example m2c-alfven \
    --features rounded-unit-periodic-chart,portable-wave
driver=$PWD/target/release/examples/m2c-alfven
p=tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214
work=$(mktemp -d)
gzip -dc "$p/catalog.txt.gz" > "$work/catalog.txt"
cd "$work"
for wave in standing travelling
do
    for boost in 0 2
    do
        "$driver" metric-event-split-resolved-limiters-step "$wave" catalog.txt 4 128 8 "$boost" > "$wave-$boost.raw"
    done
done
```

The result qualifies these four steps for a separate fresh checkpoint
test. It does not establish restart portability, general cross-platform
identity, numerical convergence or a full wave period.

The [two subsequent fresh restarts](../b01-runtime-restart-20261215/README.md)
also matched across 519 W2 intervals. That comparison uses the same
portable executable for the first window and both resumes.
