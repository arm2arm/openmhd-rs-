# Periodic short-range octree experiment

This is a candidate for the collisionless [Gaussian force
split](C1_PERIODIC_DARK_MATTER.md). Use the `cosmology-box` example
with `--treepm-quadrupole EPS THETA` in place of
`--gaussian-split-tsc EPS`. Both versions support `--block-step ETA MAX_BIN`.
The original bucket sums remain the default local correction. The planar
gas example is unaffected.

The long-range TSC assignment, Fourier filter and gather stay the same.
For context see the [TreePM split in Springel et al., §2.5](https://arxiv.org/pdf/2010.03567)
and [Dehnen's mutual tree method](https://arxiv.org/pdf/astro-ph/0003209).
The following screened energy expansion is a project choice.
The implementation builds a Barnes–Hut spatial octree and traverses
unordered node pairs symmetrically to preserve momentum. This follows
the [project's mutual-interaction requirement](galaxy/GRAVITY_PARTICLES_SPEC.md#5-tree-path-and-the-limits-of-its-conservation-claims)
with periodic images and the existing comoving spline kernel.

## Interaction

Start in stable particle-ID order. Split at geometric midplanes down to
16 particles per leaf, coincident coordinates or depth 48. Each node has
mass M, center of mass R, radius enclosing its actual members and full
second moment S = Σ m d dᵀ with d = x − R. For disjoint nodes A and B
let r = minimum_image(R_B − R_A), s = |r| and b = radius_A + radius_B
plus a roundoff guard. Prune s − b ≥ c at the Gaussian cutoff c. Accept
a group only if b < θs, s − b exceeds the spline radius and s + b < c.
The last condition ensures a unique common image since c < L/2.
Two leaves interact exactly. θ = 0 fully opens the tree.
The shared PM field acts on the coarse clock. A short pair belongs to
the larger bin index of its two members. A group can be accepted at a
kick only if all its pairs belong to that bin. Otherwise the traversal
opens the group or proves the bin absent. The tree is rebuilt at each
evaluation. This first reference uses a serial walk.

For accepted groups the shifted potential per unit G and pair mass
is K(s) = −erfc(αs)/s + erfc(αc)/c with α = 1/(2 smoothing length).
Exact leaf pairs also use this shift, with the spline potential plus
erf(αs)/s inside the spline radius. The compact cutoff makes the
potential continuous, with a small jump in its derivative. Use the
existing radial acceleration factor f = K′(s)/s. Define

```text
D = 4 α³ exp(−α²s²) / √π
h = f′(s)/s = −(3 f + D)/s²
j = h′(s)/s = (2 α² D − 5 h)/s²
H = f I + h r rᵀ
T = M_B S_A + M_A S_B
U = G [ M_A M_B K + (T : H)/2 ]
F_A = ∇r U = G [(M_A M_B f + (h tr T + j rᵀ T r)/2) r + h T r]
F_B = −F_A
```

The trace contributes because the screened potential has a nonzero
Laplacian. Differentiating this U with respect to the position and mass
of a member of A gives

```text
a_i = F_A/M_A − G M_B H d
φ_i = G [ M_B K + (S_B : H)/2 + M_B dᵀ H d/2 ] − (F_A/M_A) · d
```

Exchange A and B for the other side. The monopole comparator drops
the second-moment and tidal terms while retaining the center-of-mass
derivative. Shift these local quadratic fields down the tree before
evaluating the leaves. For fixed membership, half the mass-weighted
potential sum recovers U. Internal tidal torque is +G h r × (T r),
canceling the orbital contribution −r × F_A in the common chart.
A global periodic box has no general angular momentum conservation
law. Changes of partition can change the approximate energy. All
reported potentials and energies here cover **only the local split**.

## Pre-run checks

1. Compare θ = 0 against the direct bucket force, including periodic
   seams, coincidences and points straddling the cutoff. Check the
   potential derivatives in both spline pieces and for accepted groups,
   force and torque cancellation, ID permutation and dyadic pair counts.
   Test a two-bin trajectory, failure rollback and synchronized restart.
2. Run `cargo run --release -p cosmology --example treepm-audit -- CASE`
   for each of `uniform`, `clouds` and `seams` in separate workflows.
   These deterministic catalogs have 4,096 unequal masses in a unit
   periodic cube, total mass and G equal to one, 32³ PM and ε = 0.0015.
   The latter two put eight clouds in the interior or across the seams.
   Require relative L2 error below 10⁻¹¹ against direct total acceleration
   at full opening, exact pair coverage, momentum residual below 10⁻¹¹
   normalized by Σ m |a| and relative potential closure below 10⁻¹¹.
3. Report both multipole orders at θ = 0.7, 0.5, 0.3 and 0.15 without
   fitting θ to these runs. Compare the total and short-range force
   vectors by relative L2 norm and the short energy against full opening.
   A row without accepted groups checks exact coverage only. Report
   timings including the PM calculation, with no speed or production
   accuracy claim. Matched-box evolution, memory, MPI distribution,
   conservation with gas and 3D refinement all remain separate.
