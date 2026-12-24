# Sharing face metrics with the moving mesh

17 December 2026 UTC · [Plan](PLAN.md) · [Archived results](../../../tests/reference/m3_operator_faces/aaa5acdf40/)

The 8³ Lloyd shear used 4,061 faces. Sharing their metrics removed
4,061 additional slots of 104 bytes each, or 422,344 bytes per rank
for one drift or reopening operator. Every rank still stores the
accepted geometry. After validation, the median rank read 90.4% of
the face metrics on eight ranks and 38.6% on 96 ranks.

## What each rank reads

The moving geometry stores face coordinates relative to the left
generator. The magnetic and fluid operators previously held another
complete array containing both endpoints, the wrapped image, area,
normal and absolute centroid. For a face in the new
[view](../../../crates/moving-mesh/src/three_d/operator_mesh/surfaces.rs),
the operator reads the original generator position and adds the
stored centroid offset in the same order as the earlier conversion.
It also obtains the normal, area and periodic image from that face.
The `Arc` shares immutable storage within an MPI process.

All ranks still validate every surface and each cell's closure in
canonical order. Route construction and wider stencil walks can
read the connectivity without projecting a face metric. The first
ring uses the face area to weight the fit. Gas reconstruction also
needs the neighbours of both endpoints of each assigned solve.
An explicit request for a contiguous slice can still reconstruct
the array. The distributed check rejects that allocation on either
a drift or a reopening.

<!-- replay: python3 verify_faces.py -->

| Cells | MPI ranks | Faces | Drift reads | Reopening reads | Median drift share |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 | 537 | 537–537 | 537–537 | 100.0% |
| 4³ | 96 | 537 | 77–537 | 77–537 | 99.1% |
| 8³ | 8 | 4,061 | 3610–4046 | 3610–4046 | 90.4% |
| 8³ | 96 | 4,061 | 1294–2078 | 1294–2078 | 38.6% |

| Ranks × workers | Operator metrics | Wall 1 / 2 / 3 (s) | Median wall (s) | Peak MiB | Received MiB | Array bytes |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 8 × 2 | Stored | 36.357 / 36.208 / 36.408 | 36.357 | 255.6 | 294.65 | 422,344 |
| 8 × 2 | Shared | 36.159 / 36.258 / 36.407 | 36.258 | 254.9 | 294.65 | 0 |
| 96 × 1 | Stored | 24.017 / 24.877 / 24.455 | 24.455 | 285.7 | 2319.04 | 422,344 |
| 96 × 1 | Shared | 24.416 / 24.503 / 25.750 | 24.503 | 285.4 | 2319.04 | 0 |

The first table counts distinct faces read for numerical metrics
after validation, per rank and evaluation. The range includes all
14 resumed updates and, separately, the three reopenings at updates
5, 9 and 13. The median share uses the drift observations only.
A bitset records repeated reads once, including reads by Rayon
workers. Timing runs disable the bitset. Array bytes are additional
face slots times the measured size of one slot in a single operator
on one rank. They exclude the common mesh, allocation headers and
the operator's other buffers.

The shared view cut median wall time by 0.27% on eight ranks and
increased it by 0.19% on 96 ranks. It was faster in two of three
pairs on eight ranks and one of three on 96. In the last 96-rank
pair it took 1.30 s longer. Three trials with this spread give no
evidence of a consistent speedup. Median peak RSS fell by 0.64 MiB
and 0.32 MiB respectively. Median received bytes were identical
between modes on each layout.

Even on 96 ranks, the median rank read 1,568 metrics per drift
on the 8³ mesh. Each rank solves only 42 or 43 faces during
parent reconstruction. A storage estimate based on those solves
alone would miss the overlapping stencils. The next measurement
should separate reads for first-ring fits from reads needed to
reconstruct states at the ends of gas faces.

