# Does a moving pressure threshold change an expanding box?

Registered 1 January 2027 for #546. The [frozen response](../README.md)
held volumes and gas inventories fixed. Here the gas, dark matter, stars,
winds and K08 sink evolve from the original collapsing C2 snapshots at
a = 0.2. The scientific question is how much gross stellar formation
changes when the direct H/He closure matches the pressure at 10⁴ K
at every accepted endpoint. The standard fixed calibration stays the default.

## Cases

Use the [paired schedules and parents](../../../paired/PROTOCOL.md),
seed 17, 50 comoving Mpc/h, periodic boundaries, f64, γ = 5/3 and
adaptive particle gravity with η = 0.001 and maximum bin 8. Keep
the 25% wind reservation, mass loading 2 and K08 seeding at a = 0.202.
Use the complete schedule via `--source-stops` within one launch
except for the explicit restart control. Keep the synthetic UV cap
at 0.001 dex. The dark control retains the signed CMB term.

First run four 32³ controls on the 27-step schedule. Use synthetic
UV with the fixed threshold and with the network ionization target.
Repeat the latter from four ranks through a = 0.202 and eight thereafter.
Require identical final checkpoint, source table and pressure history
for that restart. Reject an incompatible pressure rule without changing
the saved state. Reject unknown, duplicate and table-combined pressure
flags before initialization. Also run the fully ionized target without UV.

After the controls pass, cross both backgrounds with three calibrations
(fixed, ionized and atomic) and both clock schedules (27 and 54 endpoints)
at 64³ gas and 64³ dark particles. Use one REANA workflow per history,
8 CPUs, 24 GiB, eight MPICH ranks unless specified and one thread per
rank. Keep all original inputs and results. Compare fixed runs with the
archived seed 17 rows and source table by SHA-256. Require exact agreement.

## Checks and reporting

Require the [volume checks](../../../PROTOCOL.md), exact binary64
stops, one adaptive particle update per stop, no photoheating in dark
runs and relative baryon and scaled thermal source residuals ≤ 10⁻⁹.
Bind the requested pressure rule and UV identity to each checkpoint.
For each moving threshold compare every accepted density with the
[independent caloric elimination and bisection](../response.py) using
the same radiation at that endpoint. Require relative error ≤ 10⁻⁸ and
exact agreement of the final logged density with the checkpoint.
The fixed threshold must reproduce the archived density.

Report gross formation before immediate returns, particle counts, final
gas heat, dense cell counts and black hole mass. At each schedule and
background use (moving − fixed) / fixed where defined. Test sensitivity
to the clock by comparing the two schedules. This one-seed diagnostic
cannot establish convergence, a physical star formation law, a realistic
reionization history or a preferred calibration.
