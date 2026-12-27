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

## Results on 27 December 2026

**The original potential first passes on both meshes at 5 pc in this
ladder.** At 10 pc the irregular mesh gives 11.07% vector error, above
the 10% limit, even though its fitted peak is within 1%. In the radial
gauge the same mesh gives 5.84% at 10 pc. Neither representation passes
at 20 pc. At 1.25 pc all four cases give vector errors below 0.23%.
The two sampled analytic fields agree exactly within each geometry and
spacing pair. The alternative gauge changes the reconstruction error
without changing the intended continuum field.

<!-- replay: python3 patch_report.py -->
| Mesh | pc | Potential | Peak (μG) | Vector L1 | Energy ratio | Gradient L1 | Face L1 | Local screen |
|:---|---:|:---|---:|---:|---:|---:|---:|:---|
| regular | 40 | vertical | 0.164752 | 1.085 | 1.5108 | 0.116 | 0.116 | FAIL |
| regular | 40 | radial | 0.0782554 | 0.367 | 0.71551 | 0.0142 | 0.0142 | FAIL |
| regular | 20 | vertical | 0.103499 | 0.2706 | 0.89073 | 0.0559 | 0.0559 | FAIL |
| regular | 20 | radial | 0.0966442 | 0.1672 | 0.87686 | 0.00355 | 0.00355 | FAIL |
| regular | 10 | vertical | 0.099806 | 0.08986 | 0.98837 | 0.0185 | 0.0185 | pass |
| regular | 10 | radial | 0.0994134 | 0.04719 | 0.96325 | 0.0012 | 0.0012 | pass |
| regular | 5 | vertical | 0.0999458 | 0.02162 | 0.99433 | 0.00432 | 0.00432 | pass |
| regular | 5 | radial | 0.0998672 | 0.01347 | 0.98949 | 0.000333 | 0.000333 | pass |
| regular | 2.5 | vertical | 0.0999833 | 0.004684 | 0.99843 | 0.00134 | 0.00134 | pass |
| regular | 2.5 | radial | 0.0999675 | 0.003442 | 0.99728 | 9.57e-05 | 9.57e-05 | pass |
| regular | 1.25 | vertical | 0.0999882 | 0.001649 | 0.99946 | 0.000374 | 0.000374 | pass |
| regular | 1.25 | radial | 0.0999897 | 0.001005 | 0.99923 | 2.54e-05 | 2.54e-05 | pass |
| jitter | 40 | vertical | 0.139084 | 0.7302 | 0.89243 | 0.302 | 0.29 | FAIL |
| jitter | 40 | radial | 0.0756261 | 0.4193 | 0.68986 | 0.014 | 0.0216 | FAIL |
| jitter | 20 | vertical | 0.115763 | 0.3197 | 0.87272 | 0.15 | 0.146 | FAIL |
| jitter | 20 | radial | 0.0964083 | 0.1969 | 0.85479 | 0.00575 | 0.0112 | FAIL |
| jitter | 10 | vertical | 0.0998336 | 0.1107 | 0.94853 | 0.0488 | 0.0487 | FAIL |
| jitter | 10 | radial | 0.099322 | 0.05844 | 0.95462 | 0.00203 | 0.00561 | pass |
| jitter | 5 | vertical | 0.0998403 | 0.03157 | 0.9876 | 0.0135 | 0.0133 | pass |
| jitter | 5 | radial | 0.0998447 | 0.0163 | 0.98732 | 0.000683 | 0.00235 | pass |
| jitter | 2.5 | vertical | 0.0999643 | 0.008272 | 0.99662 | 0.00387 | 0.00388 | pass |
| jitter | 2.5 | radial | 0.0999602 | 0.004179 | 0.9967 | 0.000181 | 0.00108 | pass |
| jitter | 1.25 | vertical | 0.0999917 | 0.00224 | 0.99904 | 0.00101 | 0.00115 | pass |
| jitter | 1.25 | radial | 0.0999908 | 0.001055 | 0.99917 | 4.77e-05 | 0.000566 | pass |

### What this means for the two galaxies

The full support at the peak is 2H√(1−1/√3) = 162.53 pc. The original
5× mesh provides a median of 1.33 cell lengths across the support in
the peak annulus. At the maximum itself this corresponds to roughly
122 pc per cell. The two successful local examples at 5 and 10 pc
sample 32.5 and 16.3 cell lengths respectively. No spacing between
rungs has been tested. There is only one perturbation pattern, and the
sampled horizontal area shrinks with spacing. Neither patch models
the full distribution of cell aspect ratios or the outer gas.

For scale, the volume of the ellipsoid inside radii r₁ to r₂ equals
4π H R²/3 times the difference of (1−r²/R²)^(3/2) at the two radii.
The 6.6–7.1 kpc annulus alone contains 3.485 kpc³ of support.
Filling that volume uniformly with (5 pc)³ cells would take about
27.9 million gas cells. At 10 pc it would take about 3.48 million.
These are geometric cost illustrations, not estimates of the minimum
cell count for an adaptive method. The matched galaxies have 227,521
gas cells each including the atmosphere. Changing only the number of
collisionless particles cannot repair under-sampling by the gas.

The radial potential has vertical tails. Its local improvement does not
supply a whole-domain gauge or allow the registered wall conditions to be
omitted. A revised gas distribution would need a matched hydrodynamic
comparison, an atmosphere check and a fresh full-mesh decision. No
initial condition, physical threshold or production run changed here.

### Records

The source is `4d4485b93904b4eb2fde57f6bb5736c1c8be8aca`. Eleven
[separate REANA controls](patch/controls.json) passed before submission.
The release example has SHA-256
`d7911c435b95b37a73164cfe570fabea04203e2f56b9c5634f1874f850dad099`.
The [logs and receipts](patch/) use the workflow suffix
`MESH-POTENTIAL-SPACING`, with a decimal point encoded as p.
Each REANA name is `oc3-magpatch4d4485b-SUFFIX.1`. Every measurement
completed with status zero. The [reducer](patch_report.py) applies the
predeclared physical limits separately. The patch measurements include
the maximum and integrated independent divergence of each analytic and
fitted field. The table shows the fitted integrated values.
