# Exact observation rows before the bounded fit

27 December 2026 UTC. This is the fixed-geometry input stage of
[O1 to O2a](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#71-exact-selected-rows-support-and-spaces-o1o3).
It uses the original [literal supports](fit/support.json),
[unit cube](fit/unit8.json), [constraint rows](fit/constraints.json)
and [observation designs](fit/design.json). The [QR review](QR_KERNEL_REVIEW.md)
requires exact inputs. The first implementation covers the registered
dyadic geometry only. Do not apply it to a general moving mesh.

Use the current support and incident wall set. Prove h³ = V and
h d = c_j − c_i for every stored scaled coordinate in exact dyadics.
Check the analogous plane identities against anchor or anchor + width.
Reject an inexact chart. Compute M from the displacements again using
exact products and factorials. Store the P3 numerators with the same
common divisor 3 as L. Retain the exact denominator 1 + d·d of W².
Keep component-major order and exact structural zeros. The old rounded
monomials and weights are diagnostics only.

For d free coefficients require d > 0 and at least d + 2 scalar or
d + 6 vector observations. Otherwise return the named shortfall before
checking rank. The rank on the admissible space is rank([L; M]) − rank(L),
since the kernel of the stacked operator is ker L intersect ker M.
All weights are positive. Use exact elimination without constructing a
floating nullspace. A full exact rank only permits the separate condition
check. In particular the thin control remains a required rejection there.

## Independent controls

Use one locked Linux release library test binary after the support
and trace controls pass, independent review and matching immutable
preflight. Run one REANA workflow per name under
`three_d::bounded::design::tests`, with one CPU, one thread and 4 GiB.
Synthetic stars use the support namespace, the closed [−16,16]³ box,
volume 1 and diameter 2. Unit8 uses [0,1]³, side 1/2, centroid
coordinates 1/4 or 3/4, Cartesian face links and three incident walls.

| Control | Required result |
|---|---|
| `scalar_corner` | Owner 000, first seven bit masks in [unit8](fit/unit8.json), exact W² denominators 1,2,2,3,2,3,3. L rank 19. One free coefficient, observed rank one. Verify each cubic column of M against the factorials. |
| `vector_corner` | The same seven owners in three blocks, L rank 27, observed rank three. Check the three P2 blocks, off-block zeros and repeat weights. |
| `surplus` | The short star has 11 scalar or 33 vector observations and insufficient surplus even at the last attempt. |
| `plane` | The 12 coplanar owners have observed ranks six and 18 for scalar and vector. Reject both. |
| `thin` | The thin star retains full scalar rank ten. The denominator for owner 5 is exactly 1 + 2⁻⁵⁴. |
| `ring_six` | Scalar ring6 has eight and ten observations on attempts one and two. Both lack surplus. The final attempt has the 12 registered owners and rank ten. |
| `inexact_chart` | Reject an inexact cube root, lost displacement and lost upper-plane addition on the respective charts. |

This stage produces no fitted map and performs no QR comparisons.
All unsuccessful attempts, subsequent condition decisions and final
comparisons retain their existing gates.
