# How much of the late softening response enters particle trajectories?

Registered 27 December 2026 UTC for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).
The [force experiment](../RESULTS.md) measured a 50.37% RMS change
on halving ε from 0.01 to 0.005 comoving Mpc/h, confined to 2,339
particles. Here we measure the trajectories of those particles and
their neighbours, keeping the clock independent of ε.

## Six matched short restarts

Start from the identical 262,144-particle [late state](../../LATE.md)
at a = 1. End at 1.0048. Use the same periodic 100 comoving Mpc/h
cube, 512³ Gaussian-split TSC gravity with direct short-range buckets,
comoving spline softening, flat ΛCDM with Ωm = 0.308, H₀ = 100 and
G = 43.0187083681447. Peculiar velocities are in km/s, masses in
10¹⁰ solar masses/h, q = a v. Keep binary64 states. No gas. Use all
three [previous softenings](../softening_case.py) and two shared clocks,
including a final interval clipped to the endpoint.

| Keys | ε in comoving Mpc/h | Maximum Δ ln a | Intervals |
| --- | --- | ---: | ---: |
| eps005-s62, eps010-s62, eps020-s62 | 0.005, 0.01, 0.02 | 0.000078125 | 62 |
| eps005-s123, eps010-s123, eps020-s123 | 0.005, 0.01, 0.02 | 0.0000390625 | 123 |

Use the [same Linux release](../../LATE.md#short-restart-results-on-27-december-2026-utc)
and exact uncompressed initial snapshot. Pin SHA-256 for each with
`softening_case.py`. Require the previous seven late preflight controls,
all six adaptive short runs, all five static softening controls and
three static force comparisons. Retain the failed coarse shared
diagnostic as recorded. This experiment uses finer shared steps only.

## Separate time and force comparisons

Require unchanged starting bytes, expected native configuration and
step counts, exact output epoch, complete ordered IDs and identical
masses, finite periodic coordinates, v = q/a and normalized canonical
momentum drift below 10⁻¹⁰. Compare 62 intervals to 123 **at each ε**.
Require minimum-image position RMS ≤ 0.00207873 times that ε, relative
velocity RMS ≤ 0.0005504 and all four [time power gates](../../STRUCTURE.md).
Report the 31-interval output at ε = 0.01 from the original late
restart against both finer clocks as a diagnostic only.

At each clock subtract the larger ε state from its smaller neighbour
for (0.005,0.010) and (0.010,0.020). Report minimum-image position
RMS in comoving Mpc/h and in units of 0.01, and velocity RMS in km/s
and relative to the ε = 0.01, 123-interval endpoint. Compare the
resulting **vector differences** between clocks, divided by the RMS
of the finer difference, separately for position and velocity. This
measures timing contamination of the softening response. Report a null
ratio for a zero denominator. Select particles once by membership in
at least one initial pair at separation below 2.8 times the larger ε.
Require exactly 1,197 pairs touching 2,339 particles and 7,271 touching
12,537 respectively. Report RMS inside and outside each subset and
the subset share of summed squared response.

For each comparison report the signed power ratios and coherence from
the original four direct Fourier shells, both halo count bins, entrants,
exits and same-halo pairs added and lost under the original periodic
friends-of-friends definition. No new threshold is set on changes
between softenings. A failed clock comparison blocks a convergence
claim. Retain the measurements and all failures. This continuation past
redshift zero inherits the earlier trajectory errors and has no matched
GADGET endpoint. It cannot establish full-history softening convergence.

## Execution

Stage `run_case.py` and `../softening_case.py` together. First run each
method in `test_cases.CaseTests` separately on REANA with one CPU and
1 GiB. Require all to pass before numerical work. Each trajectory is
a separate concurrent REANA workflow with eight CPUs and eight Rayon
threads, single-threaded BLAS and OpenMP, 20 GiB and a one-hour solver
timeout. With the verified executable as `solver` and initial state as
`initial.csv`, run `python3 -B run_case.py KEY`. Archive both raw stdout
and the native `endpoint.tar.gz` digest. Retain the large packets in
the originating REANA workspaces. Recompute the signed statistics from
those packets. The archived reports identify every workflow.

## Replay from the native files

Install NumPy and SciPy as for the [original reader](../../late_review.py).
Use its [late packet extractor](../../late_packets.py) to restore the
earlier nine snapshots under `previous/` if needed. The additional
control here uses only `previous/refined/`. For each key in
`rows/provenance.json` obtain `endpoint.tar.gz` from the indicated
workflow and keep it at `packets/KEY/endpoint.tar.gz`. From this
directory, run

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3 -B review.py initial.csv native previous --packets packets > results.json
```

Omit `--packets packets` to recheck an existing extraction. The reader
always redoes the Fourier sums and periodic groups. Full count vectors
use the original seven bins. The required-bin entries extract the two
preregistered lower edges, each with its reference count. Ratios in
`clock_difference` compare the two vector responses before taking
their RMS. The velocity denominator in `scaled` is the all-particle
RMS for ε = 0.01 and 123 intervals. The position denominator there
is always 0.01 comoving Mpc/h. Subset values retain their physical units.
The clock verdict uses its own ε and same-ε finer reference instead.
