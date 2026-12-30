# Damping between cells

**Registered 30 December 2026 before the first run on a galaxy.** The magnetic force is [unstable in strong fields](SHOCK.md): neighbouring
cells push each other back and forth, more and more, even in gas at rest. This damps it. It is off by default.

## The scheme

[`Carried::damped`](../../../../crates/galaxy-sim/src/magnetic/carried/damp.rs) switches it on, together with the force and the [heat](HEAT.md). At each face the
fits of the two cells give two values of the velocity and of the potential. The difference is damped with the Alfvén speed s there:

- the momentum ½ ρ s (vₗ − vᵣ) passes through each unit of the face, and
- 0.03 times ½ s (Aₗ − Aᵣ) of the potential.

In a smooth field the two values agree nearly, and little happens. The energy of gas and field stays conserved to rounding.

**A run stops by itself before the force can be unstable.** Without damping it adds up the growth that a disturbance can have at most, 0.75 times
the ratio of magnetic to gas pressure for each crossing of a cell by sound, and stops at one power of e. With damping it stops where
the ratio exceeds 1.

## Runs

`damped_thermal` and `damped_kinetic` start from the same states and the same field as the runs without damping.

1. The thermal galaxy with cells of 100 pc, as a trial. The program also repeats the three trials without damping: without a force it has to
   end with the bytes of `fda675976`, with the force alone to print the numbers of `a25af7221`, and with heat those of `75c023ef7`.
2. If every check of the trial passes, both galaxies with cells of 48 pc.

**The limits** are those of the [runs with heat](HEAT.md#runs), and one more: the growth of the magnetic energy at 5 Myr differs by at most 0.02 from
that of the run with heat and without damping.
