# Take the closing speed from the velocities

Registered on 29 December 2026 before any run of the new mode on REANA. It follows the [failed six-case release](../RESULTS.md) (#489).

## Why the iteration stopped

A small replica restarted from the saved state at step 1,152 and stopped at the same step, 1,258. The solver now prints its trials when it stops,
and a local run of the unchanged law gave the same numbers. The first eight trials converge by a factor of about 14 each. From trial 9
to trial 32 the largest velocity change is the same number, 5.0526 × 10⁻¹³ at node 148. The limit is 5 × 10⁻¹³.

This is a cycle of two states that differ by rounding. The spectral radius of the iteration at that point is 0.07, so slow
convergence is ruled out. The law takes the closing speed as (h₀ − h₁)/D. The stored positions round at about 1.1 × 10⁻¹⁶ and D is
3.05 × 10⁻⁵, so one rounding step changes the speed by 3.6 × 10⁻¹².

## The change

The positions follow from x₁ = x₀ + D(q₀ + q₁)/2. In exact arithmetic the closing speed is therefore the mean of the old and new velocity
differences across the layer. The new mode uses

    vᵢ = ½[(q₀ᵢ + q₁ᵢ) − (q₀ᵢ₊₁ + q₁ᵢ₊₁)]   if h₀ᵢ > h₁ᵢ, otherwise 0

in place of (h₀ᵢ − h₁ᵢ)/D. Everything else in the [strain law](../PROTOCOL.md) stays: the common strain of three layers,
pressure, heat from the stored widths, thermal work, the tolerance 5 × 10⁻¹³, 32 trials, the clock and every check. The old mode stays available
under its own name and gives the same output as before while it converges. Its failure stays on record.

In the replica the new form completed all 4,096 steps of the stopped case with at most ten trials per step. That was seen before this
registration. No case has been compared with the exact shock.

## Runs and checks

One locked offline Linux release build, 16 codegen units, LTO off, with formatting and strict Clippy. On REANA with one CPU and one thread:

1. All Rust tests of the example that concern the collision or the strain law, each reader test, and the old mode at 256 layers and rate 16.
   The old mode must stop at step 1,258 again and print 32 trials. This confirms the diagnosis on the release build.
2. After all of these pass, the six cases N = 64, 128, 256 with rates 16 and 32 together:

       timeout 1800 ./solver strain-velocity-collision N RATE

The unchanged [balance reader](../../balance.py) recomputes pressure, impulse, work, heat and entropy of all 33 stored pairs from the
positions, with its original limits. The release passes only if **all six** cases complete and pass. One failure fails the release.

Report the same measurements as before: front speeds, displacements, L₁ errors, entropy, pressure variation, plateau
range and velocity. Compare them with the local law and with the five completed cases of the old mode. The two forms differ only by rounding. A
difference from the old mode above 10⁻⁶ in any of these measurements is reported as a finding, since rounding should not grow that far in 4,096 to 8,192 steps.
There is no other new threshold.

A pass releases the expanding sheet with this pressure for registration under its own protocol. It does not resolve the cosmological shock.
