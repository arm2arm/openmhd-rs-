# The field warms the gas

**Registered 29 December 2026 before the first run on a galaxy.** In the [runs with the force](FORCE.md) the thermal galaxy
lost up to 23% of the work against the field: the fits smooth the field, and that energy was gone. Here it becomes heat of the
gas. This is off by default. Without it the gas has the same bytes as before.

## The scheme

[`Carried::warming`](../../../../crates/galaxy-sim/src/magnetic/carried/heat.rs) switches it on, together with the force. Every cell has
an account of the energy that its field should have. In a unit of time it changes by

−(work of the field) − Σ S [p · v + ½B² (v − w) · n],

where p is the momentum of the [force](FORCE.md#the-scheme) through a unit of the face, v the velocity of the gas there and w that of the
face. What one cell gets the other loses. After each step of the gas the account is compared with V B²/2 from the fits. The difference
becomes heat, and the account starts again from the fits. When cells split or merge, the account moves with the volume as
the mass does. **The energy of gas and field together is conserved to rounding.**

- The fits reach over two rings of neighbours. So the cells share the heat by mass over two rings.
- The heat has either sign. Where the fits give a cell too much field, the gas pays for it, at most with half of its heat above
  its floor at once. The rest waits in the same tracer as unpaid work of gravity.
- In gas on the equation of state of star formation, and where gas cools, the heat goes the way of all other heat there.

**This does not make the scheme one for strong fields.** The Riemann solver still does not know the field. This is a scheme of
this project and not the one of [Springel, Mayer & Pakmor (2026)](https://arxiv.org/abs/2609.35989).

## Tests with known answers

They run in CI as `magnetic::carried::heat::tests`. Their limits were set after the first measurement.

- **Conservation.** The energy of gas and field changes by less than 10⁻¹³ in the [sheet](FORCE.md#tests-with-known-answers), and by less than 10⁻¹² in
  a turning ring with splits, mergers and a new order of the cells. A run goes on from its two files to the last bit.
- **Shock.** Two streams with a field along the shock meet at 1.0 times the speed of sound. The magnetic pressure is 0.53 of the gas
  pressure before the shock. The answer follows from the conservation of mass, momentum and energy.

The finer meshes ran once at `75c023ef7` ([output](heat/unit.txt)).

**The heat is not well placed.** Most of what cells give and take in the sheet is energy that the fits move between neighbours, and
not a loss. The mean error of the entropy, which should not change, is larger with heat:

| Cells of the sheet | 12³ | 24³ | 36³ | 48³ |
| --- | ---: | ---: | ---: | ---: |
| Net heat over work | 5.5% | 5.0% | 2.6% | 1.6% |
| Error of the entropy, force alone | 0.16% | 0.04% | 0.01% | 0.01% |
| Error of the entropy, with heat | 0.50% | 0.34% | 0.19% | 0.12% |

**The force alone fails in the shock.** Errors behind it, with 96 to 384 cells across the box:

| Cells along x | 96 | 192 | 288 | 384 |
| --- | ---: | ---: | ---: | ---: |
| Gas pressure, force alone | -4.7% | -1.2% | +5.4% | **+18.0%** |
| Gas pressure, with heat | -4.3% | -2.4% | -2.6% | -3.7% |
| Density, force alone | -2.9% | -1.3% | -1.2% | -2.0% |
| Density, with heat | -3.0% | -1.5% | -1.1% | -0.9% |
| Field, force alone | -1.8% | -1.1% | -1.9% | -2.9% |
| Field, with heat | -2.0% | -1.2% | -1.8% | -1.9% |

With the force alone the gas behind the shock gets energy from nowhere, and more of it with smaller cells. The conserved energy
prevents that. **But the errors with heat do not converge either:** those of the pressure and the field stop falling at about 2 to 4%. Why is open. Neither
scheme should be used where magnetic shocks matter.

## Runs

`warmed_thermal` and `warmed_kinetic` start from the same states and the same field as the runs with the force alone.

1. The thermal galaxy with cells of 100 pc, as a trial. The program also repeats the trial without a force, which has to end with the
   bytes of `fda675976`, and the one with the force alone, which has to print the numbers of `a25af7221`.
2. If every check of the trial passes, both galaxies with cells of 48 pc.

**The limits** are those of the runs with the force, checked at the start and at every fourth step. One is new:

- The gain of the field, the work and the heat add up to zero within 10⁻⁷ of the magnetic energy at every check.

These are results without a limit: the heat given and taken, the growth of the magnetic energy against the run with the force
alone, and the gas within 9 kpc of the axis and 1 kpc of the plane next to the run without a field.

## Results with cells of 100 pc

The trial ran at `75c023ef7` on 29 December 2026 and passes every check ([log](heat/thermal-100.txt)). Without a force the program ends with the
bytes of `fda675976` ([log](heat/off-100.txt)), and with the force alone it prints the numbers of `a25af7221`. The [reader](heat/report.py) computes
each verdict again.
