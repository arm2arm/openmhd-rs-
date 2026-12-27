# Independent spherical reference for G-COLLAPSE

Registered 27 December 2026 UTC, before the radial evolutions.
The [static cloud](../collapse-initial/README.md) passed all nine
initial projection and field comparisons. The next question is how
accurately a solve of the spherically symmetric Euler equations with
the matched Plummer integral can locate and resolve an outgoing shock.
This is the project's own smooth, cold fixture. The three-dimensional
comparison in [G-COLLAPSE](../../../docs/galaxy/GRAVITY_PARTICLES_SPEC.md)
still requires its own live calculation. The separate rotating magnetic
[cloud](../blob-surface/isolated/PROTOCOL.md) has different physics.

## Initial and boundary data

Use physical coordinates, binary64 and G = M_cloud = R = 1. The
initial radial speed and magnetic field vanish. The ideal adiabatic
gas has γ = 5/3 and specific internal energy 0.05. Add a uniform
gravitating ambient density of 10⁻⁶ to the static test's profile

    ρ_cloud = A t³ (10 − 15 t + 6 t²) / sqrt(r² + 0.05²)
    t = clamp(8(1 − r), 0, 1).

Integrate A once from the unit cloud mass on 256 radial intervals.
Use two eight-point Gauss rules per interval, also for the actual
shell masses. There is no discrete renormalization. Use an isolated
Plummer force with fixed ε, no periodic replicas or mean subtraction.
At the origin reflect the velocity and impose zero flux through zero
area. A spherical reflecting wall at radius 2 encloses the live
ambient gas. Its mass and exterior geometry differ from the 4³ volume
of the static cubic comparison. Test domain and ambient separately.

## Independent algorithm

The [serial Rust example](../../../crates/gravity/examples/collapse-radial.rs)
uses a uniform radial spacing h = 1/N. Each shell stores the integrals
of mass, radial momentum and gas energy. For gravity place the shell's
mass uniformly on a sphere with its volume-weighted mean radius. Use
the exact angular kernel for every pair, including a shell with itself,

    D± = sqrt((r ± s)² + ε²)
    K(r,s) = −2/(D₊ + D₋)
    g(r,s) = −2 [(r+s)/D₊ + (r−s)/D₋] / (D₊ + D₋)².

Accumulate potential and radial acceleration with the actual shell
masses, including the ambient. The reference does not call any 3D
force, mesh or hydrodynamics routines.

Use piecewise linear primitive density, speed and pressure, with a
monotonized central slope on the physical centroids and face bounds.
Use the HLLC flux with the HLLE fallback for inadmissible star states.
The geometric pressure source is the integral of 2p/r. In momentum
use A₋(F₋ − p₋) − A₊(F₊ − p₊) − V dp/dr with reconstructed shell-side
pressures. This form cancels constant pressure exactly. Add m g to the
radial momentum rate. Advance synchronously with a forward predictor
and explicit trapezoidal corrector. Compute gravity on the old,
predicted and accepted masses.

At each stage use its actual integrated outward transfer F from shell
i to i+1. Use the first flux in the predictor and the average of both
fluxes in the corrector. Set ψ = (φ_old + φ_stage)/2. Add
F(ψ_i − ψ_{i+1})/2 to **each** adjoining gas energy. For a fixed
symmetric kernel this sums to the negative change in U = mᵀKm/2.
No kinetic kick is added to the energy. Do not repair nonpositive
thermal energy or density. Reject the run on a nonphysical stage.

## Release and controls

Run formatting, strict Clippy and a locked offline Linux release with
LTO off and 16 codegen units. Require the previously verified static
results, every Rust example test, every Profiles and Radial reader
control on REANA and a successful archive check for each earlier
stage. One workflow per case, one CPU and thread including all runtime
pools. Use 1 GiB per Python control and 2 GiB per Rust case. Run ready
peers concurrently. Preserve all commands, digests, receipts and
failures. The bounded commands are

