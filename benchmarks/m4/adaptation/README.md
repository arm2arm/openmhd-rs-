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
