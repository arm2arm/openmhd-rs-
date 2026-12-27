# Force and power at the smooth initial sheet

Registered on 27 December 2026 UTC. This is a new instantaneous
quadrature comparison with existing trajectories. The
[measured work discrepancy](../source-split/README.md) persists under
clock refinement even as the time-centering remainder decreases.
Measure how much of the signed discrepancy is consistent with the
covariance of velocity and gravity within each gas volume. Keep the
earlier physical verdicts, including the failed linear clock test.
No new fluid step, adjusted force or change of limits is part of this test.

## Physical reference

Use the [original initial map](../../CROSSING.md) in the periodic unit
cube with G = H₀ = 1, Einstein–de Sitter expansion, a = 0.25, γ = 5/3,
zero field and mean density 3/(8π). Both components start with the
same smooth displacement. Gas carries 16% of the mass. For uniform
mass label u, D = a/0.4 and s = D sin(2πu)/(2π), set

    x = u + s,   q = √a s,   dm = 0.16 × 3/(8π) du.

Here q is the specific canonical momentum, dx/dτ. Integrate in u
between the inverse images of fixed Eulerian plane edges i/N and
(i+1)/N. Let m = ∫ dm and q̄ = (∫ q dm)/m. Reconstruct the instantaneous
supercomoving force F, power P and signed covariance contribution C
in each plane for a given acceleration field g,

    F = a ∫ g dm,   P = a ∫ q g dm,   C = a ∫ (q−q̄) g dm.
    P = q̄ F + C.

Also compute the corresponding uniform-target force
Fᵤ = a m N ∫ g dx over that Eulerian plane. A spatially constant q or
g gives C = 0. For uniform mass density and affine q and g, the exact
answer is a m q′ g′/(12 N²), independent of a uniform velocity boost.
C is a rate of work on velocity variations. Its sign can be negative.
It cannot by itself diagnose entropy production.

## Independent source and target representations

Use the [layer convention](../../../../../crates/cosmology/examples/sheet-force.rs)
and [gas averages](../../../../../crates/cosmology/examples/sheet_force/volumes.rs)
with ε = 1/16, support radius R = 2.8 ε. The reference uses Fourier
integration instead of the Rust real-space primitives. In the unit
periodic coordinate the nonzero positive modes and their conjugates
give

    g(x) = −4 Σₖ ρ̂ₖ Sₖ sin(2π k x)/k,
    Sₖ = ∫₀¹ w(t) sinc(2π k R t) dt,
    sinc(z) = sin(z)/z,   sinc(0) = 1.

The homogeneous mode is removed. Reflection makes each mass
coefficient real. The normalized radial mass weight w(t) is
t²(32−192t²+192t³) on [0,1/2] and 64t²(1−t)³ on [1/2,1].
Use three independent coefficient sums at each N = 16, 32, 64.

* The continuous total density uses ρ̂ₖ = 3/(8π) ∫ cos(2π k x(u)) du
  over all labels. Split its contribution in the mass fractions
  0.16 and 0.84 for comparison with each sampled source.
* The gas layers use Σ mᵢ cos(2π k (i+1/2)/N) sinc(π k/N) with
  cell masses from the label intervals. Retain the gas self term.
* The point layers use 0.84 × 3/(8πN) Σ cos(2π k x(i/N)) over the
  original dark matter labels. They have no top-hat multiplier.

Use smooth gas targets for all three sources. For the separate uniform
target, the cell-center sine acquires a further sinc(π k/N). The sum
of the sampled gas and dark matter uniform-target forces, divided by
a m, must reproduce each archived FIELD0 gas acceleration within
10⁻¹⁰ absolute. This compares the same finite sources and targets.
The continuum source includes the same physical spline.

## Numerical checks

The [runner](covariance.py) uses binary64 and no third-party library.
For each resolution compare 512 and 1024 positive Fourier modes at
the finer integration settings. Independently compare two quadrature
settings at fixed 1024 modes. Double the periodic trapezoidal rule
for continuous source labels from 4096 to 8192 points, the composite
eight-node Gauss–Legendre spline rule from 256 to 512 panels split
at the half radius, and the target rule from 512/N to 1024/N eight-node
panels per plane in u. Retain the fine values.

