# Independent review of the exact observation design

27 December 2026 UTC. Source and archived records only. I reviewed
`7ec9f31fe00da2db794c5867c08ecca52900220b` against the
[registration](DESIGN_KERNEL.md) at `88d92166236a3d4f22a1837126ec3fbf720bbaed`,
[O1 through O2a](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#71-exact-selected-rows-support-and-spaces-o1o3)
and the original [fit packet](fit/README.md). I ran no project code,
builds, tests or workflows.

**Conditional go for all seven controls below. No kernel or test fix is
needed for this registration.** At the reviewed commit the
[trace records](records/serial/trace.json) show seven individual passes
on the preflighted `21e425e5` binary. The [owner preflight](records/serial/owners-preflight.json)
lists eight names for `0539e31f`. The eight owner pass receipts and the
design preflight are absent from this tree. Require those passes and a
fresh immutable preflight of the locked Linux release `moving-mesh --lib`
test binary for the reviewed source. Pin its digest and all seven full
names under `three_d::bounded::design::tests`. Then run one independent
REANA workflow per exact name concurrently, each with one CPU, one thread
and 4 GiB. The existing [receipt checker](serial_controls.py) has no
design stage yet. Add the source, inventory and digest binding when
recording this stage. No earlier preflight covers this binary.

## Exact inputs and rank

* [Chart](../../../crates/moving-mesh/src/three_d/bounded/design.rs#L53-L98).
  Each call obtains a fresh O1 support from the supplied graph. The
  traversal, inclusive physical radius, sorted real IDs and target-only
  walls are unchanged. Exact dyadic comparisons require positive h from
  the target volume to satisfy h³ = V and every stored coordinate to
  satisfy h d = cⱼ − cᵢ. For walls the right side is the anchor minus
  the target coordinate, plus the exact width on upper sides. Rebuilding
  that sum from its operands catches rounding in the original face
  coordinate. A mismatch returns `InexactChart` before trace or rank.
  Graph completeness and true incidences remain caller inputs.
* [Rows](../../../crates/moving-mesh/src/three_d/bounded/design.rs#L99-L146).
  The shared trace tables match both orders in [basis.json](fit/basis.json).
  P2 halves pure squares. Only the three-wall scalar uses P3. Its stored
  numerator is three times the factorial basis, giving x³/2 for a pure
  cube, 3x²y/2 for a mixed square and 3xyz for three distinct factors.
  Divide **every** P3 entry by three, as for L. Each vector row occupies
  its own ten columns in x,y,z block order with exact zeros elsewhere.
  The denominator is recomputed as 1 + Σ dₖ², repeated by component.
  Its reciprocal is W². Neither rounded O1 diagnostic enters the design.
* [Rank](../../../crates/moving-mesh/src/three_d/bounded/design.rs#L150-L185).
  For p columns and r retained trace rows, d = p − r. Zero space takes
  precedence over surplus. A design with fewer than d + 2 scalar or
  d + 6 vector rows fails before rank. Stacking L above M gives a
  matrix S with kernel ker L ∩ ker M, so the rank of M on ker L is
  rank(S) − r. Positive weights and
  common nonzero divisors preserve it. Each incoming row eliminates
  prior pivots by exact cross multiplication, removing only a common
  power of two and an odd gcd. Earlier pivot zeros persist even when
  pivot columns are out of order. Reaching p pivots suffices for full
  rank. Arithmetic errors propagate separately. Trace changes only
  widen visibility of the powers and raw rows.

## Seven source checks

The [tests](../../../crates/moving-mesh/src/three_d/bounded/design/tests.rs)
compare exact sign, exponent and limbs for the checked entries. The
[synthetic graphs](fit/support.json) use the registered unit h and
counter IDs. The expected ranks below follow directly from the points.

| Name | Independent check |
| --- | --- |
| `scalar_corner` | Two rings give masks 000 through 110 and denominators 1,2,2,3,2,3,3. All 20 numerator columns are checked. The three shifted wall factors leave one cubic with nonzero central value, hence L rank 19 and observed rank 1. |
| `vector_corner` | The three complementary shifted products yz, xz, xy survive in separate components. Their central samples give rank 3 after L rank 27. All 21 × 30 entries and repeated denominators are checked. |
| `surplus` | At the last attempt the short graph gives 11 < 12 scalar and 33 < 36 vector rows. Both fail surplus. |
| `plane` | The 4 × 3 grid at z = 0 spans the six bivariate quadratic terms. Twelve owners suffice for surplus but give ranks 6 and 18. |
| `thin` | The map z = x + 2⁻²⁷ z_old is invertible. The origin, signed axes and three pair sums determine P2 before the shear, so rank remains 10. Owner 5 checks (2⁵⁴ + 1)/2⁵⁴ exactly. The later condition rejection remains mandatory. |
| `ring_six` | Counts 8 and 10 fail surplus. Owner 11 lies at both final limits, 12 exceeds radius and 13 needs seven hops. IDs 0–11 include the same determining ten points and give rank 10. |
| `inexact_chart` | Each O1 support must succeed first. Volume 2 has no dyadic cube root. With ε = 2⁻⁶⁰, the displacement 1 − ε and upper face 1 + ε each round to 1 in separate fixtures. All three must return the chart error. |

The [unit8 mask](fit/unit8.json) checks use synthetic ID counters equal
to mask indices. In [meshes.json](fit/meshes.json) masks 000 through 111 have
ID suffixes 4,1,6,3,8,5,2,7. Sorting the seven included masks by those
IDs gives 001,110,011,000,101,010,100, matching the target ending in 4
in [design.json](fit/design.json). Preserve that order for packet replay.
The seven masks always give xyz = 0 and cannot distinguish x²y from xy².
The source implements both correctly. A later exact comparison should
also use distinct nonzero coordinates to exercise these terms.

This decision covers one attempt at a time on the registered dyadic
fixtures. Retry handling, weighted QR, conditioning, fitted maps,
candidate comparisons and physical use remain outside it.

## Input identity

The fit Git tree `9714fb888344f67f13356e0a903f7977a5a6433f` matches
`92dfb616`. The specification matches the SHA-256 in [freeze.json](fit/freeze.json).

| Source | SHA-256 |
| --- | --- |
| DESIGN_KERNEL.md | `3972d14a4453c7f31a0dfdc32d68e44fdf2678d4567d2d9893a0234c61bd4257` |
| bounded/design.rs | `bd04a47ee23c890d4caea9b32796d42b335e38fcbbfd341475bc7b5620a2ccbf` |
| bounded/design/tests.rs | `f2fa264b1a1b18d3ae224830ccefecee4a6476691135ea2a1a001535dfb9caf4` |
| bounded/trace.rs | `34b3f666c58b8a679e580a5b0930682b5ddcecee4e6937da97e2e2d9e8269f8d` |
