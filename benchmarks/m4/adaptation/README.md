# Adaptive periodic 3D cells

Prospective checks for issue #13, 13 December 2026 UTC. The source is
[Springel, Mayer & Pakmor, section 5.3, pp. 16–17](https://arxiv.org/pdf/2609.35989v1#page=16).
The [source map](../../../docs/PAPER_IMPLEMENTATION_SPEC.md) records the PDF digest.
These checks use binary64, box lengths and times in code units, and
orthorhombic periodic geometry. The case decisions are separate from C03.

## Single-site geometry

Insert a site at the farthest vertex from the selected generator, with
the lexicographically largest local offset breaking exact distance ties.
Remove a site by deleting it from the real catalog. Hold every other
generator fixed during an edit. Insertion clips each old Voronoi cell by
the new site's bisectors, including periodic images. Thus every surviving
owner keeps exactly its smaller cell. The volume claimed from it equals
its volume before insertion minus its volume after insertion. Removal
reverses this relation. Recompute after each edit. This identity does
not apply to moving a generator or inserting several sites simultaneously.

Require unchanged surviving positions and windings, monotonic volumes,
a complete partition of the edited volume within 1e-10 relative, and no
resolved transfer beyond the inserted site's new neighbours or the
deleted site's former neighbours. In a periodic unit cube with 4³
regular sites, refine the last site across three seams. The new
octahedron at the corner must receive eight equal tetrahedra with
edge 3/16, each within 1e-14 absolute volume. Reject a second displaced
generator, stale handles and duplicate IDs.

## Integration choices

Use the section 5.3 free intercept for a new A (equation 51) and
the most recent centroid Jacobian for displacement of a survivor.
The project uses the same rule for the cleaning scalar, whose transfer
is unspecified in the paper. Keep the mean harmonic field independent.
Use the following sequence on a synchronized periodic total-energy
state. All owners are active. No flux or time register crosses an edit.

1. Flag light cells for removal before evaluating oversized cells for
   insertion. Allow user flags in place of mass limits. Order competing
   candidates by a seeded hash of the adaptation epoch and persistent ID.
   Exclude immediate neighbours and owners already touched in this pass.
2. Build the new periodic tessellation for one site. Use piecewise
   constant conserved densities times the overlap volumes. Subtract
   each contribution from its donor and add it to the receiver. For
   removal, normalize by the measured sum of claimed volumes and send
   the final floating-point remainder to the largest claimant.
3. At a new centroid, sample the old centroids of the new face neighbours
   in the correct periodic chart. Fit each of the four scalars by
   face-area weighted linear least squares with a free intercept. For
   surviving owners use the old stage's gradient operator applied to
   the accepted A and phi, dotted with the centroid shift. Do this for
   both insertion and removal. Discard the removed potential.
4. Rebuild curl, auxiliary velocity, face rates and CFL limits. Keep
   total energy fixed and reject nonpositive thermal pressure. Carry
   time, frame, gauge and original conservation budgets forward.
   Reject any normalized budget defect above 1e-10 or relative mean
   field error above 1e-9. Never apply a pressure floor.
5. Commit all edits together with the time ceilings and ID allocator
   only if every edit passes. The new owner inherits the target's
   prescribed generator velocity and the shortest donor step ceiling.
   Fluid motion is chosen afresh at the next hydro window. Reserve a
   fresh namespace for all inserted cells and retain the high-water
   mark even when the most recently allocated cell is removed.

## Solver checks before evolution

For ideal gas gamma 5/3 on 4³ and 6³ grids with spacing 1/4, require
the expected volume-weighted mass transfers, preservation of a boosted
uniform state, and affine centroid values for A and phi in an interior
patch to 2e-12 absolute. Exercise both directions with distinct donor
masses. Reverse input order, conflict neighbouring flags, prioritize
removals and force a failure on the second edit to verify atomicity.
Use a factor-two subcycle and check restart equality during an open
clock, after retiring an ID, and after the next synchronization.
Corrupted bytes, a reused namespace and an inconsistent high-water
mark must fail. These are unit checks, before acceptance of any
physical campaign.

## Registered remap and evolution comparisons

The release driver is [adaptive-mesh](../../../crates/mhd-vector-pot/examples/adaptive-mesh.rs).
Run each row as a separate REANA workflow with [run_case.py](run_case.py),
four Rayon threads, one BLAS thread, 5 GiB and a 5,300 s execution limit
after a locked eight-core, 12 GiB release build and the five solver tests.
Use the C03 reference math library. Every case uses a periodic unit cube,
gamma 5/3, a mean field (1/8, −1/16, 1/4) and a unit field scale.

| Mode | N per side | Frame | Purpose |
| --- | --- | --- | --- |
| patch | 4, 8 | rest | Spatial comparison on an exact density wave |
| mixed | 4 | rest, boost | Two local clocks, two splits and two merges |
| resume | 4 | rest | Resume during pending flux and again immediately after an insertion |
| equal | 4 | rest | Matched single-clock control |
| fixed | 4 | rest | Moving mesh without adaptation |

The patch uses exact volume averages of 1 + sin(2πx)/4 on cubes.
Insert at the centre, then remove the added site without elapsed time.
For each of eight donors compute the analytic octant contribution by
integrating the density over a tetrahedron of edge 3/(4N). Check
against the exact averages on the clipped cells. The maximum absolute
density error on both the clipped and restored grids must decrease
at 8³. A piecewise constant transfer mixes different donor states.

The other five runs use the deterministic jitter of the M4 irregular
fixture, centroid density and velocity perturbations in all three
directions, a transverse cosine potential of amplitude 0.003, and
unit pressure in the initial total energy computed with the mean
field. Thermal pressure after curl reconstruction is measured. Use
one predictive Lloyd iteration capped at 0.1 of the sound speed.
Advance four intervals of 2⁻²⁰ with a second, twice as fast bin for
x < 1/2 initially, except for equal. For each insertion set the
upper threshold halfway between the two largest masses. For removal
set the lower threshold halfway between the two smallest. This
deliberately tests both decisions on the current catalog. It does
not calibrate production mass limits.

Require the expected stable IDs and volumes, every overlap and all
five conserved components independently reconstructed within 1e-10
of their box scales, volume and geometric closure within 1e-12,
positive density and pressure, the expected bin deadlines, actual
cross-bin fluxes, no pending flux at synchronization, projection
residual ≤1e-9 and volume-weighted mean B within 1e-9. Compare the
physical positions, volumes, primitives and centroid offsets after
undoing the (1, −1/2, 1/4) boost to 1e-9. Require exact trace replay
after both restarts and the same edits with equal clocks. Report
the effect of changing clocks and disabling adaptation. Report the
volume-weighted RMS of the cell least-squares, arithmetic face and
limited face divergences separately. No zero-divergence criterion
is implied for those independent operators.

## Parallel restart

The optional [two-node test](parallel.sh) uses the same mixed case
and a Peano–Hilbert partition of face work. Compare native checkpoints
from one process with a four-rank prefix, a 48-rank continuation and
a direct 48-rank run, using 96 physical cores for each MPI segment.
Require byte-for-byte equality at the first nonempty ledger and at
the endpoint, exact cumulative face counts, four edits and positive
work on each rank. All ranks retain geometry and cell states. This
tests consistency across layouts, without a scaling claim.

## Magnetic cycling control

For issue #13 also test repeated adaptation without any physical
evolution. Reuse the patch insert/remove pair eight times at one
location. Run a uniform control at 4³ and an initially sinusoidal
A_z = 0.003 sin(2πx) at 4³ and 8³. These three separate workflows
have unit density, zero velocity and the same mean field and total
energy prescription as above. Apply the same independent remap,
closure, mean-field, positivity and budget checks to all 16 edits.

* Uniform B must stay within 2e-12 componentwise at every edit.
* For the sine, compute the energy of the fluctuating field alone,
  Σ V |B − B_mean|² / 2. Compare like geometries after each complete
  cycle. Require the largest fractional deviation to stay below
  0.05 on the coarse grid and 0.01 on the fine grid. Require the
  final volume RMS change in B relative to the original fluctuation
  RMS to decrease at 8³. Report signed energy changes including
  intermediate insertions. The tolerances are engineering targets
  for cumulative drift. They do not assert exact preservation of
  magnetic energy or impose a magnetic correction to the gas budget.

### Parallel repeat after the idle-rank failure

Retain the [two stopped launches](../../../tests/reference/m4_adaptation/3616148cd5/newton-history.json).
Job 1730 completed its 48-rank restart with a byte-identical result
but allocated no faces to three ranks. In a replicated sweep, order
cells by their producer's curve coordinate with an ID tie-break, then
order each producer's faces by the original face index. Assign equal
contiguous intervals of this expanded sequence. For F faces and R
ranks each rank must receive floor(F/R) or ceil(F/R) tasks per sweep.
The scatter order must not change. Repeat the same cases with the
original checks on checkpoints, nonempty ranks and total work.
Require max minus min work over each segment ≤ its number of sweeps.
The two-bin fixture evaluates all faces once per common tick.
