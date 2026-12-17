# Numerical-method specification (draft)

> This is a **planning specification**, not a complete transcription of Springel, Mayer & Pakmor (2026). M0 must verify every paper-specific equation, term, sign, numerical operator, timestep stage and parameter using the **full text**, not only the abstract.

The M0 extraction is now in [PAPER_IMPLEMENTATION_SPEC.md](PAPER_IMPLEMENTATION_SPEC.md), with v1 PDF provenance, page/equation references, explicit discrete stencils, stage ordering and unresolved review findings. That document distinguishes published choices from our proposals and remains a review draft. The [Cartesian pilot](KINEMATIC_2D.md) covers prescribed planar transport. The [experimental coupled reference](COUPLED_2D.md) adds conservative MHD, periodic Voronoi cells and planar Az evolution, with an explicitly different method-of-lines integrator and fixed/rigidly translating geometry. Neither establishes reproduction of the full paper method.

See the [M0 acceptance record](M0_REVIEW.md) for the independent AI review and remaining M1 work. The [isolated gauge/cleaning audit](M0_OPERATOR_CHECKS.md) implements source kernels and measures the temporal order of a manufactured gauge mode; the general 2.5D implementation now reuses the cleaning stages and adds coupled face stencils. See the [paper-global-v2 implementation contract](VECTOR_POTENTIAL_REFERENCE.md), including the explicit auxiliary-origin amendment and unresolved nonuniform mean-field boost discrepancy.

The separately named [bulk-frame-v1 gauge comparator](M1_WAVE_LOOP_RESULTS.md) is an explicit gauge amendment, not a replacement for the default paper-global-v2. Its bounded mean-field and physical comparisons preserve failed and unexecuted gates.

