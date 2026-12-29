# Does the sampled pressure follow the cooling applied at every step?

Registered on 27 December 2026 UTC for M6a. The [trace study](../trace/RESULTS.md)
passed all 84 energy checks and failed four pressure checks. Those
discrepancies were sensitive to output cadence. Its registered
decision stands. This experiment acquires new measurements on the
same twelve trajectories through Ωt = 6.

## What stays fixed

Use the [original seeds](../PROTOCOL.md), [clock](../dyadic/PROTOCOL.md)
and [trace sensor](../trace/PROTOCOL.md). Use binary64 on the 128²
unit-depth sliding periodic sheet, side 8, Ω = 1, S = 1.5, G = 0.2
without smoothing, γ = 2 or 5/3, β = 20, ν = 0.001, thermal
conductivity 0.06 and zero magnetic field. Keep all fluxes, sources,
rollbacks, clocks and positivity checks unchanged. Start at 1/256
or 1/512 and retain each halving after a rejected step.

Require exact repeat of the original physical observations, including
trials, each stability limit, the 97 samples and every final cell.
Check the executable and native checkpoint digests within their
respective builds. Preserve the byte checks across each rejected
attempt and native restart. Validate the repeated physical records
using the trace and dyadic readers, with the original independent
initial and final Fourier checks. Reproduce the four failed γ = 2
pressure windows from 4 to 5 at 16 intervals per unit.

## Independent thermal account

After each accepted step and initially, compute the area mean and
extrema of (γ−1)(E − |P|²/(2m))/V using the lab-frame integrals,
including all three momentum components. Record the step, time,
these three pressures and the cumulative cooling per area. Require
positive finite pressures and increasing cooling from zero. Never
include a rejected state. At every multiple of 1/64 acquire a full
stress sample, applying the original checks at the actual spacing.
Require the independently recovered pressures to agree with those
samples within 10⁻¹¹ absolute and the cumulative losses to coincide.
Keep separate maxima of the absolute blend power over each 1/64
and 1/16 interval, with the coarse value equal to the maximum of
the four fine values.

In the [solver](../../../../crates/mhd-vector-pot/src/shearing.rs)
thermal energy decays exponentially on either side of the hydro
update. Set x = Δt/(2β) with Ω = 1. For the area means p₀ and p₁
at the accepted boundaries, the pressure directly before the second
cooling half was exp(x)p₁. Thus require

    |ΔC − [−expm1(−x)p₀ + expm1(x)p₁]/(γ−1)| ≤ 10⁻¹²

on every step, where ΔC is the increment of cumulative cooling per
area. Report the maximum error and accumulated signed difference.
This tests the split source directly. Separately integrate pressure
using trapezoids over all accepted intervals with their actual Δt.

## Decision

For all six unit windows and [0,6] on each trajectory compute the
original trapezoidal statistics at 16, 32 and 64 intervals per unit.
Apply the original pressure and energy limits independently to
**both** finer cadences. With C the actual mean cooling rate,
require positive C, |⟨p⟩/[(γ−1)βC] − 1| < 0.001 and
|ΔE/Δt + C − S⟨T⟩|/C < 0.1. Require the same pressure limit on
the accepted-step trapezoid. Additional convergence checks require
the pressure discrepancy to change by less than 0.0005 between
32 and 64 and between 64 and all accepted steps, and the signed
normalized energy residual to change by less than 0.025 between
32 and 64. These are absolute differences. No Simpson reweighting
or substitution of integrated cooling for measured pressure.

Preserve all original failures. A new measurement passes only if
every new check passes for every window and trajectory. Late
transport is unmeasured. This registration covers neither a longer
evolution nor a saturation decision.

## Execution

First reproduce the archived six-unit trace report. Keep the
unchanged library and its [22 controls](../trace/rows/provenance.json).
Build the example and its test harness from one locked offline
Linux release with LTO off and 16 codegen units. Require formatting,
strict Clippy and every sheet-onset example test, one per workflow.
Run every method of Cadence separately, staging cadence.py,
test_cadence.py, compare.py, dyadic.py, onset.py, limits.py and
check.py flat. Require all controls before evolution.

```sh
./solver TEST --exact --nocapture
python3 -B test_cadence.py Cadence.test_NAME -v
timeout 5400 ./solver cadence NAME MODE CAP 6
```

Use NAME in g2, g53, MODE in axis, lead, phase and CAP in 256, 512.
Launch all ready cases concurrently on REANA, one CPU and one
thread including Rayon, OpenMP and BLAS per workflow, 2 GiB for
Rust or 1 GiB for Python. Archive compressed records, hashes and
receipts. Replay with `python3 -B cadence.py rows`.
