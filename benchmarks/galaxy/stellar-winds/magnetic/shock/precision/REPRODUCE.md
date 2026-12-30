# Replay the guarded shock comparison

[The protocol](PROTOCOL.md) was fixed at `f94fd07d9`. All Rust runs
use `c4b955e6a` with release test executable SHA-256
`cadde960f683be1a80d0e6c51bc96a04755062e1be84cbc8a93ac36ee5fd286b`.
The [measurements](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/precision.rs)
belong to a test module. The [damping strengths and stop
rule](../../../../../../crates/galaxy-sim/src/magnetic/carried/damp.rs)
are unchanged. The trial explicitly enables the stability watch,
including for the original collision test fixture.

## Reduce downloaded evidence

From the repository root, use Python 3 and Matplotlib 3.9.4 for the
plot. The first three commands need only the standard library.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/precision
python3 -B "$d/cases.py" receipts
python3 -B "$d/reduce.py"
python3 -B "$d/reduce.py" --csv /tmp/guarded-shock.csv --differences /tmp/return-deltas.csv
python3 -B "$d/plot.py" /tmp/guarded-shock.png --contrast /tmp/return-layer.png
```

[Each packet](rows/) gives a unique workflow name, command checksum,
raw test output and execution receipt. The checks reconstruct the
script, verify the binary and log hashes and require exactly one named
test per case. A stop on the named stability watch has exit code 101.
The reader records that case as incomplete. Any other unexpected exit
breaks the reduction. The original source studies and historical
failures remain verifiable through [the integration reader](../integration/README.md).

## Fields and checks

* `START` gives the return geometry, nominal N, actual x count and
  width, upstream field magnitude, initial mass, total energy and
  SHA-256 of the gas restart, including geometry. The magnetic
  potential is held separately. The paired width-six runs must
  agree on that gas hash at each N.
* `STATE` gives actual time, outer steps, retries, fractional mass
  change, norm of momentum change over initial mass times unit speed
  and fractional energy change. Energy includes thermal, kinetic,
  deferred and fitted magnetic energy. Next come minimum density
  and pressure, the two independent divergence diagnostics, maximum
  sampled local magnetic to gas pressure ratio, failed fits and
  cumulative linear substitutions. Both divergence numerators are
  Σ V V^(1/3) |div B| and the denominator is Σ V |B|. The first
  uses the trace of the neighbour gradient, the second the sum of
  normal fluxes of arithmetic face fields over cell volume.
* `REGION` gives label and total volume, then signed mean, mean absolute
  value and RMS for each quantity. Each starts from **cell** errors
  and weights by cell volume. The return window measures fractional
  magnetic normal-stress and pressure errors, then
  1 + sign(x) vx with x measured from the box centre. Its reference
  is unperturbed incoming gas. The downstream window ordering is
  density, pressure, Bz, Bz/(B ρ), entropy proxy, normal momentum
  flux and transverse speed. The first six are relative to the
  [downstream state](PROTOCOL.md), last in incident speed units.
  The reader checks the nested volume, first and second moment
  identities and the inequality |bias| ≤ MAE ≤ RMS.
* `STOP` records the start time of the rejected outer interval, the
  step count and the reason. Never substitute the preceding profile
  for a missing endpoint. The CSV keeps both target and actual
  snapshot times and lists errors as fractions.
* The differences file gives every return and downstream statistic
  for rotating or wider minus the original abrupt return, paired
  by field, N and target time. Both actual times are included.
  Take 100 times a difference to express it in percentage points.
  Only snapshots present in both cases are paired.

## Regenerate separate REANA workflows

Build the library tests without running them at source `c4b955e6a`
using the [original Linux musl recipe](../REPRODUCE.md#rebuild-and-prepare-independent-workflows).
The measured host used Rust 1.101.0, LTO disabled and 16 release
codegen units. A rebuilt executable may have a different hash.
Use the staging script from this checkout.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/precision
python3 -B "$d/cases.py" controls results/shock-solver results/guarded-controls
python3 -B "$d/cases.py" standard results/shock-solver results/guarded-standard
```

Submit all four controls concurrently on REANA, in separate workflows.
After their receipts and assertions pass, submit the eight standard
profiles the same way. Use a fresh name per folder and cache disabled.
Only when the registered stop occurs, prepare `weak` with the same
command and submit those independent cases. Each workflow requests
4 CPUs and 4 GiB, four Rayon threads and one test, BLAS and OpenMP
thread. Keep physical data, receipt and any failed outcome together.
