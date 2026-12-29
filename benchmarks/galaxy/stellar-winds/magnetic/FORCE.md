# The carried field pushes the gas

**Registered 29 December 2026 before the first run on a galaxy.** In the [runs without a force](CARRIED.md) the
magnetic pressure reached a tenth of the gas pressure in a few cells of the thermal galaxy after 5 Myr. Here the field acts on
the gas. It is off by default, and without it the gas has the same bytes as before.

## The scheme

[`Carried::force`](../../../../crates/galaxy-sim/src/magnetic/carried/force.rs) switches it on. The momentum that passes through a face of
area S from left to right in a unit of time is

S (½B² n − B (B · n)).

B on the face is the mean of what the quadratic fits of the two cells give at its centre. What one cell gets the other
loses, so the momentum of the gas is conserved. The force changes the momentum and the kinetic energy that belongs to
it, and heat stays. Half of the push comes before a step of the gas and half after it. The length of the step follows from
√(c² + B²/ρ) instead of the speed of sound c.

**This is for weak fields.** The Riemann solver does not know the field. Magnetic shocks have no dissipation of their own,
and the energy that the fits lose does not turn into heat. This is a scheme of this project and not the one of
[Springel, Mayer & Pakmor (2026)](https://arxiv.org/abs/2609.35989).

## Tests with known answers

They run in CI as `magnetic::carried::force::tests`, in a periodic box with a jittered mesh that follows the gas. Their limits were set
after the first measurement. They guard the scheme against changes and are no independent prediction.

- **Uniform field.** The force is zero to rounding. The forces of any field add up to zero.
- **Strings.** The gas shakes across a field of strength cos(2πx), so every field line swings with its own Alfvén speed. Tension.
- **Sheet.** Magnetic pressure pushes a resting gas. The answer comes from a one-dimensional calculation with 2,000 zones. The
  magnetic pressure starts at up to 0.32 of the gas pressure.
- **Ring.** A closed ring of field, in gas that turns with the Alfvén speed. Tension holds the gas on its way, and nothing changes.

Errors of the velocity, relative to its mean size, or for the strings to the amplitude:

| Test | 12³ | 16³ | 24³ | 36³ | 48³ | No force |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Strings | 20% | 11% | 6.1% | 3.9% | | 83% |
| Sheet | 88% | 49% | 19% | 7.9% | 4.2% | 100% |
| Ring | 88% | 69% | 39% | 20% | 12% | 120% |

The meshes with 36³ and 48³ cells ran once at `a25af7221` ([output](force/unit.txt)). Between the two finest meshes the order is 2.2 for the
sheet, 1.8 for the ring and only 1.1 for the strings, whose exact solution leaves out the pressure of the wave.

The total energy changes by 0.6% of the magnetic energy for the strings at 16³, and by 7% of the work of the field for the sheet.
A run with splits goes on from its two files to the last bit.

## Runs

`forced_thermal` and `forced_kinetic` start from the same refined states and the same field as the runs without a force.

1. The thermal galaxy with cells of 100 pc, as a trial. The program also repeats the trial without a force, which has to end with the bytes of
   `fda675976`.
2. If every check of the trial passes, both galaxies with cells of 48 pc.
3. If every check of those passes, both galaxies with cells of 40 pc.

**The limits are those of the runs without a force**, checked at the start and at every fourth step, except for the last one there: the
gas now has to differ. The growth of the magnetic energy at 5 Myr counts as settled for a galaxy if 48 and 40 pc differ by at
most 0.02, as before.

These are results without a limit: the difference of the growth from the run without a force, the work of the field, and for
the gas within 9 kpc of the axis and 1 kpc of the plane the mass, the mean height, the motions and the heat, each next to the run
without a field.
