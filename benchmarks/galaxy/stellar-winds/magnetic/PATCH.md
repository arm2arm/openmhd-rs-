# A local resolution ladder through the toroidal maximum

Registered 27 December 2026 after the [full-mesh rejection](RESOLUTION.md)
and before the local runs. This diagnoses the cause of the error at
frame zero. It cannot change the whole-galaxy verdict.

Use R = 9 kpc, H = 125 pc and a 0.1 μG toroidal peak. Centre the
computational patch at (R / 3^(1/4), 0, 0) in physical disc coordinates.
Construct fixed Voronoi meshes on a regular lattice and on the same
lattice with independent deterministic perturbations of up to 0.1 cell
per axis. Use 40, 20, 10, 5, 2.5 and 1.25 pc spacing. Use 16 sites in
each horizontal direction and enough even vertical layers to cover
±150 pc and at least six more layers on either side. Use the actual
volume centroids. Score the central four nominal spacings in each
horizontal direction and |z| ≤ 150 pc, including zero-field samples.
Evaluate the numerical curl also on the immediate neighbours needed by
the divergence stencils. Reject any failed fit. No boundary value, gas
force, pressure or velocity is inferred from this artificial patch.

Compare two representations of exactly the same continuum field.

* Vertical uses the registered compact A_z.
* Radial uses χ = −∫₀ᶻ A_z(x,y,u) du. Thus A + ∇χ has components
  (∫₀ᶻ B_y du, −∫₀ᶻ B_x du, 0). Integrate to the edge of the seed at
  most, with composite Gauss quadrature. Require centred differences of
  this potential to recover the field within 10⁻⁷ of the peak, including
  off-axis samples and exterior points. This gauge has nonzero potential
  above and below the disc. Use it only as a local diagnostic.

Use the same double precision interior curl, vector L1, integrated energy
ratio and independent divergence norms as in the full test, restricted to
the core. Report analytic and fitted peaks against the requested peak.
Flag a local failure for a fitted peak off by more than 1%, vector L1
above 0.1, energy ratio outside [0.9,1.1] or either fitted integrated
divergence above 0.1. Report both mesh families separately. This is a
necessary local screen only. The gas distribution in the galaxy is
different and the atmosphere and real mesh still require their own tests.

Run the controls first and then one separate REANA workflow per spacing,
geometry and gauge, using one CPU, one Rayon thread, 4 GiB and single
threaded native libraries. Replay with the release example
`wind-disc magnetic-patch {regular|jitter} {vertical|radial} SPACING_PC`.
No evolution or implicit refinement of either 5× galaxy is authorized by
this ladder.
