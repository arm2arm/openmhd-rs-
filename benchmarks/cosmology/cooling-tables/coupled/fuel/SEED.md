# Does the half-cell cap delay K08 activation?

Follow-up to the [uniform lattice prediction](KERNEL.md), 1 January
2027. Exercise only the actual divided gas and K08 source at a = 0.252.
Use the same periodic 4 comoving Mpc/h cube, staggered gas lattice,
γ = 5/3, h = 0.678, carbon tracer 0.015 and total gas mass
85.24035304493192. Set the uniform gas to rest with scaled thermal
energy per mass 60000 (km/s)². This prescribed state tests removal
of gas by the source independently of gravity and thermal evolution.
Use the original central position, a stellar aperture of mass 1.2,
the 40-neighbour gas kernel and 1 Myr source calls at fixed epoch.
No stellar mass forms. This experiment has no evolving dark matter,
radiation, gas motion or expansion. Count source calls, not elapsed
cosmic time.

Start with separate 16³ jobs on one and three MPI ranks. Require
each first transfer to match the analytic minimum of the seed mass
and the half-cell capacity. Require the initial and next kernel
density ratio and both radii to match the independent lattice
calculation within 10⁻¹⁰ relative. Require identical histories across
ranks. If both pass, repeat at 32³ and 64³, on one and three ranks
each. At 64³ require a partial first transfer and delayed activation.
For every job stop after the first active transfer, with a bound of
64 calls. Record failure to complete within this bound. Require no
accretion or heat before activation, positive rates and growth on
the first active transfer, positive final gas masses and heat,
and closure of mass, carbon and scaled energy including the hole
to 10⁻⁹ of opening values. No minimum active rate is fitted.

Use one REANA workflow per case with four CPUs, 8 GiB, one worker
per process and library, and 900 s. Build separately on four CPUs
and 16 GiB. Keep the 32³ and 64³ projections separate from the
original expanding runs.

## Results

All [six REANA cases](evidence/seed/receipts.json) passed. Every
one-process history and balance matched its three-process counterpart
exactly. The largest relative discrepancy from the first transfer,
density ratio and radius predictions was 1.06 × 10⁻¹³ or less. The
largest absolute balance residual was below 1.74 × 10⁻¹⁵.

| Grid | Source calls for assembly | First active call | First transfer | Density before active call (kg/m³) | Active Bondi rate (kg/s) |
|---|---:|---:|---:|---:|---:|
| [16³](evidence/seed/cap-16-3.json) | 1 | 2 | 0.002 | 2.56495 × 10⁻²⁶ | 6.37849 × 10¹⁵ |
| [32³](evidence/seed/cap-32-3.json) | 1 | 2 | 0.002 | 2.39469 × 10⁻²⁶ | 5.95510 × 10¹⁵ |
| [64³](evidence/seed/cap-64-3.json) | 4 | 5 | 0.000801971 | 1.22259 × 10⁻²⁶ | 3.04032 × 10¹⁵ |

Mass units are 10¹⁰ solar masses/h. At 64³ the first transfer
assembled 40.1% of the seed. The next three transfers supplied
0.000608641, 0.000482194 and 0.000107195. Neither accretion nor
feedback occurred during assembly. A comparison after exactly two
source calls would show a zero active rate at 64³ because the hole
was still collecting its seed. A comparison at the first active
call instead samples a more depleted kernel on the finer grid.
Record both the activation condition and the state of the gas when
comparing fuel across resolutions.

## Replay

Use `apps/openmhd-mpi/examples/seed-cap-mpi.rs` at the recorded build
revision with the [MPI build and file conventions](REPLAY.md), using
`seed-cap-mpi` as the example name. Each case takes [seed.py](seed.py),
[kernel.json](evidence/kernel.json), `mpi_runtime.py`, `build.json`,
`solver.gz` and the saved case plan as `plan.json`. Check the input
hashes and use `timeout 900 python3 -Bu seed.py SHA`, where SHA is the
plan digest. Compare the output digests with the receipts and the
`values` across each rank pair. The history columns give the radius
in physical kpc/h, proper density in kg/m³, seed transfer, closing
hole mass, Bondi rate in kg/s, accreted mass and heat in mass units
times (km/s)². Balances are mass, carbon and scaled energy.
