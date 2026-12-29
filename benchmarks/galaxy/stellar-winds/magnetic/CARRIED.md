# A field that the gas carries along

**Registered 29 December 2026 before the first run on a galaxy.** The [settled discs](SETTLED.md)
showed that cells of 48 pc can hold the starting field. Here the field evolves. The gas moves, stretches
and compresses it, and **the field does not act on the gas**. In the settled runs its pressure
stayed below 0.4% of the gas pressure. This is a first step towards the matched magnetic pair of
[#486](https://github.com/arm2arm/openmhd-rs-/issues/486), and it does not replace it.

## The scheme

[`Carried`](../../../../crates/galaxy-sim/src/magnetic/carried.rs) keeps a vector potential A at the centre of
every gas cell. After a gas step the way of the gas is followed back from the new centre x to X(x), with
Heun's rule and the velocities and their gradients before and after the step. With ξ = X − x,

A′ᵢ(x) = Aᵢ(X) − Σ ξₖ ∂ₗAₖ(X) ∂ᵢXₗ.

This is the exact law ∇X · A(X) of ideal induction, less the gradient of ξ · A(X), which leaves B = ∇ × A as it is.
To first order the change is the electric field of ideal MHD. A(X) and its slopes come from the
quadratic fit over two rings of neighbours that also gives B. Where a cell splits or merges, the same fit gives A
at the new centres. A value read between the centres may leave the range of the cell and
its neighbours by 5% of that range. Cells without a field get none below 10⁻⁸ of the largest
A. Cells at a wall hold none, and a run stops if more than 10⁻⁴ of the largest A comes next to them.

This is a scheme of this project. It is not the one of [Springel, Mayer & Pakmor (2026)](https://arxiv.org/abs/2609.35989), it has no
cleaning, and it does not use the periodic magnetic solver of this repository.

## Tests with known answers

They run in CI as `magnetic::carried::tests`. The error is Σ V|B − B exact| / Σ V|B exact|. The last column is the
error when the exact potential is put on the same mesh, so it belongs to the cells and the fit.

| Test | Cells | Followed field | Exact potential |
| --- | ---: | ---: | ---: |
| Vortex that winds the field, sites follow the gas | 16³ / 24³ / 36³ | 75% / 45% / 24% | 65% / 35% / 18% |
| The same, sites at rest | 16³ / 24³ / 36³ | 73% / 41% / 21% | 66% / 36% / 18% |
| Collapse to half of the volume, sites follow the gas | 24³ / 36³ | 41% / 21% | 35% / 17% |
| The same, sites at rest | 24³ / 36³ | 70% / 41% | 53% / 28% |
| Vortex in the gas solver, 539 splits, 125 mergers | 20³ | 42% | 38% |

The fields in these tests are only a few cells wide, which is why the errors are large. They fall with order 1.5 to 1.7 in the
cell size, and they do not depend on the number of steps. The gas is the same to the last bit with and
without the field, and so is a run that goes on from its files.

## Runs

`carried_thermal` and `carried_kinetic` start from the refined states at 100 Myr of the runs at `5626b0726`, put the
starting field of the settled runs on them (R = 9 kpc, H = 0.6 kpc, peak 0.1 μG) and follow it for 5 Myr.

1. A trial of the thermal galaxy with cells of 100 pc. It is too coarse to hold the field and has no limit on it.
   It has to reach 5 Myr with the same gas as before.
2. Then the thermal and the kinetic galaxy with cells of 48 pc.

**Added 29 December 2026, 12:19 UTC, when the 100 pc trial had passed and both 48 pc runs had shown only their start.**

3. If every check of both 48 pc runs passes, both galaxies with cells of 40 pc, from the refined states of the 40 pc
   runs at `5626b0726`, with the same program and limits.

The growth of the magnetic energy is E/E₀ − 1, with the E₀ of the same run at its start. **It counts as settled for a galaxy if the
values at 5 Myr for 48 and 40 pc differ by at most 0.02.** Otherwise it still depends on the cells. The peak is the value of a
single cell and has no such rule.

## Limits, checked at the start and at every fourth step

- Every cell in the field has a quadratic fit for B.
- Σ V h|∇·B| / Σ V|B| is at most 0.1 with a linear fit and with the fluxes through the faces.
- At most 1% of the magnetic energy is in cells where the magnetic pressure exceeds a tenth of the gas pressure. A
  run stops there, because the gas would feel the field.
- The total mass changes by less than 10⁻¹¹.
- **At the end the gas has the same bytes as in the settled run without a field.**

The energy, the peak, the part of the energy around the axis and its spread away from the plane are results and have no
limit. No exact answer is known for them. A run at 40 pc would have to show how far they depend on the cells.
