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

## Measured exposure

All 108 independent REANA cases enclosed a positive integral of the D–E face area. The integration covered three perturbation depths, three event-centre offsets, six permutations of the axes, and both time and boundary settings. The widest certified interval had relative width 1.91e-06, below the registered 0.001 limit. The contribution from root uncertainty was at most 8.94e-92 of the corresponding positive lower bound. A separate workflow verified the full family, and the published archives replayed to the same summary. [Original workflow identities and rational enclosures](../../../tests/reference/m2_transient_face_area/index.json) · [Independent joint reduction](../../../tests/reference/m2_transient_face_area/reduction.json).

| Input perturbation | Bounded, Δt = 1 | Periodic, Δt = 0.1 |
| --- | ---: | ---: |
| 2⁻⁹ | 5.6509681e-10 | 5.6509681e-11 |
| 2⁻¹⁶ | 3.0488153e-15 | 3.0488153e-16 |
| 2⁻²⁸ | 2.8394350e-24 | 2.8394350e-25 |

These are interval midpoints in code area × time for the unshifted path with the original axis ordering. At each depth and shift, all six coordinate permutations gave identical rational exposure bounds. Across the two consecutive depth ratios, the observed dependence on ε had exponents 2.49998–2.50000. The computation measures how rapidly the area and lifetime of this particular face shrink together. [Complete family summary](../../../tests/reference/m2_transient_face_area/family.json).

![Three actual clipped triangular faces during contact, followed by time-integrated area across all three perturbation depths](../../../tests/reference/m2_transient_face_area/face-area.png)

The upper panels show the retained triangle vertices at one-quarter, one-half and three-quarters of the bounded event with ε = 2⁻⁹ on one common spatial scale and viewing angle. The face has zero area at both contacts. The points in the lower panel show the two physical timestep choices. Their enclosure widths are smaller than the markers.

Five independent mathematical and provenance tests and the initial short periodic calibration all passed. Each physical workflow requested one CPU and 4 GiB. This supplies the reference for the 1% candidate area comparison. The corresponding moving-solver stage samples and the resolved mass and induction fluxes are the next event measurements. [Raw inputs, enclosures, and execution records](../../../tests/reference/m2_transient_face_area/evidence.tar.gz).

One initial start request lost its connection. REANA retained the workflow in its created state with no jobs. All eight original input files matched byte for byte before starting that original UUID once. Its completed area measurement is included in the 108 cases. [Original request, input checks, start and terminal receipt](../../../tests/reference/m2_transient_face_area/start-recovery.json).

To replay the two original archives and render the figure, run

```sh
python3 benchmarks/m2/events/review_area.py tests/reference/m2_transient_face_area tests/reference/m2_transient_face /tmp/face-area-family.json
python3 benchmarks/m2/events/plot_area.py tests/reference/m2_transient_face_area tests/reference/m2_transient_face /tmp/face-area.png
```

The subsequent periodic reference integrates the prescribed density and moving-face velocity across these polygons. [Measured mass and transport direction](MASS.md#measured-mass-transport).