The [moving-volume integrator](../benchmarks/m4/moving-bins/METHOD.md)
uses periodic, total-energy 3D MHD. It integrates swept volume and
oriented face area with the same signed transfer for both cells.
Individual clocks consume deferred contributions on their own
boundaries. The common-time induction solve, the Lloyd velocity cap
and the symmetric plane constraint are project choices. See the
[measured temporal orders and divergence](../benchmarks/m4/moving-bins/RESULTS.md#which-clocks-were-tested).

## Local clocks through a change of neighbours

The [topology experiment](../benchmarks/m4/topology-clocks/README.md)
starts at a synchronized boundary on a single periodic affine path.
`advance_resolving_events` selects it when the kinetic proof cannot
certify fixed vertex supports. Failures such as an image budget overrun
still propagate. The event solver constructs an independent set of
owner registers at each of the three refinement levels. It limits the
requested bins to a 2:1 neighbour ratio on the union of the initial mesh
and all certified contacts along the trajectory. The shortest nominal
step at level ℓ is H/2^ℓ. A guard may subdivide that step. Successive
slower owners close at powers of two times the nominal step.

At any knot the predicted gas integral is the committed integral plus
all pending exchanges. Each corrector contributes one trapezoidal
physical flux plus its swept-volume correction, scattered with opposite
signs to the persistent owners. A missing endpoint supplies zero area
and rate. The full face key includes the relative periodic image.
Only the old and predicted endpoint samples enter this quadrature.
Retiring the face leaves the accumulated cell balances intact.

For slow cells integrate the raw potential and cleaning scalar with
the owner's opening derivatives. At closure add half the owner step
times the difference between the closing predictor and opening
derivatives. Keep the screened induction correction on the common
geometry grid. This still requires every face evaluation at each guard.
The periodic metric curl uses distinct incoming and outgoing derivatives
at a Cartesian split. For a partially deformed mesh the quadratic metric
profile can also integrate [one-sided edge speeds](../benchmarks/m4/topology-clocks/README.md#polygonal-one-sided-derivatives)
on the actual polygons. Unrepresentable geometry, singular intersections
and failed area-vector closure still reject a trial.
Publish the finest solution only after comparison of the nested histories,
the native sweep gate and the caller's review. Restart and cell edits
remain at synchronized event boundaries.

## Single-generator edits

The [adaptive 3D profile](../benchmarks/m4/adaptation/README.md)
implements the [section 5.3 transfer](PAPER_IMPLEMENTATION_SPEC.md)
at common time boundaries. For a surviving cell i, write V⁺ for its
volume in the mesh with the extra site and V⁻ in the mesh without it.
All shared generator coordinates are identical, so V⁺ ≤ V⁻. On
insertion transfer the fraction (V⁻ − V⁺)/V⁻ of its old conserved
vector to the new site. On removal divide the retired vector in
proportion to the same volume differences. Recompute the cells before
each subsequent edit. A uniform gas state is preserved in exact
arithmetic. Differences between donor states cause mixing.

Use the new faces' area weights in a linear fit to old centroid
potentials at the neighbouring sites. The free intercept supplies
the new value. Shift a survivor by its old gradient applied to the
centroid displacement. Applying this same rule to the cleaning
scalar is a project choice. Rebuild curl and recover pressure at
fixed total gas energy. Reject a failed fit or nonpositive pressure
without committing any edits. See the [transfer and magnetic
measurements](../benchmarks/m4/adaptation/RESULTS.md).

## PM sampling across edits

The [retained-site comparison](../benchmarks/m4/adaptation/GRAVITY.md)
holds the positions of 64 gas quadrature sites fixed during each edit.
Let Wᵢⱼ ≥ 0 be the fraction of gas cell i's mass assigned to site j.
Each row sums to one. Transfer those fractions with the conserved
mass so that the site masses M = Wᵀm stay fixed under a pure remap.
Return the interpolated site accelerations with a = Wg. Then the gas
impulse per unit time is mᵀa = Mᵀg. The same potential and impulse
can therefore survive a change of gas cells, up to roundoff. This
says nothing about resolving structure finer than the PM sites.
Between edits the sites move and their masses can change. Test
mechanical work and total energy drift independently.

The optional [volume assignment](../benchmarks/m4/adaptation/volume/PLAN.md)
represents cell i by constant density mᵢ/Vᵢ. For each periodic CIC
basis function Nⱼ, its weight is the integral of Nⱼ over the actual
cell divided by Vᵢ. Evaluate the x antiderivative on outward faces
in the owner's periodic chart, cutting each polygon at all grid
planes. Integrate the resulting polynomial patches with the mapped
three by three Gauss rule. Bound the total candidate nodes before
integration. Check normalization and the first moment before folding
periodic images. Reject weights from an earlier geometry epoch.

With one row per carrier and one column per node, deposit gas and
particle masses by Wᵀ and gather the common spectral acceleration by
W. Retain the continuous gas self binding. Record the full mesh
potential energy and the particle diagonal separately. A uniform
receiver after remapping can change the deposited mass distribution
even when gas mass is exactly conserved. The spectral gather need
not be the position derivative of either mesh energy.

In the experimental [uniformly translating frame](../benchmarks/m4/adaptation/volume/grid/PLAN.md),
use the same origin s(t) = ut for every row of W. Integrate gas
weights and evaluate particle weights at x − s. For the post-edit
gas correction, subtract s(t) − s(t_fit) from the unwrapped centroid
displacement before interpolating the factors. Carry the original fit
until the next successful edit. Use laboratory momentum for kick work.
For constant u the frame adds no acceleration. This construction
requires a supplied velocity and a common gravity time.

The optional [work diagnostic](../benchmarks/m4/adaptation/volume/work/PLAN.md)
accumulates only committed transfers over each shared gravity interval.
Positive mass moves from the lower to the higher owner key. Positive
swept volume enlarges the lower owner. Retain the trajectory image of
each periodic contact. Evaluate both endpoint assignments on the same
mean nodal potential to separate work from mass transport and changes
of shape. Subtract each particle's own contribution before taking the
path derivative. The diagnostic makes no change to the kicks.

The [event transfer record](../benchmarks/m4/adaptation/volume/work/force/live/transfer/README.md)
uses only the accepted finest Heun correctors and their corrected
sweeps. At a certified contact a vanishing face can later return with
the same periodic key. Accumulate the two pieces and count both
transitions. Discard the private record if review or either force
fails. For mass F moving from i to j, the mass part of the potential
change is F (ψⱼ − ψᵢ), where ψ is the mean of the two assignment
rows applied to the mean nodal potential. The corresponding shape
part for cell i is its mean mass times the change of its assignment
row dotted with that same mean potential. A uniform gas of density ρ
moves mass −ρ S for oriented sweep S. Its summed shape term cancels
the swept mass term on a periodic box with exact volume integration.

### Reciprocal gas and particle forces on periodic cells

The opt-in [smooth-flow experiment](../benchmarks/m4/adaptation/volume/work/flux/README.md)
retains the spectral self forces and the ordinary kinetic energy change
in each kick. Let φᵢ be the cell average of the CIC-interpolated potential
due to the particles, S the area vector pointing from i to j and R the
mean of either the two cell values or two unlimited linear reconstructions
at the face centroid. Use the periodic image of the right cell in both
the fit and its evaluation. Define the gas acceleration by the identity

    Σ pᵢ · aᵢ = −Σ (R(p/V) · S) (φⱼ − φᵢ)

for arbitrary cell momenta p. Apply the transpose of R, including the
neighbors in each linear fit. For the particle reaction accumulate
−S R(m/V) on i and +S R(m/V) on j. Deposit these three signed cell
fields with the same volume weights, apply the symmetric scalar Poisson
kernel and gather at particle positions. Setting pᵢ = mᵢ times an
arbitrary common velocity proves cancellation of the cross impulse.
The implementation applies no bulk correction.

This identity concerns the interpolated laboratory momentum. The
mass flux accepted by the moving-face Riemann solver generally differs.
Use the midpoint momentum of each half kick for work, the endpoint
potential at that kick for the identity and the time-centered potential
for the actual mass transfer. Separate the potential time weighting,
sweep and changing assignment weights from the remaining flux difference.
Closing the force identity alone gives no bound on total energy drift.

### Sampling and subcycling in the periodic wave

In the [two-grid comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/PLAN.md)
the number of gas cells, force nodes and particles are independent
inputs to the force calculation. Keep the 8³ particle sample fixed
when comparing the two force grids. On the 16³ grid the initial
particle lattice populates only even nodes. The resulting copies of
the source spectrum affect the force and the work of moving the
faces. The [initial rate calculation](../benchmarks/m4/adaptation/volume/work/flux/refine/SAMPLING.md)
separates the fundamental mode from the kₓ = 7 contribution. It
assumes initial alignment with the nodes. Measure the subsequent
motion term from actual swept volumes and potentials.

For the opt-in `-sub2` cases the synchronized gravity interval h
contains two gas windows. Each lasts h/2. Alternate x layers have
gas caps h/2 and h/4. The CFL check still applies. The trial is
invalid if an intervening shorter window changes the requested
clock pattern. Keep both kicks on the original gravity clock.

### Pairwise gravity clocks at fixed scale factor

The [reciprocal block experiment](../benchmarks/m4/gravity-clocks/README.md) uses a synchronized
block of width H, maximum gravity bin D and finest interval
$h = H/2^D$. Gas and particle bins stay fixed until the block closes.
For target i and source j, use stride $s_{ij}=2^{D-\max(b_i,b_j)}$.
A pair contributes at boundary index $t$ exactly when $t$ is divisible by
$s_{ij}$. Multiply its acceleration by $s_{ij}$ before the h/2 kick. At an
interior boundary the preceding closing and next opening half
kicks share the same position-dependent field. Only an opening
kick precedes a particle drift. The gas advances its own local
finite-volume schedule between consecutive gravity boundaries.

For each populated source bin, deposit just those masses on the
periodic grid and gather with all target weights. All source bins
below the slowest active level use identical target multipliers
and can share a solve. This evaluates the linear PM sum without
forming a pair table. The periodic spectral derivative is skew
and deposition and gathering are transposes. Both ends of a
pair receive the same stride, so their impulses cancel to roundoff.
Changing particle positions or gas cell shapes can still change
the discrete energy. Check that change independently of kinetic
work. No tree correction, expansion or mid-block remap is included.

#### Holding a slow pair force until its next update

The [held-force comparison](../benchmarks/m4/gravity-clocks/held/README.md) is an opt-in project method.
The same source masks and target weights give a separate contribution
for each interaction level. Store the force on each target, including
its mass. Holding an acceleration instead would change the paired
impulse whenever gas crossed a face.

For an interaction sampled every $s$ fine intervals of duration $h$,
write $F_0$ and $F_1$ for successive force samples. Apply $F_0$ on
the first half kick and on all intervening fine boundaries. The last
half kick must supply the remainder of the trapezoidal impulse,

$$
\frac{sh}{2}(F_0 + F_1) - \left(s-\frac{1}{2}\right)h F_0
= \frac h2 \left[F_1+(s-1)(F_1-F_0)\right].
$$

At an interior sample, average this corrected closing force and the
next opening force $F_1$. Both half kicks then use
$F_1 + (s-1)(F_1-F_0)/2$. No mass, position or gas flux changes
between the halves. At a block end there is only one half kick,
so use the full correction. For $s=1$ the force is always fresh.

Apply opposite impulses at the two ends of each interaction. Divide
by the current mass when passing each force to the kick operator.
The first force in a block is fresh, so a synchronized restart
requires no force history. Discard history after a rejected trial.
These identities constrain the impulse for given samples. They do
not impose time reversibility or conservation of gravitational energy
on the evolving trajectory.

## Governing equations

Use ideal MHD in units with magnetic permeability `μ0=1`. For density `ρ`, velocity `v`, pressure `p`, magnetic field `B` and adiabatic index `γ`, the conserved fluid state is:

```text
U = (ρ, ρ v_x, ρ v_y, ρ v_z, E)
E = p/(γ−1) + 0.5 ρ |v|² + 0.5 |B|²
∂t U + ∇·F(U,B) = 0
B = B_mean + ∇×A
∇·B = 0    (continuum constraint)
```

A discrete implementation of `div(curl(A))` does not necessarily vanish for arbitrary irregular-cell operators. We must identify the exact discrete identity and report independent divergence diagnostics.

## Coupled algorithms

1. **Gas finite volume:** conservative mass/momentum/energy cell integrals; face-area fluxes in each moving face's rest frame; HLLD-style Riemann solver with positivity/fallback handling.
2. **Magnetic field:** pointwise vector potential `A` at geometric cell centres, evolved with gauge `psi = u dot A`, separate cleaning scalar `phi`, auxiliary smooth velocity `u`, and the paper's finite-difference/upwind terms. This is not a conservative finite-volume evolution of A.
3. **Field reconstruction:** compute `B` from a documented, conditioned discrete curl of `A`, adding any periodic mean/background field consistently.
4. **Geometry:** compute oriented faces, areas, volumes, centroids, mesh/face velocity and reconstruction stencils; update Voronoi topology when generating points move.
5. **Integration:** first implement the paper's globally synchronized endpoint-geometry stages, including generator-to-centroid velocity correction and its explicitly frozen second-stage cleaning source; verify temporal convergence. Later introduce power-of-two local timesteps.
6. **Adaptive changes:** conservative transfers for gas variables and carefully defined A/mean-flux handling when cells are inserted/removed.

## M0 equation-to-code traceability

Before numerical coding, record source equation/page and exact pseudocode for:

| Topic | Must specify |
|---|---|
| Vector-potential gauge | Complete `D_w A/Dt` evolution, gauge scalar `φ`, signs, any non-conservative terms |
| Smooth auxiliary velocity | Differentiability, interpolation/smoothing, periodic handling, spatial gradients |
| Discrete curl and divergence | Stencils, least-squares conditioning, discrete identities, cell/face reconstruction |
| Periodic mean magnetic flux | `B_mean`, background correction and gauge compatibility |
| Fluid solver | Moving-face flux transform, normal field, positivity and robust fallbacks |
| Energy coupling | Consistency of conservative total energy with reconstructed magnetic energy |
| Cleaning | Cleaning equations, wave speed/damping, CFL restrictions, boundary conditions |
| RK stage sequencing | Exact tessellation/field/flux/curl order per stage |
| Refinement & local steps | Transfer operators, deferred fluxes, stage synchronization |

## Unit/integration tests

- Uniform states and constant/linear vector potentials produce expected derivatives and zero-update limits.
- Analytic `A` fields have convergence-tested curls under mesh refinement.
- Equal-and-opposite shared-face fluxes give correct total mass/momentum/energy budgets.
- Galilean boosts preserve solution in appropriately shifted/comoving coordinates.
- Cleaning controls gauge noise without unexpected changes to physical magnetic observables.
- Changing topology and mesh degeneracies are monitored, not silently ignored.

## Known risks

A cell-centred least-squares curl is **not** automatically the same as machine-precision constrained transport. Correctly reproducing the published stable gauge and coupled integrator is the central scientific challenge. The initial 2D baseline does not establish correctness in the target 3D moving Voronoi method.
