# Does swing amplification start sustained gravitational transport?

Registered 27 December 2026 UTC. The [small-amplitude radial comparison](../sheet-cooled/FINER.md)
passed at 128² for both adiabatic indices. The [homogeneous controls](../sheet-cooled/RESULTS.md)
also showed that viscosity alone can reproduce the equilibrium stress
parameter. Here we ask whether two leading velocity waves can produce
measurable nonaxisymmetric transport in a cooling sheet.

## Six initial conditions

Retain the [cooled sheet](../sheet-cooled/PROTOCOL.md) in binary64 with
128² equal-area Voronoi cells, radial sliding images, periodic azimuth,
unit depth, L = 8, mean surface density one, Ω = κ = 1, shear S = 1.5,
sheet G = 0.2 with no smoothing, β = Ωτ = 20, ν = 0.001 and thermal
conductivity 0.06. Both the vertical speed and the magnetic field are
zero. Use the same regularization, contact flux, cooling halves and
SSPRK update with Δt = 1/256 and the existing CFL and diffusion checks.
Do not add floors or change the clock upon rejection.

For γ = 2 and 5/3 start with c₀ = 1.05πG, p₀ = c₀²/γ, ε = 0.01,
k = 4π/L. Use the actual cell centres with x centred and y in [0,L).
All cases have Σ = 1 + ε cos(kx), p = p₀[1 + γε cos(kx)] and the
radial-mode peculiar velocity (0, ε(2−S) sin(kx)/k). The axisymmetric
case is called `axis`. For `lead` and `phase` add the divergence-free
peculiar velocity

    0.02 c₀ ∑ (1,m) cos[2π(y−mx)/L + φₘ] / √(1+m²),   m = 3, 6.

Both have φ₃ = 0. Set φ₆ = 0 for `lead` and π/2 for `phase`. The two
labels swing at Ωt = 2 and 4. These are project choices. We have no
initial turbulent state. The earlier linear contrast bound of 1.25
remains in force for the earlier linear study. For all six finite
amplitude histories record the first sample where either global ratio
reaches this value and the maxima. Count no such history as linear.

## Records and checks

Use the [previous energy account](../sheet-cooled/check.py) unmodified.
At Ωt = 0 and every 1/16 require an exact clock and finite values,
positive extrema bracketing the means, density within 10⁻¹⁰ of one,
zero magnetic stress, energy, mean field and both magnetic divergences,
peak conservation residual and net gravity impulse below 10⁻¹⁰ per area,
and absolute gravity work residual below 10⁻⁵ per area. Check α to
10⁻¹¹ absolute. Require strictly increasing cumulative cooling and
nondecreasing viscous heat, both from zero.

Measure the total population variance of Σ about its global mean and
the mean variance around each column's azimuthal mean. For each stage
let b be the applied shear power per area of the face flux minus that
of the clamped high-order Riemann flux. Accumulate signed blend work
with weights Δt(1,1,4)/6 and report the maximum |b| since the previous
sample. Bound each increase in absolute magnitude by the sampling
interval times this peak, allowing 10⁻¹² roundoff. Record its signed
contribution and the full energy residual independently.

Use all successive unit windows, all six-unit segments and all
prefixes ending at a multiple of six. In each require C > 0,
|⟨p⟩/[(γ−1)βC] − 1| < 0.001 and |ΔE/Δt + C − S⟨T⟩|/C < 0.1.
Here C is the loss rate from cumulative cooling, T includes Reynolds,
gravitational and viscous stresses and E includes internal, peculiar
kinetic and gravitational energies. Use trapezoidal means. Retain the
two α reductions, Q, signed storage, residual, transport and cooling.

At each multiple of six, archive all five lab-frame integrals per
cell. Independently reconstruct gas quantities, both variances,
the full shear viscous flux and gravitational stress and energy by
[direct Fourier sums](../sheet-balance/PROTOCOL.md). These epochs have
integer shear displacements in row units. Require agreement with
the sample within 10⁻¹¹ absolute for each reconstructed quantity.
Check the initial analytic seed by the same reconstruction. Check
the native checkpoint round trip in the same binary. A longer run
replays from the seed. Require byte-identical repeated rows, cells
and checkpoint digests, including their order.

## Decision and execution

A separate transport screen requires, for **each** nonaxisymmetric
case in **both** [6,12] and [12,18], positive mean gravitational stress,
mean Reynolds plus gravitational stress greater than both the mean
viscous stress and the matched axisymmetric Reynolds plus gravitational
stress, and the ratio of integrated azimuthal to total variance above
0.10. A vanishing denominator fails. Report each condition and do not
infer saturation from this screen. Even the endpoint spans only 0.9
cooling times. Measuring stationarity would require longer independent
windows, storage and drift checks, and resolution and width controls.

1. Reproduce `../sheet-cooled/finer/results.json` exactly using
   `python3 -B ../sheet-cooled/finer.py ../sheet-cooled/finer`.
   Use the [new example](../../../crates/mhd-vector-pot/examples/sheet-onset.rs)
   in one locked offline Linux release with LTO off and 16 codegen units.
   Apply format and strict Clippy checks, then build the example and
   its test harness. Run every Rust example test separately with
   `./solver tests::NAME --exact --nocapture`. Stage `onset.py`,
   `../sheet-cooled/check.py` and `test_onset.py` together for
   `python3 -B test_onset.py Onset.test_NAME -v` for every Python control.
2. Require all preflight results before any evolution. Run each ready
   case in its own concurrent REANA workflow with one CPU, one Rayon
   thread, one BLAS/OpenMP thread and 2 GiB (1 GiB for Python).
   Use `timeout 1800 ./solver NAME MODE END`, with NAME = g2 or g53
   and MODE = axis, lead or phase. Use END = 6, 12 and 18 in order.
   Require all six cases at each shorter endpoint to pass the numerical
   and archive checks before releasing the next six. Retain failures.
3. Save receipts and output in `rows/` and run
   `python3 -B onset.py rows --through END`. The exit status reflects
   all available numerical checks and, only at 18, the transport
   screen. The JSON separates the physical and numerical verdicts.
