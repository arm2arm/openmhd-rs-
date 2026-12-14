# Initial magnetic divergence on the scaling wave

14 December 2026 UTC · [Scaling protocol](../PLAN.md)

The serial scaling endpoints gave **higher** local divergence on 16³ than
on 8³ with all three diagnostics. Is this already present at initialization?
Freeze an independent time-zero comparison before interpreting the change.

Use the same [travelling wave](../../../../../../crates/mhd-vector-pot/src/benchmarks/oblique3.rs)
and [moving clock fixture](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
on a regular periodic unit cube, at 8, 16, 24 and 32 cells per side.
Use binary64, γ = 5/3, code units, magnetic permeability one, amplitude
0.1 and direction (1, 2, 3). Do not advance the gas. Use all cells
in permanent order, with equal volume before any drift.

1. Evaluate the analytic magnetic cell means by separable integration of
   the harmonic on each cube. Apply the three independent divergence
   operators to these means and to the solver's actual initialized field
   after its two screened corrections. Record RMS and maximum absolute
   divergence, signed volume integral and RMS magnetic field error.
2. On this grid the linear least-squares trace and the face-mean operator
   both reduce to centered differences. Independently predict their
   analytic RMS using the Fourier symbol. Require agreement within
   2e-12 absolute and signed divergence integrals within 2e-12 of zero.
   Require positive pressure and density, harmonic mean errors ≤ 2e-12
   and finite data throughout. Check the limited operator separately.
3. Build once. Give the 8³ and 16³ controls separate workflows. Require
   both to pass before starting independent 24³ and 32³ cases. Keep
   every measurement including adverse trends. Compare against the
   8³ and 16³ endpoints as a diagnostic only. At the endpoint the
   moving mesh has deformed. The comparison cannot isolate a single
   spatial or temporal error and sets no new physical acceptance gate.