For each of F, P, C, Fᵤ require the maximum absolute difference divided
by a m across all sources and target planes below 10⁻¹⁰ on **both**
comparisons. Require the largest change of any Sₖ below 10⁻¹⁰.
Require spline normalization, gas mass and integrated momentum,
reflection parity, net force and the covariance identity within
10⁻¹⁴ absolute in the applicable code units. The reported convergence
differences are sensitivities of the selected quadratures.

The mass-weighted covariance inequality gives
|C| ≤ a m range(q) range(g)/4. At this epoch |dq/dx| ≤ 5/6.
For each finite Fourier series use |g′| ≤ 8π Σ |ρ̂ₖ Sₖ|. For the
continuous map also apply |g′| ≤ 2.5 from the plane Poisson equation.
Indeed the maximum initial total density is (8/3) times the mean
and positive normalized smoothing cannot increase it. Require
|C| ≤ a m (5/6) max|g′|/(4 N²) plus 10⁻¹⁴ for each bound. The
continuous limit is (25/192)m/N². Do not apply that density limit
to discrete particle layers.

## Signed initial rates from the archive

The [review](review.py) checks the pinned [source split](../source-split/results.json)
and all 30 distinct ledger digests. Both reconstructions use the
same sampled initial sources. Read only the first interval for the
rate comparison, after checking the complete ledger framing and
continuity. Verify initial masses and momentum to 10⁻¹⁴, particle
positions and velocities to 10⁻¹⁰, and accepted mass, work and kick
identities to 10⁻¹⁴. Use each interval's own Δτ.

Compute the signed rates of the opening plus nominal closing impulse
and of the opening plus applied reflected closing impulse, both
divided by Δτ. These are gravity impulses only. The scaled exchange
and hydrodynamic momentum flux do not enter either sum directly.
Compute the nominal kinetic power from both kick-midpoint velocities
and the face power from the accepted signed mass transfers and
endpoint potentials. The applied closing impulse must reconcile
that power in the integrated energy check.

For each plane and each rate y use the intercept
y₂ + (y₂−y₁) Δτ₂/(Δτ₁−Δτ₂) of the line through two successive
intervals. Form signed intercepts **before** any norms. Use the
768 and 1536 clocks for all spatial comparisons. Report sensitivity
to using 384 and 768. For N = 16 separately use 6144 and 12288 and
compare with 3072 and 6144. Preserve all original clocks. These
are limiting-rate estimates with a first-order extrapolation model,
not exact time derivatives.

Write subscripts c and s for the continuous and sampled source sums
on smooth targets. Let F₀ be the sampled source with uniform target.
For the extrapolated face power W and nominal kinetic power K require
the signed identity below within 10⁻¹⁴ per plane.

    W − K = (W − Pₛ) + Cₛ + q̄(Fₛ − F₀) + (q̄ F₀ − K).

Report each term, the change in F and P from each sampled species,
the paired and nominal force differences from F꜀, the covariance of
the smooth field, and W minus q̄ times the paired force. Keep signed
plane values and signed half-box sums. Normalize absolute sums of
force and power differences by Σ|F꜀| and Σ|P꜀| respectively. These
are diagnostic comparisons. Neither a smaller discrepancy nor an
accurate initial rate establishes a general local force law, a
resolved shock or subsequent thermodynamic convergence.

## Execution

Stage `covariance.py`, `review.py` and `test_covariance.py` together
for the five independent controls. Use one concurrent REANA workflow
per method, one CPU and 1 GiB each. With Python 3.9 or later run
`python3 -B test_covariance.py Covariance.test_uniform -v`, and the
same command for `test_affine`, `test_source`, `test_rates` and
`test_integrity`. After the controls pass, run three independent
single-CPU, 1 GiB workflows using just `covariance.py`.

```sh
python3 -B covariance.py 16 > 16.json
python3 -B covariance.py 32 > 32.json
python3 -B covariance.py 64 > 64.json
```

Record source, command, status and raw output hashes for each job.
Collect the three outputs together in DIRECTORY. Run
`python3 -B review.py DIRECTORY` in a separate single-CPU, 1 GiB job.
Use `--archive PATH` if staging the parent directory elsewhere.
PATH must contain `check_common.py`, `source-split/results.json`,
the 24 refinement ledgers in `refinement/` and the six 16³ ledgers
for clocks 3072, 6144 and 12288 in `tail/`. Verify the hashes of
the collected references against the review output. A failed
identity, missing input, changed source or failed numerical control
stops that stage. Keep all failed records. No evolution is required.
