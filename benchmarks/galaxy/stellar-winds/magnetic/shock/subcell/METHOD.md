# How the local two-shock reconstruction works

The reconstruction is confined to the test build. It estimates
a **symmetric** impact of two uniform ideal gases and tracks it
over the first gas steps. In this model the pressure, density
and incoming speed in the contact frame agree on both sides.
There is one velocity jump direction. There is no magnetic force,
tangential shear model, general contact or rarefaction fan here.
The [registered controls](PROTOCOL.md) retain the old solver and
its failures.

## Detect and transport the initial impact

The [detector](../../../../../../crates/galaxy-sim/src/gas/planar/exchange/subcell.rs)
takes the actual opening primitives. Each pair of adjacent cells
must be converging, have a velocity jump larger than their mean
gas sound speed and agree in pressure and density to 10⁻⁸ relative.
Its unit velocity difference defines the normal n of the two shocks,
distinct from the Voronoi face normal m. Reorient n consistently by
its largest component. The midpoint velocity w of the two streams
advects the impact plane. The incident speed u in that frame is half
the velocity jump magnitude.

For upstream pressure p, density ρ and c² = γp/ρ, eliminate downstream
density and pressure in the mass, normal momentum and energy jump
conditions. The speed D of the incident flow in the shock frame solves

    D² − (γ + 1)u D/2 − c² = 0.
    D = b + √(b² + c²),    b = (γ + 1)u/4.
    s = D − u,    ρ★ = ρD/s,    p★ = p + ρDu,    v★ = w.

Each outgoing shock moves a distance s t relative to the impact
plane. The clock sums gas steps, adding the current step length for
the predicted mesh. The solver supplies the actual time increments.
No nominal shock distance, prescribed impact point or true wave
speed enters this calculation. The spherical search uses the nearest
periodic image of each initial detected face centroid after drift
by w t, within three local spacings of the queried face centroid.
The local spacing is the average of the cube roots of the two initial
volumes. Coherence requires normals, drift, propagation speed and
star pressure and density to agree to 10⁻⁸ in the model's units.
No support or incompatible detections give the native flux. This
prototype scans the detections and does not address distributed
storage or search.

**Area** estimates the present contact height by averaging the
advected face centroids along n with projected area weights a|n·m|.
**Margin** uses the midpoint between the maximum projection of
the advected initial incident gas centroids from the left and the
minimum projection from the right. An inverted bracket keeps the
native flux. The estimators use the same local stream data and
the same physical jump. Neither directly uses the gas in the
subsequently shocked cells. This makes them especially restrictive
for nonuniform flow.

## Clip and normalize the gas

The [geometry code](../../../../../../crates/galaxy-sim/src/gas/planar/exchange/subcell/geometry.rs)
uses the unsliced, oriented vertices of the real shared polygons.
It clips each polygon against the two planes with signed coordinates
−s t and +s t relative to the moving contact. Each of the three
pieces yields its area and first area moment. For a face exactly
on a wave plane use the interior trace. The implementation checks
the summed area and first moment against the native polygon.
The flux uses the actual moving-frame velocity at the area centroid
of each piece.

For the other two trials, use the Area plane on a local face stencil.
For each adjacent cell recover the three volume fractions fᵢ
by integrating the normal component of

    (I − n nᵀ)x / 2

over the clipped native faces of that cell, using its generator as
origin. The divergence is one. The additional cap surfaces parallel
to the shock have zero normal contribution. Periodic faces are
translated to the receiving cell's image with the opposite normal.
Roundoff-sized negative fractions are clipped at zero.

**Balanced** matches each cell's stage primitive state (ρ₀, v₀, p₀).
For the model pieces compute mean density R, mass-weighted velocity W,
volume-averaged pressure Q and relative kinetic energy density K.

    R = Σ fᵢ ρᵢ,        W = Σ fᵢ ρᵢ vᵢ / R
    Q = Σ fᵢ pᵢ,        K = Σ fᵢ ρᵢ |vᵢ − W|² / 2
    α = ρ₀/R,           β = [p₀ − (γ−1) α K] / Q
    ρᵢ′ = α ρᵢ,         vᵢ′ = vᵢ + v₀ − W,          pᵢ′ = β pᵢ

Reintegrating the profile gives the five live conserved densities
including total energy. This is a face-local fit. Fits on different
faces of one cell can have different inferred positions. A nonpositive
state prevents the substitution. **Mixed** keeps this adjustment only
where at least two fractions exceed 10⁻¹². It retains the native
limited face value on a pure side and the complete original flux if
both sides are pure.

## Shared conservative flux and diagnostic

The [measurement](../../../../../../crates/galaxy-sim/src/gas/planar/exchange/subcell/measure.rs)
evaluates both incident states in a single HLLC solve on each
nonempty piece. Sum its area-weighted rows for one face. Reversing
the two sides and normal must negate the mass, three momentum
components, energy and all tracer entries to the frozen tolerance.
The reverse solve is a check. Area and Margin retain each side's live
face tracer concentrations. The adjusted states use that cell's
stage concentrations.

The separate `true_cuts` diagnostic supplies the analytic patches
to the same local incident and star states. Its results cannot
trigger a live trial. Only scoring uses the analytic cuts, impact
position, axis, spacing or benchmark labels. The archive uses
the [same exact moving-face reference](../front/REPRODUCE.md).
The fixed-trajectory observer leaves every accepted step intact.
