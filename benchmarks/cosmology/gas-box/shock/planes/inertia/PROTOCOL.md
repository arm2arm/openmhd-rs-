# Does the representation of gas inertia displace the front after the fold?

Registered on 30 December 2026 after restoring the bounded
[cold sheet](../COLD.md) control from `23cf29e01`. This is a
one-dimensional expanding gas and dark matter experiment. It
has no magnetic field or cooling. The collision in the 3D
vector-potential solver has neither expansion nor gravity.

## Motivation

The [curvature law](../CURVATURE.md) at 64 layers misses the
first gas front radius by +47.82% at a = 1.20, against 30%.
Projecting the 4096-layer solution to a staggered 64-layer
observation in `23cf29e01` gave +26.72%. Reducing the
[quadratic stress](../sampling/COMPACT.md) made the error
+51.27%. Leave that failed change out. Keep the 16-bin profiles,
the original interpolation and the reference denominators.

Gas layer boundaries carry velocities. The reported layer velocity
is the mean of the two ends. If a layer of mass m has a linear
velocity in its mass coordinate, the exact kinetic energy is

    T = m (vL² + vL vR + vR²) / 6.

Half the mass at each end overestimates T by m (vR − vL)² / 12.
The relative error is largest near a strong velocity gradient.
Test the consistent linear-element mass matrix alone. On this
equal-mass grid its action on velocity increments divided by m is

    A Δvᵢ = (Δvᵢ₋₁ + 4 Δvᵢ + Δvᵢ₊₁) / 6.

Apply the same nodal gas forces to both sides of each face and
solve for gas velocity increments with A. Keep the dark particles
diagonal. Keep the gravitational point masses and force quadrature
unchanged to isolate inertia. The pressure and gravitational impulses
are those of the original curvature method. The velocity used for
the displacement and the pressure work remains the arithmetic
midpoint of old and final velocity. Contracting the impulse with
that midpoint gives the change in consistent kinetic energy.
A preserves total gas momentum. It can amplify short-wave
acceleration, so retain every positivity and oscillation check.

## Cases and gates

1. On REANA use one locked offline Rust 1.101.0 Linux release
   build with LTO off and 16 codegen units. Require formatting
   and strict example Clippy. Run each of the five historical
   Rust methods and the new matrix, kinetic work and boosted step
   controls separately. Require unmodified `local`, `strain`,
   `curvature` and `compact` at 64/1 to reproduce the recorded
   [SHA-256 digests](baselines.json) from `23cf29e01`. Require
   the independent analysis to recover the curvature verdicts
   from the three archived profiles and a manufactured linear
   kinetic integral. Submit all ready controls concurrently.
2. On success only, run `timeout 1800 ./solver affine N RATE`
   for (32,1), (64,1), (64,2), one independent concurrent REANA
   job each. Use one CPU, 2 GiB and one thread per case and
   analysis job. Stop at these three cases even if all pass.
   A failed preflight blocks the evolutions. Preserve failed
   receipts and partial records. No tuning or new resolution.
3. Require all [cold solver checks](../COLD.md) including the
   32-trial and 5e-13 full velocity limits, 1e-11 impulse, chain
   and mechanical errors, 1e-10 entropy and momentum checks and
   no retries. Also check the undivided impulse through an
   independent multiplication by the full mass matrix and verify
   the kinetic integral against the exported states to 1e-14.
4. Apply every applicable [original limit](../../PROTOCOL.md)
   to the 64-layer controls including pre-fold heating, both
   clocks, all three late epochs, final jump, energy and momentum.
   Use the stricter 0.031 mass limit at 64. Require the four
   profile errors to fall from 32 to 64 at each late epoch.
   No change to a previous failure, including the 3D failures.

Report the signed radius, mass and fixed-mass radius errors,
mass interpolation at the half-speed crossing, near-front speeds,
the excess of endpoint kinetic energy over the integral and
inward velocity variation inside the reference radius in mass
coordinates. Keep the same pressure and kinetic definitions when
computing thermal comparisons. Do not convert unresolved kinetic
energy into heat. A reduction in early radius error on both clocks
indicates sensitivity to inertia. It cannot replace any failed
criterion. This experiment cannot qualify the 3D gas solver.
