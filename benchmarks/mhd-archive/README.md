# What the archived MHD and gravity runs can measure

This is a post hoc comparison for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9)
and [#15](https://github.com/arm2arm/openmhd-rs-/issues/15). It uses the original
binary64 data at the precision saved. No solver ran for this reduction and no
acceptance limit or historical verdict changes. Neither issue is complete.

## Replay

From the repository root, with Python 3.9 or later and NumPy, run

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 benchmarks/mhd-archive/reduce.py
```

[Input hashes](inputs.json) pin the 16 files, including both gravity controls.
[Measurements](measurements.json) contain the full reduction, made with Python
3.9.6 and NumPy 2.0.2. All six [unit and replay checks](test_reduce.py)
[passed on REANA](rows/mhda26.json) in separate workflows with one CPU
and 1 GiB each. Stage this directory and the paths in the input
manifest relative to the repository root.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -m unittest discover -s benchmarks/mhd-archive -p 'test_*.py' -v
```

The replay checks the hashes and compares floating-point output with allowance
for library rounding. The measurements have no physical pass/fail thresholds.

## #9 · What differs on the blast and vortex midplanes?

The [C03 fixtures](../m2/c03/README.md) trace the blast and 3D Orszag–Tang
initial conditions to paper sections 6.7 and 6.10. They use ideal MHD in a
periodic unit cube, γ = 5/3 and μ₀ = 1. The [Drift recovery](../m2/c03/RECOVERY.md#drift-28-case-review)
at `bdeda42e1f` covered 28 cases with regular Cartesian Voronoi generators,
projected initial fields and global timesteps. It includes fixed and rigid
motion, eight uniform-boost pairs at 16³, four advection ladders and the
[endpoint checks](../../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
of budgets, positivity, spectra and three divergence estimators. Those
estimators use the trace of the cell least-squares fit, the arithmetic
face sum, and the sum of limited reconstructed face traces. Their normalized
RMS values are finite and nonzero. The [original failures](../m2/c03/RESULTS.md)
remain on record.

The [archived planes](../../docs/images/c03_recovery_20261212/drift/planes.npz)
come from a [laboratory-frame remap](../m2/c03/recovery/plot_comparison.py)
of the fixed and rigid-rest 64³ endpoints and a restriction of the independent
Athena++ constrained-transport (CT) 128³ reference to 64³. Each plane averages
the two central layers. These additional measurements use that display grid.
The frozen field comparisons use 16³ volume data.

### Blast at t = 0.02

The [x–z slice](../../docs/images/c03_recovery_20261212/drift/blast.png) at
y = 1/2 resolves compression around the initial sphere. Measure the outer
density contour as a proxy for the shape of the front. From the box centre,
sample 360 rays one degree apart, using bilinear interpolation of the density
at intervals of 1/8 cell out to the inscribed circle of cell centres. Linearly
interpolate a descending crossing along each ray. Require one such crossing
per ray and the density below the level at the outer edge. Average the two
radii along the imposed (1,0,1) field and the two perpendicular radii. All
distances below are in box lengths.

| Density 1.05 | Parallel radius | Perpendicular radius | Mean absolute radius difference vs CT | Largest difference vs CT |
| --- | ---: | ---: | ---: | ---: |
| CT | 0.28840 | 0.36808 | — | — |
| Fixed | 0.28950 | 0.36879 | 0.00194 | 0.00471 |
| Rigid | 0.29095 | 0.36883 | 0.00241 | 0.00752 |

At density 1.025 the mean differences grow to 0.00392 and 0.00457. At
1.075 only 336 CT rays and 328 rays on each Voronoi mesh have a unique
crossing. No full-angle comparison is reported there. These exploratory
levels illustrate sensitivity to how the front is defined. Interpolation
below the cell width of 1/64 cannot establish the physical shock location
to that precision or give a three-dimensional shock surface.

### Orszag–Tang at t = 1

On the [x–y slice](../../docs/images/c03_recovery_20261212/drift/vortex.png)
at z = 1/2, divide the sum of absolute differences by the sum of absolute CT
values for that field, including for the mesh-to-mesh comparison.

| Field | Fixed vs CT | Rigid vs CT | Rigid vs fixed |
| --- | ---: | ---: | ---: |
| Density | 5.07% | 6.25% | 3.38% |
| Magnetic field x | 16.16% | 23.61% | 12.50% |
| Momentum density x | 23.75% | 34.31% | 18.22% |

The largest relative difference in these three fields is in x momentum. The
two Voronoi runs also differ in how the endpoint is remapped. This comparison
cannot isolate transport error from remap error.

### Comparison with the published images

The [recovered energy maps](paper-planes/README.md) use the complete
cell states. They reproduce all 18 previously displayed planes exactly,
including the independent CT control. Squaring the saved *x* component
alone would miss the other two components and the variance within the
averaged layers. Both magnetic and kinetic energies are evaluated
before projection.

**Blast.** [Springel, Mayer & Pakmor, Figure 12](https://arxiv.org/pdf/2609.35989v1#page=25)
uses a moving mesh initialized with 256³ cells. Our [64³ maps](paper-planes/blast.png)
also show two opposing density caps and a high-pressure region elongated
from lower left to upper right along the initial field. Magnetic energy
is depleted along this axis and enhanced on either side. The thinner
rim and the two small central features in the published magnetic energy
panel are much less distinct here. The [logarithmic view](paper-planes/blast-log.png)
separates the faint outer kinetic arcs from the two high-energy caps.
The ratio of absolute differences to the CT sum is below 0.47% for
magnetic energy on both meshes, but reaches 12.10% for kinetic energy.

**Vortex.** [Figure 16](https://arxiv.org/pdf/2609.35989v1#page=27)
plots magnetic energy through the midplane at 256³. Read the colour
legends separately. High energies are blue in the paper and yellow
in our [logarithmic maps](paper-planes/vortex-log.png). Both show
two broad arms of strong field and narrow diagonal low-energy bands
near the centre. The paper resolves curled ends and fine structure
on the outer bands that are blurred or missing at 64³. The central
bands change between the two [mesh motions](paper-planes/vortex.png).
The magnetic energy differences from CT are 15.70% fixed and 20.47%
rigid, larger than the corresponding density differences.

The numerical map differences above are against the independent CT
reference. We have no native AREPO fields at these pixels. The
fourfold difference in linear resolution, the finite slab thickness,
the laboratory remap and the motion law all affect these visual
comparisons. For the advection problem, the [inclined tube](../m2/inclined-tube/PROTOCOL.md)
uses the published geometry. The [readings from Figure 15](../m2/inclined-tube/FIGURE15.md)
are independent of the earlier engineering sphere and tube. General
deforming motion with shocks and matched-resolution comparisons
remain open.

## #15 · What can we infer about compression, angular momentum and outflow?

The three data sets answer different parts of the question. Their units,
fields, meshes and clocks differ. Combining their diagnostics cannot validate
a rotating magnetized cloud.

### Magnetized gravity-on and gravity-off pair

The [8³ periodic blob](../gravity/gas-blob/MAGNETIC.md) uses γ = 5/3,
μ₀ = 1, G = 1, a unit cube and a uniform guide field **B₀** = (0,0,1/8).
Particle-mesh gravity omits the zero mode and uses matched cloud-in-cell
weights. Half-kicks on either side of the MHD step change momentum and
apply the kinetic energy difference at fixed mass. The matched control
omits the kicks. The [original registration](../gravity/gas-blob/README.md)
links the analytic periodic force test, work checks and zero-field controls.

At t = 1/8, let *s* be the endpoint RMS of **B** − **B₀** divided by |**B₀**|
and *d* the maximum relative vector mean drift through all stages. Expanding
the mean square gives a fractional magnetic-energy change in
[ *s*² − 2*d*, *s*² + 2*d* ]. This uses the equal cell volumes and
[archived diagnostic definitions](../../crates/cosmology/examples/gas-blob.rs).
With gravity the increase is **0.0150744%**, with a cross-term bound of
7.33 × 10⁻¹⁵ in fractional units. The control is consistent with zero.
The algebraic ranges use the printed numbers and exclude summation and
rounding uncertainty. They describe only whole-box energy.

### Adaptive magnetized slab

The [periodic slab](../m4/magnetic-collapse/PROTOCOL.md) collapses along x
with a transverse field. Its [cell-average reference and L1 errors](../../crates/cosmology/examples/jeans-refinement.rs)
use `B* = B₀ ρ*/ρ₀`. Write ‖·‖ for the sum of cell volumes times the
absolute scalar or Euclidean vector norm. For normalized endpoint errors
*e*ρ and *e*B, the triangle and reverse triangle inequalities give

```text
|eB − eρ| ≤ ‖B − B₀ ρ/ρ₀‖ / ‖B* − B₀‖ ≤ eB + eρ .
```

In the 32³ adaptive flow run, the flux-freezing defect lies between **0.0835%
and 2.5533%** of the reference magnetic wave, to the precision of the logged
errors. Over all 321 budget rows the maximum relative mass drift is
1.688 × 10⁻¹⁴ and the maximum component of momentum drift divided by initial
mass is 2.109 × 10⁻¹⁴ in code velocity units. The logged peak density 3.279411
belongs to the Lagrangian reference. The numerical peak field cannot be
recovered from these norms. The higher-contrast positivity failures and the
unqualified streaming cases in the protocol remain.

### Unmagnetized moving cloud

The [one-free-fall-time HLLD pair](../gravity/gas-blob-moving-100/ONE_TFF.md)
saves 25 snapshots of 100 rectangular moving cells in a periodic cube. The
cloud starts at rest, with no field or rotation. The [initial state](../gravity/gas-blob-moving-100/README.md)
uses γ = 7/5, 1000 K, no cooling and G = M_cloud = R_cloud = 1.
Both original half-time density failures remain in the [archive](../gravity/gas-blob-moving-100/ARCHIVE.md).

For each snapshot compute Σ **r** × m**v** from the saved centroid offsets
about the fixed box centre, including ambient gas. The largest norm is
2.39 × 10⁻¹⁷ with gravity and 5.90 × 10⁻¹⁸ without, in code angular momentum
units. The initial value is zero. Symmetry permits strong cancellation and
angular momentum about a chosen origin need not be conserved across periodic
seams. This measures neither rotational support nor magnetic braking.

For two of the registered fixed cubes, intersect each cell with the volume
and its six faces. With piecewise constant cell averages, sum ρ times the
overlap volume for mass, and separately integrate the positive and negative
parts of ρ **v** · **n** over the face patches. Use the trapezoidal rule in
time. Report positive inward and outward amounts in initial cloud masses,
including ambient gas. The residual is ΔM − inward + outward.

| Gravity | Cube half-width | ΔM | Inward estimate | Outward estimate | Residual |
| --- | ---: | ---: | ---: | ---: | ---: |
| On | 0.5 | −0.06732 | 0.22793 | 0 | −0.29524 |
| Off | 0.5 | −0.21995 | 0 | 0.08808 | −0.13186 |
| On | 1 | −0.19726 | 0.00001 | 0.00688 | −0.19039 |
| Off | 1 | −0.26352 | 0 | 0.02547 | −0.23806 |

**These reconstructed fluxes fail to account for the mass changes.** Even
the sign disagrees for the inner cube with gravity. Cell averages at 25
times omit the conservative numerical fluxes and subcell structure. The
residual measures the inadequacy of this reconstruction and cannot diagnose
a solver conservation failure. No outflow rate or ejected mass is established.

**Remaining work for #15.** Specify the rotating magnetized cloud, external
medium, thermal model, boundary physics and matched gravity-off reference.
Archive centroid positions, momenta, magnetic energies, boundary torques and
time-integrated signed mass and angular momentum fluxes through specified
surfaces. Demonstrate mass closure and convergence before interpreting
outward transport as a wind. The archived magnetic cases have no such
surface records and the one-dimensional slab cannot launch a bipolar wind.


### Later fixed-surface measurements

The [conservative ledgers](../gravity/blob-surface/RESULTS.md) now
provide the missing surface terms for the periodic magnetic blob,
including the two rotation senses. The moving unmagnetized cloud above
has a different medium and thermal history. Its inferred flux mismatch
remains on record.
