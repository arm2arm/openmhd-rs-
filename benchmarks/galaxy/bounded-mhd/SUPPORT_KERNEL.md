# Real-cell support for a fixed conducting box

Registered 27 December 2026 after the [control review](FIT_CONTROLS_REVIEW.md).
This is the geometry part of [O1](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#71-exact-selected-rows-support-and-spaces-o1o3).
It uses only a closed rectangular domain, stable real IDs, volume
centroids, volumes, diameters, incident planes and reciprocal real
face adjacency. Each invocation sees one immutable mesh. A caller must
supply the full graph and measured diameters. No periodic images,
ghosts, fitted fields, fluid variables or time updates are involved.

## Decision and precision

Use binary64 for coordinates and h = cbrt(V). Test the inclusive
physical radius on the exact dyadic values of those coordinates and h.
Round the normalized offsets and design values in binary64. Traverse
the full real adjacency before filtering by distance. Use increasing
CellId and the fixed (2,4), (4,6), (6,8) ring and radius pairs. A later
attempt is available for a downstream surplus, rank or conditioning
failure. This collection stage makes no such decision on its own.
Always include the centre. Preserve only the target's planes, in axis
and side order. Reject opposite walls or diameter above 8h and keep
every selected ID on typed rejection above 256 owners. Never truncate.
Build only scalar observation blocks and the squared O1 weights.
A vector fit repeats the block in component order. Use the special
factorial P2 order, with P3 restricted to the three-plane scalar corner.
This stage grants no fit, QR, adjoint, convergence or evolution verdict.

## Isolated controls

Require matching immutable Linux release preflight and independent
review before execution. Use one REANA workflow per named test in
`moving-mesh --test bounded_support`, with one CPU, one thread and
4 GiB. Keep status, exact selected test, compiler and executable digest.
The regression inputs are transcriptions of [support.json](fit/support.json),
[the basis](fit/basis.json) and independent edge cases. They do not
replace the 225 separately reviewed full reference comparisons.

| Test | Required outcome |
|---|---|
| `two_rings`, `four_rings`, `six_rings` | On the corresponding graph select IDs 0–11 exactly, with 11 on both limits. Reject 12 by radius and 13 by graph depth. Reversing storage and adjacency preserves the rows. |
| `radius_is_not_a_traversal_cut` | Reach an in-range cell via an out-of-range intermediate. Exclude a point at (4, 2⁻³⁰, 0) even though a rounded squared norm could tie. |
| `capacity_keeps_the_complete_diagnostic` | Return the 257 ordered IDs in a capacity failure without any polynomial or weights. |
| `target_planes_and_corner_basis` | Include only target planes. Check all P2 and P3 terms at a nonsymmetric sample, W², the unit centre and the translated wall offsets. |
| `opposites_and_diameter` | Reject each pair of opposite planes and the six-plane case. Accept 8h and reject 129h/16. |
| `bad_graph_and_domain` | Reject periodic or invalid domains, malformed coordinates, IDs, incidences, adjacency and metric inputs. |

Require exact identity and decision equality. For directly evaluated
non-dyadic basis values use absolute error ≤ 10⁻¹⁵ in these unit-scale
controls. Keep the existing fit and wall limits unchanged.
