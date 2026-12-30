# A magnetic field in the gas box

Registered on 30 December 2026. The two boxes of this project had been seen, and AREPO had not run with a field. It belongs to the two open magnetic items of C2 in the [roadmap](../../../../docs/ROADMAP.md).
A limit is not changed after its result is known, and a failure stays in the record.

## What is new

The [gas box](../README.md) had no magnetic field. The galaxies have one since 29 December: a vector potential that the gas
[carries along](../../../galaxy/stellar-winds/magnetic/CARRIED.md), that [pushes](../../../galaxy/stellar-winds/magnetic/FORCE.md) and
[warms](../../../galaxy/stellar-winds/magnetic/HEAT.md) the gas, with an optional [damping](../../../galaxy/stellar-winds/magnetic/DAMPING.md) of the smallest waves.
[`Universe::carry`](../../../../crates/galaxy-sim/src/cosmic.rs) now brings it into the expanding box.

**This is the scheme of this project and not the one of Springel, Mayer & Pakmor (2026).** Both evolve a vector potential. The way it is evolved differs.

## Equations

x is the comoving place, u = a² dx/dt and ds = dt / a², as for the gas. With the comoving field b = a² B = ∇ₓ × A:

- ∂b/∂s = ∇ₓ × (u × b), as without expansion. The potential in the box is therefore carried as before.
- In the units of the box, where the pressure is a⁵ P, the magnetic pressure a⁵ B²/2 is a b²/2.

So the program holds the field √a b. Its pressure and tension have the usual form, and the tested code for them did not change.
After each step the potential is multiplied by the root of the growth of a. The energy of the field then grows by E dln(a), which is booked, so that the sum of
all energies can be checked. The [review of the conventions](../../magnetic-expansion/CONVENTIONS.md) of the paper's Appendix A came to the same powers of a.

A uniform field has no periodic potential. It is kept apart, and gas that moves by −ξ adds B₀ × ξ to the potential, with the exact term of second order.

## Tests with known answers

In [cosmic_magnetic.rs](../../../../crates/galaxy-sim/tests/cosmic_magnetic.rs). Their limits are in the code. The first runs showed two errors of the tests themselves (the sign of
the gravitational energy, and dark matter on a lattice that pulls single cells sideways) and none of the program.

| Test | What must hold |
|---|---|
| Uniform gas from a = 0.1 to 0.2 | the comoving potential stays, the magnetic energy falls as 1/a⁴ and the heat as 1/a² |
| Plane wave that collapses, field in the plane | b follows the density of the gas until a = 0.6, with a mean error below 2% at 32³ and below 0.4 of that at 16³ |
| Sound and gravity across a field | the wave follows its equation, with the field three times as stiff as the gas at the start |
| Alfvén wave along a field | speed and field follow their equation within 2% at 32³, and the error falls to below 0.4 from 16³ |
| Sum of all energies in the last two | open by less than 1e-4 of heat and motion |
| Files | a stored field comes back to the last bit, and only for its own state |

## The box

`cosmic-box gas-magnetic START.csv GROUP 1 HOURS FOLDER 1e-14`: the gas box from z = 63 to 0 with a field that is uniform at the start, along z, of 1e-14 comoving h gauss.
It is far too weak to move the gas, so the field in units of the seed does not depend on the seed. Everything below is in these units.

AREPO runs with [arepo.sh](arepo.sh) from the same first state, as in the [comparison without a field](../arepo/PROTOCOL.md), with `MHD`, `MHD_POWELL`, `MHD_POWELL_LIMIT_TIMESTEP`, `MHD_SEEDFIELD` and `RIEMANN_HLLD`
in its `Config.sh`, `MHDSeedDir 4` and `MHDSeedValue 1e-14`. AREPO evolves the field itself and removes its divergence after Powell et al. (1999); here it is the curl of a potential.
So the comparison tests two different methods.

| Run | Cells | Program |
|---|---|---|
| `magnetic-32`, `magnetic-64` | 32³, 64³ | `cosmic-box gas-magnetic` |
| `arepo-magnetic-32`, `arepo-magnetic-64` | 32³, 64³ | AREPO |

