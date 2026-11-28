# Time-integrated area of a transient Voronoi face

The original 69-site S20 experiment certifies when the face between sites D and E exists. The next geometric observable is its exposure, the physical-time integral of its positive area. This makes an event that is short compared with the outer timestep measurable even when the face is absent at both ends. The full moving-MHD event experiment uses this reference to check how much of the transient face its physical timesteps captured. [Original event and certified input family](README.md)

## Independent enclosure

Recheck every original binary64 input and its presence certificate. In normalized time s, write the quadratic sphere predicate as F(s) = Fmin + a(s−m)². Its exact roots are m ± w, where w² = −Fmin/a. Put z = (s−m)/w. The physical triangle area from its three plane intercepts gives

    Jarea = Δt w Fmin² /(8 |det G|) ∫₋₁¹ (1−z²)² q(m+wz) dz,
    q(s) = |E(s)−D| / (α₁(s) α₂(s) α₃(s)).

The cone coordinates αᵢ are positive affine functions on the whole event. Outside this interval the certified face area is zero. The root radius uses outward square-root bounds with 384 fractional bits. The area at the event centre is independently recomputed from the cross product of the three retained triangle vertices. Its enclosure must intersect the determinant formula.

On each of 32, 64 and 128 equal subdivisions of z, integrate the linear interpolant of q against the quartic weight **exactly**. The antiderivatives of the weight and its first moment give two positive endpoint weights. Bound interpolation error by h² sup|d²q/dz²|/8 times the weight integral. For N = |E−D| use |N′| ≤ |v| and |N″| ≤ |v|²/Nmin in normalized time. For H = 1/∏α use |H′| ≤ Hmax Σrᵢ and |H″| ≤ Hmax[(Σrᵢ)²+Σrᵢ²], with rᵢ = |αᵢ′|/min αᵢ. Multiply the product-rule bound for |(NH)″| by the upper bound on w². Each quadrature bin is rounded outward before summation. No floating-point quadrature enters the integral.

Before execution, require a positive lower bound, intersecting and tightening enclosures, a finest interval width at most 0.1% of the positive lower bound, and uncertainty from the root brackets alone at most 0.01%. The root contribution includes both the interval measure and the change of q’s argument. Retain all three original brackets. These tolerances come from E2a and E5 of [the moving-stage specification](../../../docs/galaxy/MOVING_MHD_STAGE_SPEC.md#9-operational-limited-topologyexchange-controller).

Run an import-only preflight, five independently selected mathematical controls and a calibration at depth 28 on the short periodic path. Then acquire each of the remaining original domain/depth/shift/permutation cases in its own 1-CPU, 4-GiB REANA workflow. Pin each original input and certificate, and use the original normalized and physical time units separately. Gas and induction flux quadrature, the full surface ledger, and the candidate’s accepted stage coverage are separate measurements.
