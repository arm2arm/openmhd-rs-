# One asymmetric seed control

Registered on 30 December 2026 after the [unmodified lattice audit](../README.md)
at `438eb0e41`. This is a separate, one-shot synthetic perturbation. Keep
the first outcome, including any disagreement, without tuning the input.

Start from the same private instrumented archive of `3b82cb88c`.
Displace only dark index 1 (zero based), after the original four-cell
perturbation, by (1/8, −1/4, −3/8) times the dark lattice spacing
3.125 Mpc/h. Its starting position changes from (6.46875, 2.34375, 2.34375)
to (6.859375, 1.5625, 1.171875) Mpc/h. This single asymmetric shift
moves the particle closer to a gas sample near the periodic image of the
unchanged anchor at dark index 4095. Leave every mass, velocity, gas
state, source recipe, seed, clock and numerical setting unchanged.

Run the shared and mixed paths concurrently in two independent serial
REANA workflows. Use one private binary and the original driver checks.
Require the displaced dark particle and its original position inside the
initial aperture in minimum-image distance and the displaced particle
inside the aperture at seeding. Retain all eligible potentials. Call
a winning sample separated when unique and its runner-up gap exceeds
10⁻⁸ of its absolute potential. Compare its catalogue ID across clocks
at a = 0.0101. This separation test is specific to this control.

Report sink positions and drift including the distance between the two
trajectories, host stellar mass, seeded mass, activation epoch, accreted
mass, heat, gas plus stars plus hole mass drift and total momentum drift.
Retain the original checks of every pre-existing sink's opening kick
and drift, host and seed budgets, positive active accretion and feedback,
and the 10⁻¹¹ relative limits on rate and heat consistency. Compare
cross-clock heat directly without assigning a new physical tolerance.
This tests sensitivity to one perturbation, with no change to the
seeding method and no general accuracy claim.
