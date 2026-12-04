# MPI and Rayon execution

OpenMHD-RS can run a simulation on MPI ranks, with one Rayon thread pool per rank. The original Rust entry points default to one thread. Independent REANA workflows exercise separate cases. Each MPI case launches real ranks working on the **same** physical problem. [Measurement protocol](../reana/m3/mpi_matrix.py) · [REANA execution policy](REANA.md).

## Run a hybrid case

Build the MPI executable against the MPI implementation used by your launcher. The standalone Cargo manifest keeps the serial workspace usable on a machine without MPI. Building it requires a C toolchain, `mpicc`, the corresponding MPI library and libclang for the Rust bindings. The REANA build records Rust 1.85.1 and MPICH 4.3.2. [MPI package](../apps/openmhd-mpi/Cargo.toml) · [Build recipe](../reana/m3/mpi_build.py).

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

## Run with Rayon on one machine

The positional geometry and gravity examples accept a leading `--threads N`. The following command follows five generators through a 3D Voronoi face flip using four worker threads and writes the mesh at its initial and two later epochs.

```bash
cargo run --release --locked -p moving-mesh --example moving-voronoi3 -- \
    --threads 4 docs/galaxy/fixtures/m2c_tessellation_flip.txt 0.5 0.5 > mesh.csv
```

For the accepted 2.5D vector-potential profile, the ordinary `vector-potential` binary accepts its existing `--threads N` option. To distribute a single simulation between processes, use the MPI executable above. [Geometry example](../crates/moving-mesh/examples/moving-voronoi3.rs) · [Gravity example](../crates/gravity/examples/gravity-trajectory.rs).

## Where the work runs

| Path | Parallel work and ordering |
| --- | --- |
| Periodic 2D and bounded or periodic 3D Voronoi geometry | Ranks own generators in weighted Morton order. 3D owners compute exact clipping and send the supporting plane triples. Each rank reconstructs identical oriented polygons and validates shared faces. The next 3D rebuild uses measured clipping work, including the inner rebuilds of Lloyd prediction. |
| Geometry and motion | Independent per-face geometry, centroid and motion kernels use Rayon. Generator trajectories retain persistent IDs through position updates, periodic crossings and changes in adjacency. Euler and Heun swept-volume quadrature and face corrections have rank owners. Their small grounded graph solve retains the original Cholesky order. |
| Gas and vector potential in 2.5D | Owners exchange cell positions, conserved integrals, vector potential and cleaning scalar. One owner computes the Riemann solution for each shared face at each stage. The accepted solver updates both cells in the original face order and keeps its global timestep. The iterative projection distributes curl applications and their transposes. |
| 3D field and fluid operators | Shared-face reconstruction, curl, its transpose and Gram diagonal, moving-curl derivatives and ALE fluxes expose rank-aware entry points. Magnetic and fluid flux contributions retain their original signs and summation order. |
| Point-sampled 3D fields | Cell owners compute the linear, quadratic and curvature-corrected fields from the original M2b fits. Ranks share the independent divergence profiles and the six applications of the static and moving point operators. Each application retains the library's original accumulation order. |
| Collisionless gravity | Each unordered pair has one force evaluation. Bounded batches feed the original sorted compensated reductions. KDK retains particle IDs, complete force-cache identity and an atomic endpoint. A restart can use a different rank layout. |
| Planar comparators | Constrained transport, its admissibility-limited variant and planar MHD distribute face solves. Prescribed transport and passive-potential evolution distribute cell rates. The Cartesian kinematic and 1D Brio–Wu reference drivers also accept local Rayon threads. |

MPI calls run on the initializing thread with `MPI_THREAD_FUNNELED`. Worker threads produce owned records. Each rank gathers those records, checks owner coverage, then applies the serial ordering of scientific reductions. This keeps shared-face and particle-pair updates reproducible when there are empty owners or the decomposition changes. [MPI transport](../apps/openmhd-mpi/src/transport.rs) · [Ownership](../crates/mhd-parallel/src/partition.rs) · [3D geometry exchange](../crates/moving-mesh/src/three_d/oracle/distributed.rs).

