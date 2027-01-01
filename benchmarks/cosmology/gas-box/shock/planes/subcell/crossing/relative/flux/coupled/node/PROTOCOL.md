# One internal material node in the predicted swept layer

Frozen on 30 December 2026 after [the coupled one-segment test](../RESULTS.md)
failed the velocity and variance requirements in all 24 comparisons.
Retain all prior decisions, limits and negative results. Test only
isolated steps. Never advance an altered endpoint to another step.

## Question and measured controls

Can an extra velocity degree of freedom improve the variance and
velocity profile while retaining the gains in pressure work and
thermal profiles? For two equal masses with continuous piecewise
linear velocity, outer velocities L and R and midpoint velocity C,
the specific kinetic energy relative to the parent mean is

    k = (R−L)²/24 + [C−(L+R)/2]²/24.

The second term is available to the split element. It is zero at
initialization. Report the two contributions separately and compare
their sum with independent kinetic integration. Measure how much the
second term changes k relative to the change in the first.

Use exactly the [previous histories, clocks, original solver and
predictor](../PROTOCOL.md). Verify archives, native balances, predictor
and previous coupled scores and their rejection counts to 10⁻¹²
absolute or exactly for integers. Retain all original preflight
requirements. The original prediction starts only once on each side.
Obtain each provisional endpoint from a fresh native solve of the
archived **old** state. Keep the analytic solution for scoring alone.

## A single conservative trial

Insert a material node halfway in mass in **each predicted swept**
parent on both sides, including any fractional crossing of a second
parent. Use the existing predictor's positive swept fractions. Split
mass, thickness and heat equally and interpolate position and velocity
linearly. Check the original mass, volume, momentum, heat, kinetic
energy and total energy before applying any force. Do not initialize
with the predicted jump or install any of the predictor's moments.

On this refined periodic mesh use the original consistent inertia
matrix assembled with actual child masses, the original ideal gas
secant and the original midpoint velocity strain law on the actual
neighbours. Use the same old-state primary variables and timestep.
The only requested changes to that pressure law are the existing
limited work proposals, selected by the previous monotone and
thermodynamic tests on the provisional solution. Where there is
no pressure request use ordinary strain forces on the refined mesh.

For a requested work W on a split layer add a common pressure
increment to its two trial pressures Pᵢ

    δP = (W − Σ Pᵢ dᵢ)/(d₁+d₂),    dᵢ = hᵢ,old − hᵢ,trial.

The identical increment acts at the outer endpoints. It cancels
at the new node, leaving its acceleration to the two natural
strains and consistent inertia. Use each resulting pressure in
opposite impulses and in thermal work on its own child. Start with
the interpolated provisional velocities. Recompute the strain law,
secant, increments and cyclic solve each iteration. Require positive
finite loads, widths and energies. Require convergence to 5 × 10⁻¹³
in at most 32 Picard iterations. Reject the entire step proposal on
loss of compression, pressure bracket or reversible floor in either
child of a split layer. Retain the native solution on rejection.
Report rejections and never retry with looser conditions.

After the solve require both integrated heat and pressure differences
from the predicted material profile to be no larger than for the
provisional solution on **each** split layer. Apply the same guard
to the recombined parent and to the two pieces separately, using
exact mass overlaps. Reject the whole trial if either representation
fails. Report the unfiltered endpoint separately for diagnosis.
Check the material floor, entropy and work both in individual children
and in their parent. The parent's work is the sum of child work.
The shared internal traction must cancel. The original physical
outer faces must account for the full parent momentum and energy
with their own updated velocities. Keep the kinetic energy of the
internal motion when aggregating. Never turn that energy into heat.

## Fixed limits and decision

Keep all balance checks and [numerical limits](../PROTOCOL.md),
including local thermal work ≤ 10⁻¹⁴, entropy ratio and its prediction
and reflection within 10⁻¹⁰, positive thermodynamic states, global
and parent conservation, shared traction impulses, endpoint work,
kinetic decomposition, reversible specific energy and entropy loss
within 10⁻¹². Require correct counts and no missing trajectory steps.
A numerical or input failure blocks qualification. Check an exact
linear split, a nonzero midpoint response with boosts, invalid
requests and the previous limiter and coupled controls before the
histories. All work runs on REANA. Use one workflow per independent
control and history in concurrent stages. Allow a four-CPU, 16 GiB
build with one CPU, one thread and 2 GiB for each measurement.

For the accepted solution require strictly reduced total absolute
work error, a change on the true interval in each comparison,
strictly closer actual half-crossing variance, and no increase above
10⁻¹² absolute in any of the four original profile errors, separately
on both sides and both crossings of N = 64, 128 and 256 at R = 16
and 32. Require the original parent profiles as well as the refined
profiles to pass. Use the same exact spatial overlap and scores.
Report work on the true and remaining layers, every quarter,
all rejections and all failed gates. The diagnostic has no authority
to enable live feedback or change production.
