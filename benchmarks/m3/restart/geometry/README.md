# Sharing checkpoint reconstruction across MPI ranks

17 December 2026 UTC · [Test plan](PLAN.md) · [Archived results](../../../../tests/reference/m3_restart_geometry/d689bffc34/)

On the 8³ Lloyd shear, distributing cell clipping and face solves
reduced the median time to resume and finish on 96 ranks from
**25.81 to 24.63 seconds** (4.6%). On eight ranks with two workers
each, the median fell from **37.61 to 36.31 seconds** (3.5%).
The distributed run finished first in all six pairs.

## What the ranks reconstruct

The [collective reader](../README.md) restores the last synchronized
state, then replays two ticks to recover the pending fluxes. In the
8³ run, 128 of the 512 cells have pending work at restart. This
experiment changes only how the ranks reconstruct that synchronized
state, called the parent.

* With `--restart-reader=N` alone, each rank clips all 512 cells
  and solves all 4,061 face Riemann problems.
* Adding `--owner-restart` assigns each irregular clip and face
  solve to one rank. The [reconstruction code](../../../../crates/mhd-vector-pot/src/moving3/checkpoint/owned.rs)
  orders generators along the Peano–Hilbert curve for clipping.
  [Face assignment](../../../../crates/mhd-vector-pot/src/moving3/stage/distributed.rs)
  uses the centroid of the cell with the lower persistent ID in
  each pair. Ranks exchange the defining planes of the
  clipped vertices and the face results. They assemble the rows in
  the original order, check the derived state and compare the
  reconstructed checkpoint with the entire input on the reader.
* Replacing `--owner-restart` with `--audit-restart` also builds a
  serial reference on every rank. It checks ordered cells, incidences,
  surface metrics, polygon coordinates, periodic images, vertex
  supports, magnetic sample keys and face weights. These checks ran
  before the timed trials. Their extra serial work is excluded below.

## Work and elapsed time on two nodes

| Cells | Ranks | Clips per rank | Face solves per rank | Faces | Certificate bytes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 | 16 | 134–135 | 537 | 99,320 |
| 4³ | 96 | 0–1 | 5–6 | 537 | 99,320 |
| 8³ | 8 | 64 | 507–508 | 4,061 | 751,320 |
| 8³ | 96 | 5–6 | 42–43 | 4,061 | 751,320 |

| Ranks × workers | Parent | Wall 1 / 2 / 3 (s) | Median wall (s) | Restart (s) | Parent (s) | Peak MiB | Received MiB |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8 × 2 | Replicated | 37.609 / 37.709 / 37.510 | 37.609 | 9.346 | 2.282 | 254.1 | 285.40 |
| 8 × 2 | Distributed | 36.357 / 36.309 / 36.309 | 36.309 | 7.931 | 0.851 | 255.7 | 294.65 |
| 96 × 1 | Replicated | 25.538 / 25.813 / 25.938 | 25.813 | 6.363 | 2.328 | 285.4 | 2193.39 |
| 96 × 1 | Distributed | 24.628 / 24.496 / 24.758 | 24.628 | 5.120 | 1.187 | 286.0 | 2319.04 |

Each 96 × 1 job read the checkpoint written on eight ranks with two
workers per rank. Each 8 × 2 job read the 96-rank checkpoint. The two
files were byte-identical. Half the ranks ran on each node.
The [schedule](submit.sh) put each trial in a separate allocation,
reversed the order for the middle pair and used the last, first and
middle rank in turn as the reader.

Wall time covers launch, restart, the remaining 14 updates, output
and exit. Restart is the maximum over ranks of the sum of that
rank's phase times. The parent column gives the maximum time in
parent restoration alone. Peak memory is the largest process
high-water mark. Received data sums application bytes over ranks
for the whole run and excludes MPI protocol overhead. The certificate
column gives the size of one complete set of vertex records. All
timing and cost summaries use the median of three runs.