~~~sh
./solver TEST --exact --nocapture
python3 -B test_profiles.py Profiles.test_NAME -v
python3 -B test_radial.py Radial.test_NAME -v
timeout 1800 ./solver N EPS CLOCK RADIUS AMBIENT END
python3 -B radial.py rows --through END
~~~

For each ε = 0.1, 0.05, 0.025 run the following six cases, first
through END = 20 (t = 0.20). After the initial and early-time
checks pass, run all six from the start through END = 125
(t = 1.25). The earlier prefix through 0.2 must agree byte for byte
apart from the header and end marker. Do not repeat any failed case
as a passing member of this registration.

| N | CLOCK | RADIUS | AMBIENT | Purpose |
| ---: | ---: | ---: | ---: | --- |
| 128 | 1 | 2 | 6 | coarsest radial grid |
| 256 | 1 | 2 | 6 | intermediate radial grid |
| 512 | 1 | 2 | 6 | primary fine profile |
| 512 | 2 | 2 | 6 | half step bound |
| 512 | 1 | 3 | 6 | larger domain |
| 512 | 1 | 2 | 7 | tenfold lower ambient density and pressure |

AMBIENT is the negative decimal exponent. The step is 0.3/CLOCK
times the minimum of sqrt(h/|g|) and V/(A_outer S), shortened to
land on each output. S covers the cell and incident face signal
speeds. Require the predictor's corresponding ratio ≤ 0.5. Output
all shells at times 0, 0.20, 0.50, 0.75, 0.80, 0.85, 1 and 1.25.
Require a strictly advancing clock, finite data, positive density
and pressure at each stage, mass error below 10⁻¹⁰ and absolute
drift of gas plus gravitational energy below 10⁻¹⁰ at every
accepted step. Record both signs, maxima and their times. Compare
initial shell masses with independent quadrature, the analytic
ambient and the cloud normalization. At every output recompute all
gas integrals and U and check the field by independent summation
at inner, core, half-radius, edge and outer probes. Use absolute
error below 10⁻¹⁰ for these checks. Require net inward momentum
inside R/2 at t = 0.20. No stopping decision uses a future shock.

## Profile and shock measurements

Use 64 uniform bins of width 1/32 from 0 to 2. Intersect shells
with bins by exact spherical volume. Use mass per volume, thermal
energy per mass and mass-weighted velocity. Divide the summed
volume-weighted absolute density error by the second run's mass.
For thermal and velocity errors weight by the second run's mass
in each bin and divide by its integrated thermal energy and total
mass times unit speed, respectively. Report [0,1], [1,2], [0,2],
the core and the resolved part of [0,1] separately. Split at
max(3ε, 2h_coarse) exactly. Keep every contribution including the
counts below 200. These are deterministic shell integrals and do
not establish 3D sample support.

At t = 0.75, 0.80, 0.85 take the strongest positive outward
log-pressure drop per distance at a face in [0.03,0.75], innermost
in a tie. Use zero-based shells f−4 through f−2 and f+1 through f+3
on either side of face f. Require larger inner mean density and
pressure by volume, and larger inner velocity and log(p/ρ^γ) by
mass at all three times. Require increasing radii and an apparent
speed (r₈₅ − r₇₅)/0.10 greater than the upstream velocity plus
sound speed at t = 0.80. Report the candidate, individual reasons
and core proximity even on failure. No second choice of front.

At each fixed softening compare 128 to 256, 256 to 512 and each
fine control to the primary fine run. For the reference to be
usable, at 0.80 and 1.25 require all three scaled profile changes
below 1% in both the full and resolved cloud for the final grid
pair and each fine control. At 0.80 require a supported front on
each of these grids with radius outside the core and displacement
below 0.5% relative to the primary fine radius. Report the coarser
changes, the effects of ε, any unresolved centre and any missing
front. These stricter reference budgets reserve room for the
unchanged 3D limits of 5% for profiles, 2% for shock radius and
0.005 for energy. A failed reference remains in the record and
does not release the matching three-dimensional comparison.
