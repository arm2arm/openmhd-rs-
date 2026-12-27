# Tree opening on the matched 64³ particle catalogues

Registered on 27 December 2026 UTC for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).
Measure the change in short and total acceleration as the reciprocal
octree is opened on four frozen particle distributions. The
[previous tree checks](../../treepm/README.md#results-on-12-december-2026)
used synthetic catalogues. The [short trajectories](../TREE.md)
measured particle error but did not count accepted groups. A walk that
accepts zero groups exercises the exact path only.

## Inputs and physics

Use the high-redshift [matched input](../FOUNDATION.md) and each
synchronized **rust512-half** output of the original shared-clock
[64³ history](../HISTORY.md). The [pinned reports](../../../../tests/reference/c1_nonlinear_clock/matched-3dc41ea718.tar.gz)
identify the reference SHA-256 digests. The original matched archive
contains the native files. Decompress `1/particles.csv.gz` for `initial`
and `N/rust512-half.gz` for `epochN` without rewriting CSV values.

| Case | a | Bytes | Uncompressed SHA-256 |
| --- | ---: | ---: | --- |
| initial | 0.015625 | 35817620 | `64f32d501533103653e1f7a5e3faa00b6315d86aae81e889f27d714e9a61224d` |
| epoch1 | 0.3535533905932738 | 60200727 | `bbb32961bcafe6774c52c75621b1be705dcdf221f2d98d462b873f43e6e32108` |
| epoch2 | 0.5946035575013605 | 60197684 | `82969c49e9f331847f6540ebc8717d0778d3863dedf3d064663d3da6c0dbef15` |
| epoch3 | 1 | 60198332 | `01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c` |

Require 262,144 equal positive masses in 10¹⁰ solar masses/h, IDs 1
through 262,144 in order and finite binary64 positions in the periodic
100 comoving Mpc/h cube. The initial eight-column file gives peculiar
velocity in km/s. The eleven-column snapshots additionally store
specific canonical momentum q = a v. Require q/a to reproduce v
bitwise. The [shared reader](../../../../crates/cosmology/examples/box_io/mod.rs)
checks this before any force solve. The background of these snapshots
is flat ΛCDM with Ωm = 0.308 and H₀ = 100. Only positions, masses
and G = 43.0187083681447 enter these static accelerations −∇ₓ(a Φ),
in (km/s)²/(Mpc/h).

Keep the 512³ periodic TSC force mesh, zero mean, compensated assignment
and gather, ε = 0.01 comoving Mpc/h and spline support 2.8 ε. The
Gaussian split width is 1.5 cells (0.29296875 Mpc/h) and the short
cutoff is eight widths (2.34375 Mpc/h). No translation, integration,
restart step, gas or adaptive clock enters this comparison.

## Registered comparisons and decisions

The [audit](../../../../crates/cosmology/examples/matched-opening.rs)
evaluates the production direct bucket force once. Independently
compute the long PM field once via `tree_long` and add it once to each
of nine `tree_short` fields. Use one reciprocal tree lane. First open
all nodes (quadrupole θ = 0). Then compare monopole and quadrupole,
each in order θ = 0.70, 0.50, 0.30, 0.15. Keep the
[existing limits](../../../../docs/C1_TREEPM.md#pre-run-checks).

- Count all unordered pairs with minimum-image squared distance strictly
  below the squared cutoff. Use a separate geometric census that checks
  adjacent periodic bins and inserts each particle after querying
  previous particles. Require nonzero coverage and exact count agreement
  at every angle. The open tree must accept zero groups and evaluate
  every covered pair directly. Record accepted node pairs separately
  from represented particle pairs (`covered_pairs − exact_pairs`).
- Require relative L2 error below 10⁻¹¹ for the open total field versus
  direct buckets. Define relative L2 as the square root of the sum of
  squared vector differences divided by the sum of squared reference
  magnitudes, with the square root applying to the entire ratio.
  Report short and total errors versus the open tree and total errors
  versus buckets independently over the full catalogue.
- Require |Σ m g| / Σ m |g| below 10⁻¹¹ for the direct total, every
  tree total and each tree short field. This tests net internal force.
  For each short field require |(Σ m φ/2)/U − 1| below 10⁻¹¹.
  Report |U/U₀ − 1| against full opening. Both U and the potential
  omit the PM contribution and use the same zero at the cutoff.
- Require finite measurements and nonempty trees. A failed open
  reference blocks its finite-angle comparisons. Preserve all failures.
  For each epoch and order report the error sequence as θ decreases,
  recording increases, ties and rows with no accepted groups. Compare
  the two orders at equal θ. A zero-group row checks coverage but
  supplies no converged multipole measurement. No finite-angle accuracy
  tolerance, monotonicity gate or production opening is selected here.

## Execution and evidence

Require the prior [static catalogue controls](../../../../tests/reference/c1_treepm/691690a5be/report.json)
and [periodic and CSV controls](../FOUNDATION.md#analytic-control-replay-on-27-december-2026-utc).
Build the locked Linux example and test harness from the same revision
with release LTO off and 16 codegen units. Check formatting and strict
Clippy for the example. Compile the release harness with
`cargo test --locked --release -p cosmology --example matched-opening --no-run`.
Run each of the following controls separately on REANA with
`--exact --nocapture`, up to four CPUs and 6 GiB each.

- `tests::registered_arguments`
- `tests::native_catalogues`
- `tests::periodic_pair_census`
- `tests::tiny_opening_ladder`

After all four pass, launch one independent REANA workflow for each
input concurrently. Each uses eight CPUs, eight Rayon workers, 20 GiB
and single-threaded BLAS and OpenMP. All angles share one fixed PM
reference within a workflow. Stage the same executable as `solver`
and the pinned CSV as `initial.csv`. For each registered CASE run

```sh
timeout 1800 ./solver --threads 8 "$CASE" initial.csv
```

Preserve the revision, build and workflow identities, command and
input, binary and stdout hashes, return codes and raw CSV. Expect
one header and exactly nine rows per case, with matching epoch, scale,
digest, particle count, mesh, census and order. The `passed` column
covers the checks above. The single elapsed time per walk excludes
PM, setup and reductions. It supports no speedup claim.

The evolved distributions retain the earlier shared-clock errors.
The common PM field cancels from the difference between tree totals.
The [independent periodic references](../late-force/RESULTS.md),
[softening response](../softening/RESULTS.md) and
[adaptive histories](../ADAPTIVE.md) address different errors.
This audit alone cannot establish absolute gravity accuracy or
convergence of cosmological trajectories, power or halo counts.
