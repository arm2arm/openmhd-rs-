# Full adaptive histories on the matched 64³ initial conditions

Registration on 27 December 2026 UTC for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).
The [shared-clock histories](HISTORY.md) failed the original time and
matched comparisons. The [nonlinear restart](RESULTS.md) and [late
restart](LATE.md) passed their short mixed-clock criteria. This is a
new comparison over the entire history. Keep every earlier failure.
No gas, production clock selection or claim of C1 acceptance follows
from the short restart checks.

## Fixed inputs and clock matrix

Use the [original experiment](FOUNDATION.md) with the archived
[resolved protocol](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/6542b4e3b/matched-box64-slurm/resolved-protocol.json),
SHA-256 `de6e2b07dc986cfd54acf0fc10ed5eed48f456705a2d2dec93c67f40b5ddf681`.
Retain the periodic 100 comoving Mpc/h cube, 262,144 equal-mass particles,
a = 1/64 at z = 63, flat ΛCDM with Ωm = 0.308, H₀ = 100 and
G = 43.0187083681447. Positions are comoving, velocities peculiar in
km/s and masses in 10¹⁰ solar masses/h. Use binary64 and the archived
GADGET-4 reference at `c64a4a2dd3c95fc97f3c1efb4b7287599ea9ea4b`.
All five new histories use the same direct short-range buckets,
TSC assignment, Gaussian split of 1.5 PM cells, cutoff of eight split
widths, comoving spline softening 0.01 Mpc/h and maximum dyadic bin 12.
The mesh pair changes both force spacing and physical split length.
No octree approximation is made.

| Case | PM side | Maximum Δ ln a | Local η | Cumulative steps at the three outputs |
| --- | ---: | ---: | ---: | --- |
| coarse | 512 | 0.0025 | 0.0025 | 1248, 1456, 1664 |
| fine | 512 | 0.00125 | 0.0025 | 2496, 2912, 3328 |
| local | 512 | 0.0025 | 0.000625 | 1248, 1456, 1664 |
| joint | 512 | 0.00125 | 0.000625 | 2496, 2912, 3328 |
| mesh | 256 | 0.00125 | 0.000625 | 2496, 2912, 3328 |

All start from the original **eight-column** CSV, SHA-256
`64f32d501533103653e1f7a5e3faa00b6315d86aae81e889f27d714e9a61224d`.
The native **eleven-column** initial state adds specific canonical
momentum q = a v. Require its distinct registered SHA-256
`71350b163cbacd16bf781e880135b5d0ab139e1904e261db83fadb72fe8768d9`.
The full outputs occur at a = 0.3535533905932738, 0.5946035575013605
and 1.0. No intervening restart or extra synchronization is permitted.

## Prerequisites and execution

Reuse the [same Linux release](../../../tests/reference/c1_nonlinear_clock/late-1d7e6b3b46/provenance.json)
as the late restart at `1d7e6b3b46` with LTO off and 16 codegen units.
Require the pinned CLI and all 16 periodic-box control receipts, the
six passing late adaptive comparisons and the earlier mixed-clock
decision. Check the original protocol, reference snapshots and
workflow inputs at all epochs before evolving. Require the registered
GADGET-4 internal power controls and the time and force reference data.
The failed shared Rust clock is the reason for changing the time policy.

Run the new clock and particle reader controls first. Run each exact
Python test separately on REANA with one CPU and 1 GiB. Then run one
short high-redshift control for **each** row, ending at
a = (1/64) exp(0.0024) in one or two intervals. These five starts test
the actual high-redshift input, ID and mass integrity, bin accounting,
clock, momentum, and synchronized output. They do not measure long-term
accuracy. Require all five and the comparison-reader controls before
launching the corresponding full histories. Use a fresh directory per
case and separate concurrent REANA workflows within each stage. The
short and full stages both use eight CPUs, eight Rayon threads, 20 GiB
and single-threaded BLAS and OpenMP per calculation. Preserve all
failures and the original workflow IDs. Use one uninterrupted invocation

```sh
./solver --threads 8 --gaussian-split-tsc 0.01 --block-step "$ETA" 12 initial.csv 100 "$SIDE" 0.308 100 43.0187083681447 0.015625 "$CAP" epochs native
```

The measured late direct-bucket jobs (including packaging) took 41 s
for two and 60 s for four PM intervals. Multiplying those rates by
the full counts gives about 9.5 and 13.9 hours. These estimates do not
bound machine contention or changing short-force cost. Limit each
high-redshift control to 900 seconds and each full solver to 23 hours.
Retain partial outputs on any timeout. Obtain owner approval before
any day-long or longer run. No automatic extension or retry.

## Decisions fixed before execution

Require all requested snapshots, finite periodic coordinates, exact
IDs and masses, consistent canonical and peculiar momenta, and total
momentum drift below 10⁻¹⁰ relative to the sum of initial momentum
magnitudes. Require each step to advance by the specified log cap or
clip at the next output, and a complete dyadic bin inventory covering
all particles. Check the finest subdivision, maximum bin and actual PM
evaluation counts. Report the first mixed step, number of mixed steps,
scheduled pair kicks, bin populations and highest occupied bin. Require
each full history to use mixed bins. Uniform early intervals remain
valid when the acceleration criterion admits a common timestep.

