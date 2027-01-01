# How much does hot carbon cooling change black hole fuel?

**1 January 2027.** Including fully stripped carbon increased the
integrated radiation loss by **0.347%** and the conditional Bondi rate
by **0.00151%** in the eight-interval runs. Changing the grid from
8³ to 16³ decreased that rate by **0.823%** with every cooling model.
The rate depends more on how the source samples its surroundings
than on the carbon treatment in this uniform, hot box.

[Original protocol](PROTOCOL.md) · [Partition comparison](PARTITION.md) ·
[Replay and units](REPLAY.md) · [Case data](evidence/cases.json) ·
[Summary](evidence/summary.json) · [Workflow records](evidence/receipts.json)

## Expanding gas

The periodic 4 comoving Mpc/h cube evolved from a = 0.25 to 0.252.
All cases began with equal specific thermal energy and carbon mass
fraction 0.015. The direct and tabulated primordial models carried
the carbon passively. The [hot model](../../MODEL.md) included it in
the equation of state and continuum cooling. The microwave background
evolved with redshift. Ionizing radiation was zero.

Both resolutions gave the same integrated loss at each time resolution.
At eight intervals the final proper density was uniformly
2.58927 × 10⁻²⁶ kg/m³. The thermal ranges also collapsed to single
values. The loss is in 10¹⁰ solar masses/h times (km/s)².

| Model | Loss | Final temperature (K) | Sound speed at 16³ (km/s) | Bondi rate at 16³ (kg/s) |
|---|---:|---:|---:|---:|
| Direct primordial | 231,240.701 | 44,160,567 | 609.76172 | 6.536616 × 10¹⁵ |
| Primordial table | 231,240.712 | 44,160,567 | 609.76172 | 6.536616 × 10¹⁵ |
| Hot carbon table | 232,042.706 | 44,599,560 | 609.75865 | 6.536714 × 10¹⁵ |

At fixed opening energy the mapping from energy to temperature depends
on composition. The carbon case ends hotter despite losing more energy.
Its slightly lower sound speed raises the rate at fixed sampled density.
Gas and carbon masses before the sink measurement remained 85.24035
and 1.27861 in simulation units. No stars formed. The stellar mass,
star formation rate density and supernova energy were all zero.

## Measuring the source

After expansion a copy of the gas funded a seed of 0.002 in the same
mass units. A prescribed stellar aperture enabled one 1 Myr active
interval at fixed scale factor. The empty aperture gave no accretion
or heating. In the 16³ carbon case the active hole gained
7.03376 × 10⁻¹² mass units. Its Eddington limit was 4.126 × 10²² kg/s,
well above the Bondi rate. The gas received 0.003161 energy units
of feedback. The seed and accretion together swallowed 1,859.03 energy
units. The energy check includes the sink's kinetic energy.

The 40-neighbour radius fell from 272.798 to 136.399 physical kpc/h.
After seeding, the sampled density fell from 2.58623 to 2.56495
times 10⁻²⁶ kg/m³. The [uniform lattice calculation](KERNEL.md) predicts the observed
rate ratio to within 2 × 10⁻¹⁵ from removal of the seed alone. This
comparison changes the physical sampling volume and the fraction
removed by the seed. It cannot establish spatial convergence of
accretion in a resolved halo.

A [separate fixed-epoch test](SEED.md) confirmed a change in the
activation sequence. The seed required one transfer at 16³ and
32³ but four at 64³. Only the next source call could accrete.
These higher-resolution runs use a prescribed gas state. They do
not extend the expanding histories above.

## Numerical checks

The [initial serial test](PARTITION.md) **failed** exact agreement
in two accumulated radiation fields. The original runs and verdict
are preserved. An [independent reconstruction](ROUNDING.md) found
all 16,384 cell losses identical. The two summation methods reproduce
the discrepancy exactly. The separate MPI series kept the divided solver on
both one and three processes. All 16 jobs passed individual checks,
and all four matched rank pairs agreed exactly. Both four-interval
carbon controls at 16³ also reproduced the original three-rank result.

| Check | Largest relative difference | Limit |
|---|---:|---:|
| Tabulated versus direct primordial loss | 5.159 × 10⁻⁸ | 0.01 |
| Tabulated versus direct Bondi rate | 2.238 × 10⁻¹⁰ | 0.01 |
| Eight versus four intervals, loss | 0.003170 | 0.01 |
| Eight versus four intervals, Bondi rate | 9.442 × 10⁻⁶ | 0.01 |
| Mass, composition and energy balances | 1.497 × 10⁻¹³ | 10⁻⁹ |
| Independent rates, growth and heat | 3.331 × 10⁻¹⁶ | 10⁻¹⁰ |

The cooling change is comparable to the change from halving the time
interval. The matched carbon response stayed positive at both time
resolutions. This control does not validate enriched cooling across
cold and hot phases, reionization, stellar feedback or black hole
growth in a forming galaxy. [Issue #547](https://github.com/arm2arm/openmhd-rs-/issues/547)
remains open.