Use `field3-tangent-points` to evaluate both magnetic representations at the same smooth periodic mesh epoch. Its arguments are the generator catalog, the field sample file, the adiabatic index, the three components of the mean magnetic field, and a new output directory. Each field row contains the persistent ID, density, three velocity components, pressure, three vector-potential components, cleaning scalar and local step size. The extra `point-operators.csv` contains the three point reconstructions, their independent divergences and the static and moving point operators. [Point-sampled driver](../apps/openmhd-mpi/src/point3.rs) · [Reproducible jittered example inputs](../reana/m3/mpi_case.py).

## Indexed periodic tessellation

The opt-in `mesh-indexed` driver uses the certified periodic search on each
rank's owned cells. Rank zero reads and retains the global catalogue,
chooses the exact periodic cover and computes the weighted Morton split.
It sends each worker the union of the occupied candidate bins for that
worker's owned sites. The periodic covering radius bounds the distance
from an owner to its cell vertices. A bisector farther than that radius
cannot support a vertex. The worker keeps all sites in the bins admitted
by the same exact search, including the wrapped images, and clips in
persistent-ID order. The per-rank catalogue logs record delivered site
counts and bytes. A wide cover can request the complete catalogue.

Workers clip the sites marked as locally owned in their catalogue. Rank
zero retains the complete owner table and checks the producing rank and
coverage of every batch of clipped vertices. It reconstructs the vertices
from their defining planes, checks the oriented geometry and writes the
mesh. The next epoch's wrapped coordinates and clipping weights set the
partition for a fresh scatter. Use `--halo full` for the replicated
geometry comparison and `mesh-indexed-reference` for the one-rank serial builder.
[Rank-specific catalogue packets](../crates/moving-mesh/src/three_d/oracle/distributed/catalogue.rs) ·
[Exact search and reconstruction](../crates/moving-mesh/src/three_d/oracle/distributed.rs).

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

On Newton, four-rank controls passed for variable-length packets delivered
only to rank zero and for a failed producer reaching all ranks. The sparse
halo routing and producer-error controls passed on the same build.
[Build and transport control receipts](../tests/reference/m3_parallel/newton-slurm-validation/root-packet-controls-ca0c341.json)

## Scope and performance

