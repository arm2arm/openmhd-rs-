# Does a contact-resolving low-order flux change the excess shear work?

The [grid measurement](RESULTS.md#short-grid-and-clock-comparison)
found that the contrast-dependent blend supplied 6.162% of cooling
in the γ = 2, 32² window from Ωt = 3 to 4. The total residual exceeded
10% at both step sizes. Rusanov diffuses tangential momentum even
across a stationary contact. The test below changes one part of the
flux calculation and measures the entire subsequent evolution. It
does not subtract a measured term from the physical stress.

## Single operator change

Retain the same [sheet model, units and initial data](PROTOCOL.md)
and [grid comparison](GRID.md) through Ωt = 4. Use regularized
nonmagnetic sheets with zero vertical boost. In the low-order part
of the blend evaluate the [existing Riemann solver](../../../crates/mhd-core/src/lib.rs)
on the two cell averages in the common face frame. For zero field
the rotational waves coincide with the contact. Retain the solver's
fallback for invalid intermediate states. Keep the high-order traces,
contrast sensor, blend weight, shared conservative flux, cooling,
gravity and time integrator. Preserve the default Rusanov option.
The caller selects the experimental rule at each step. A stored
hydrodynamic state alone cannot select it for the next step.

Use γ = 2 and 5/3, N = 32 and 64 and 128 equal steps per Ω⁻¹.
For each of these four cases repeat the original choice on the
same binary and require all printed stage, boundary and sample
records to match the corresponding [earlier records](grid/provenance.json)
exactly. Compare checkpoint bytes between observed and unobserved
steppers after every step inside each run. Omit only the executable
and state fingerprints from comparisons across builds.

## Decision and scope

Reapply all [stage power checks](STAGES.md), positivity, conservation,
mean field, divergence and gravity checks. Evaluate the four unit
windows with the same 17 samples each. Require absolute relative
cooling error below 0.001 and absolute stress residual below 10%
of measured cooling. Preserve the known failed default window.
For each variant record signed changes in blend, residual, mean Q,
α and every stage contribution relative to the simultaneous control.
Report whether the magnitude of the blend and the total residual
both shrink in the original failing interval. There is no new limit
on these changes. Neither an improvement nor a pass of all short
windows qualifies this solver for shocks or releases a later stage
of the original duration ladder.

## Execution

On one locked Linux release with LTO off and 16 codegen units, require
formatting and strict Clippy. Repeat all sheet stress controls and
run the new opt-in flux controls independently on REANA with one CPU,
one Rayon thread, 2 GiB and single-threaded OpenMP and BLAS. Replay
`python3 -B failure.py` and require `python3 -B grid.py grid` to
reproduce the saved grid report including both failures. After these
checks, submit one independent concurrent REANA workflow per case
and flux rule with the same resources. Use the same binary for all
eight runs, with NAME equal to g2 or g53 and N equal to 32 or 64.

    timeout 900 ./solver --grid-work NAME N 128
    timeout 900 ./solver --contact-work NAME N 128

Save stdout and receipts in control/ and contact/ with the usual
NAME-N-128.txt names. From this directory use
`python3 -B contact.py control contact` to reproduce the comparison.
Return nonzero if any new window fails. Retain the prior failures
independently of the outcome.
