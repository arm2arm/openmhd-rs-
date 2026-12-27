# Does unresolved face contrast distinguish a shock from a steep resolved slope?

Registered on 27 December 2026 UTC after the [step-halving
experiment](../dyadic/RESULTS.md). In the sixteen failed intervals
the low-order blend supplied 74.75–90.42% of the energy residual.
All [four choices of time quadrature](../dyadic/SAMPLING.md) left
the energy errors above the original limit. Test a new operator on
the actual trajectories. Never subtract the measured blend from
the stress test.

## Operator

For density and pressure independently let a and b denote the
neighbouring cell averages. Let l and r be their traces on the
shared Voronoi face, reconstructed and clamped as in the
[contact solver](../../sheet-balance/CONTACT.md). Use

    j = min(|b − a|, 2 |r − l|) / (a + b)
    s = max(j_density, j_pressure)
    w = clamp((9s − 1)/2, 0, 1)².

Use the same w for the entire vector of conserved fluxes and EMF.
The two inputs to the blend stay the contact Riemann solutions
for the reconstructed traces and cell averages respectively.
The shared face orientation, pressure fallback, maximum signal
speed over active solves, exchange at the seam, gravity work,
explicit transport and cooling are unchanged. This option is
restricted to regularized, nonmagnetic sheets with zero vertical
boost. It is selected at each step and is absent from restart data.

For a grid-aligned step between two constant plateaux the centred
slopes advance both traces by one quarter of the cell jump. The
factor of two recovers the original sensor in that case. The cap
retains the original upper bound if the traces cross. On resolved
affine data l = r. This derivation gives no guarantee of monotonicity
at an oblique shock or of positive pressure after a step. Require
the same physical and stability checks. No extra fallback, pressure
floor, change in conductivity or adjustment of the original pressure
and energy tolerances is allowed.

## Release and comparison

Reproduce the failed [dyadic decision](../dyadic/through-6.json)
before any new evolution. Keep all six [original seeds and
parameters](../PROTOCOL.md) in binary64, including 128² cells in a
periodic shearing box of side 8 and unit depth, Ω = 1, S = 1.5,
G = 0.2 without sheet softening, β = 20, ν = 0.001 and thermal
conductivity 0.06. Use the [same two clocks](../dyadic/PROTOCOL.md)
starting at 1/256 and 1/512. Halve only after actual stage CFL
rejections, check native rollback and retain every accepted
ceiling. Allow different rejected stages in the new trajectories.

Use the same 1/16 sample interval and trapezoidal rule. For all
unit windows and the six-unit prefix require positive cooling C,
|⟨P⟩/[(γ−1)βC] − 1| < 0.001 and |ΔE/Δt + C − S⟨T⟩|/C < 0.1.
Apply all original sample, field, positivity, conservation, gravity,
clock, blend, checkpoint, independent seed and final direct Fourier
checks. Each trajectory must match its original initial sample.
Both axisymmetric controls at each cap must reproduce their older
physical histories exactly. Run the existing cell sensor again
on the new binary for both lead seeds at 1/256. These two histories
must also reproduce the original physical records exactly.
Treat only executable and serialized checkpoint hashes as specific
to a build. Within each build every rollback and native reload
must match byte for byte.

Retain the original failed decision. Report changes in blend,
residual, pressure discrepancy, transport, gravitational stress,
mean Q and α at matched windows. No window is discarded. A failed
physical comparison stops the study. A pass at six would still
leave the late transport comparison and saturation unmeasured.

## Execution

Use one locked Linux release with LTO off and 16 codegen units.
Require formatting and strict Clippy. Stage the two Rust test
executables and the solver separately. Run each library test in
`shearing::contact_tests` and `shearing::transport::tests` and every
sheet-onset example test as `./solver TEST --exact --nocapture`.
Run every Dyadic and Compare method separately with dyadic.py,
onset.py, limits.py and check.py, adding compare.py for Compare.

```sh
python3 -B test_dyadic.py Dyadic.test_NAME -v
python3 -B test_compare.py Compare.test_NAME -v
```

Require all controls before evolution. Execute each ready case
concurrently in its own REANA workflow with one CPU, one Rayon and
BLAS/OpenMP thread and 2 GiB for Rust or 1 GiB for Python. Use NAME
in g2 and g53, MODE in axis, lead and phase, CAP in 256 and 512.

```sh
timeout 5400 ./solver dyadic NAME lead 256 6
timeout 5400 ./solver trace NAME MODE CAP 6
```

Archive all receipts, hashes and compressed histories. Replay with
`python3 -B compare.py rows`. The two cell-sensor controls must
reproduce the old failures. The numerical verdict concerns the
twelve new histories only. Do not release any longer histories here.