The 3D shared-face curl, ALE flux and conservative swept-mesh update route numerical rows to their consumer ranks by default. Use `--halo full` after the thread count for the complete-row comparison. The grounded mesh solve and geometry outside the indexed exporter use replicated data. The REANA measurements use distinct MPICH processes in one Kubernetes pod. Inter-node scaling, the remaining distributed geometry stages and parallel HDF5 remain open. [Sparse exchange and timings](M3_SPARSE_HALOS.md) · [M2 and M3 roadmap](ROADMAP.md#m3--hybrid-mpi--rayon-36-weeks).

The registered comparisons record actual workflow identities, source and executable hashes, full numerical outputs, rank work, halo bytes, wall time and the available CPU affinity. Strong scaling holds the physical input fixed. Weak scaling increases the number of cells per job or, for direct gravity, keeps pair evaluations per rank nearly constant. The release also compares complete checkpoints across a change of layout. [Case runner](../reana/m3/mpi_case.py) · [REANA comparison and timing reduction](../reana/m3/mpi_reduce.py).

[Measured parallel results](M3_PARALLEL_RESULTS.md).

For a controlled threading comparison, the standalone direct-gravity benchmark runs OpenMP and Rayon against the same compiled force kernel. Both use MPICH to partition targets and gather the results. The reproduction instructions cover the pinned REANA build, input catalogues, CPU placement and individual rank/thread layouts. [Gravity benchmark](../benchmarks/m3/gravity-threading/README.md).

## Slurm benchmark campaigns

Use the repository's pinned Rust version and the site's MPI installation. The Slurm driver uses the same case generators and numerical checks as the REANA benchmark runners. Its MPI launch runs inside the requested allocation with one Rayon or OpenMP team per rank. [Case runner](../reana/m3/mpi_case.py) · [Gravity runner](../benchmarks/m3/gravity-threading/case.py)

Prepare a clean committed source tree on a machine that has Git. Copy the complete resulting run directory to shared cluster storage if preparation takes place elsewhere. Submit from a Slurm client host. Load the site's MPI environment before submission so its dependent libraries are available to the jobs. The site paths and scheduler settings are supplied at submission.

```bash
run="$NEWTON_RUN_ROOT/openmhd-canary"
python3 -B scripts/slurm_benchmark.py prepare "$run" canary
python3 -B "$run/source/scripts/slurm_benchmark.py" check "$run"
python3 -B "$run/source/scripts/slurm_benchmark.py" submit "$run" \
  --partition "$NEWTON_PARTITION" --node "$NEWTON_NODE" \
  --mpi "$NEWTON_MPI" --mpi-prefix "$NEWTON_MPI_PREFIX" --rust-bin "$NEWTON_RUST_BIN"
python3 -B "$run/source/scripts/slurm_benchmark.py" wait "$run"
```

The canary uses the archived 3D face flip on one and two ranks and the analytic two-particle gravity case with both threading backends. `mesh` times a fixed jittered $8^3$ mesh on 1, 2, 4 and 8 threads. The first Newton attempt for this size hit the seven-minute trial limit on the exact reference path. The revised single-thread baseline on the production path also reached that limit. Use `mesh-calibration` to measure the same layouts on a $4^3$ fixture. Both timing suites use one solver path throughout and verify scientific files against their single-thread output. The canary provides the exact-reference comparison. `hybrid` and `gravity` stage the registered strong-scaling and force-kernel matrices. `analysis` reruns the published face-flip reduction and the archived 48-case gravity audit.

The build job checks formatting and strict Clippy, compiles each selected executable once, and records the compiler, linked libraries, job ID and executable checksums. Array groups share one resource declaration. Tasks run one at a time for comparable timing. The independent review depends on successful completion of the build and every array group. Use `--build-from` with a verified run directory to reuse binaries for the same source and site environment. Keep `plan.json`, `submission/`, `build/receipt.json`, case receipts, raw outputs and `verified.json` with the results. Memory is the Slurm job cgroup peak when the site exposes it.

Select `indexed-geometry` to replay the registered MPI geometry matrix on Slurm. The 6³ and 9³ periodic meshes cover prescribed deformation and periodic crossings. Other cases exercise reversed generator order, empty rank ownership and the legacy geometry driver. The suite opts into Cargo's `moving-mesh/large-geometry-budget` feature, as in the original REANA build. The independent reduction requires byte-identical scientific output for every layout against its family's serial reference. Each Slurm task writes rank-specific stderr files so the runner can verify both tessellation timings for every rank. [Registered cases](../reana/m3/mpi_matrix.py) · [Independent reduction](../reana/m3/mpi_reduce.py)

Select `field-operators` to compare sparse and complete exchange for the
static, moving shared-face and point-sampled magnetic diagnostic files.
Shared-face curl stays on the cell owners while the ALE solver exchanges
primitive states and their signed face fluxes. Rank zero gathers the
finished field and extensive rates, the shared-face adjoint and Gram terms,
the auxiliary interpolation, and the final diagnostic columns. Only the
ranks that evaluate the three point divergence profiles receive their
reconstructed fields. The suite checks these receivers and compares the
CSV files byte for byte with the serial reference through eight ranks,
including a reversed point-sampled input.

The manually dispatched GitHub workflow requires a protected default branch, a site-approved self-hosted submit runner in the `newton-slurm` group, and the `newton-benchmarks` environment. Restrict the runner group to the default-branch workflow and configure its site variables in that environment. The workflow waits for the numerical verdict and uploads the result and scheduler IDs. [GitHub workflow](../.github/workflows/slurm-benchmarks.yml) · [Slurm job arrays](https://slurm.schedmd.com/job_array.html).

### Inter-node comparison

Select `inter-node` with two distinct compute nodes in the same partition.
Supply the primary node with `--node` and the second with `--peer-node`.
The GitHub workflow takes the second node from `NEWTON_PEER_NODE`.
The suite runs the 9³ and 16³ indexed meshes and the moving magnetic
operator fixture. Each measured pair uses eight MPI ranks with one
thread per rank. One case places all ranks on the primary node and the
other places four ranks on each node. A one-rank run provides the
scientific file comparison for each fixture.

Each MPI launch records the host and CPU affinity of every rank. The
reducer checks the records against the declared allocation and reports
the median two-node to one-node wall-time ratio for each matched mode.
The paired mesh runs must also reproduce the ownership files. Rank zero
writes the raw scientific outputs to scratch on its batch host. The
completed case archives the scientific files with the rank logs and
checksums. [Slurm task placement](https://slurm.schedmd.com/srun.html)

The Newton preflight passed seven placement checks and reproduced all
thirteen existing mesh diagnostics with the streaming reader. The live
submission check found one compute node in `pilot` and stopped before
queuing the inter-node campaign. [Preflight receipt](../tests/reference/m3_parallel/newton-slurm-validation/inter-node-preflight-ab2f262.json)

### Newton validation on Rocky Linux 9.9

The pinned Rust 1.85.1 build linked against Open MPI 5.0.10 with the site UCX libraries on the loader path. The native face-flip outputs reproduced the archived scientific files at one and two MPI ranks. The two-particle OpenMP and Rayon cases produced identical force files with disjoint rank CPU masks. The separate Slurm analysis job reproduced six archived mesh layouts and verified the archived 48-case gravity study. The recorded attempts retain the initial linker error and archive-selection failure. [Newton evidence](../tests/reference/m3_parallel/newton-slurm-validation/verification.json)

The native Newton gravity campaign ran 48 cases at 2, 256 and 2,048 particles. Every layout and both threading backends produced the same force file for each catalogue. The maximum scaled acceleration and relative potential-energy errors were $1.93\times10^{-16}$ and $1.85\times10^{-16}$, with zero measured net-force residual. The independent reduction verified the force, timing and CPU placement records. [Native gravity measurements](../tests/reference/m3_parallel/newton-slurm-validation/native-gravity-15fd804.json)

The Newton hybrid campaign verified all 131 cases across 21 benchmark
families. The independent reducer compared the scientific files with
each family's serial reference on the same node. The campaign includes
one-, two- and four-rank layouts, up to four Rayon threads per rank,
and five reversed-input controls.
[Build, array jobs and comparison hashes](../tests/reference/m3_parallel/newton-slurm-validation/native-hybrid-54b2837.json)

All 13 indexed geometry cases also passed on Newton. The 6³ and 9³
periodic deformation cases, reversed input, empty ranks and legacy control
reproduced their serial scientific files. For the 9³ case, elapsed time was
389.55 s on one thread and 101.68 s on four threads within one rank.
Two ranks with two threads each took 133.00 s, and four single-threaded
ranks took 147.42 s.
[Timings, corrected feature selection and comparison hashes](../tests/reference/m3_parallel/newton-slurm-validation/native-indexed-54b2837.json)

Three paired four-rank runs compared root-only geometry export with
full geometry assembly on every rank. Each pair produced identical
`mesh.csv` and `ownership.csv` bytes. In the root-only run, only rank
zero received and assembled the geometry in both epochs. The sum of
reported received bytes across all four ranks fell by 72.65% on the
6³ mesh, 71.79% on the 9³ mesh and 50.99% on the single-cell control
with empty ranks. The full and root-only 9³ runs took 147.01 and
148.17 seconds, respectively. Each mode ran once on one node.
[Paired geometry, ownership and per-rank communication records](../tests/reference/m3_parallel/newton-slurm-validation/root-mesh-pairs-ca0c341.json)

The root-only executable also passed the full 13-case indexed replay.
Every mesh and ownership file matched the earlier all-rank campaign for
the same layout. The 72 rank/epoch records verify that only rank zero
assembled the exported geometry.
[Full indexed replay and artifact hashes](../tests/reference/m3_parallel/newton-slurm-validation/root-export-replay-ca0c341.json)

The batched exporter gathers at most 1,024 owner packets at a time and
discards each raw batch after rank zero has reconstructed it. A paired
1,331-point periodic case exercised two batches per epoch on four MPI
ranks with two threads each. Both versions wrote byte-identical mesh and
ownership files. The original exporter took 64.36 seconds and the
batched exporter took 75.79 seconds in this pair. Five geometry controls
passed, including a check that a truncated batch prevents subsequent
gathers. The initial paired launch stopped at the dynamic loader before
either solver ran. The successful replay used the site's MPI library path.
[Large batch comparison and original job receipts](../tests/reference/m3_parallel/newton-slurm-validation/root-batch-pair-31af044.json)

The batched exporter also passed the full 13-case indexed replay on
Newton. Every same-layout mesh and ownership file matched the original
root-only exporter byte for byte. All 72 rank and epoch records confirmed
that rank zero alone assembled the exported mesh.
[Batched replay and artifact hashes](../tests/reference/m3_parallel/newton-slurm-validation/root-batch-replay-31af044.json)

After the catalogue scatter was enabled, all 13 cases again reproduced
their mesh and ownership files byte for byte. For the 6³ and 9³ fixtures,
the conservative cover included the full catalogue on each computing
rank. In the single-cell case, the two nonroot ranks with no cells received
zero coordinates at both epochs. [Replay, traffic and file hashes](../tests/reference/m3_parallel/newton-slurm-validation/scattered-catalogue-replay-0804226.json)

A four-rank follow-up on the Newton login host reproduced the mesh and
ownership CSVs byte for byte for the two-epoch 216-cell and single-cell
periodic fixtures. Across both epochs, received catalogue bytes fell from
104,616 to 95,544 for the 216-cell fixture and from 1,056 to 1,010 for
the single-cell fixture. Seven geometry tests and ten MPI controls passed,
including empty, missing and misowned packet checks.
[Measured traffic, controls and output hashes](../tests/reference/m3_parallel/newton-slurm-validation/rank-owned-catalogue-f7402bb.json)

A short inline-limb experiment raised median tessellation time from
10.81 to 13.48 seconds on the same 216-cell moving mesh, using four
threads and two epochs per run. All four runs reproduced the mesh
and ownership CSVs byte for byte. The two-step Alfvén comparison also
reproduced the full trace and physical checkpoint payload. Each checkpoint
verified against its own executable fingerprint. We restored the
heap-backed significand implementation after this comparison.
[Measured samples, exact state hashes and test receipts](../tests/reference/m3_parallel/newton-slurm-validation/inline-dyadic-trial-0e76400.json)

A separate trial reused exact intersections within each received owner
packet. The four-rank runs reproduced the mesh and ownership CSVs for the
216-cell periodic mesh and the single-cell case with empty ranks. The
nine geometry controls passed. Across two trials per build on the
216-cell fixture, median tessellation time rose from 14.19 to 15.11
seconds. We restored the original receiver after this comparison.
[Newton timing and exact geometry receipts](../tests/reference/m3_parallel/newton-slurm-validation/received-vertex-cache-148446b.json)

The 27-cell moving-field control ran on the Newton login host with eight
MPI ranks and one thread per rank. Sparse and full exchange both reproduced
all three serial field, operator and rate CSVs byte for byte. For the
shared-face adjoint, Gram and moving forward and adjoint collections, the
sum of recorded receives fell from 1,653,757 to 197,381 bytes. In sparse
mode only the writer received those contributions. The login-host control
used Open MPI shared-memory transport. [Control, checksums and Slurm job identities](../tests/reference/m3_parallel/newton-slurm-validation/field-output-login-aaa3abc.json)

At 2,048 particles on one MPI rank, the seven-sample median force-kernel time fell from 87.77 ms on one thread to 5.50 ms on sixteen OpenMP threads. Rayon went from 87.89 ms to 5.57 ms. These are single-node direct-force measurements. [Timings and execution identities](../tests/reference/m3_parallel/newton-slurm-validation/native-gravity-15fd804.json)
