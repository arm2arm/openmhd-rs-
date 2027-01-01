# The gas profiles respond to gravitational work on transported mass

**Omitting one work term brings all eight 200 kpc/h gas fractions
closer to AREPO at both resolutions, but fails energy conservation
on both grids. Keep the term.** At 64³ the median enclosed gas mass
excess at that radius falls from 59.9% to 2.4%. The box gains energy
equal to 2.61% of its kinetic energy, exceeding the 2% limit.

[Design](PROTOCOL.md) · [32³ comparison](evidence/response-32.json) ·
[64³ comparison](evidence/response-64.json) ·
[REANA records](evidence/receipts.json) · [Replay](REPLAY.md)

## One change to the original trajectories

Gas can cross between moving cells in a gravitational field. In the
production update, the work associated with this transport enters a
signed energy reservoir. The next gas update determines how much to
turn into heat. The [temporary experiment](suppress.py) multiplies
only this contribution by zero in the nonmagnetic flow function at
`8f1bc4620`. It retains the reservoir, ordinary gravitational kicks,
entropy recovery, mesh motion and timestep rules. The trajectories
and their step counts can consequently differ. This differs from
deleting a column in a completed energy budget.

The unrefined, periodic 50 comoving Mpc/h box starts at z = 63,
restarts at z = 10 and stops at z = 1.5. Both grids have equal
counts of gas cells and dark particles, γ = 5/3, a shared clock,
binary64 state and Collapsing mesh motion. No radiative cooling,
magnetic field, stellar source or black hole enters this comparison.
The earlier [z = 0 test](../../../../../../../gas-box/angle/heat/README.md)
used Angled motion and different observables.

## Profiles at fixed dark IDs

At each resolution use the [same eight ID sets](../PROFILES.md)
as the original comparison. Follow their centres in the new run.
No halo is removed or added based on the modified outcome. Gas and
dark masses include every cell centre or particle inside each physical
sphere. The original OpenMHD and AREPO clocks remain a = 0.4 and
0.3993654. The table gives medians of individual OpenMHD / AREPO
ratios inside 200 physical kpc/h. Thermal energy is per unit gas mass.
F is gas mass divided by total mass and then by Ωb/Ωm. The last
column is the median absolute difference in F.

| Grid | Work on transported gas | Gas mass | Dark mass | Thermal energy | Median absolute gap |
| --- | --- | ---: | ---: | ---: | ---: |
| 32³ | Included | 4.664 | 1.048 | 0.423 | 0.6270 |
| 32³ | Omitted | 0.910 | 0.943 | 1.016 | 0.0562 |
| 64³ | Included | 1.599 | 1.010 | 0.838 | 0.3159 |
| 64³ | Omitted | 1.024 | 0.998 | 1.031 | 0.0143 |

At the higher mass cut there is only one common pair. At 200 kpc/h
the signed F difference for this pair changes from +0.622 to −0.045
at 32³ and from +0.312 to +0.039 at 64³.

| Physical kpc/h | 64³ median absolute gap with work | Without | Smaller gap, 64³ | Smaller gap, 32³ |
| ---: | ---: | ---: | ---: | ---: |
| 50  | 0.4145 | 0.0354 | 7/8 | 3/8 |
| 100 | 0.4389 | 0.0213 | 8/8 | 8/8 |
| 200 | 0.3159 | 0.0143 | 8/8 | 8/8 |
| 400 | 0.1191 | 0.0405 | 8/8 | 8/8 |
| 800 | 0.0227 | 0.0203 | 5/8 | 8/8 |

Five 32³ differences at 50 kpc/h are unchanged. Only one original
coarse sphere contains gas centres in both codes there. The outer
fine-grid comparison is mixed. Three of the eight gaps widen at
800 kpc/h.

## Why the modified solver fails

The energy account adds gas heat, signed deferred work, gas and dark
kinetic energy and the integrated gravitational term. Subtract the
true opening account, divide by current kinetic energy and retain the
sign. The second check uses the first printed history row at step 3
as the origin. Both require an absolute value at most 2%. The two
checks agree on each verdict. Values below use the true opening.

| Redshift | 32³ with work | 32³ without | 64³ with work | 64³ without |
| ---: | ---: | ---: | ---: | ---: |
| 7   | −0.056% | +0.057% | +0.001% | +0.147% |
| 5   | −0.040% | +0.198% | −0.004% | +0.541% |
| 4   | −0.038% | +0.450% | −0.009% | +1.026% |
| 3   | −0.032% | +1.191% | −0.035% | +1.707% |
| 2   | −0.070% | **+2.654%** | −0.070% | **+2.375%** |
| 1.5 | −0.142% | **+3.544%** | −0.075% | **+2.614%** |

At the final epoch the modified 64³ box contains 31.6% more heat
than the original. Its unbalanced energy is 44.7% of its own heat.
The original [32³](evidence/budget-32.json) and
[64³](evidence/budget-64.json) runs passed all twelve checks of the
saved outputs. The two modified runs finished in
[504](evidence/suppressed-32.json) and [905](evidence/suppressed-64.json)
steps. Both passed the ID, restart, entropy, partition, momentum,
mass, volume and no-retry checks. Both failed both energy accounts
at the last two outputs.

All 15 REANA workflows completed, including a temporary diagnostic
build, eight ID tests, two production budget checks, two modified
trajectories and two comparisons. Formatting and Clippy passed.
The workspace tests were compiled and the eight ID tests executed.
The changed profiles show sensitivity to the work term. They cannot
establish the exact AREPO implementation, the correct physical gas
profile, or convergence. The production code and C2 limits are unchanged.

The [donor-density check](slip/README.md) retains the work and changes
only how the volume correction contributes to it. This restores the
first mass moment in a closed box. At z = 1.5 the sum of absolute
work changes in one step is 6.17 and 3.77 parts per million of the
absolute transport work on 32³ and 64³ respectively.