Compare each pair below at **all three epochs** using the original
direct Fourier sum, one mode per conjugate pair and the four shells
with edges 2, 4, 8, 12, 16 in fundamental units. Require at least 12
independent modes and reference power greater than four times Poisson
in every shell. No empty or missing comparison can pass.

| Candidate → reference | Maximum relative power error | Minimum coherence |
| --- | ---: | ---: |
| coarse → fine, local → joint | 1% | 0.999 |
| coarse → local, fine → joint | 1% | 0.999 |
| mesh → joint | 3% | 0.99 |
| joint → gadget-force | 5% | 0.98 |

Use the same periodic friends-of-friends estimator with linking length
0.2 initial mean spacings. Retain groups with at least 64 particles
for the membership comparison, using the [earlier partition method](HISTORY.md).
Report gained and lost members and same-group pairs without a new
threshold. At a = 1 apply the original halo decisions to the four
time comparisons and the matched pair. Require both 128–255 and
256–511 particle bins, at least 20 reference groups in each and a
nominal radius of at least two fine PM cells. Bound the count
difference by max(0.15 times reference count, its square root).
Report the mesh halo comparison separately as a diagnostic.
Recheck the original internal GADGET-4 decisions. Keep time, force
and matched verdicts separate, including all unresolved bins.
These five histories do not measure softening or opening-angle
convergence. The instantaneous force studies retain their own scope.

## Early controls and full-history launch on 27 December 2026 UTC

All [eight reader tests and five initial trajectories](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/early/provenance.json)
passed on REANA. Each early trajectory preserved all 262,144 IDs,
individual masses and the initial state digest. All particles stayed
in bin zero. This is expected to be possible at high redshift and
does not satisfy the mixed-clock requirement for a full history.

| Early run | Intervals | PM evaluations | Pair kicks | Relative momentum error |
| --- | ---: | ---: | ---: | ---: |
| coarse and local, each | 1 | 2 | 4,702,345 | 3.00925 × 10⁻¹⁹ |
| fine and joint, each | 2 | 3 | 9,404,677 | 6.49629 × 10⁻¹⁹ |
| mesh | 2 | 3 | 56,033,855 | 9.68381 × 10⁻¹⁹ |

All five [full histories](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/launch.json)
started on REANA between 02:22:19 and 02:22:28 UTC. The launch record
identifies inputs and submitted commands. No power, halo or full-history
decision follows from a launch. The previous matched failures remain.

Run `python3 -B adaptive_packets.py` in this directory to verify the
archived early control receipts. For a native replay, recover each
workflow's `trajectory.tar.gz` under `PACKETS/CASE/`, then run

```sh
python3.12 -B adaptive_packets.py --unpack PACKETS OUTPUT
python3.12 -B adaptive_packets.py --replay OUTPUT
```

The [reader](adaptive_packets.py) checks every packet member and
reconstructs the clock, particle and momentum records. All five
downloads replayed exactly using CPython 3.12.13. On CPython 3.9.6
the final mesh momentum diagnostic was 9.683812008353616 × 10⁻¹⁹
instead of the recorded 9.683812008353618 × 10⁻¹⁹. That exact
comparison failed. Use 3.12 for the native replay. The 10⁻¹⁰ physical
limit and all recorded inputs, outputs and numerical checks are unchanged.

## Full-history reduction

The [compact clock archive](CLOCKS.md) records the coarse, local, fine and mesh
trajectories and separates the offline bin audit from the full
particle, spectrum and halo replay.

After all five full jobs have supplied valid receipts, store them in
the sibling `full/` receipt directory. Verify their command hashes,
workflow IDs, resources, solver, script and initial data against the
[launch record](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/launch.json).
The native comparison needs the original three matched review directories
under MATCHED, plus NumPy, h5py and SciPy. Starting with fresh output
and each full packet in FULL_PACKETS/CASE, use

```sh
python3.12 -B adaptive_packets.py --full --unpack FULL_PACKETS FULL_OUTPUT
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3.12 -B adaptive_comparison.py FULL_OUTPUT MATCHED > comparison.json
```

The [comparison reader](adaptive_comparison.py) reports the four clock
pairs, mesh pair, matched pair and the two archived internal controls
separately. A complete failed comparison prints JSON and exits with
status 1. Discard any interrupted output. The cache under FULL_OUTPUT
is disposable. Use a fresh cache when independently reproducing the
spectra and membership partitions.

At a = 1 the separate [particle overlap audit](ADAPTIVE_OVERLAP.md)
tracks which haloes exchange members across each comparison, including
the effect on the original count bins. All six [synthetic controls](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/overlap-controls/provenance.json)
passed on REANA. This diagnostic requires the original full comparison
and its snapshots. The controls alone imply no halo agreement.
