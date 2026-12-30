# Halving the opposing opening impulses leaves room for the closing correction

30 December 2026 UTC · [Issue 492](https://github.com/arm2arm/openmhd-rs-/issues/492)

**All 256 restored states had enough closing capacity after halving
the opposing normal part of the opening kick at each periodic seam.**
The unmodified opening retained the original 204 exclusions. Removing
the full opposing part introduced a shortfall at the first step of
every run. These are one-step measurements from the same archived
states. The results support a short, separately registered live test.

Each row below covers both signs of rotation and the guide and
zero-field controls. Each grid has four histories of 32 steps. Let K₀ and K₁
be the kinetic increments at opening and closing, and W the signed
face work. A positive saving D = K₀ + K₁ − W is feasible if the
maximum saving available from opposite seam pairs at closing
exceeds D by more than 10⁻¹⁰ and an explicit choice of impulses
attains D to that tolerance. An overshoot
means D is negative beyond the guard. It requires *adding* kinetic
work and lies outside this positive-saving test. No row fell within
the uncertainty band.

| Grid | Opening reduction | Feasible | Excluded | Overshoot |
| --- | ---: | ---: | ---: | ---: |
| 8³ | None | 28 | 100 | 0 |
| 8³ | Half | 128 | 0 | 0 |
| 8³ | Full | 124 | 4 | 0 |
| 16³ | None | 24 | 104 | 0 |
| 16³ | Half | 128 | 0 | 0 |
| 16³ | Full | 112 | 4 | 12 |

The smallest half-reduction margin was 3.762 × 10⁻⁶. The constructive
closing factors ranged from 0.2486 to 0.6043 times the individual
maximizing reductions. For the 8³ guide on step one, halving left
D = 6.592 × 10⁻⁶ with capacity 1.046 × 10⁻⁵. Removing the full
opposing part left D = 6.690 × 10⁻⁶ with capacity only 5.289 × 10⁻⁶.
At 16³, full removal also overshot on steps 2, 31 and 32 of every
history. The smaller summed deficit at full removal hides these
step-level failures.

## Which faces carry the change?

For every accepted Heun mass transfer F from cell i to j, measure
δF relative to the unchanged branch. Sum |δF| for the amount
rerouted. Sum δF (χᵢ − χⱼ) for the signed change in released
potential energy, where χ averages the **two endpoint potentials**.
Both branches have the same starting masses. Symmetry of the isolated
gravity kernel makes this sum equal to the full change in release.

The table uses the half reduction. Values sum 32 independent forks in
code units for each positive-spin run. The adjacent set consists of the
first interior faces parallel to the seam on both sides, one layer
inward. The last three columns partition ΔW.

| Grid | Field | Σ\|δF\| seam | Σ\|δF\| adjacent | Σ\|δF\| other | Seam ΔW | Adjacent ΔW | Other ΔW |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | Guide | 8.32e−7 | 1.112e−3 | 2.443e−4 | +1.26e−12 | −2.341e−4 | +3.868e−5 |
| 8³ | Zero | 8.21e−7 | 1.116e−3 | 2.435e−4 | +1.19e−12 | −2.350e−4 | +3.848e−5 |
| 16³ | Guide | 2.07e−7 | 5.613e−4 | 2.176e−4 | +8.07e−13 | −6.408e−5 | +2.262e−5 |
| 16³ | Zero | 1.94e−7 | 5.786e−4 | 2.202e−4 | +8.07e−13 | −6.608e−5 | +2.292e−5 |

The adjacent faces carry 72.0–82.1% of the absolute mass-transfer
change. The seam itself carries less than 0.07%. Periodic mass
transfer keeps the gas inside the domain. In the 16³ guide case
the summed deficit falls from 0.00444089 to 0.00228153. The opening
kinetic change accounts for −0.00211537, the closing kinetic change
for −0.00008545 and the decrease in signed release adds back
0.00004146. Evaluating a changed opening at fixed flux would miss
both endpoint effects.

## Numerical checks

The reference solver log, face and work streams matched all 24 original
SHA-256 digests before probing. Every original capacity matched exactly
and the largest baseline deficit difference was 2.39 × 10⁻¹⁷ or less.
Reversing the spin changed no verdict. Across the two signs, the largest
stepwise absolute difference in D, capacity, W or any of the three
transport magnitudes was below 3.69 × 10⁻¹⁸.

Across 768 probes the minimum density was 0.7084 and the minimum
pressure was 0.05490 in code units. Maximum absolute residuals were
5.46 × 10⁻¹² for signed face work against direct potential release,
2.09 × 10⁻¹⁷ for the change in release reconstructed from transport,
1.31 × 10⁻¹⁸ for mass in any cell, and 2.46 × 10⁻²⁰ for the summed
absolute pair impulse imbalance. Direct kinetic subtraction reproduced
every feasible saving within 9.29 × 10⁻¹⁹.

## Limits of this evidence

Every probe starts immediately before one of the original face-work
steps. At the opening half kick it reduces only the opposite normal
part of each seam pair's impulse. The two-stage MHD fluxes, direct
endpoint gravity and kinetic closing kick are recomputed. The
[original closing bound](../SEAM.md) then uses the new masses,
momenta and accelerations. A constructive witness checks the
saving by direct kinetic subtraction. It does not update the next
parent. Even the unperturbed probe uses kinetic work at closing
so that the cost of the missing energy correction can be measured.

These sums describe sampled states. No branch accumulated altered
momentum over 32 steps. A future live test would have to measure
the modified force and infall, angular momentum, entropy and magnetic
diagnostics and stop if a step lacks closing capacity. The
[prior kinetic and face-work failures](../../RESULTS.md), the
[closing-only exclusions](../BOUNDARY.md), the
[global projection's force changes](../RESULTS.md) and the remaining
[cloud requirements](../../../../ISSUE_492.md) stand. Defaults and
thresholds are unchanged.

## Reproduce the measurement

The [registration](PROTOCOL.md) preceded the changes at `2dd890557`.
The [six REANA controls](controls.json) passed before the
[eight case workflows](runs.json) were submitted together. Each
case ran with one CPU and 6 GiB. Each control used one CPU and 2 GiB.
The manifests include input hashes, command arguments, workflow names,
container image digests, resource observations, times and output hashes.

From this directory, `python3 -B replay.py` verifies the control
receipts, the unchanged [closing-only packet](../capacity.json), the
workflow inputs and decompressed [raw outputs](rows/), all step
inventories, capacity polynomials and transport identities. It prints
per-case totals and spin differences. Each row gives the two kinetic
increments, signed face work, deficit, extrema, residuals, transport by
face set and [closing capacity](../SEAM.md). A feasible row includes
the common factor applied to the individual maximizing reductions and
the direct kinetic witness error. The rows retain checkpoint hashes.
Recomputing the underlying pair witnesses requires the following
native procedure.

Use Rust 1.101.0, target `x86_64-unknown-linux-gnu`, release LTO off,
16 codegen units. From the repository root at `6e2e53819`, set
`CARGO_PROFILE_RELEASE_LTO=off` and
`CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16`. Build the example and
separate test binary with

```sh
cargo build --locked --release --target x86_64-unknown-linux-gnu -p cosmology --example gas-blob
cargo test --locked --release --target x86_64-unknown-linux-gnu -p cosmology --example gas-blob --no-run
```

Run the six exact methods listed in `controls.json` in separate
REANA workflows. After those pass, stage the example executable as
`solver` and [case.py](case.py) in a fresh directory per workflow.
Also stage the parent directory's `seam.py`, `transport.py`,
`capacity.json`, `deficit.json` and the
[original entropy record](../../entropy/results.json) as `entropy.json`.
Set `RAYON_NUM_THREADS`, `RUST_TEST_THREADS`, `OPENBLAS_NUM_THREADS`,
`OMP_NUM_THREADS` and `MKL_NUM_THREADS` to 1. Submit one concurrent
workflow per name in `runs.json` using, for example,

```sh
timeout 900 python3 -B case.py face-guide-plus-8 > progress
```

The driver regenerates the pre-kick checkpoints and checks the original
streams before probing them. The uncompressed `progress` file is the
corresponding JSON in `rows/`. Native checkpoint bytes include build
identity and can differ across executables.
