# The gas box against AREPO, from the same initial state

Written on 29 December 2026, before the first run of AREPO. A limit is not changed after its result is known.
A failure stays in the record.

## Why

The [gas box](../README.md) passes its own limits, but its temperatures have not converged. Roadmap item C2 asks for a
comparison with AREPO from matched initial conditions. AREPO is the moving-mesh code of the method paper's authors.

The public version is built from [its repository](https://gitlab.mpcdf.mpg.de/vrs/arepo) at commit `351aa811`. It has the
GPL v3 licence. It runs as a separate program. None of its source enters this repository, and only its documentation was read
for the settings. The code is described by Springel (2010, MNRAS 401, 791), Pakmor et al. (2016, MNRAS 455, 1134) and
Weinberger, Springel & Pakmor (2020, ApJS 248, 32).

## Runs

Every run starts from `a-0.0156.bin`, the state of `cosmic-box` at z = 63. `start.py` converts it: the same sites, gas masses,
temperatures, velocities and dark matter particles.

| Name | Gas cells | AREPO joins and splits cells | Compared with |
|---|---|---|---|
| `arepo-32`, `arepo-64` | 32³, 64³ | no | `cosmic-box gas` |
| `arepo-refined-32`, `arepo-refined-64` | 32³, 64³ | yes, outside 0.5 to 2 times the mean mass | `cosmic-box gas-refined` |

A 128³ run follows if the 64³ runs finish within four hours on one node.

The physics is matched: Ωm = 0.308, ΩΛ = 0.692, Ωb = 0.0482, a box of 50 Mpc/h, γ = 5/3, no cooling and no magnetic field.
So are the comoving spline softening, 0.04 of the mean spacing for both kinds of matter, and the gravity mesh, twice as many
cells along the box as particles.

The accuracy settings of AREPO are those of its own cosmological example. They are in `Config.sh` and `param.txt`, here for `arepo-64`. At 32³ `PMGRID` is 64 and all softening
lengths are 0.0625. (AREPO wants two softening types, so gas and dark matter have one each with the same length. The first
build asked for this before any run.) The refined runs add `REFINEMENT_SPLIT_CELLS` and `REFINEMENT_MERGE_CELLS` to the first file, and to the second
`ReferenceGasPartMass 0`, `TargetGasMassFactor 1`, `RefinementCriterion 1` and `DerefinementCriterion 1`. These things differ on purpose, because each code runs as its users run it:

- AREPO gives every cell and particle its own time step.
- AREPO finds the heat of cold gas from the total energy alone. `cosmic-box` also carries the entropy of gas below 10 000 K.
- The Riemann solver, the gradient limits and the rule that keeps cells round are AREPO's own.

## Limits

At z = 0, between the two codes at 64³. They hold for the pair without joining and splitting and for the pair with it.

| Quantity | Limit |
|---|---|
| Power of all matter, each shell with k below a quarter of the particles' Nyquist wavenumber (1.0 h/Mpc) | 2% |
| Power of the gas, each shell with k < 0.4 h/Mpc | 5% |
| M200 of the largest halo | 5% |
| Its gas over the cosmic share | 5% |
| Its temperature | 10% |
| Mean temperature of the gas by mass | 10% |
| Number of dark matter halos with at least 100 particles, linking length 0.2 | 10% |

The first two and the way to measure them come from the [first protocol](../PROTOCOL.md). The temperature limits are the change of
`cosmic-box` from 64³ to 128³, which is 10% for the mean and 6% for the halo, rounded up. A difference below that is smaller
than what the grid leaves open.

Reported without a limit: all numbers at 32³, the temperature of the median cell, the gas mass above 100 000 K, the profiles of the
halo, the masses of the cells, steps and run time.

**If a limit fails**, the pair counts as not in agreement, and the profile and temperature tables must show where the codes
part. A 128³ pair may then test whether the difference falls with the grid, but it does not replace the verdict at 64³.

`compare.py` reads both states with the functions of [judge.py](../judge.py).

This is a comparison of two codes in one small box. It does not show that either is right, and it says nothing about magnetic fields.
