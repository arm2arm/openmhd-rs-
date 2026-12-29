# How do the expanding gas fronts change at 128 layers?

Registered on 27 December 2026 UTC, before the refined trajectories.
The [64-layer relaxed solve](../relaxed/RESULTS.md) reached a = 0.625
on two clocks. No sampled pair of flanks satisfied the joint jump
screen. Before the cold fold, the [original stream](../RESULTS.md)
already held 8.95% more gas internal energy than its reversible
reference on 64 layers at CLOCK = 384. Keep the original iteration
failure, all earlier measurements and the open C2 shock requirement.

## Spatial and temporal controls

Use the [original periodic material equations](../../PROTOCOL.md)
in binary64. The comoving period, G and H₀ are one. Keep Einstein–de
Sitter expansion, a₀ = 0.25, baryon fraction 0.16, γ = 5/3, sound
parameter 0.018, initial displacement amplitude 0.625, spline
softening 1/16, no magnetic field and no remap. Start with 128 equal
gas widths. Invert the original displaced map at their boundaries for
the gas mass labels. Each previous gas mass interval splits in two.
Dark matter has 128 equal masses with the original analytic
displacement and velocity. Shared even labels match the coarser
points, but both species and the represented gravitational field
change with resolution.

The new command only selects the grid, clock, duration and existing
model. Use [relaxed](../relaxed/PROTOCOL.md) for all dissipative
runs. Preserve the factor 0.8 on intermediate gas trials, unmodified
particle update, full accepted candidate and undamped maximum
velocity change ≤ 5 × 10⁻¹³ within 32 iterations. Preserve the
[quadratic stress](../PROTOCOL.md) and its unit coefficient.
In smooth compression, the velocity difference across a layer is
proportional to its width, so this extra pressure scales as width
squared at fixed density and velocity gradient. The argument does
not apply across a discontinuity. Measure the effect on early heat
and on the availability of distinct upstream and downstream states.

Use [smooth](../../precursor/PROTOCOL.md) as the reversible control
through END = 98 only. Keep the undamped smooth iteration and
ordered particles. The dissipative runs retain particle labels
through crossing. Gas must always stay ordered.

## Releases

Use one locked Linux release, offline with LTO off and 16 codegen
units. Check formatting and Clippy. Run each material Rust control
and each Refinement method in a separate REANA workflow. Stage
the Python tests flat with refine.py, crossing.py, stream.py,
profiles.py, entropy_jump.py, material.py, precursor.py and front.py.
Use one CPU and thread per job including BLAS, OpenMP, Rayon and the
Rust test runner. Use 1 GiB for Python controls and 2 GiB for Rust.
Submit ready peers together. Preserve receipts, failures and raw
outputs in lossless gzip form.

1. After controls pass, run smooth and relaxed at CLOCK = 384 and
   768 through END = 98. Require identical initialization through
   the complete first state, including labels, potentials and loads.
2. After all four jobs and their independent checks pass, run
   relaxed on both clocks from the seed through END = 128.
3. After the second pair and its checks pass, run relaxed on both
   clocks from the seed through END = 192. Stop there.

Each group uses one run per case. The endpoint is
a = 0.25 × 2.5^(END/192) after END × CLOCK/192 steps.
Use case IDs "refine-MODE-128-CLOCK-END" and the commands below
from this directory. Keep the JSON of each successful review
beside this file as through-END.json. A process, archive or
engineering failure holds every later group. Keep partial data.
Do not retune the clock, force, viscosity or limits after a failure.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_refine.py Refinement.test_NAME -v
timeout 1800 ./solver refine MODE 128 CLOCK END
python3 -B refine.py rows --through END
~~~

## Independent checks

Require full case inventories, the release identity and resources,
matching command and solver input, successful exit, native and
archived SHA-256, and the previous positive decisions with the
same identities and hashes. Compare every earlier relaxed prefix
byte for byte except the header step count and previous END marker.
Reconstruct all steps of each new trajectory, including the full
prefix once per new history. Earlier smooth reports and the
archived 64-layer references are linked to their checked raw inputs.

Use the scalar [material oracle](../../material.py), [stream checks](../stream.py)
and [smooth checks](../../precursor/precursor.py). The default replay
evaluates the same density-jump spline polynomials and integrals
with NumPy. Cross-check all fields and unassembled forces against
the scalar oracle on the first and final states, and both path
quadratures on the first interval. Require agreement within 10⁻¹¹.
Use the --scalar option to evaluate all integrals in scalar Python.
Keep every original tolerance, including the following checks.

- Require finite fields, positive masses, widths, pressure and heat,
  fixed particle and layer masses, reflection, net momentum and force.
  Use 10⁻¹⁰ for velocity, reflection and fields, 10⁻¹⁴ for masses,
  integrated kinetic and internal energies and local work.
- Reconstruct both Gauss rules and the pressure, inertia, impulses,
  gravitational work and chain rule on every interval. Require
  10⁻¹¹ for quadrature, position, impulse, summed pressure work,
  mechanical closure and the predicted expansion offset. Retain
  the raw signed expansion residual and its sum uncorrected.
- Keep the smooth local and total adiabat within 10⁻¹⁰ of unity.
  Require the dissipative local step and cumulative entropy ratios
  and total thermal ratio ≥ 1 − 10⁻¹⁰. Require agreement with
  1 + 2H/[(1+r)I₀] within 10⁻¹⁰ at each step. Preserve H and
  2rH/(1+r) separately.

## Measurements

At END = 98 compare the two integrated internal energies as
I_relaxed/I_smooth − 1. Separately compare each dissipative gas
with the adiabat for its own current density. Preserve central
density and pressure changes. Compare the same clock to the
archived 64-layer relaxed history and its smooth control. Distinguish
this common epoch from the last native sample at or below 0.4,
which can be later on the finer clock in the longer runs.

At each release compare 64 → 128 at CLOCK = 384 and 384 → 768
at 128 layers. Align exact common j/CLOCK, with no interpolation
of thermodynamic states. Compare gas on nested initial mass
intervals. Sum masses, kinetic and internal energies, width,
integrated pressure and integrated canonical momentum before
taking means. Compare mass-weighted log entropy and the density
on 16 common intervals. Track particle label positions and
velocities where they coincide initially. Record both signs
of entropy change, the minimum, mass below the original floor,
central values, peak density, first nonpositive particle gap,
and the [linearly interpolated reversal](../../../shock-profile/PROTOCOL.md)
of labels N/2 ± 1. Those labels have different separations on
the two grids.

At every boundary after 0.4 track the strongest outward log
pressure drop on each side and its moving position. Keep the
[existing flank and velocity tests](../profiles.py) and the
[common compression and entropy test](../jump/PROTOCOL.md)
with the 10⁻¹² relative guard. Report every reason, simultaneous
overlaps, counts after reversal, motion while the same face is
selected, and paired positions at common epochs. Retain missing
support. A change of face number cannot give a propagation speed.
Overlap is necessary for the sampled ideal jump and insufficient
to identify a shock. No new physical accuracy or timing threshold
applies. These one-dimensional diagnostics do not qualify a
three-dimensional expanding gas solution.
