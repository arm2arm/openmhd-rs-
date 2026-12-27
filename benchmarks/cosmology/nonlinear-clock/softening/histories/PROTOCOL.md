# Does force softening affect the full matched histories?

Registered on 27 December 2026 UTC for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66),
before the new controls or trajectories. The previous
[shared-clock continuation](../trajectories/RESULTS.md) found a
9.70 km/s velocity response to halving ε in an already clustered
state. It covered only a = 1 to 1.0048. The [adaptive histories](../../ADAPTIVE.md)
include no softening change. Their 0.01 results on 512³ will be
the middle of a three-point ladder. Coarse and local clocks have
completed and two finer histories are still running. No verdict
is presumed for their spectral or halo comparisons.

## Fixed force and time matrix

Use the identical Linux solver at `1d7e6b3b46` and the
[original initial conditions](../../ADAPTIVE.md#fixed-inputs-and-clock-matrix).
Keep 64³ equal masses, periodic 100 comoving Mpc/h, binary64,
flat ΛCDM, Ωm = 0.308, H₀ = 100 and G = 43.0187083681447.
Velocity is peculiar in km/s, q = a v, mass in 10¹⁰ solar masses/h.
Keep the direct short buckets, 512³ PM grid, TSC, 1.5 mesh-cell
Gaussian split, cutoff at eight split lengths and maximum bin 12.
No opening approximation. Use comoving spline softenings in Mpc/h.

The [accelerational step rule](../../../../../crates/cosmology/src/block.rs)
depends on η ε as well as the actual acceleration. Hold this product
fixed across the three force choices at each clock, so changing ε
alone does not rescale the step criterion at a given acceleration.
Measured accelerations and hence actual time bins can still differ.
Use names eps005 and eps020 with the following suffixes. The ε = 0.01
column reuses the four existing 512³ runs without resubmission.

| Suffix | Maximum Δ ln a | η at ε = 0.005 | η at 0.01 | η at 0.02 |
| --- | ---: | ---: | ---: | ---: |
| coarse | 0.0025 | 0.005 | 0.0025 | 0.00125 |
| fine | 0.00125 | 0.005 | 0.0025 | 0.00125 |
| local | 0.0025 | 0.00125 | 0.000625 | 0.0003125 |
| joint | 0.00125 | 0.00125 | 0.000625 | 0.0003125 |

## Two independent short checks for each new row

Require the registered adaptive controls and solver and input
hashes, the three shared-step softening checks and the late
direct-bucket tests. Retain the failed coarse shared diagnostic.
Run all new driver and comparison controls individually on REANA.
Require all to pass before starting the sixteen independent short
jobs. Use the same binary, command pattern and resource limits for
short and full cases. Preserve the native initial and final snapshots,
all step bins, configuration and snapshot index. Verify IDs, masses,
configuration, q, finite periodic states, endpoint, exact step counts,
all bin occupancies and PM evaluations. Require net momentum drift
below 10⁻¹⁰ of the sum of initial momentum magnitudes.

* **Early** starts at a = 1/64 and ends at (1/64) exp(0.0024).
  Check one or two steps, allowing uniform early bins. Require the
  original converted initial state, including all canonical momenta.
* **Late** starts at the [identical clustered state](../../LATE.md)
  at a = 1 and ends at 1.0048. Require two or four steps with mixed
  bins on every step. Compare to the [123 shared intervals](../trajectories/PROTOCOL.md)
  at the same ε. Require minimum-image position RMS ≤ 0.00207873 ε,
  relative velocity RMS ≤ 0.0005504 and all four original time power
  and coherence limits. Record changes in retained membership and
  same-group particle pairs without a new tolerance.

For each softening independently, require the entire four-clock
square to pass both short checks before the corresponding four full
histories. Do not recover a failed comparison by dropping a clock.
Retain all results, including the previous failures. No clock or
softening change after seeing results.

## Full histories and comparisons

For released squares, integrate from z = 63 straight through
a = 0.3535533905932738, 0.5946035575013605 and 1, clipping at exactly
those three endpoints. Require 1248, 1456, 1664 or twice these
cumulative step counts according to the PM cap. Require at least one
mixed step per history. Keep the same inventory and integrity checks.

At each ε use the [four adaptive time comparisons](../../ADAPTIVE.md#decisions-fixed-before-execution)
at all three epochs. Preserve their original direct Fourier modes,
1% power and 0.999 coherence requirements, 12-mode minimum, fourfold
Poisson floor and final resolved halo count tests. Use the original
0.2-spacing periodic friends-of-friends groups and 64-member cut.
For every clock compare adjacent ε pairs, smaller minus larger, at
each epoch. Report signed relative power changes, coherence, halo
counts, retained members gained and lost, changes to same-halo pairs,
minimum-image position RMS and peculiar velocity RMS. For each of
the four time edges compare the *vector* softening response between
clocks relative to the finer response, with a null ratio when its RMS
is zero. Use the nearest image on the periodic box. Separate measured
sensitivity to ε from timing error. No force convergence is inferred
from unchanged counts. Do not introduce a cross-ε cutoff or use this
study to select a new softening or supersede the pinned GADGET run.

## Execution

Stage history.py with the original adaptive_run.py. Use a fresh
working directory, solver and initial.csv. With STAGE in early,
late, full and KEY such as eps005-local run

    python3 -B history.py STAGE KEY

Each trajectory runs in a separate REANA workflow with eight CPUs,
eight Rayon threads, one OpenMP and BLAS thread, and 20 GiB. Run
ready peers concurrently. Each Python control has one thread, one
CPU and 1 GiB. The early solver limit is 900 s, the late limit
3600 s and the full limit 23 hours, without automatic retries.
The completed middle-softening coarse and local histories took
under seven hours each. Assess the cost again from short cases before
launch. A day-long run needs owner approval. Preserve timeouts,
partial output and hashes. The short checks and timing comparisons
are prerequisites for interpreting the full force response. The
short checks alone cannot close a roadmap item.
