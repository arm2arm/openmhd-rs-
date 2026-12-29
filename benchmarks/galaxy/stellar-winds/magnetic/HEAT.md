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

## Runs

`warmed_thermal` and `warmed_kinetic` start from the same states and the same field as the runs with the force alone.

1. The thermal galaxy with cells of 100 pc, as a trial. The program also repeats the trial without a force, which has to end with the
   bytes of `fda675976`, and the one with the force alone, which has to print the numbers of `a25af7221`.
2. If every check of the trial passes, both galaxies with cells of 48 pc.

**The limits** are those of the runs with the force, checked at the start and at every fourth step. One is new:

- The gain of the field, the work and the heat add up to zero within 10⁻⁷ of the magnetic energy at every check.

These are results without a limit: the heat given and taken, the growth of the magnetic energy against the run with the force
alone, and the gas within 9 kpc of the axis and 1 kpc of the plane next to the run without a field.
