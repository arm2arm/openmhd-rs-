# How the pressure threshold changes star formation in an expanding box

**Under synthetic UV, matching the fully ionized pressure at each
source time reduced gross stellar formation by 75.0% on the 27-step
schedule and 78.2% on the 54-step schedule.** Matching the pressure
of the network at 10⁴ K produced no stars on either schedule.
The fixed threshold remains the default.

[Protocol](PROTOCOL.md) · [Measurements](evidence/summary.json) ·
[Workflow records](evidence/receipts.json) · [Replay](REPLAY.md) ·
[Options](../../../../../../docs/galaxy/COSMIC_STARS.md#source-and-clock)

## Paired histories

All 12 histories advanced the same periodic 50 comoving Mpc/h box
with 64³ gas cells and 64³ dark particles from a = 0.2 to 0.205
in 57.93 Myr. The eight MPI ranks used adaptive particle gravity
and the same seed, 17. Within each schedule, every source update
occurred at the same scale factor across the six histories.
The 54-step schedule bisects the 27 intervals in scale factor.
The synthetic UV history is a numerical control.

Gross mass in the table is in millions of solar masses before
immediate recycling. Births count sampled particles. Dense cells
exceed that run's threshold at the endpoint. The heat column is
final gas thermal energy in 10⁶ box energy units. One energy unit is
10¹⁰ solar masses/h times (km/s)², with h = 0.678.

| UV | Pressure rule | Gross mass 27 / 54 | Births 27 / 54 | Dense cells 27 / 54 | Heat 27 / 54 |
|---|---|---:|---:|---:|---:|
| Synthetic | Fixed | 1,492.46 / 1,581.78 | 2 / 2 | 14 / 14 | 10.442 / 10.402 |
| Synthetic | Ionized | 373.73 / 344.61 | 1 / 0 | 6 / 6 | 10.438 / 10.397 |
| Synthetic | Atomic | 0 / 0 | 0 / 0 | 1 / 1 | 10.436 / 10.395 |
| Zero | Fixed | 1,499.42 / 1,588.73 | 2 / 2 | 14 / 14 | 9.681 / 9.637 |
| Zero | Ionized | 1,499.99 / 1,614.75 | 2 / 2 | 14 / 14 | 9.681 / 9.637 |
| Zero | Atomic | 0 / 0 | 0 / 0 | 0 / 0 | 9.675 / 9.629 |

With fixed eligibility, switching on UV reduced gross formation by
0.464% and 0.437% on the two schedules. Across all three pressure
rules, UV increased final gas thermal energy by 7.81–7.95%. The
ionized threshold without UV changed gross formation by +0.038%
and +1.64% relative to the corresponding fixed runs. All 12 sinks
retained their seed mass of 0.002 box mass units. The final gas
fraction ranged from 0.99999879 to 0.99999999.

Under synthetic UV the finer clock increased formation by 5.98%
at fixed threshold and reduced it by 7.79% with the moving ionized
rule. No relative clock change is defined for two zero masses.
With one seed, at most two births and so few dense cells, these
changes cannot establish convergence or a cosmic star formation law.

## Why one dense cell need not form stars

The earlier [frozen response](../README.md) measured the next
1 Myr on copies of already evolved gas. Here the threshold affects
the full trajectory. In both synthetic atomic runs, one cell ended
above 0.088115 H cm⁻³ but there was no gross formation. A subsequent
inspection of the [27-step](evidence/phase-27.json) and
[54-step](evidence/phase-54.json) checkpoints identified that cell
as row 23997. It reached 0.09711 and 0.09713 H cm⁻³, respectively.
It contained no cold mass, and G3 classified it as ordinary gas.
The other previously cloud-bearing row, 110448, stayed below
the threshold at both endpoints. These are endpoint observations.

## Verification

The four 32³ controls passed. Changing the writer count from four
to eight on resume reproduced the uninterrupted pressure series,
checkpoint and source table exactly. An incompatible pressure rule
was rejected with all files intact. All fixed histories reproduced
the [earlier paired](../../../paired/README.md) gas, dark matter,
star and source table digests. The largest relative discrepancy from
independent bisection over 405 pressure epochs was 2.89 × 10⁻¹⁵.
Peak relative baryon and scaled thermal source residuals were
4.37 × 10⁻¹⁴ and 4.34 × 10⁻¹⁶, respectively.

The [root workspace](evidence/workspace.json) passed 2,107 tests
with 114 ignored. The initial serial test tried an unsupported
combination of winds and individual particle clocks. The corrected
serial test uses the shared clock. All volume runs retain individual
particle clocks. Physical radiation, enriched cooling, shielding and
a resolved population comparison remain open.
