# Does the tree opening change particle trajectories?

Registered 27 December 2026 UTC for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).
The [force measurements](../RESULTS.md) hold positions fixed. Here the
particles move. Compare each quadrupole tree to the fully opened tree on
the same **shared** logarithmic clock. This keeps changes in individual
time bins out of the comparison. Compare the fully opened tree separately
to direct short-range buckets, which sum in a different order.

## Inputs and controls

Use the verified Linux release of `cosmology-box` from `1d7e6b3b46` and
the matched 64³ collisionless particles. Keep the 100 comoving Mpc/h
periodic cube, 512³ TSC mesh, Gaussian width 1.5 cells, cutoff at eight
widths, comoving spline softening 0.01 Mpc/h and one ordered tree lane.
Use binary64, Ωm = 0.308 in flat ΛCDM, H₀ = 100 and G = 43.0187083681447.
Mass is in 10¹⁰ solar masses/h, peculiar velocity in km/s and q = a v.
No gas. Use θ = 0, 0.15, 0.30, 0.50 and 0.70 at every clock.

| Initial a | Final a | Maximum Δ ln a | Intervals | Direct reference |
| ---: | ---: | ---: | ---: | --- |
| 0.015625 | 0.01566254503602161 | 0.0025 | 1 | Fresh shared step |
| 1 | 1.0048 | 0.000078125 | 62 | [eps010-s62](../../softening/trajectories/PROTOCOL.md) |
| 1 | 1.0048 | 0.0000390625 | 123 | [eps010-s123](../../softening/trajectories/PROTOCOL.md) |

Use the [matched initial conditions](../../ADAPTIVE.md) for the early
control and the [identical late snapshot](../../LATE.md) for both restarts.
Require the original 36 static opening rows, seven late preflights,
successful adaptive short checks, six softening trajectory receipts and
their time checks. Preserve the earlier failed coarse shared diagnostic.
Run each new Python control independently on REANA with one CPU and
1 GiB. After all prerequisites pass, submit the six early and ten late
jobs independently and concurrently. Each uses eight CPUs, eight Rayon
threads, single-threaded BLAS and OpenMP, 20 GiB and a solver timeout
of 900 s early or 7,200 s late. Retain the native configuration,
snapshot manifest and final catalogue in each REANA workspace. Bind
all three to the input, executable and command by SHA-256 receipts.

## Recorded comparisons

Require the expected initial snapshot bytes, configuration, final scale
factor and step count, complete ordered IDs, unchanged masses, finite
periodic positions, v = q/a and normalized canonical momentum drift
below 10⁻¹⁰. Use the same signed minimum-image displacements and
peculiar velocity differences throughout. Report RMS, maxima and
numbers of changed particles. Scale position RMS by ε and velocity
RMS by the reference RMS. At the early epoch report ties to θ = 0
explicitly. The initial static walk accepted zero groups. The executable
does not report how many groups it accepts during integration.

At each late clock measure whether the position and velocity RMS
differences from θ = 0 strictly decrease as θ decreases. Record every
tie or reversal. For each finite θ subtract its θ = 0 response on
the fine clock from its response on the coarse clock **as vectors**.
Divide the RMS of this difference by the fine response RMS, separately
for positions and velocities. Use null for a zero denominator. No
acceptance bound is assigned to the angle response.

For each θ compare 62 to 123 steps using the existing time limits of
0.00207873 ε for position RMS and 0.0005504 for relative velocity RMS.
Apply the [four power and coherence checks](../../STRUCTURE.md) to
each of these time comparisons. For every late comparison report signed
band power changes, coherence, halo count changes, entrants, exits and
same-group pairs gained and lost using those same periodic friends-of-
friends definitions. Preserve failures and withhold a convergence claim
if a time check fails. The late continuation runs past a = 1 and has no
matched GADGET endpoint. Neither window establishes full-history opening
convergence or resolves the separate halo comparison.

## Replaying a completed stage

Use Python with NumPy and SciPy as for the [late reader](../../late_review.py).
Restore the eleven-column synchronized initial catalogue from the
[early control](../../ADAPTIVE.md) or the original late restart.
For the late stage also restore the two direct reference directories
under `previous/` as described in the [softening replay](../../softening/trajectories/PROTOCOL.md#replay-from-the-native-files).
For each key in the relevant stage manifest, obtain `endpoint.tar.gz`
from its named workflow and save it under `packets/KEY/`. With one
BLAS thread, from this directory run the corresponding command.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B measure.py early early-initial.csv native --packets packets
python3 -B measure.py late late-initial.csv native --packets packets --previous previous
```

Omit `--packets packets` to recheck existing native files. The raw
input and initial snapshot have different digests at the early epoch.
A zero exit status covers momentum and the applicable clock checks
only. A small or vanishing opening response has no independent pass
threshold. The per-band time limits apply to the time comparison only.
