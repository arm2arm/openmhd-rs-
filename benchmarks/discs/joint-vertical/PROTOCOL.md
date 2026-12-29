# Two self-gravitating vertical profiles

Register the [joint vertical tests](../../../crates/galaxy-sim/tests/joint_vertical.rs)
before execution. These are isolated, nonmagnetic, tide-free limits of
[Paper I, Appendix D.2 and D.4](https://arxiv.org/html/2503.13136v1#A4).
They avoid the approximate Figure 4 normalization discussed in the
[separate reconstruction](../vertical-equilibrium/README.md).

The [joint force tests](../joint-gravity/RESULTS.md) used prescribed
Gaussian and sinusoidal sources. The [terminal drift controls](../dust-support/RESULTS.md)
used stellar gravity alone. The older [heavy column](../../../crates/galaxy-sim/tests/dust.rs)
integrates a different reference with a stellar tide, drag recoil and a
finite dust fraction. Here the two analytic density profiles determine
the force, and the measured joint potential must independently recover
both profiles. A short hold then checks the two-fluid evolution.

## Exact references and finite stopping times

Choose project units with orbital frequency Ω, reference speed and
slab length all one, G = 1/(2π), and permeability irrelevant. The
conserved states are binary64. Suppress the stellar vertical tide and
retain Keplerian shear q = 3/2. For z measured from the midplane let
s = sech² z, u = tanh z and L = ln cosh z. The reference acceleration
is g(z) = −4πG ∫₀ᶻ (ρg + ρd) dz′. The potential obeys Φ′ = −g. The
formulas below include the entire deposited dust component.

| Case | ρg | ρd | g | Φ(z) − Φ(0) |
| --- | ---: | ---: | --- | --- |
| Mixture | s/2 | s/2 | −2u | 2L |
| Trace | s | ε s² | −2[u + ε(u − u³/3)] | 2L + ε(4L + u²)/3 |

For the trace case ε = 10⁻⁵ is the midplane dust-to-gas ratio. Removing
the symmetric tails outside z = ±3 does not change g or potential
differences anywhere inside. The infinite-column normalizations are
Σg = Σd = 1 for the mixture and Σg = 2, Σd = 4ε/3 for the trace. No
normalization is fitted from the gravity solve.

* **Mixture.** The common profile is the perfectly coupled massive slab
  of Eq. 72 with QH = 1. In the numerical model, dust is pressureless
  and drag acts back on gas. Gas pressure alone must support the combined
  inertia. Set P = 2ρg, giving P = ρg + ρd on the reference profile.
  Thus dP/dz = (ρg + ρd)g. This is a project realization of the
  equal-scale limit using a mixture sound speed of one. It does not
  assign a separate pressure to dust or equate the code's gas sound
  speed to both species' effective speeds in the paper. Use constant
  stopping time τ = 10⁻⁴ and zero diffusion. The density reference is
  exact as τ tends to zero. A finite τ permits slow settling.
* **Trace.** Eq. 68 at squared effective speed ratio 2 gives gas s
  and dust proportional to s² when gas dominates gravity. Set P = ρg,
  τ = D = 0.01 and diffuse the dust-to-gas concentration with D. In the
  trace limit terminal drift w = τg and zero net dust flux imply
  d ln(ρd/ρg)/dz = τg/D. This reproduces the stated power law. The
  density reference is a limiting solution. Finite inertia, dust
  self-gravity and drag recoil stay active in the actual calculation.
  Their effects count towards the errors. The force and potential
  reference above includes the finite ε term exactly.

Start each gas cell on the local orbit and initialize dust on the same
orbit with relative vertical velocity τg. Use γ = 5/3 and the
[isothermal reset](../../../crates/galaxy-sim/src/disc.rs) with the
pressure ratios above. The reset exchanges heat with a reservoir.
These tests make no total-energy or turbulent-stress claim.

## Domain and gravity

Use gas-following moving Voronoi cells, sliding radial images, periodic
y, reflecting fluid walls and gravitational vacuum at both vertical
boundaries. Store z + 3. Use 16 × 16 × N cubic cells of side h = 6/N,
N = 24 and 48. The horizontal width changes with N. Both calculations
resolve the same horizontally uniform vertical solution. Initialize
each mass by centroid density times its cell volume. Deposit both
components together through `DiscBox::from_fluids` on a gravity mesh
of the same dimensions, with Gaussian softening 4h/15, split length
1.2h and near cutoff 5.1 split lengths. The cutoff is below half the
horizontal extent. Use Courant factor 0.3, orbital step parameter 0.05
and fall parameter 0.05. No magnetic field, external vertical force or
stochastic driving enters the boxes.

## Stage 1. Static operator and support

Run `mixture_static` and `trace_static` independently. Neither advances
time. Anchor the potential at the first positive plane z₀ = h/2. Use
the analytic ρᵢ(z₀) and the solver's potential difference ΔΦ to infer
ρᵢ(z) = ρᵢ(z₀) exp(−bᵢ ΔΦ). Use b = (1, 1) for the mixture and
(1, 2) for the trace. The finite trace contribution deliberately
remains in ΔΦ. Compare the inferred profile with each species' actual
mass using Σ |mᵢ − Vᵢ ρᵢ| / Σ mᵢ over the whole volume.

Report peak absolute acceleration and potential-difference errors
divided by their respective peak absolute analytic values. Independently
check support using the production limited pressure acceleration
aₚ = `Gas::prepare().pressed(i)[2]`. Within |z| ≤ 2.5, measure the RMS
of g_solver + aₚ m_g/(m_g+m_d) relative to analytic g, with both sums
weighted by joint cell mass. This excludes the reflected wall stencil.
All five errors must fall on refinement and be below these limits.

| N | Vertical force | Potential difference | Each inferred profile | Support RMS |
| ---: | ---: | ---: | ---: | ---: |
| 24 | 0.015 | 0.015 | 0.04 | 0.08 |
| 48 | 0.005 | 0.005 | 0.012 | 0.03 |

Require peak horizontal acceleration below 2 × 10⁻¹² and the magnitude
of summed internal force divided by the sum of force magnitudes below
10⁻¹⁰. Each `STATIC` line gives case, N, force, potential, gas and dust
profile errors, support RMS, horizontal acceleration and net force ratio.

## Stage 2. Short holds

Only after both static tests pass, run `mixture_hold` and `trace_hold`
independently. At each N compare enabled and disabled self-gravity
from identical initial states, including the same initial vertical
drift. Both runs end at Ωt = 1/8. This duration exceeds 12 stopping
times even in the trace case. The gravity-off control must expand
with positive mass-weighted ⟨z v_g,z⟩, gas vertical RMS speed above
0.05 and gas height ratio above one.

For the supported run compare each species to the analytic profile at
the **final** cell centroids, using the whole-volume mass error above.
Both profile errors must decrease on refinement. Use H² = Σ m z²/Σ m
including the walls for each species independently. Measure gas
vertical RMS speed with gas mass weights. On |z| ≤ 2, compare the
actual relative velocity v_d,z − v_g,z to τg(z) using the dust-mass
weighted RMS difference divided by the reference RMS.

| N | Each profile and absolute H/H₀ − 1 | Gas RMS speed | Relative drift RMS |
| ---: | ---: | ---: | ---: |
| 24 | 0.02 | 0.03 | 0.15 |
| 48 | 0.01 | 0.015 | 0.08 |

Require strictly increasing times, positive gas density and pressure,
nonnegative dust masses and finite velocities. For both runs require
each fractional mass error below 10⁻¹⁰. For every gravity step retain
the static net internal force limit. Each `HOLD` line gives case, N,
gravity flag, steps, gas and dust profile errors, gas and dust height
ratios, gas RMS speed, relative drift RMS, ⟨z v_g,z⟩, both fractional
mass errors and peak net force ratio. The last field is zero when
gravity is off. Drift in this comparison run is reported against the
same initial reference without a physical verdict.

## Execution

Build once on Linux with the locked release toolchain, LTO disabled
and 16 codegen units. Verify the exported binary digest on REANA.
Use one independent workflow per exact name, one CPU thread,
`RAYON_NUM_THREADS=1`, no nested thread teams and 4 GiB per runtime.
Keep the source revision, compiler, binary digest, command, status
and complete stdout including failed runs.

```sh
cargo test --locked --release -p galaxy-sim --test joint_vertical -- NAME --exact --nocapture
```

These project limits apply to these two closed forms, a short hold and
the specified walls. They do not establish an exact finite-loading
solution at arbitrary stopping time, turbulent settling, Figure 4's
normalization, horizontal box convergence or long-time stability.

## Replay

Save each test's full output as `<test_name>.txt` in one directory.
The [replay](check.py) uses the Python 3.9 standard library. If
`provenance.json` is present, it checks the archived digests, exact
test arguments and return codes. Run the first command before advancing
to the holds and the second after collecting all four logs.

```sh
python3 check.py --static rows
python3 check.py rows
```

The replay checks the printed metrics and refinement independently.
It relies on Rust's exit status for per-cell validity and timestep
checks, since the logs contain aggregate measurements only.
