# Live periodic particle forces through a moving gas contact

14 December 2026 UTC · [Frozen force error](../README.md) · [Gas contact](../../../CONTACT.md)

## Question

How much of the force improvement from a fully opened TSC TreePM
calculation survives in the live two-species trajectory, and how
does its force and energy consistency compare with direct periodic
point forces as the step is refined?

Use the original 27 moving magnetized gas cells and 64 live particles.
Use binary64 code units, a periodic unit cube, γ = 5/3, G = 1, unit
permeability, fixed scale factor one and no expansion. Preserve the
prescribed trajectories, mean field and nonconstant wave from the
[contact fixture](../../../../../../../crates/mhd-vector-pot/examples/topology_clocks/fixture.rs).

## Controlled changes

Hold gas–gas and reciprocal gas–particle terms fixed at the original
8³ volume-integrated cloud-in-cell (CIC) prescription. Remove the
particle-only 8³ CIC acceleration and pair energy and replace them
together, at **both** kick evaluations, using one of these choices.

* Keep the original particle terms for a live CIC control.
* Use the direct periodic point-pair reference. Fail before any pair
  enters the spline support at 2.8 × 0.0015.
* Use Gaussian-split triangular-shaped cloud (TSC) long-range gravity
  with the mutual octree at zero opening angle, 0.0015 softening and
  32³ or 64³ force nodes. Require zero accepted groups and include
  short-range energy with the long-range pair energy.

The particles must drift on their own updated velocities in every case.
All accelerations and energies must use the evolving positions. No
frozen path or externally supplied acceleration is allowed. Check
the old and new pair momentum sums separately. This isolates the
particle part of the coupled gravity error. The gas still has the
coarse assignment and its existing gravitational work rule.

## Gates and measurements

1. Preserve [event and restart requirements](../../../../../topology-clocks/GRAVITY.md).
   Use H = 1/256 and the original end time 2H. Compare gravity
   intervals H, H/2 and H/4 with the same 2:1 gas cap pattern scaled
   to each interval. Require the three certified topology histories
   on the window containing the contact. Demand a mixed contact with
   deferred transfers, positive thermodynamics and zero leftover
   balances. Reject on any failed native or independent comparison.
2. Require two correctly timed forces at every interval and a
   synchronized endpoint. Enforce the original 1e-10 joint mass,
   momentum and applied-work tolerances. Resume at H and require
   exact final gas and particle bytes. Reject a mismatched gravity
   method or timestep on restore. Check an injected force failure.
3. Stage one nnewl2 job per force law at H after the locked build,
   unit and negative tests. Release finer timesteps after the
   corresponding coarse controls pass. Keep one thread per external
   library. Report any failed refinement and stop its descendants.
4. At 2H compare the RMS position (nearest image) and momentum
   errors against the direct trajectory at each matching timestep.
   Report the inter-resolution changes for the direct trajectory.
   Separate changes in particle-pair potential and applied work
   from the full-system energy balance. Track three independent
   magnetic divergence diagnostics at the common endpoints.
   Do not infer force convergence from one energy residual or
   extrapolate this control to expanding structure formation.
