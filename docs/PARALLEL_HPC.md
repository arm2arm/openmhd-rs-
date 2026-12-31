# MPI and Rayon execution

OpenMHD-RS can run a simulation on MPI ranks, with one Rayon thread pool per rank. The original Rust entry points default to one thread. Independent REANA workflows exercise separate cases. Each MPI case launches real ranks working on the **same** physical problem. [Measurement protocol](../reana/m3/mpi_matrix.py) · [REANA execution policy](REANA.md).

## Which layout for which program

These layouts refer to the specific benchmarks linked below. File layouts
and the final bits of some global sums can depend on the rank count.

| program | what a rank owns | good layout | measured |
| --- | --- | --- | --- |
| `cosmic-box-mpi` without sources | its gas cells and particles, and copies of the neighbours | one rank for each core, up to one for each plane of the Fourier mesh | [1 to 1,024 ranks](../benchmarks/cosmology/gas-box-ranks/README.md) |
| `cosmic-box-mpi stars-zero-uv` | gas owners, dark slices, cyclic stellar records and one shared sink orbit | one thread per rank in the short controls, multi-node scaling open | [1 to 4 ranks with restarts](../benchmarks/cosmology/source-restart/README.md) and [driver instructions](galaxy/COSMIC_MPI.md) |
| `galaxy-mpi` | its stars and dark matter with their part of the tree, and the gas during its steps. All ranks know all bodies | 8 threads for each rank | [1 to 256 ranks](../benchmarks/galaxy/node-scaling/README.md) |
| `disc-mpi` | its gas and dust, and planes of the Fourier grid. All ranks know all accelerations | 8 threads for each rank | [1 to 256 ranks](../benchmarks/discs/node-scaling/README.md) |
| `moving-wave-mpi` | planes of the magnetic solve and the clipping and fits of its cells. **Every rank stores the whole mesh** | 4 ranks for each node of 48 cores, 11 threads each and a core for messages, with the profile `reuse` | [1 to 8 nodes](../benchmarks/m2/shared-solve/README.md#fewer-processes-with-more-threads), 3.6 times faster on 8 nodes than on 1 |

On one node with Open MPI use `--mca pml ob1 --mca btl vader,self`. Between nodes use
`--mca pml ucx -x UCX_TLS=self,sysv,rc_v -x UCX_RNDV_THRESH=inf`, and `ud_v` in place of `rc_v` for a
thousand ranks or more, because reliable connections run out.

The magnetic solver is not ready for a thousand ranks. Its solve gives each rank whole planes of
the lattice, so at most N ranks can share it on N³ cells. Each rank also stores the whole state: on 64³
cells the first rank needs 7.9 GB with 8 ranks and still 3.0 GB with 64. On 128³ cells
it needs 23.3 GB with four ranks on each of eight nodes, about 93 GB per node. Eight steps on that mesh take
[1,901 s on two nodes, 1,180 s on four and 770 s on eight](../benchmarks/m2/shared-solve/README.md#the-larger-mesh-on-fewer-nodes).
The recommended build uses `RUSTFLAGS="-C target-cpu=x86-64-v3"`. It was 3.5% faster on one node and gives the same state.

## The magnetic solver and older examples

The [3D gas and particle example](../benchmarks/cosmology/coupled-box/RESULTS.md#two-node-comparison)
now has two Newton comparisons on 96 cores. The small synchronized
tests exercise Peano–Hilbert face ownership, reciprocal tree work and
cross-layout restart. The gravity reduction can change the last bits
when layouts change. Its rank-zero FFT and replicated arrays remain
scaling limits. The timings below for the main MPI executable cover
different kernels.

The [moving-bin MPI example](../apps/openmhd-mpi/examples/moving-bins-mpi.rs)
uses weighted Peano–Hilbert partitions at each common sweep. The
[Newton comparison](../benchmarks/m4/moving-bins/RESULTS.md#mpi-and-work)
checks the full serial bytes on both sides of a 4 × 24 to 96 × 1
restart. Each rank retains all generator and cell state, reconstructs
the pending ledger and participates in the same ordered face exchange.
This measurement covers a 512-cell correctness test. Use a larger
problem and measure peak memory before drawing scaling conclusions.

The [moving owner example](../benchmarks/m3/restart/README.md)
can also distribute the replay of pending ticks. One rank reads a
checkpoint, all ranks replay on the new partition and the reader
checks the reconstructed bytes. In the 8³ irregular shear, both
8 × 2 → 96 × 1 and 96 × 1 → 8 × 2 reproduced the serial result
on two nodes. The first number counts MPI ranks and the second
counts Rayon workers per rank.

With [`--restart-reader=N --owner-restart`](../benchmarks/m3/restart/geometry/README.md)
the ranks also divide the clipping of irregular cells and the face
solves for the last synchronized state. The Peano–Hilbert cuts use
generator positions for cell clipping. For the solves, sort the cells
by their centroids and use the lower-ID cell of each pair to place
the face in that order. The detailed assignment is below.
The accepted geometry catalogue remains replicated. Use
`--audit-restart` in place of `--owner-restart` to compare against
a serial reconstruction before timing a new layout.

For the irregular mixed-clock example, replace `--first-ring-keys`
with [`--shared-operator-faces`](../benchmarks/m3/operator-faces/README.md)
to read face metrics from the same immutable mesh during a drift
and when reopening a window. Use `--audit-operator-faces` to count
distinct metrics read on each rank. Connectivity and the initial
closure check still visit the entire catalogue. The count excludes
these passes.

To run the [owner slope comparison](../benchmarks/m3/owner-slopes/README.md),
use `--owner-slopes` in place of `--shared-operator-faces` on the same
driver. Keep the owner-incidence, motion, projection and mixed-clock
options in the [registered command](../benchmarks/m3/owner-slopes/case.py).
The `LIMITED` lines report owned rows, required donors, outgoing
and incoming slopes. `REUSEFITS` counts static rows shared from the
closing cut. `SAMPLES` and `OPENSAMPLES` give local face count, side
uses, prepared fits, sample uses, prepared samples and peak live
samples in the bounded motion calculation.

To compare [exact swept distances](../benchmarks/m3/swept-cover/README.md),
add `--tight-path` after the operator choice and before the restart
reader on the distributed owner-proof path. Each `PATHSITES` row gives
the rank, update, locally checked cells, broad candidates and retained
real sites summed over those cells. Counts include the owner.

For [distributed path searches](../benchmarks/m3/trajectory-halo/README.md),
use `--path-halo` instead of `--tight-path` in the same position.
The example requires owner proofs and direct peer communication.
It emits `PATHSITES` for the same per-cell checks and `PATHHALO`
for the rank, update, full and locally retained trajectory counts
summed over the search openings. The latter counts each stored site
once per opening. The option preserves existing checkpoint
encoding. Rebuild the experimental index after every change of cut,
winding or motion.

## Balancing replicated periodic MHD face work

The [adaptive MPI driver](../apps/openmhd-mpi/examples/adaptive-mpi.rs)
uses the same moving face sweeps. In the initial 48-rank restart
[three ranks received no faces](../tests/reference/m4_adaptation/3616148cd5/newton-history.json).
A cell with many faces could cover an entire rank's worth of work
without assigning a single face to that rank.

In the [revised assignment](../crates/mhd-vector-pot/src/moving3/stage/distributed.rs),
use the smaller persistent ID of the incident pair as the producer
for ordering. Sort the producers by their centroids on the selected
curve and break ties by ID. Count faces per producer and use a prefix
sum to locate each producer's first face. For F independent jobs and
R ranks, job j in this sequence belongs to floor(jR/F). The plan can
cut within a producer's list. Results still enter the solver in the
original canonical face order. Only the producer of a computation
changes. This procedure applies to replicated 3D Riemann sweeps.
It neither migrates persistent owners nor changes the weighted
partition of tree and mesh records.

The [adaptive gas comparison](../benchmarks/m4/adaptation/RESULTS.md#two-node-restart-on-96-cores)
now passes the 4 → 48 rank pending restart on Newton job 1731.
For the [coupled PM comparison](../benchmarks/m4/adaptation/GRAVITY.md#collective-comparison-results),
call `advance_kdk_with_distributed_faces` to partition the hydro
sweeps inside the common gravity window. Each rank computes the force.
The collective checks the initial state, duration, opening and closing
forces and the endpoint. Stage external particle changes in temporary
storage and publish them after success. All ranks must call the same
entry point, including when a local force computation returns an error.

## Run a hybrid case

Build the MPI executable against the MPI implementation used by your launcher. The standalone Cargo manifest keeps the serial workspace usable on a machine without MPI. Building it requires a C toolchain, `mpicc`, the corresponding MPI library and libclang for the Rust bindings. The recorded REANA scaling builds used Rust 1.85.1 and MPICH 4.3.2; new builds use the pinned toolchain. [MPI package](../apps/openmhd-mpi/Cargo.toml) · [Build recipe](../reana/m3/mpi_build.py).

```bash
cargo build --release --locked --manifest-path apps/openmhd-mpi/Cargo.toml
exe=./apps/openmhd-mpi/target/release/openmhd-mpi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1

# Two MPI ranks and two Rayon threads per rank. The final two arguments are time increments.
mpiexec -n 2 "$exe" 2 mesh docs/galaxy/fixtures/m2c_tessellation_flip.txt mesh-output 0.5 0.5

# The registered iterative 2.5D profile. The two times are successive absolute targets.
mpiexec -n 2 "$exe" 2 mhd2 alfven 8 8 0 0.0078125,0.015625 wave-output
mpiexec -n 4 "$exe" 1 mhd2-restart wave-output/checkpoint.bin 0.03125 resumed-wave
```

Use the same executable when resuming a 2.5D MHD checkpoint. The checkpoint records hashes of the numerical build and the executable itself. The rank and thread counts may change at restart. [Checkpoint codec](../crates/mhd-vector-pot/src/checkpoint.rs).

Supply a new output directory for each run. Rank zero reads shared inputs, broadcasts the bytes and writes the scientific files. Every rank verifies the command arguments. The mesh example writes vertices, volumes, oriented face incidences and an ownership history. The MHD example writes the full numerical state and a versioned checkpoint. The Slurm example passes the requested CPUs per task to the Rayon team and reserves distinct cores for each rank. [Slurm script](../examples/slurm/hybrid.sbatch) · [Driver dispatch](../apps/openmhd-mpi/src/main.rs).

## Spatial ownership and time bins

Pass `--curve peano-hilbert` or `--curve morton` after the thread count,
before the mode. Either can be combined with `--halo full` or `--halo sparse`.
Morton remains the default. The [partitioner](../crates/mhd-parallel/src/partition.rs)
uses 21 bits per axis and breaks ties by permanent ID. The Hilbert key uses
two dimensions in the plane and three for volumes and particles. Assign each
site to the rank containing the midpoint of its cumulative work interval.
The smaller persistent ID determines the writer for each shared face.

The [moving-cell example](../benchmarks/m4/moving-bins/owners/balance/README.md)
chooses Peano–Hilbert explicitly. Its optional `distribute_balanced`
session charges each cell 2ᵇ updates in bin b. It checks the current
owners **once per mixed window at synchronization**. After the initial
assignment, the example tries a new cut only when the peak exceeds
115% of the mean. It accepts a cut only if the new peak plus the
configured cost of changing owners is lower. The example uses zero
change cost because the synchronized state is still replicated. Restart
or a changed ID catalogue needs a fresh assignment. The separate
`distribute` control starts with equal weights and explicitly requests
migration at the first fine close.

The [routed example](../benchmarks/m4/moving-bins/owners/halo/README.md)
uses the same schedule with `distribute_routed(&layout, Some(policy))`.
Its 48-rank wave changed cell owners once in four windows. The face
partition assigns Riemann work at **each distributed sweep**. The gas
and particle pilot partitions short-range tree work **at each force
evaluation**. Neither operation automatically changes cell ownership.

The [gas stencil example](../benchmarks/m4/moving-bins/owners/stencil/README.md)
uses `distribute_stencils(&layout, Some(policy))` on a sparse layout.
It checks cell ownership on that same schedule. At each intermediate
tick it updates gas subscriptions for the current face geometry and
the assigned solves. A change to this list leaves cell owners intact.
One rank folds the posted totals and velocity samples in permanent-ID
order. Magnetic inputs, cell rates, the projection and the state at
synchronization are still common to all ranks.

For [distributed magnetic correction](../benchmarks/m4/moving-bins/owners/projection/README.md)
use `distribute_projection(&layout, Some(policy))` on a sparse layout.
This keeps owner-sized Krylov vectors during iterative mixed midpoints.
Each rank exchanges the samples required by its matrix rows and
transpose columns. One rank folds individual dot products in permanent-ID
order. The common solve is faster on the measured small cases. Opening
rates, the synchronized parent, geometry and the uniform-grid Fourier
candidate still use global data.

For a sparse layout, `checkpoint_on_rank(metadata, writer)` collects
pending cell and face records on one MPI rank. Call it collectively
with the same metadata and writer index. Only the writer gets
`Some(bytes)`. The caller handles filesystem output and any write
failure. `checkpoint_bytes` still assembles the image on every rank.

```bash
mpiexec -n 4 "$exe" 1 --curve peano-hilbert mesh \
  docs/galaxy/fixtures/m2c_tessellation_flip.txt hilbert-output 0.5 0.5
mpiexec -n 4 "$exe" 1 --curve peano-hilbert --halo sparse field3-bins \
  0.0078125 input.txt fields.txt 1.6666666666666667 0.5 -0.25 0.125 bins-output
```

The second command takes a periodic generator catalogue and a field file with
rows `ID density vx vy vz pressure Ax Ay Az phi local_dt`. The first number
after the mode is the synchronization interval, followed by the two files,
gamma, mean B and output directory. The [fixture generator](../reana/m3/mpi_case.py)
uses these inputs for [the time-bin comparison](M3_CURVE_COMPARISON.md).
Geometry starts with unit costs. Once the face catalogue is known,
`field3-bins` recomputes rank ownership using the local step bounds and
predicted face counts. It rejects a bound finer than one eighth of the
interval. The extra `ownership.csv` gives the bin, cell count, combined
work estimate and the two rank assignments for each ID. Both `field3` modes
return a single instantaneous evaluation. Neither advances the 3D solver.

## Run with Rayon on one machine

The positional geometry and gravity examples accept a leading `--threads N`. The following command follows five generators through a 3D Voronoi face flip using four worker threads and writes the mesh at its initial and two later epochs.

```bash
cargo run --release --locked -p moving-mesh --example moving-voronoi3 -- \
    --threads 4 docs/galaxy/fixtures/m2c_tessellation_flip.txt 0.5 0.5 > mesh.csv
```

For the accepted 2.5D vector-potential profile, the ordinary `vector-potential` binary accepts its existing `--threads N` option. To distribute a single simulation between processes, use the MPI executable above. [Geometry example](../crates/moving-mesh/examples/moving-voronoi3.rs) · [Gravity example](../crates/gravity/examples/gravity-trajectory.rs).

## When Peano–Hilbert owners change

The [moving MPI example](../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
selects Peano–Hilbert explicitly. The general MPI executable defaults to
Morton and accepts `--curve peano-hilbert`. The curve sets the spatial
ordering. Each solver path determines when to partition.

* **Moving gas with the [balance policy](../benchmarks/m4/moving-bins/owners/balance/README.md)** checks
  once at the start of each synchronized mixed window. There is no
  wall-clock interval. Startup, restoring into a fresh session or a new
  set of cell IDs requires a fresh partition. Otherwise the example
  tries a new cut only when the old peak exceeds 115% of mean predicted
  work. It adopts the cut only if peak work plus migration cost falls.
  Both threshold and cost are configurable.
* **Predictive Lloyd motion and trajectory checks** use a temporary
  [geometry assignment](../benchmarks/m4/moving-bins/owners/geometry/opening/README.md) in the optional
  `--window` driver. At each synchronized opening, before bins are
  known, each site receives unit weight. The same cut covers both
  predictions and the path check. It leaves the retained cell owners
  unchanged. Plane-constrained motion keeps its separate fast path.
* **Shared faces** get a separate assignment at each common-time sweep.
  The [owner clipping example](../benchmarks/m4/moving-bins/owners/geometry/README.md)
  uses the retained cell assignments to clip at every drift. It does
  not repartition cells on every drift.
* **Standalone distributed 3D tessellation** weights the next rebuild
  by clipping work from the previous geometry epoch. This includes
  rebuilds within the distributed Lloyd example.

In the [two-bin comparison](../benchmarks/m4/moving-bins/owners/projection/assembly/work/README.md)
the checks fell at ticks 1, 5, 9 and 13. After startup the commit-based
model repartitioned once at tick 9 when the fast half switched. The
model that also charges intermediate magnetic predictions kept its
owners throughout. Neither result fixes a cadence for gravity or a
future combined cosmological run.

## Repeat the two-node moving-wave measurements

The [Slurm instructions and archived results](../benchmarks/m4/moving-bins/owners/scaling/README.md)
cover a separate MPI example, `moving-owners-mpi`, using
`--scaling --window` with the assembly policy. The tests include
per-rank timers, bindings, I/O, communication, native checkpoints
and three independent divergence operators at every synchronization.
The [collector](../benchmarks/m4/moving-bins/owners/scaling/collect.py)
requires the entire matrix before writing the new archive.

The [paired fit comparison](../benchmarks/m4/moving-bins/owners/scaling/fits/README.md)
uses `--fits` in place of `--window` on the same cores. It limits the
quadratic fits built between synchronizations to the cells required by
each rank for the supported topological method. The method retains a
complete parent for rollback. The 16-rank advance time improved on the
16³ wave, while the 64-cell Lloyd control needed the full support on
every rank. Size MPI memory for the complete synchronized state.

The [linear reconstruction comparison](../benchmarks/m4/moving-bins/owners/scaling/linear/README.md)
uses `--linear` in place of `--fits`. It builds the two linear fits
only for owners and endpoints of locally assigned face solves on
eligible intermediate ticks. The 16³ wave was fastest on two ranks
with eight workers each at a fixed 16 cores across two nodes. This
change left the amount of data exchanged unchanged. Recheck both
layout and memory for larger or irregular meshes.

## Where the work runs

| Path | Parallel work and ordering |
| --- | --- |
| Periodic 2D and bounded or periodic 3D Voronoi geometry | Ranks own generators in weighted Morton or Peano–Hilbert order. 3D owners compute exact clipping and send the supporting plane triples. Each rank reconstructs identical oriented polygons and validates shared faces. The next 3D rebuild uses measured clipping work, including the inner rebuilds of Lloyd prediction. |
| Geometry and motion | Independent per-face geometry, centroid and motion kernels use Rayon. Generator trajectories retain persistent IDs through position updates, periodic crossings and changes in adjacency. Euler and Heun swept-volume quadrature and face corrections have rank owners. Their small grounded graph solve retains the original Cholesky order. |
| Gas and vector potential in 2.5D | Owners exchange cell positions, conserved integrals, vector potential and cleaning scalar. One owner computes the Riemann solution for each shared face at each stage. The accepted solver updates both cells in the original face order and keeps its global timestep. The iterative projection distributes curl applications and their transposes. |
| 3D field and fluid operators | Shared-face reconstruction, curl, its transpose and Gram diagonal, moving-curl derivatives and ALE fluxes expose rank-aware entry points. Magnetic and fluid flux contributions retain their original signs and summation order. |
| Point-sampled 3D fields | Cell owners compute the linear, quadratic and curvature-corrected fields from the original M2b fits. Ranks share the independent divergence profiles and the six applications of the static and moving point operators. Each application retains the library's original accumulation order. |
| Collisionless gravity | Each unordered pair has one force evaluation. Bounded batches feed the original sorted compensated reductions. KDK retains particle IDs, complete force-cache identity and an atomic endpoint. A restart can use a different rank layout. |
| Planar comparators | Constrained transport, its admissibility-limited variant and planar MHD distribute face solves. Prescribed transport and passive-potential evolution distribute cell rates. The Cartesian kinematic and 1D Brio–Wu reference drivers also accept local Rayon threads. |

MPI calls run on the initializing thread with `MPI_THREAD_FUNNELED`. Worker threads produce owned records. Each rank gathers those records, checks owner coverage, then applies the serial ordering of scientific reductions. This keeps shared-face and particle-pair updates reproducible when there are empty owners or the decomposition changes. [MPI transport](../apps/openmhd-mpi/src/transport.rs) · [Ownership](../crates/mhd-parallel/src/partition.rs) · [3D geometry exchange](../crates/moving-mesh/src/three_d/oracle/distributed.rs).

Use `field3-tangent-points` to evaluate both magnetic representations at the same smooth periodic mesh epoch. Its arguments are the generator catalog, the field sample file, the adiabatic index, the three components of the mean magnetic field, and a new output directory. Each field row contains the persistent ID, density, three velocity components, pressure, three vector-potential components, cleaning scalar and local step size. The extra `point-operators.csv` contains the three point reconstructions, their independent divergences and the static and moving point operators. [Point-sampled driver](../apps/openmhd-mpi/src/point3.rs) · [Reproducible jittered example inputs](../reana/m3/mpi_case.py).

## Indexed periodic tessellation

The opt-in `mesh-indexed` mode uses the certified periodic search on the cells owned by each MPI rank. Ranks exchange the defining planes of the clipped vertices and reconstruct and validate the oriented shared geometry in persistent-ID order. `mesh-indexed-reference` uses the corresponding one-rank serial builder. The result is a complete geometry catalogue on every rank. [Rank-owned clipping and reconstruction](../crates/moving-mesh/src/three_d/oracle/distributed.rs).

```bash
cat > periodic-site.txt <<'EOF'
domain periodic 0 0 0 1 1 1
cell 00000000000000000000000000000001 0.5 0.5 0.5 0 0 0 0.125 -0.0625 0.25 1
EOF
mpiexec -n 4 "$exe" 1 mesh-indexed periodic-site.txt indexed-output 8
```

All nine hybrid comparisons produced byte-identical mesh files to the four serial references. The indexed cases cover two epochs of jittered `6³` and `9³` meshes, periodic crossings, reversed generator order and a one-cell torus with three empty ranks. The legacy mesh path also matched its serial reference. The remote build passed formatting, strict Clippy and release compilation. Both separately selected Rust geometry tests passed. [Case identities, exact geometry comparisons and measurements](../tests/reference/m3_indexed_geometry/verification.json) · [Raw outputs and build logs](../tests/reference/m3_indexed_geometry/indexed-periodic-geometry.tar.gz).

| Layout | `6³` tessellation (s) | `9³` tessellation (s) |
| --- | ---: | ---: |
| Serial reference, one thread | 20.85 | 155.03 |
| One rank × four threads | 6.25 | 50.27 |
| Two ranks × two threads | 16.51 | 61.73 |
| Four ranks × one thread | 15.63 | 130.79 |

Each table entry is the median of two runs of the sum of the slowest-rank tessellation time at each of the two epochs. Each layout ran in its own one-node REANA workflow. One rank with four threads was fastest on both meshes, about 3.34× and 3.08× faster than the serial tessellation. The original empty-rank attempt reconstructed the identical geometry and failed the timing reader when stderr messages interleaved. The repeated workflow used the same executable and scientific inputs with Hydra's per-rank stderr files. The archive retains both attempts. [Hydra output settings](https://github.com/pmodels/mpich/blob/main/doc/wiki/how_to/Using_the_Hydra_Process_Manager.md#managing-output).

## Thin disc on one node

The [turbulent sheet](../benchmarks/discs/sheet-turbulence/PROTOCOL.md) runs on the threads of one node. Its solver now uses its arrays again in every stage, finds neighbours in a table, transforms eight lines of the gravity at a time and adds in fixed blocks. Before, one thread had to return and request the memory, and did several of the sums alone.

Time per step on a node with two 24-core Intel Xeon processors, from `sheet-turbulence 2 20 N 1 0.25 0.1 THREADS out` without the start-up. Both programs were built by the same compiler and ran one after the other on the empty node.

| Cells | Threads | Before (s) | Now (s) | Faster by |
| --- | ---: | ---: | ---: | ---: |
| 512² | 6 | 0.744 | 0.411 | 1.8 |
| 512² | 12 | 0.438 | 0.223 | 2.0 |
| 512² | 24 | 0.298 | 0.133 | 2.2 |
| 512² | 48 | 0.247 | 0.088 | 2.8 |
| 1024² | 48 | 1.038 | 0.334 | 3.1 |

The gas and the field keep the same bits as before in six small setups, each with one and four threads: sheets with and without a field, a box and a disc between walls, with the plain, trace and balanced contact steps. The histories of the runs in the table agree in every printed digit for all numbers of threads. The totals of heat and work are now summed in blocks, so their last bits can differ from those of older runs.

### Conduction in steps of its own

With `sheet-turbulence split-heat …` the gas conducts its heat in a few cheap stages before and after each step ([step_split_heat](../crates/mhd-vector-pot/src/shearing/heat.rs), scheme RKL2 of Meyer, Balsara & Aslam 2014). The conduction then no longer limits the step of the gas. γ = 2, Ωτ = 20, seed 1, the same node and 48 threads:

| Cells | Field | Up to Ωt | Steps, joint | Steps, split | Time, joint (s) | Time, split (s) | Mean pressure, joint and split |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 512² | none | 3 | 2535 | 722 | 238 | 73 | 1.0380692, 1.0380684 |
| 256² | By = 0.1 from Ωt = 2 | 6 | 1356 | 627 | 42 | 21 | 1.4261114, 1.4261076 |
| 1024² | none | 1 | | 462 | | 169 | |

Shorter steps bring both methods together with second order ([tests](../crates/mhd-vector-pot/tests/sheet_split_heat.rs)). The choice belongs to a run and cannot change at a restart.

Before 30 December 2026 the gravity of a single layer left a vertical pull of 1e-20 from rounding. It tilted a field in the plane by as little, and the cleaning of the potential then limited the step of the magnetised run above: 1682 steps instead of 1356. The pull is now exactly zero.

## Scope and performance

The 3D shared-face curl, ALE flux and conservative swept-mesh update route numerical rows to their consumer ranks by default. Use `--halo full` after the thread count for the complete-row comparison. The geometry catalogue, grounded mesh solve and several other operators still use replicated data. The REANA measurements use distinct MPICH processes in one Kubernetes pod. Inter-node scaling, distributed geometry and parallel HDF5 remain open. [Sparse exchange and timings](M3_SPARSE_HALOS.md) · [M2 and M3 roadmap](ROADMAP.md#m3--hybrid-mpi--rayon-36-weeks).

The registered comparisons record actual workflow identities, source and executable hashes, full numerical outputs, rank work, halo bytes, wall time and the available CPU affinity. Strong scaling holds the physical input fixed. Weak scaling increases the number of cells per job or, for direct gravity, keeps pair evaluations per rank nearly constant. The release also compares complete checkpoints across a change of layout. [Case runner](../reana/m3/mpi_case.py) · [REANA comparison and timing reduction](../reana/m3/mpi_reduce.py).

[Measured parallel results](M3_PARALLEL_RESULTS.md).

For a controlled threading comparison, the standalone direct-gravity benchmark runs OpenMP and Rayon against the same compiled force kernel. Both use MPICH to partition targets and gather the results. The reproduction instructions cover the pinned REANA build, input catalogues, CPU placement and individual rank/thread layouts. [Gravity benchmark](../benchmarks/m3/gravity-threading/README.md).
