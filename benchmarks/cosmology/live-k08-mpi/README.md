# A live central black hole in a divided gas and stellar box

The [protocol](PROTOCOL.md) uses the [G3 dense control](../stellar-mpi/README.md)
with a selected halo. At a = 0.0100001 the solver finds the lowest specific
TreePM potential within 2 physical kpc/h of the final dark tracer. This
selection precedes new births. After stellar conversion the gas supplies
mass, metals and momentum through the [K08 donor model](../k08/mpi/PROTOCOL.md).
The next two steps evolve the central orbit and include the changed gas,
stars, dark matter and hole in the gravitational field.

## Measurements on 30 December 2026

All seven REANA workflows passed. The [live serial reference](evidence/serial.txt)
and [one](evidence/divided1.txt), [two](evidence/divided2.txt) and
[four](evidence/divided4.txt) MPI ranks produced matching ID-tagged
fingerprints of gas, dark matter, stars, births, the hole and current
accelerations at every accepted endpoint. The [rejection case](evidence/guard4.txt)
refused a mismatched anchor, then rejected inconsistent epochs and an
invalid metal fraction on one owner both before seeding and after the
first step. The repaired four-rank run repeated every clean endpoint value.

| Scale factor | Stars with K08 | Stars with G3 alone | K08 run SFR (M☉/yr) | Host stars (10¹⁰ M☉/h) |
| --- | ---: | ---: | ---: | ---: |
| 0.0100001 | 1662 | 1662 | 36.9545624 | 1.23563 × 10⁻⁸ |
| 0.0100002 | 3324 | 3324 | 36.9300020 | 2.55797 × 10⁻⁸ |
| 0.0100003 | 4981 | 4983 | 36.9292847 | 3.81528 × 10⁻⁸ |

The [G3-only run](evidence/stars.txt) and the live run had the same
birth table at the first step. Their gas mass difference was
0.001999999999997115 in box mass units. The seed received 0.002
(2 × 10⁷ M☉/h) and 2.0000032556050093 × 10⁻⁶ in metals. Its comoving
x coordinate advanced from 0.8906250699996373 to 0.8906252099985961 Mpc/h.
Enclosed stellar mass stayed below the 1.2 box-unit activation threshold.
The hole added no further mass and delivered no AGN heat.

| Check | Largest relative difference |
| --- | ---: |
| Total gas, stars and hole mass versus the initial gas | 5.29 × 10⁻¹⁴ |
| Metals versus the initial inventory plus smooth yield | 5.38 × 10⁻¹⁴ |
| First-step seed debits versus G3 gas and metal inventories | 6.01 × 10⁻¹⁶ |
| Momentum components across layouts and versus the [unsourced first step](evidence/plain.txt) | 1.66 × 10⁻¹³ |
| First-step thermal, kinetic and owed energy after recorded transfers | 4.70 × 10⁻¹⁴ |
| K08 sample and budgets across layouts | 1.91 × 10⁻¹⁵ |
| G3 budgets and SFR across layouts | 2.94 × 10⁻¹⁴ |

The registered limit was 10⁻¹¹. At the measured source the distributed
stellar aperture rounded once and the serial sum rounded in catalogue
order. These gave slightly different host inventories with identical
particle records. The [later active comparison](../active-k08-clocks/README.md)
uses a common single rounding after its boundary control. The initial
density, cloud fraction and random sampling
mass are synthetic. This test covers seed assembly and gravity on the
shared clock. Active AGN feedback, long-term evolution, restart and large
MPI jobs require separate controls. Each container reported one available
processor despite distinct MPI processes and one CPU requested per rank.

## How to run the control

The library entry points on all ranks are `enable_divided_stars` and
`enable_divided_k08` before the first `step`. The ordinary stellar driver
and `enable_k08` remain single-process. The hole is replicated, including
the closing force at `pull().last()`. Rank zero supplies the single gravity
row and counts the hole in energy and momentum. Stellar IDs keep their
birth order. The hole occupies the row after the last star at every step.

Use the [same build and staging procedure](../stellar-mpi/README.md#reproduction)
at `dfffcea20`, including the MPICH runtime and the
[example](../../../apps/openmhd-mpi/examples/cosmic-stars-mpi.rs).
Stage [this wrapper](case.py) in each separate REANA job. The command
`timeout 900 python3 -B case.py RANKS MODE` launches these cases.

| Mode | Ranks | Sources |
| --- | ---: | --- |
| `plain` | 1 | No sources, one step |
| `stars` | 1 | Undivided G3 |
| `serial` | 1 | Undivided G3 and K08 |
| `divided` | 1, 2, 4 | Rank-owned G3 and one K08 sink |
| `guard` | 4 | Divided G3 and K08 with rejection and repair |

The wrapper passes `--live-k08` in the last three rows. The
[receipts](evidence/receipts.json) identify every workflow, its requested
resources and its input and output hashes. Verify the archived outputs and
recompute the comparisons from the repository root with Python 3.10 or later.

```sh
d=benchmarks/cosmology/live-k08-mpi
python3 -B "$d/compare.py" "$d/evidence"
```

The `BOX` records retain the gas and stellar inventories separately from
the hole. Their force fingerprint includes the hole exactly once. Each
`HOLE` state records mass, metals, activation epoch (zero when inactive),
comoving position, canonical velocity and acceleration. The sample records
host stellar mass, kernel radius, physical density, sound speed and both
candidate rates. Its last and total budgets give seed mass, active accreted
mass, deposited heat, swallowed energy and scaled exchange. See
[the K08 units and budget definitions](../../../docs/galaxy/COSMIC_BLACK_HOLE.md).
