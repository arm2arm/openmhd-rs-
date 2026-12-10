# Dual-energy validation

The Mac controls passed all 22 frozen Brio–Wu comparisons and 29 switch-off
checks. Both 64³ C03 replacements have completed their first steps. Endpoint verdicts are pending.
[Preregistered criteria](freeze_v1.json)

## Brio–Wu

The paired matrix used the release `vector-potential` from `9aacecdf`, the
frozen iterative M1 candidate and one thread per case on Apple arm64. The
release build from `58317933` reproduced all 44 sets of scientific files
byte for byte. Both variants reached their endpoints with positive density and pressure. The
registered profile, boost, magnetic and seam checks passed on their
applicable meshes. The largest injection-corrected sampled budget residual
was $2.92\times10^{-14}$ against the $10^{-10}$ limit. The largest raw
accepted-state budget residual with the switch active was $6.08\times10^{-5}$.
The largest accepted injection across runs was $2.71\times10^{-5}$ in code
units. [Per-case measurements and SHA-256 digests](evidence/mac-brio-v1.json)

| Endpoint | Pairs | Density L1 | Pressure L1 | x-velocity L1 | y-field L1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| $t=0.01$ | 4 | 1.48e-5 | 1.13e-4 | 2.50e-4 | 5.86e-5 |
| $t=0.1$ | 18 | 1.15e-4 | 1.54e-4 | 3.89e-4 | 1.95e-4 |
| Frozen maximum | | 0.003 | 0.004 | 0.003 | 0.004 |

Each row reports the largest volume-weighted, scaled on/off L1 across its
pairs. The minimum accepted pressure with the switch active was 0.06542
across the matrix. The switch-off minimum was 0.03363.

| Endpoint | Entropy cell-closures | Post-shock cell-closures | Entropy and post-shock | Entropy and pre-shock | Entropy within two x cells of reference shocks |
| --- | ---: | ---: | ---: | ---: | ---: |
| $t=0.01$ | 292 | 9,604 | 0 | 210 | 4 |
| $t=0.1$ | 6,536 | 1,684,746 | 0 | 2,990 | 524 |

The counts include predictor and corrector closures. The proximity diagnostic
uses the strongest compressive pressure jump on either side of the initial
interface in the pinned Athena++ profile. At $t=0.1$ these are near $x=0.9700$
and $x=1.1429$. Positions at other times use self-similar propagation from
$x=1$ after removing the boost. The entropy cells that fell within two nominal
cell widths were near the right shock. They were flagged pre-shock or
unflagged by the code's post-shock detector.

## Default output

Compared release builds from base `d5289376` and candidate `58317933` on the
same Mac. All scientific file and trace bytes matched. The `timing.json`
files and mesh-build wall-time line contain independently measured durations.
The C03 checkpoint controls verified byte identity within each executable's
own restart chains, including their executable-specific seals.
[Per-control measurements and SHA-256 digests](evidence/mac-switch-off-v1.json)

| Control | Result |
| --- | --- |
| C03 8³ traces on all four motions, including both F02 advection fixtures | 16/16 byte-identical |
| C03 projected initial, segment/restart and fail-closed controls | Passed on both builds with locally generated F02 targets |
| Archived C02 8³ and 16³ full-period inputs | 8/8 byte-identical, with catalog hashes verified against the archives |
| M1 Brio–Wu, Orszag–Tang, Alfvén and default-profile Alfvén | 4/4 scientific output sets byte-identical |

The Mac candidate passed formatting and strict Clippy. `cargo test --workspace`
passed with 806 tests on `58317933` and 797 on `d5289376`. Both suites
reported ten ignored tests.

## Newton vortex jobs

Slurm accepted jobs **1562** (fixed) and **1563** (rigid-rest) independently
on `pilot` under `arm2arm`. Both run `periodic-orszag-tang-v1` at 64³ with the
opt-in switch, through $t=1$ with a cap of $1/6144$. Both use the exact
pushed source `58317933bb5fc3d5c3add30ce84ff8684a861170`. Each job has eight
threads, 48 GiB and a 48-hour wall limit. The estimate is 26 wall hours and
4.33 node-hours per job. [Launch inputs and checksums](evidence/newton-launch-v1.json)

Both jobs verified the source archive and built the pinned executable. Each
stopped after 81 seconds when Slurm attempted to start `/usr/bin/time`, which
was absent on the pilot node. Both traces are empty and both vortices have
zero evaluated stages. Positivity, pressure minima, budgets, divergence,
field accuracy and spectrum are all unevaluated. [First-attempt evidence](evidence/newton-attempt-v1.json)

The owner approved one replacement per motion. Jobs **1564** (fixed) and
**1565** (rigid-rest) used the same solver archive, frozen arguments and
resources. Both reached solver startup on December 10 at 15:16:21 UTC. The
owner cancelled them at 20:51:07 UTC. The fixed trace ends with its step
1322 corrector stage and lacks the corresponding DUAL line. The rigid trace
contains every record through step 1329. Both were still positive in the
last visible corrector stage. [Replacement input hashes and startup proof](evidence/newton-replacement-startup-v1.json)

The accelerated reruns use pinned source `2dc71e9c`. Jobs **1570** and
**1571** reached solver startup at 16 threads and were stopped when the
32-thread calibration arrived. Jobs **1580** and **1581** reuse their
verified executables at 32 threads, on `nnew001` and `nnew002`. The latter
jobs both passed step 1330 and their complete archived trace comparisons.
The fixed comparison includes 5,287 available records and the rigid-rest
comparison includes 5,316. [Execution amendment](vortex_rerun_v2.json)

The live comparisons explicitly flushed each line through step 1331. The
wrapper then copied the remaining stream using a buffered output file. On
Newton the file buffering follows the 4 MiB filesystem block size. At a
read-only inspection after step 1331, both solver processes were active
and had written more than 2.6 MB each to their output pipes, while the
files still showed their flushed prefixes. The stream is published when
the buffer fills or the wrapper closes the file. The runner now flushes
each available block after the prefix check for future jobs.

The endpoint reducer independently reproduced all twelve published
field errors and the magnetic spectrum of the archived fixed vortex at
the original tolerances, using the pinned Athena++ CT128 endpoint. This
checks the reducer before applying it to the accelerated endpoints.
[Historical C03 results](../c03/RESULTS.md)

## Reproduction

Build the two C03 and C02 examples with `cargo build --release --locked -p
mhd-vector-pot --features moving-mesh/large-geometry-budget --example
m2c-c03-initial --example m2c-alfven`. Build the M1 binary with `cargo build
--release --locked -p openmhd --bin vector-potential`. Use the same defaults and
features when building each revision.

`run_brio.py` executes and reduces the frozen pairs using the registered M1
configuration and validation helpers. Set `PYTHONPATH=scripts` for this
runner. `check_switch_off.py` expects both release directories and the F02
8³ target directory generated by `benchmarks/m2/c03/f02_targets.py`. Use the
`PYTHONPATH` from C03's `phase0.sbatch`. `review_vortex.py` additionally needs
`benchmarks/m2/c03/athena` on that path. It reads a native dual-energy trace,
the matching 64³ initial export and the pinned CT128 endpoint. It uses the
historical conservative common-grid remap and frozen C03 field and spectrum
limits. The local copies of the large CT and native tables stay outside Git.
