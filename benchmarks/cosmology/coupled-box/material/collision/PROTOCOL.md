# Do the material pressure forces capture a known shock?

Registered 27 December 2026 UTC. This isolated test follows the
[reversible compression study](../precursor/RESULTS.md). Use its
linear nodal velocities, consistent periodic inertia and pressure
secant. Add a quadratic pressure during compression only. Keep the
[cosmological experiment](../PROTOCOL.md) unchanged. This control
has no gravity, particles, expansion, magnetic field, cooling or
mass exchange. It cannot settle the cosmological shock or qualify
the moving three-dimensional calculation.

## Exact solution near the centre

Use a periodic unit length and unit transverse area in binary64.
The ideal gas has γ = 5/3, density 1, pressure 3/5 and sound speed
1. The left stream has velocity +9/8 and the right stream −9/8.
The discontinuity at x = 1/2 produces two shocks. The one at the
periodic seam produces rarefactions.

In the frame of the right shock the upstream and downstream speeds
toward the left are 2 and 7/8. This gives mass flux 2 on both
sides, momentum flux 23/5 and enthalpy plus kinetic energy per mass
7/2. The downstream gas is at rest with density 16/7 and pressure
57/20. The left wave is its reflection. At time 1/8 the shocks
are at 25/64 and 39/64. The rarefaction heads have travelled
(9/8 + 1)/8 = 17/64 from the seam. The central interval
[5/16,11/16] stays clear of the rarefactions.

Use N = 64, 128 and 256 equal masses m = 1/N. Start nodes at i/N.
Set the velocities of nodes 0 and N/2 to zero and interpolate
linearly between every two consecutive nodes. Set each integrated
thermal energy to 3m/[5(γ−1)]. The four layers touching the two
discontinuities reduce the initial kinetic energy from 81/128 by
27/(16N). Use the actual discrete energy for every closure.

## Force and heat

Use N × RATE equal intervals to time 1/8 for RATE = 16 and 32.
Let D be the time step, h₀ and h₁ the old and new widths, and
I₀ the opening heat. Define

    Δh = h₁ − h₀
    r = (h₁/h₀)^(1−γ)
    Q = 2m max(0, −Δh/D)² / (h₀+h₁)
    H = −Q Δh
    P* = −I₀ (r−1)/Δh + 2rQ/(1+r).

Use the continuous pressure limit at Δh = 0. Keep the coefficient
of Q equal to one. The same P* contributes opposite impulses to
the endpoints and internal work −P* Δh. With midpoint drift and
the periodic inertia matrix, solve M Δq = D (P*left − P*right).
Require a Picard change at most 5 × 10⁻¹³ within 32 iterations.
Evaluate pressure again on the accepted drift. Then

    I₁ = r I₀ + 2rH/(1+r)
    K₁/K₀ = 1 + 2H/[(1+r)I₀],    K = P/ρ^γ.

H measures dissipation in the time-centred pressure formula. The
increment above reversible heat at the closing width is 2rH/(1+r).
The two differ during compression. Keep them distinct.

## Engineering decision and physical measurements

Require finite states, positive widths and pressure at each step.
Keep maximum absolute drift and nodal impulse errors, absolute
momentum and total energy drift from the initial state at most
10⁻¹¹. Require local internal-energy error at most 10⁻¹⁴ and
each entropy ratio at least 1−10⁻¹⁰, agreeing with the expression
above within 10⁻¹⁰. Retain all step summaries. Save the states
before and after the first step and those ending at each 1/32
of the duration. Independently reconstruct every recorded pair,
including the pressure impulses, kinetic energy of linear velocity,
entropy, integrated heat and reflection to 10⁻¹⁰ absolute. A failed
identity, control or missing record fails the engineering decision.
Preserve partial output on failure. Do not retry with a different
coefficient or time step.

On each of the 32 positive sample times apply the [two-sided
screen](../../shock-profile/PROTOCOL.md) to both halves. Use true
moving face coordinates, label order and cell-mean velocities.
Include absent support, failed contrasts and failed jumps. Estimate
the outward speed by differencing the pressure-drop locations at
3/32 and 1/8. Report locations and speeds independently of the
jump verdict. Measure final integrated absolute errors in density,
pressure and mean velocity on [5/16,11/16] against the exact
piecewise constant solution. Split overlaps at the exact fronts.
Report changes on doubling N and RATE. These are diagnostics.
No physical threshold or new cosmological release is defined.

## Execution

Use one locked offline Linux release with LTO off and 16 codegen
units. Require formatting and strict Clippy. Run each Rust material
test and each Balance, Front and Collision method in a separate
REANA workflow. Stage the respective test file and its reader
modules flat. Submit all six histories concurrently after all
controls pass. Use one CPU and thread including BLAS, OpenMP,
Rayon and Rust tests, 1 GiB for Python and 2 GiB for Rust. Keep
the commands, inputs, digests and results including failures.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_balance.py Balance.test_NAME -v
python3 -B test_front.py Front.test_NAME -v
python3 -B test_collision.py Collision.test_NAME -v
timeout 1800 ./solver collision N RATE
python3 -B collision.py rows
~~~