The submission connection closed after the first two timings
were queued. After checking their job IDs we continued from the
second job's success dependency, skipping just that submitted pair.
All 12 timings ran once. The initial offline check also counted
two solves per face on every update. The corrected check uses
two on window opening and one otherwise, and independently checks
the committed face count at each synchronization. We replayed
the same control records.

## What was checked

All runs use the [periodic Lloyd shear](../restart/PLAN.md), a
binary64 total-energy ideal-MHD calculation on a unit cube with
γ = 5/3 and unit magnetic permeability. The four windows of mixed
dyadic clocks end at 2⁻¹⁹ and 2⁻²³ in code units for 4³ and 8³.
After two updates, 32 or 128 cells have pending fluxes. The
checks require positive minimum density and pressure, geometric
closure error at most 10⁻¹², budget error at most 10⁻¹⁰ and
projection residual at most 10⁻⁹.

* The [measured revision](https://github.com/arm2arm/openmhd-rs-/commit/aaa5acdf40b119beb9b8433069c998f36a23e48a)
  used Rust 1.97.1 and Open MPI 5.0.10 on two Slurm nodes.
  The mesh test exercises self-images, repeated neighbours,
  exact fit coefficients and recovery of the complete public slice.
  The mixed-clock test covers a pending restart, rollback, reopening
  and a transition to a common clock.
* For 4³, two ranks wrote the prefix and four and 96 ranks resumed
  separately. A modified pending record with a new checksum failed
  collectively. For 8³, eight ranks with two workers each wrote the
  file read by 96 ranks with one worker each, and vice versa.
  Both prefixes matched the serial digest. The [parent comparison](../restart/geometry/README.md)
  ran before timing. The controls and the 12 timed continuations
  reproduced all 14 remaining serial diagnostics and checkpoint
  digests on every rank, and the final files byte for byte.
* The paired trials used separate consecutive allocations, half
  the ranks per node and a single executable. Each pair used the
  same input, reader and owner-clipped restart. Pair two reversed
  the order. The three pairs used the last, first and middle rank
  as reader. Wall time includes launch, restart, the 14 updates,
  output and exit. Peak memory is the highest rank RSS. Received
  bytes sum the application counters across all ranks. Summary
  columns use medians of three trials.
* REANA used Rust 1.85.1 and MPICH 4.3.2. The two serial trajectories,
  two two-rank prefixes, two audited four-rank restarts and one
  independent failure and retry run use separate workflows. Native
  identity is required within a build. Across Open MPI revisions the
  [comparator](../../m4/moving-bins/owners/scaling/compact/compare_checkpoints.py)
  verifies the executable fingerprints and seals before comparing
  both pending and both final payloads.

## Reproduce

From the repository root, replay the evidence using the Python
standard library.

```sh
python3 -B benchmarks/m3/operator-faces/verify_faces.py
python3 -B benchmarks/m3/operator-faces/test_views.py -v
```

For a fresh experiment, use the [two-node setup](../restart/README.md#repeat-the-experiment)
through the comparison of the two prefix files. In the same Bash
shell use the collective reader for both options. The following
example runs the audit and one pair on 96 ranks.

```bash
for mode in audit-operator-faces first-ring-keys shared-operator-faces; do
    opts[${#opts[@]}-1]="--$mode"
    parent=--owner-restart
    if [[ "$mode" == audit-operator-faces ]]; then parent=--audit-restart; fi
    run_layout 96 1 --restart-reader=95 "$parent" irregular mixed \
        "$out/eight" end "$out/$mode" assembly 8
    cmp "$out/serial" "$out/$mode"
done
```

The [case wrapper](case.py) chooses the mode and the [collector](run.py)
checks every rank before recording its operator inventory. The
[Slurm schedule](../restart/geometry/submit.sh) uses `control` for the
stored array and `distributed` for the shared view. The complete
moving geometry catalogue and the first synchronized reconstruction
remain common. This small, fixed-incidence test leaves distributed
mesh storage and large-volume scaling open.
