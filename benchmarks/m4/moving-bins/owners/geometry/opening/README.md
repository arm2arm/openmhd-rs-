# Sharing Lloyd prediction and trajectory checks at synchronization

14 December 2026 UTC · [Plan](PLAN.md) · [Measurements and hashes](../../../../../../tests/reference/m3_moving_owners/22959bc2a3/checks.json) · [Drift clipping](../README.md)

On the 64-cell irregular gas test, four MPI ranks on two nnewl2 nodes
completed 16 fine ticks in **41.12 s** with distributed window opening,
down from **98.85 s** with distributed drift clipping alone. Advance
payload grew by 23.6%. All scientific ticks and native final files
matched serial, including a restart from two ranks to four. Each
configuration ran once. These timings apply to this small fixed-incidence
test. M3 remains open.

## When do owners change?

The [MPI example](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
uses `--window` with the `assembly` policy. Three assignments coexist.

1. Before the new bins are available, [window opening](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/opening.rs)
   takes a Peano–Hilbert cut with one unit per accepted generator.
   It reuses that cut for both predictive Lloyd tessellations, the
   continuous trajectory checks and any retries on the same parent.
   This temporary assignment leaves the cell ledger unchanged.
2. With the new bins, the [retained cell policy](../../balance/README.md)
   checks predicted commits at each synchronized opening, here ticks
   **1, 5, 9 and 13**. A fast cell costs two commits and a slow one
   costs one. After startup, the example considers a new cut only when
   peak load exceeds 115% of the mean and adopts it only if the peak
   falls. This run charges zero migration cost. Every drift clips on
   those retained owners. A fresh session reconstructs its assignment
   even when resuming in a window with pending flux.
3. Shared faces take a separate assignment at every common-time sweep.

The switching wave changed 320 of 512 cell owners at tick 9. Predicted
peak commits fell from 384 to 192. Neither gas case changed owners after
initial placement. The irregular case had 24 commits per rank per window,
yet 12, 12, 16 and 24 cells per drift on the four ranks. Each rank
covered 16 sites in each opening operation. The [forecast including
intermediate magnetic work](../../projection/assembly/work/README.md)
is a separate comparison.

## Irregular gas on two nodes

The [fixture](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
uses a periodic unit cube, code units, binary64, γ = 5/3, unit magnetic
permeability, mean field (0.125, −0.0625, 0.25), one Lloyd correction
with a 0.1 sound-speed limit and no gravity. The [mixed midpoint
method](../../../METHOD.md) advances the jittered 4³ gas to 2⁻¹⁹.

| Slurm job | Mode, ranks × workers | Wall s | Advance s | Opening s | Drift geometry s | Advance MiB | Peak MiB per rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2296 | Serial | 223.57 | 218.08 | — | — | — | 31.07 |
| 2294 | Drift only, 4 × 2 | 98.85 | 91.14 | 73.60 | 17.41 | 9.92 | 190.17 |
| 2295 | Opening and drift, 4 × 2 | 41.12 | 33.68 | 16.10 | 17.44 | 12.25 | 189.36 |
| 2298 | Opening and drift, 8 × 2 | 26.75 | 19.07 | 9.05 | 9.88 | 27.58 | 191.80 |
| 2297 | First two ticks, 2 × 1 | 28.66 | 21.50 | 15.26 | 6.21 | 0.68 | 168.84 |
| 2299 | Remaining 14 ticks, 4 × 2 | 79.71 | 27.19 | 12.12 | 14.96 | 10.34 | 193.00 |

Wall time includes launch, initialization or restore and output. Each
phase gives the maximum across ranks of the sum over that rank's ticks.
Phase maxima can occur on different ranks. Peak memory is the largest
rank VmHWM. Jobs shared the nodes' memory and network resources.

| Job | Motion s | Refresh velocity-dependent data s | Prove fixed support s |
| --- | ---: | ---: | ---: |
| 2294 | 20.50 | 10.39 | 42.82 |
| 2295 | 5.34 | 0.14 | 10.62 |
| 2298 | 3.32 | 0.14 | 5.59 |

The four openings divided 512 predictive cell clips and 256 continuous
support checks among the ranks. The accepted sites stayed fixed while
refreshing velocities, so the solver reused their immutable supporting
geometry and rebuilt the operators, field and rates. These changes
together reduced opening time by 78.1% and wall time by 58.4%.
The drift still involved 1,024 clips. The complete geometry, support,
parent for rollback and several operators still occupy each rank.

The [replay](analyze_opening.py) accounts for all 2,449,344 extra
nonlocal receive bytes on four ranks. Predictions contributed 2,410,560
and trajectory checks contributed 38,784. Each exchange sends each
other rank eight header bytes per sender and 17 bytes plus the body
per task. Each successful path verdict takes 33 body bytes. Total
received payload including checkpoint work grew from 11.30 to 13.63
MiB. These counts exclude agreement operations and MPI protocol costs.

## Scientific checks and reproduction

* Job 2288 passed 933 locked workspace tests at `fb2e6bf27e` with
  Rust 1.85.1 and 10 ignored. Job 2289 built `22959bc2a3` with Rust
  1.97.1 and Open MPI 5.0.10. Strict MPI Clippy, 179 release library
  tests, two geometry tests and 26 MPI tests passed.
* Jobs 2290 and 2291 ran the [failure controls](../../../../../../apps/openmhd-mpi/examples/moving-face-faults.rs)
  on four ranks with direct and relayed exchanges. All ranks rejected a
  mode disagreement, a damaged prediction and a damaged path verdict
  on one receiver. The parent survived each error and retry matched serial.
* The 8³ prescribed switching wave (2292) and plane-constrained Lloyd
  gas (2293) ended at 1/512. Neither needed a new geometry exchange.
  The wave took 6.32, 5.67 and 5.82 s in serial, drift only and
  distributed opening modes. Gas took 4.78, 5.27 and 5.27 s. Payloads
  stayed at 128.23 and 30.25 MiB respectively. The wave was slightly
  slower with distributed opening in this single sample.
* All three problems retained positive density and pressure with zero
  rejected trials. Maximum geometric conservation error stayed below
  4.36e-14, absolute budget error below 6.23e-15 and projection residual
  below 1.00e-11. The respective limits are 1e-12, 1e-10 and 1e-9.
  Job 2297 stopped with 32 waiting cells. Job 2299 restored that exact
  180,726-byte image. Job 2300 compared all five 11,342-byte irregular
  endpoints byte for byte. The [cross-build check](../../../../../../tests/reference/m3_moving_owners/22959bc2a3/images.json)
  also matched jobs 2270, 2271 and 2274 after excluding only build
  identity and the enclosing checksums. Restart still requires the
  matching build.
* Use the [staging instructions](../../projection/metric/README.md#checks-and-reproduction)
  with [run.py](run.py) from `d883e6db70` and the driver above. Split
  MPI ranks evenly over two nodes, bind cores and keep external libraries
  single threaded. After passing both failure controls run `wave` and
  `gas` independently on 4 × 2. Once both pass, run `serial`, `clip`,
  `window`, `wide` and `prefix` with the allocations above. After
  `prefix` passes use `restart wave-PREFIX_JOB_ID`. Save Slurm bindings
  as `placement-JOB_ID.txt`. The archive replaces hostnames with ordinals.
  Job 2311 passed 42 archive tests, including eight for this comparison.

Replay the archived results from the repository root with Python 3.11 or later.

```sh
dir=benchmarks/m4/moving-bins/owners/geometry/opening
python3 -B "$dir/test_opening.py" -v
python3 -B "$dir/analyze_opening.py" tests/reference/m3_moving_owners/22959bc2a3
```
