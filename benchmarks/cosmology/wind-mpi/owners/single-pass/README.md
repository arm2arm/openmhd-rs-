# A single TreePM walk after the particle catalogue changes

**On 30 December 2026 the single-pass policy reduced gravity-refresh
traffic by 8.22% on four ranks and 12.51% on eight in the 32³ box.**
All physical checks in the [protocol](PROTOCOL.md) passed. This is
a controlled MPI source experiment with a deliberately dense cloud
distribution. It does not validate cosmological galaxy formation.

## What changed

Normally, when a distributed field has no previous work estimates,
TreePM starts with equal particle counts, walks the tree, reassigns
cells from measured costs and walks a second time for the forces.
The first black hole and new stars change the number of particle rows.
The previous per-body work table then no longer describes the catalogue.

With `--mpi-profile-single-pass`, the first walk computes forces,
any requested short potential and the cost of the next partition.
Known work still controls the first partition when available. The switch
is opt-in. It applies at initialization and to subsequent constructions
without work estimates. The default measured policy and the two-walk
counted control are unchanged. Clustering can make a particle-count
partition expensive for the slowest rank. The [six controls](evidence/unit.json)
include a clustered force and potential comparison, mixed clock levels,
empty owners and collective refusal when ranks use different policies.

## Data

Maxima are taken across ranks for each phase. Traffic is the sum of
outgoing remote application bytes for both refreshes. The peak is the
highest Linux VmHWM on any process, including initialization. MB are
decimal. Source time includes refresh. The driver also covers the
orbits, gas dynamics, setup and three checkpoint saves.

| Grid | Ranks | Initial walks | Refresh MB | Peer calls | Refresh s | Source s | Driver s | Peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 16³ | 8 | 2 | 37.49 | 2,416 | 0.606 | 1.697 | 3.863 | 35.29 |
| 16³ | 8 | 1 | 30.81 | 2,112 | 0.350 | 1.443 | 3.794 | 36.69 |
| 32³ | 4 | 2 | 189.90 | 1,176 | 9.376 | 18.090 | 27.974 | 131.93 |
| 32³ | 4 | 1 | 174.29 | 1,008 | 7.159 | 15.929 | 27.601 | 128.86 |
| 32³ | 8 | 2 | 250.84 | 2,480 | 8.750 | 13.957 | 30.819 | 89.72 |
| 32³ | 8 | 1 | 219.47 | 2,144 | 3.196 | 7.793 | 14.077 | 89.76 |

The single-pass runs sent 5.12% and 7.28% fewer bytes over the
whole driver at 32³. The four-rank wall times were close. The
eight-rank counted run took 30.82 seconds, well above the
[earlier median of 16.71 seconds](../repeat/PROFILE.md). All times
are single observations on one node per job. They include contention
and waits inside peer calls. The table gives no multi-node speedup.

At 32³, both policies reproduced 65,536 births, 32,766 wind pairs,
the live sink, every short particle clock decision across four levels
and all endpoint records. The eight-rank restart from the earlier
[four-rank seed](../repeat/evidence/seed4.xz) preserved each old TSV
prefix. Its source totals differed from the uninterrupted run by
at most 2.14 × 10⁻¹³ relative against the 10⁻¹¹ bound. Maximum
relative baryon error was under 5.18 × 10⁻¹³. At 16³ four of the
eight ranks had no gas. Both policies reproduced the same 8,192
births and 4,092 wind pairs. These initial conditions and the
artificial loading 10⁸ are those of the [parent study](../README.md).

## Reproduce

From the repository root, using Python 3.12, replay the evidence.

```sh
d=benchmarks/cosmology/wind-mpi/owners/single-pass
python3.12 -B "$d/compare_passes.py" | diff -u "$d/results.json" -
```

All seven native outputs exactly equalled their same-layout archives
apart from the [elapsed columns](evidence/wall.json). The reader
rebuilds each compressed stream and checks the raw files and original
archive hash against the [small](evidence/small.json) and
[large](evidence/large.json) REANA receipts. It decodes the checkpoint,
checks the independent mass, metal, momentum and energy ledgers,
and checks decisions, IDs and rank ownership. `--small` limits the
physical comparison to the two empty-owner runs.

Linux build `086945429` used an offline locked release with LTO
disabled and 16 codegen units. Use [execute_case.py](execute_case.py)
at `d96d4d6f2` with the original box, wind and particle driver helpers
identified by each workflow. Supply the archived MPICH files as
`mpi.tar`, the release `cosmic-box-mpi` as `solver` and the seed as
`previous.xz` for `resume8`. The receipts contain each full argument
list, resource limits, timings and input hashes.
