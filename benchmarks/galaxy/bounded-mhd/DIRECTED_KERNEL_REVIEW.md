# Independent review of the directed QR arithmetic

27 December 2026 UTC. I inspected `5537a0397ee5b76190efd238cf6a25a68878cacf`
against [the registration](DIRECTED_KERNEL.md) at
`90b66b73fa6c224089c6894460c333d8a6a7741b`, the [weighted review](WEIGHTED_KERNEL_REVIEW.md),
the frozen fit data and [O2a–O2b](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#711-numerical-qr-policy-without-changing-the-exact-map-o2a).
Source and archived records only. I ran no project code, builds or workflows.

**Lift the `thin_map` hold. All 19 isolated controls may proceed after
matching immutable preflight.** I found no kernel or test change needed
for this run. Use one locked Linux release `moving-mesh --lib` executable
on the registered image. Pin source, executable digest and exact inventory.
Run one concurrent workflow per name with one CPU, one thread and 4 GiB.

| Module under `three_d::bounded` | Exact names |
| --- | --- |
| `qr::tests` | `identity_and_completion`, `tiny`, `condition`, `rank_ratio`, `scaled_fit`, `repivot`, `zero_scale_and_rank`, `decision_edges`, `unsupported_inputs` |
| `design::tests` | `quotient_rounding`, `scalar_map`, `vector_map`, `interior_map`, `deficient_map`, `thin_map` |
| `qr::tests` additions | `grid_rounding`, `directed_roots`, `separate_hulls`, `signed_interval_products` |

The [previous receipts](records/serial/weighted.json) show 14 separate
passes on `6c5f361a`, all with the preflighted binary SHA-256
`d0b32b5878552366e041e1b6b0224af3b28d9deb978be98a9bf58475d860bd59`.
The largest of the three printed errors was
7.32053306862212594 × 10⁻¹⁶ for the interior. The old inventory included
`thin_map`, but it had no run. Repeat all 14 on the changed binary.

**Receipt handling.** At the reviewed commit [serial_controls.py](serial_controls.py#L58-L108)
still needs the directed stage binding and a parser for `thin-map`.
The generic success branch requires bare `ok` and would reject a good
uncaptured log with `rho_last` and `kappa_lower`. Require both finite
ratio endpoints in order, 0 < lo ≤ hi < 10⁻¹⁰, finite κ lower > 10⁸ and
the final `ok`. Preserve the three maximum errors and any failures.
Keep the old exclusion confined to the weighted archive.

## Arithmetic and the previous hold

* [Endpoints](../../../crates/moving-mesh/src/three_d/bounded/qr/directed.rs#L18-L106)
  represent signed 16-word little-endian magnitudes in units U = 2⁻²⁸⁸.
  Euclidean division handles negative bit offsets. The two fragments
  from adjacent words occupy disjoint bits. Any discarded nonzero low
  fragment increments the magnitude for positive ceilings and negative
  floors only. Zero is canonical. High fragments and a final carry past
  the last word reject. Binary64 conversion compares the nearest value
  back to the exact endpoint and steps only in the required direction.
* [Operations](../../../crates/moving-mesh/src/three_d/bounded/qr/directed.rs#L108-L243)
  add corresponding endpoints, negate in reverse order and take extrema
  of all four exact products. Squaring a spanning interval starts at zero.
  The monotone bit search compares exact squares or divisor products.
  Equality gives a singleton. Otherwise it checks strict inequality at
  both adjacent grid points. Reciprocal reverses endpoints and requires
  a positive lower bound. Arithmetic failures become unresolved.
* [Paired values](../../../crates/moving-mesh/src/three_d/bounded/qr/number.rs)
  keep the exact midpoint and parity test for rational scores. The proof
  uses the exact quotient on equality or encloses the numerator and
  multiplies by the directed reciprocal for thirds. Only the proof
  endpoints enter subsequent interval operations. A zero score with
  nonzero proof survives the zero shortcuts. Division checks the
  divisor's full hull even for a zero numerator. Both the divisor score
  and its proof lower bound must be positive.
* The score order for weights, scaled tail norms, pivot ties, reflector
  signs, ordered dots, backward solves and column-major Frobenius scans
  is unchanged. The proof sums directed squares for norms. Both reported
  ρ and κ hulls enter the unchanged ambiguity, ratio, condition decision
  in that order. Rejected factors cannot furnish a map.

The former first-reflection argument relied on feeding binary64 endpoint
padding back into each later product. That step is gone. For the archived
`support-thin-phi` first attempt, R₀₀ = 1 on the score path and the last
ρ spans about 1.37 × 10⁻¹⁷ to 4.86 × 10⁻¹⁷. The corresponding squared
scale is well above U. The [revised test](../../../crates/moving-mesh/src/three_d/bounded/design/tests.rs#L447-L469)
requires exact rank ten, a completed reduced rejection, permutation
(0,2,1,7,6,5,3,9,4,8), positive last diagonal and ratio lower bounds,
ratio upper below the limit, κ lower above its limit and `RankRatio`.
An unresolved result still fails. Actual enclosure widths remain to
be measured.

The [four additions](../../../crates/moving-mesh/src/three_d/bounded/qr/tests.rs#L246-L333)
check signed units and half-units, 2⁻²⁵⁶ + U/2, overflow at 2²²⁴,
adjacency for √2 and 1/3, and exact √4 and 1/8. The cancellation
case retains 2⁻⁶⁰ while reporting [0, 2⁻⁶⁰] and refusing division.
The signed product and quotient targets are [−12,15] and [−1,3/2].

## Limits for later proofs

The largest magnitude is 2²²⁴ − U. Squaring 2¹¹² or taking the reciprocal
of 2⁻²²⁴ already exceeds it. Small squares may have lower bound zero.
Retain rejection on range loss. Future edge cases should exercise a carry
through all-ones limbs, negative overflow and reciprocal overflow.

The raw grid endpoints alone cannot satisfy every [frozen proof check](fit-comparison/enclosures.py#L34-L59).
For example, the identity column norm is exactly [1,1] here, while
[the decimal replay](fit/audit.py#L68-L80) steps outward even for √1.
Before export, preserve the signed integer endpoints, enclose the
independent replay at each checkpoint and propagate the full submitted
widths. Keep the score hulls separate from that propagation. This
review grants no export, full B-FIT or physical qualification.