The first two are complete and count as they are, because the same program would repeat them to the last bit. The limits below come from them.

## What the two boxes of this project gave

[field.py](field.py) measures the size of the field, over its seed, at z = 0. The bins hold gas of one density over the mean, and the numbers are medians by mass.

| | 32³ | 64³ | Ratio |
|---|---:|---:|---:|
| Mean by volume | 1.28 | 1.51 | 1.18 |
| Root mean square by volume | 2.30 | 5.90 | 2.57 |
| Mean by mass in the largest halo | 48.5 | 194 | 4.0 |
| Density 0.03 to 0.1 | 0.492 | 0.396 | 0.80 |
| 0.1 to 0.3 | 0.671 | 0.640 | 0.95 |
| 0.3 to 1 | 1.07 | 1.10 | 1.03 |
| 1 to 3 | 1.75 | 2.12 | 1.21 |
| 3 to 10 | 3.37 | 5.15 | 1.53 |
| 10 to 30 | 6.94 | 13.1 | 1.89 |
| 30 to 100 | 15.9 | 27.7 | 1.74 |
| 100 to 300 | 26.2 | 49.8 | 1.90 |
| 300 to 1000 | 38.2 | 83.4 | 2.18 |
| 1000 to 3000 | 56.4 | 152 | 2.70 |
| 3000 to 10 000 | 105 | 314 | 2.99 |

**The damping warms the gas.** It also brakes the ordinary motion of the gas, as [it does in galaxies](../../../galaxy/stellar-winds/magnetic/DAMPING.md),
with a stress that grows as the field and not as its square. At 64³ this turned 4513 units of motion into heat, 1.8 million times the energy of the field but only 5e-7 of the heat of the gas.
A seed of 1e-9 h gauss would warm the gas by about 5%. The results here hold for weak seeds, up to about 1e-10 h gauss.

In thin gas the field follows from the compression alone, and the grid does not matter much. In dense gas the motions stretch it, and a finer grid has more of them.
No size of the field in haloes can therefore be taken from these boxes.

## Limits

### The boxes of this project

| Quantity | Limit |
|---|---|
| Heat and mass of the largest halo against [the same box without a field](../angle/README.md), both grids | 1% |
| Energy equation, open part over kinetic energy | 2% |
| Change of the gas mass | 1e-10 |
| Energy of the field against the sum of all that it gained and lost. The table holds nine digits, which leaves open up to 2.6% at 32³ | 3% |
| Change from 32³ to 64³ of the median field, each bin below the mean density | 25% |

### Against AREPO at 64³

A difference is a factor, in either direction. It may be as large as the change of the boxes above from 32³ to 64³, rounded up. A smaller one is less than what the grid leaves open.

| Quantity | Factor |
|---|---:|
| Median field, each bin below the mean density | 1.25 |
| Median field, each bin from 1 to 10 | 1.6 |
| Median field, each bin from 10 to 300 | 2 |
| Median field, each bin above 300 with at least 100 cells in both | 3 |
| Mean field by volume | 1.25 |
| Mean field by mass in the largest halo | 4 |

Both limits of this comparison are wide. It can show an error in the powers of a, in the units or in the freezing of the field, and not which method is the better one.

Reported without a limit: all numbers at 32³ against AREPO, the growth from 32³ to 64³ in dense gas in both codes, the peak, and h|∇·b|/|b|, with h the cube root of the volume.
For this program it is measured with a linear fit to the neighbours and with the fluxes through the faces, for AREPO with its own estimate. These are three different operators. The field of this program is a curl of a potential
and not free of divergence for either of its two.

## What follows

If every limit holds, both magnetic items of C2 can be closed for this scheme, with the box as a test of flux freezing in thin gas and an open question in haloes.
If one fails, the second item stays open and no limit changes. This is no test of a dynamo, of a strong field or of runs on several processes: the field needs an undivided box so far.
