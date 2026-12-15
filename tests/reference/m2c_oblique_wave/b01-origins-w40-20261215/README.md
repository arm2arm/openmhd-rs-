# Auxiliary-grid motion on deforming Alfvén waves

15 December 2026 UTC · [Registered checks](../../../../benchmarks/m2/alfven/cleaning/ORIGIN.md) · [Results and compressed file digests](verification.json)

**The reconstructed position and signed winding of the auxiliary grid
match all 24 original window endpoints exactly.** These six 512-cell
trajectories continue from window 36 through 40 of 128. Each trajectory
has one standing or travelling wave, one boost and four consecutive
Heun histories. The box is periodic with unit length, ideal gas γ = 5/3,
unit magnetic permeability and wave period T = 1/√14 in code units.

| Frame | Intervals | Largest absolute lifted displacement error |
| --- | ---: | ---: |
| Standing, boost 0 | 1,028 | 1.798e−16 |
| Standing, boost 1 | 1,024 | 7.658e−16 |
| Standing, boost 2 | 1,031 | 1.058e−15 |
| Travelling, boost 0 | 1,028 | 9.205e−16 |
| Travelling, boost 1 | 1,024 | 2.057e−16 |
| Travelling, boost 2 | 1,031 | 9.058e−16 |

Bounds in the table round upward. The independently summed displacement
used less than 0.462% of the registered rounding allowance on every axis.
Using only the first velocity or mass weighting exceeded that allowance
in every window for at least one axis. A synthetic case also shows
that errors of opposite sign can cancel. Only the window endpoints have
observed positions. No winding changed during this portion of the
trajectory. The separate signed-wrap controls exercise periodic crossings.
The other windows, the advective potential terms and the full-period
magnetic error still require independent checks.

## Reproduce the endpoint review

Run these commands from the repository root with Python 3.10 or later.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_origin.py" -v
python3 -B "$d/origin_archive.py" tests/reference/m2c_oblique_wave/b01-origins-w40-20261215 --check
```

Each compressed binary contains five consecutive original 82,500-byte
sealed checkpoints. The JSON files contain the signed, absolute and
mass-weighted velocity statistics, ordered velocity sums after
normalization, native interval clocks and predictor stream identities.
The checker recomputes 6,166 accepted displacements and verifies
the digests and continuity against the [scalar](../b01-cleaning-w40-20261215/README.md)
and [wave](../b01-gauge-w40-20261214/README.md) records.

Slurm job 3121 found cancellation in the first synthetic control.
The replacement control changes the predictor masses while keeping
the velocity field fixed. Both cases are tested. Job 3123 passed all
five controls with both Python versions. Jobs 3124–3147 extracted
the velocity histories, and job 3149 joined and replayed the results.
The [extraction](../../../../benchmarks/m2/alfven/cleaning/origin_trace.py)
requires the original uncompressed accepted and predicted states.
The compact review uses the archived statistics and sealed endpoints.