Parent reconstruction took 49.0% less time on 96 ranks and 62.7%
less on eight. Including file access, setup, replay and verification,
the restart time fell by 19.5% and 15.1%, respectively. Sharing this
work increased received bytes by 5.7% on 96 ranks and 3.2% on eight.
Peak rank memory rose by 0.6 MiB and 1.6 MiB, respectively.

## Checks and limits

The [Lloyd-regularized shear](../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
uses total-energy ideal MHD in a periodic unit cube, γ = 5/3,
unit magnetic permeability and binary64 arithmetic. The four
windows use mixed dyadic clocks and end at 2⁻¹⁹ and 2⁻²³ in code
units for 4³ and 8³. The checks require positive minimum density
and pressure. The upper limits are 10⁻¹² for geometric closure
error, 10⁻¹⁰ for the budget error and 10⁻⁹ for projection residual.

* All 12 timed continuations matched every remaining serial
  diagnostic and checkpoint digest on every rank. Each final file
  also matched the serial bytes. Across the two Open MPI revisions,
  the [reader](../replay.py) checks the seals and executable
  fingerprints before comparing the payloads of both serial and
  both pending files.
* On 4³, a two-rank checkpoint resumed first on four ranks and
  separately on 96 ranks. In the latter test 32 ranks had no clips,
  including the reader, rank 4. A modified pending record with a
  fresh checksum failed collectively and produced no file.
* The independent REANA build ran the two serial cases, two
  two-rank prefixes, two audited four-rank restarts with two workers
  each and a four-rank fault and retry test. Each continuation
  matched its own build's serial bytes. The local Rust tests also
  exercise rollback with distributed assembly, a Cartesian parent,
  a misrouted clipping record and a missing face result.

Each rank still stores the full geometry catalogue, reconstructs
polygon metrics and fits the static magnetic stencils. The reader
and assembly options remain opt-in. The library also exposes
[`rollback_with_assembly`](../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/rollback.rs).
This experiment measures restart on two small, fixed-incidence
meshes. It leaves large-mesh scaling, arbitrary topology changes,
cell adaptation and self-gravity for separate tests.

## Reproduce the comparison

Check the [archived inputs](../../../../tests/reference/m3_restart_geometry/d689bffc34/)
and reproduce the tables with the Python standard library.

```sh
python3 -B benchmarks/m3/restart/geometry/verify.py
python3 -B benchmarks/m3/restart/geometry/test_geometry.py -v
```

The [measured revision](https://github.com/arm2arm/openmhd-rs-/commit/d689bffc34b3bf3f6af7ae3ab67f0f7bef8d73f6)
used Rust 1.97.1 and Open MPI 5.0.10 on Slurm, and Rust 1.85.1
and MPICH 4.3.2 on REANA. For a fresh run, first follow the
[two-node build and checkpoint commands](../README.md#repeat-the-experiment)
in the same shell through the comparisons of the two control files.
Use a single executable throughout. The following commands reuse
`run_layout`, `out` and the two new checkpoints.

```bash
for mode in audit owner; do
    run_layout 96 1 --restart-reader=95 "--$mode-restart" irregular mixed \
        "$out/eight" end "$out/$mode-96" assembly 8
    cmp "$out/serial" "$out/$mode-96"
    run_layout 8 2 --restart-reader=7 "--$mode-restart" irregular mixed \
        "$out/ninety-six" end "$out/$mode-8" assembly 8
    cmp "$out/serial" "$out/$mode-8"
done
```

The [rank wrapper](case.py), [allocation checks](run.py) and
[collector](collect.py) record the exact modes, counts, bindings,
timings and hashes. The cluster launcher expects a staged build,
a site environment and the [earlier wrapper](../../../../tests/reference/m3_first_ring_keys/ec8e522699/slurm_case.py.txt)
as `rank.py`. The archive identifies nodes by ordinal and omits
private paths.
