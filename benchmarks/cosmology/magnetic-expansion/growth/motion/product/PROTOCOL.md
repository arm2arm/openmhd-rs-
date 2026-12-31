# High-order face averages on moving planes

Registered 30 December 2026 UTC. [Compact HLLD](../compact/RESULTS.md)
missed the gas mode by 2.07–2.35% with plane motion. Even on
uniform cells its growth lagged by 1.34–1.60%. Existing high-order
Cartesian traces check for uniform cubes, so they cannot be used on
the actual moving cells. Test an opt-in line reconstruction that uses
the instantaneous widths on each side.

## Method

Restrict the method to periodic Cartesian products of rectangular
cells. Check opposite neighbors, face normals, transverse centering,
half widths, areas, volumes and six distinct consecutive owners.
Use the same shared face and opposite conservative updates as before.
In smooth regions approximate the transverse mean of each conserved
quantity with a polynomial of degree four along the normal. Interpolate
its primitive at six successive boundaries of five cells. Differentiate
at the face to get the left trace. Reverse the six-cell union for the
right trace. Recompute the weights at every geometry. The limit at
equal width must recover (2, −13, 47, 27, −3)/60. Use centered
differences from the owner to keep constants exact. Reject degenerate
geometry. Restrict the comparison to gently varying widths with
largest/smallest ≤ 2 within each six-cell union.

Keep the existing smoothness blend into compact traces, pressure
sensor, HLLD solve, HLL and positivity fallbacks. Use no Cartesian
drift correction. Keep the existing curl, residual correction,
gas and particle forces, physical sources, limiters and evolution
schedule. This method is for smooth flows with planar symmetry.
No average along a single line can qualify arbitrary polyhedra.

## Decision and ordering

Use the [original motion limits](../PROTOCOL.md) unchanged on
`--fixed-product` and `--planes-product`. Keep both preceding
comparisons. Measure the error of the original centroid mode even
when the integrated mode is closer. Report the signed effect of
the guide and the integrated magnetic response separately.

Require formatting and targeted strict Clippy, polynomial,
symmetry, constant, invalid width and uniform stencil controls,
the example checks and the motion reader checks. Use individual
REANA workflows with one CPU and thread, 2 GiB for Rust, 1 GiB
for Python and concurrent independent submissions. After all
preflights, require four homogeneous 8³ solutions. Then require
all eight warm 8³ cases before running eight warm 16³ cases.
Stop escalation at any failed check. Retain all runs.
