# What produces the kinematic term?

Registered after the [first reduction](rows/provenance.json), before
the following secondary measurement, 30 December 2026 UTC. The first
comparison shows a large difference between binding-gradient kick work
and the translation of gas centroids. Separate the contribution of
Voronoi plane motion from clock weights and fluid velocity changes.
Retain the [original protocol](PROTOCOL.md) and its measured outcomes.

On the same four traces calculate each generator plane's x velocity w
by volume averaging the opening post-kick velocities vx + K₀ gx.
With no Lloyd iterations, a face speed is the mean of adjacent
generator speeds. Hence the centroid speed c and width rate s are

    cᵢ = (wᵢ₋₁ + 2 wᵢ + wᵢ₊₁)/4
    sᵢ = (wᵢ₊₁ − wᵢ₋₁)/2.

For a point use its opening post-kick speed for both w and c.
Check the observed displacements D c and width changes D s to 1e−14
absolute, with D the drift. Check the ratio of first Fourier mode
amplitudes of measured centroid velocity to generator velocity against
cos²(π/n) within 1e−10. Report all mismatches. Reuse the two binding
gradients on archived states. For H = m gB and J = mean(a,b) D / 2,
sum the following signed contributions at the two boundaries.

    clock           Σ H (K − J) qmid
    fluid change    Σ H J (qmid − w)
    plane motion    Σ H J (w − c)

Require agreement with the previous kinematic term to 1e−14.
Check both gas self and cross, retaining the point contributions.
No altered mesh, evolution, work source or claim of physical closure.
Use the same REANA settings. Require two new concurrent manufactured
controls (uniform boost, harmonic response and inferred width) before
the four concurrent reductions. Two planar solves per comparison.
