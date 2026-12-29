# One cooling time in the 32² hydrodynamic sheet

This registration extends the [two measured pilots](../sheet-stress/RESULTS.md)
from Ωt = 2 to at most 5, 10 and 20 in order. The pilots drew 89% and 79%
of their cooling losses from stored energy. We will measure how this
fraction changes, whether pressure and Q still drift, and how the
individual stresses contribute to shear work.

**Saturation, fragmentation and the magnetised comparison stay open.**
[Riols & Latter (2016), §§2.4 and 3.1](https://arxiv.org/pdf/1605.01873#page=4)
used a standard box 40 initial sound heights across at 2048², prepared
turbulence before enabling cooling and followed nonfragmenting states
for at least 600 Ω⁻¹. Here a small deterministic disturbance cools from
the start, and even the longest window spans just one cooling time.
There is no extrapolation to a turbulent state.

## Fixed controls

The [example](../../../crates/mhd-vector-pot/examples/sheet-stress.rs)
uses the [pilot initialization, units, stencils, flux signs and energy
definitions](../sheet-stress/PROTOCOL.md) unchanged. Use binary64 on
32² equal-area cells in an 8 × 8 affine shearing box of unit depth,
sliding radial images and a periodic azimuth. Set Ω = 1, S = 1.5,
G = 0.2 with unsmoothed sheet gravity, β = 20, ν = 0.001 and thermal
conductivity 0.06. Retain the regularization, ideal gas with γ = 5/3
(`g53`) or 2 (`g2`), zero field, resistivity and vertical speed, and the
same two modes. Each case starts from the analytic seed with Δt = 1/64.
Sample initially and every four steps.

| End Ωt | Cooling times | Steps | Samples | Required earlier pair |
| ---: | ---: | ---: | ---: | --- |
| 5 | 0.25 | 320 | 81 | archived pilots to 2 |
| 10 | 0.50 | 640 | 161 | both to 5 |
| 20 | 1.00 | 1280 | 321 | both to 10 |

At every sample require finite data at the exact epoch, positive density
and pressure, mean density within 10⁻¹⁰ of one and strictly increasing
cumulative cooling after initialization. Magnetic energy, Maxwell
stress, mean field and both magnetic divergences (centred difference
and arithmetic face flux) must stay zero. The maximum absolute
conservation residual and net gravity impulse, each divided by area,
must stay below 10⁻¹⁰, and the absolute gravity work residual per area
below 10⁻⁵.

Check every successive unit interval and the first half, second half
and full window at each reached endpoint including Ωt = 2. Thus [0,2.5]
is checked before completing the first new stage. In every window
require positive actual cooling C, |C_law/C − 1| < 0.001 and
|ΔE/Δt + C − S T̄|/C < 0.1. The program stops on the first failed
sample or completed window. Save partial output and the failure.

## Independent reductions and drift

The [reader](check.py) rechecks sample order, the analytic initial
state and all engineering limits. Require agreement within 10⁻¹¹
absolute for each initial reference quantity, all 33 archived pilot
rows and every reported window quantity. All new runs must carry the
same executable SHA-256. For each γ require identical text for the
entire earlier sequence of columns, rows, windows and checkpoint
SHA-256 values through the shorter endpoint. Each longer run computes
these from scratch. The earlier, separately built pilot provides a
numerical comparison only.

At each stage end save all 1024 integrated lab-frame mass, momentum and
energy rows in generator order (x fastest). Reconstruct pressure from
the total energy after removing lab-frame kinetic energy. Subtract the
affine velocity for Reynolds stress and peculiar kinetic energy. Recover
the full shear viscous flux with the centred, row-interpolated stencil.
Compute the density spectrum by direct separable discrete Fourier sums
in generator labels. Fold the radial label after adding S t times the
azimuthal label. Omit the mean and azimuthal Nyquist modes and zero the
radial derivative at its Nyquist boundary. Sum −πG |Σₖ|²/|k| for
potential energy and πG |Σₖ|² kₓ kᵧ/|k|³ for gravity stress, retaining
both conjugates. Require absolute agreement within 10⁻¹¹ with the last
sample for mean and minimum density and pressure, Q from the area mean
of local sound speed, Reynolds, gravity and viscous stress, α, peculiar
kinetic energy and potential energy.

Report every trapezoidal window mean, including each stress, both α
reductions, α_eq, Q, pressure, thermal, kinetic, magnetic and potential
energy. Report the four signed endpoint energy rates separately and
require their sum to agree with storage within 10⁻¹¹. Keep signed
storage/C and residual/C. To measure drift, subtract first-half means
from second-half means for each flux. Divide the corresponding changes
in pressure and Q by their full means, and the change in pressure-weighted
α by α_eq. Report these dimensionless changes without a pass limit.
Declining storage or small drift in one window cannot establish
stationarity.

## Release and execution

Use one locked Linux release build with LTO disabled and 16 codegen
units. Record source, toolchain and executable SHA-256 and verify that
digest for every REANA input and output header.

    cargo build --offline --locked --release -p mhd-vector-pot --example sheet-stress

From this directory use a fresh output directory `rows`. The release
command replays the [linear comparison](../sheet-instability/RESULTS.md),
checks the [transport](../sheet-transport/RESULTS.md) and stress control
logs, verifies the archived pilot receipts and replays both pilots.
It prints arguments only after both cases at every shorter stage also
pass. For the first pair run

    python3 -B check.py release 5 rows

Submit only the two printed argument lists as separate concurrent REANA
workflows. Give each one CPU, one Rayon thread, 2 GiB and 15 minutes.
Use `timeout 900 ./solver --balance g53 5` and the corresponding `g2`
command. Save stdout as `rows/g53-5.txt` and `rows/g2-5.txt`. Retain both
receipts, return codes, stderr and original logs. Require successful jobs
and review before requesting the next pair.

    python3 -B check.py review 5 rows
    python3 -B check.py release 10 rows

After 10, repeat the review and release sequence for 20, substituting
the printed end time in each command and filename. Finish with
`python3 -B check.py review 20 rows`. The review writes JSON with input
digests and reductions. Stop the ladder if either job or any check
fails. No further duration is released.
