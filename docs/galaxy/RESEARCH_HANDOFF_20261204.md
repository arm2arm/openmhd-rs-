# Research freeze and Slurm handoff · 4 December 2026

Development is paused at M2c moving 3D MHD and C1 periodic dark-matter validation. M0, the periodic fixed/rigid 2.5D M1 reference, static 3D geometry in M2a and revision 2 of the M2b spatial operators retain their scoped acceptance. [Roadmap](../ROADMAP.md) · [M1 decision](../../tests/reference/m1_final_acceptance/acceptance.json) · [M2a decision](../../tests/reference/m2a_static_geometry/acceptance.json) · [M2b decision](../../tests/reference/m2b_static_operators/acceptance.json)

| Area | Evidence at the freeze |
| --- | --- |
| M2c | The prescribed characteristic F02 profile passed 144 crossings and 48 refinement comparisons. C01 passed the uniform-state cases. The full-period C02 wave convergence and full-window B01 boost comparisons remain open. [F02 decision](https://github.com/arm2arm/openmhd-rs-/blob/ef6d8254eb0cd92b62c5d7b9e6c1deee8192c072/tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-qualification.json) · [C01 decision](https://github.com/arm2arm/openmhd-rs-/blob/689e1d6a7543de1cc1fd6a431366b1e1c2b6d17d/tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-uniform-qualification.json) · [B01 first steps](https://github.com/arm2arm/openmhd-rs-/blob/39e1acbc1e2c088f195da9d1b433db9db211f8d4/tests/reference/m2c_oblique_wave/c02-b01-resolved-face-first-step-ed018898f3/verification.json) |
| C02 performance | Exact clip reuse reproduced all 3,036 face witnesses byte for byte. The measured median fell from 183.57 to 156.06 seconds in the same REANA allocation. Separately, the (64^3) fixed standing calibration completed 16 steps in 47.8 minutes at eight threads. Its conservative full-period projection is 76.5 hours versus the registered 12-hour budget. The full case stayed on hold. [Clip reuse](https://github.com/arm2arm/openmhd-rs-/blob/703f4ee5cf103fcbd937b564ac3e2ee5440a446c/tests/reference/m2c_oblique_wave/c02-owner-clip-reuse-6d6788927f/verification.json) · [Measured runtime hold](https://github.com/arm2arm/openmhd-rs-/blob/7818ea2baf57aace67eb76bc2becb0b75466cf77/tests/reference/m2c_oblique_wave/c02-scaled-64-standing-calibration-b19fec8c63/manifest.json) |
| C1 | Five of the six matched (64^3)-particle evolutions have verified native snapshots at all three epochs. The finer-timestep Rust evolution is still running. The independent power-spectrum and halo comparisons await a separate release. [Registered larger box](../../benchmarks/cosmology/c1_box64_matched_validation.json) |
| C2 cosmological MHD | The three comoving analytic reference cases passed. Coupling to the production solver remains downstream of C1 and moving MHD. [Reference evidence](../../tests/reference/c2_comoving_analytic/ea52c27b3c/verification.json) |
| M3 | MPI and Rayon measurements cover multiple ranks inside one REANA pod. Inter-node scaling and parallel HDF5 remain open. [Measured parallel scope](../PARALLEL_HPC.md#scope-and-performance) |

## Finish the original runs

The 11:52 UTC roster observed eleven running workflows, five finished and four created with no verified start. Six running workflows are B01 windows, two are fixed jittered C02 segments, two are standing-wave third-window reviews and one is the finer-timestep C1 evolution. The local launchers were suspended. The existing remote workflows can finish, and a read-only collector retrieves their declared outputs, native traces and restart records by their original version and UUID. Further windows, comparisons and physical cases wait for the next release. [Original workflow roster and input pins](research_freeze_20261204.json)

The local working copy of the receipt directory is `results/research_freeze_20261204/` beside the campaign directories. Its `freeze.json` pins the original staging plans and start receipts. Each completed acquisition has a separate `cases/<label>/closure.json`. The collector uses the registered (64^3) particle count for C1, replacing the older host wrapper's (32^3) check for this acquisition. The emitted `drained.json` records when every started workflow has terminal evidence. After a laptop restart, retain the original campaign folders and check the collector lock before resuming the read-only acquisition.

## Move the next campaign to Slurm

Run a fresh pilot from the frozen source and inputs after a cluster account is available. The project already has a batch script for the MPI executable. Its default requests four nodes, so override the resource settings for a one-rank pilot. Slurm also supports a separate task per independent case through job arrays. Group cases that share CPU, memory and wall-time requests. [Project batch script](../../examples/slurm/hybrid.sbatch) · [Slurm job arrays](https://slurm.schedmd.com/job_array.html)

| REANA campaign element | Direct Slurm equivalent |
| --- | --- |
| Pinned container and staged input files | A cluster-approved Apptainer image from the same OCI digest, or a locked build against the cluster's MPI. Pin the executable, the case manifest and the input hashes on shared scratch. |
| One case per workflow | One `sbatch` task per case, with a separate run directory and an array index mapped to the frozen manifest. |
| CPU, memory and timeout | `--ntasks` for MPI ranks, `--cpus-per-task` for Rayon threads, `--mem` per node and `--time` for allocation wall time. Reserve time for startup and writing results. |
| Preflight → solver → independent review | Slurm batch dependencies carry ordering. Each wrapper checks the application exit, complete output inventory and hash joins before returning zero. `afterok` then releases only the dependent stage whose predecessor succeeded. |
| Retrieval and evidence | Collect the batch and task IDs, accounting record, logs, native outputs, checkpoints and SHA-256 manifest from shared storage. Apply the existing scientific validators and thresholds. |

The pilot should reproduce a small stored case on one node at the registered thread count. Then compare a two-node run using the site's MPI launcher before changing the physics or increasing the problem size. The site needs to provide a login host, account, partition, shared scratch path, MPI module and PMI or PMIx launcher choice, and any Apptainer and wall-time rules. [Slurm resource and dependency options](https://slurm.schedmd.com/sbatch.html) · [MPI launch guide](https://slurm.schedmd.com/mpi_guide.html) · [Apptainer and MPI](https://apptainer.org/docs/user/latest/mpi.html)

The commands below illustrate the pilot once the site modules and variables are set.

```bash
cargo build --release --locked --manifest-path apps/openmhd-mpi/Cargo.toml
job=$(sbatch --parsable --account="$SLURM_ACCOUNT_NAME" --partition="$SLURM_PARTITION_NAME" \
  --nodes=1 --ntasks=1 --ntasks-per-node=1 --cpus-per-task=2 --mem=8G \
  --time=00:10:00 --error='openmhd-%j.err' examples/slurm/hybrid.sbatch \
  mesh docs/galaxy/fixtures/m2c_tessellation_flip.txt mesh-output-slurm-pilot 0.5 0.5)
sacct -j "${job%%;*}" --format=JobID,State,ExitCode,Elapsed,AllocCPUS,MaxRSS
```

Checkpoints are pinned to the executable. For a continuation, first verify that the same binary and its runtime are usable on the cluster. A build with a different executable identity needs its own validated restart path or a fresh run from the matched initial data. [Restart contract](../PARALLEL_HPC.md#run-a-hybrid-case)

REANA can also orchestrate new jobs on a configured Slurm backend. That route needs cluster administrators to verify the deployed backend, authentication and shared storage. Direct `sbatch` is the proposed first pilot with an ordinary cluster allocation. No Slurm allocation was used during this freeze. [REANA Slurm backend](https://reana-job-controller.readthedocs.io/en/latest/#slurm)
