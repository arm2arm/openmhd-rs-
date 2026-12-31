# The first quarter improves, then the pressure work gets worse

**Do not feed the material pressure into the solver.** It increases
absolute work error by **3.74–5.27% in every complete crossing**.
All 24 comparisons fail that one [registered condition](PROTOCOL.md).
The [decision](rows/verdict.json) retains both sides, two successive
intervals, three resolutions and two clocks. The original midpoint
estimate also fails all 24, increasing work error by 5.13–7.81%.

In contrast, errors in the profiles reconstructed on these same
measured paths decrease for all four fields. With the new estimate
the reductions are 31.99–40.35% for density, 14.97–17.03% for
velocity, 18.19–21.62% for internal energy per mass and 29.81–39.32%
for pressure. Those profile errors include the local split even when
the trial falls back to native work. They say how well the recorded
states can be represented. Nothing here demonstrates a more accurate
dynamical evolution.

## Where the error enters

The table shows percentage changes in the sum of absolute work errors
over the measured mass. Negative means smaller error than native.
The range spans all 24 comparisons. Each quarter has 16 or 32 steps,
depending on the rate. The count is for the true crossing interval.

| Fraction of crossing | Previous midpoint | Material entropy | Material steps changed |
| --- | ---: | ---: | ---: |
| 0–¼ | +1.81 to +3.19% | −4.69 to −3.00% | All |
| ¼–½ | +3.07 to +5.47% | +1.09 to +1.90% | All |
| ½–¾ | +16.67 to +23.69% | +11.13 to +16.12% | 12–26 |
| ¾–1 | +2.03 to +5.77% | +8.93 to +15.39% | None |

The split is supported at all 2,304 true transitions. The material
pressure changes 1,592 of them. The original reversible-compression
guard blocks 712, including the entire last quarter. At 598 other
locations the pressure change occurs exactly one interval upstream.
These upstream changes account for the entire fourth-quarter loss.
The net penalty also survives if only the true interval is scored,
where absolute work error rises 4.02–4.68%. Removing upstream edits
alone would still fail.

The [previous sparse sample](../RESULTS.md) found no true corrections
at 128 and 256 layers. That sample always ended at a layer boundary.
Dense output resolves the earlier corrections and confirms the missed
late ones. The old heat-profile failures on the sparse histories
remain recorded. The two samples answer different questions.

## Work during both complete crossings

The first exact interval index on each side is N/8, counted from zero.
Observe it and the next interval from t = 1/16 through 1/16 + 1/N.
The time window is shorter on finer grids. Compare methods within
each row. These totals alone cannot give a convergence order.
Each pair of entries is the sum of absolute work errors in the whole
measured mass on one side during the first and second crossing. The two
sides agree to the shown precision and were evaluated independently.
The original native method is best in every row.

| N | Rate | Native | Previous midpoint | Material entropy | Corrected true steps |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 16 | .014655 / .014512 | .015796 / .015646 | .015414 / .015255 | 45 / 44 of 64 |
| 64 | 32 | .014654 / .014514 | .015776 / .015625 | .015395 / .015279 | 90 / 89 of 128 |
| 128 | 16 | .008082 / .008544 | .008605 / .009086 | .008466 / .008931 | 44 / 44 of 64 |
| 128 | 32 | .008086 / .008546 | .008622 / .009078 | .008469 / .008933 | 88 / 88 of 128 |
| 256 | 16 | .004926 / .005218 | .005195 / .005492 | .005114 / .005414 | 44 / 44 of 64 |
| 256 | 32 | .004932 / .005218 | .005196 / .005486 | .005120 / .005414 | 88 / 88 of 128 |

## Why track the material separately?

Write s = ln(K / Kᵤ), where K = p V^γ. In the exact sharp solution,
the average entropy of the parcels is f ln(Kᴅ / Kᵤ). Every parcel
that crosses gains entropy and the others keep their entropy. If
we compress the same data to a single averaged volume and heat, its
inferred entropy can fall near the end. In fact

    e(f) = f eᴅ + (1−f)eᵤ
    V(f) = f Vᴅ + (1−f)Vᵤ
    de/dV = −(pᴅ+pᵤ)/2.

The sign of the entropy change of the mixed state follows
de + p(f) dV. Once p(f) exceeds the secant pressure, that sign is
negative because dV < 0. In the manufactured test the unfiltered
material estimate recovers the exact 1.725 pressure to within
6.1 × 10⁻¹⁴. The original reversible-compression guard still
rejects the last 39 of 128 transitions. A uniform boost in either
direction leaves the result unchanged.

The observable estimate uses the old and new **native** positions,
velocities and heat to locate material in the two states. Its raw
work follows the entropy carried by the three mass strips. The change
in a strip's kinetic energy includes both its bulk motion and its
remaining variance. Their sum recovers the measured nodal kinetic
energy with a velocity linear in mass. The calculation does not create
kinetic energy to match the sharp solution. The exact front enters
only when scoring errors. Every trial is separate and the next step
starts from the original history.

## What is missing from the measured layers?

In the sharp solution at half crossing the kinetic variance energy
per mass is 0.158203125. The observed linear velocity has only
**14.54–15.01%** of this amount at that phase. On the true crossing
the raw pressure inferred from entropy transport ranges from 1.4570
to 1.5696. This is below the exact sharp secant pressure. The measured
width change also differs from the sharp one, so imposing the exact
pressure would not by itself recover the correct work.

In the native histories the single mixed gas state has no entropy
loss above 10⁻¹². Reconstructing the two pieces independently at each
endpoint reveals a different issue. For mass that stays downstream
the inferred entropy falls on 716 of the 2,304 transitions. For mass
that stays upstream it falls on 796. The inferred mass-weighted
component entropy falls on 54. Newly shocked mass always gains entropy.
These are inconsistencies of the reconstructed parcel histories.
They do not overturn the native balance checks. Imposing reversible
persistent gas and positive shock heating in the trial removes those
parcel losses, yet worsens the measured work.

A next isolated test should examine whether an explicitly evolved
relative velocity and a persistent material boundary can carry the
missing kinetic variance through a complete crossing. Such a test
would have to balance that energy against the work of the same
two nodal impulses. It must keep the original entropy and work
limits. No such evolution was started.

## Provenance and scope

All 18 REANA workflows completed. The temporary observer build passed
formatting and targeted Clippy. Seven algebra and three Rust controls
passed. Each of six isolated restarts matched every overlapping
native record byte for byte, 1,152 STEP records and 34 complete frames.
All 198 previously saved pairs and all dense pairs passed the balance
audit. Maximum native energy drift was 8.88 × 10⁻¹⁵, maximum absolute
per-step thermal plus kinetic change was 3.33 × 10⁻¹⁶ and the largest
component or trial work closure residual was 7.50 × 10⁻¹⁶ or less.

The C2 expanding shock remains open. The [inertia trial](../../inertia/RESULTS.md)
missed the radius (+47.54% against 30%) and total heat (+11.67%
against 10%) at a = 1.20 on both clocks. Its pre-fold heating increase
also stands. This isolated gas test omits expansion, gravity and
magnetic fields. It changes no production code or threshold.

[Replay commands, input identities and receipts](REPLAY.md)
