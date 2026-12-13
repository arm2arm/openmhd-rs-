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
