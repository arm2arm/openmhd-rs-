# Dual-energy validation

The Mac controls passed all 22 frozen Brio–Wu comparisons and 29 switch-off
checks. Both 64³ replacements reached time 1 with positive pressure. Both
missed the raw budget, field and spectrum limits. [Endpoint verdicts](#accelerated-64³-vortex-results)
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

<!-- replay: python3 tables.py brio -->

| Endpoint | Pairs | Density L1 | Pressure L1 | x-velocity L1 | y-field L1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| $t=0.01$ | 4 | 1.48e-5 | 1.13e-4 | 2.50e-4 | 5.86e-5 |
| $t=0.1$ | 18 | 1.15e-4 | 1.54e-4 | 3.89e-4 | 1.95e-4 |
| Frozen maximum | | 0.003 | 0.004 | 0.003 | 0.004 |

Each row reports the largest volume-weighted, scaled on/off L1 across its
pairs, rounded upwards. The minimum accepted pressure with the switch active was 0.06542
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

## Accelerated 64³ vortex results

Jobs 1564 and 1565 stopped at the owner’s request at 20:51 UTC on 10 December. The 16-thread jobs 1570 and 1571 then verified solver startup and were stopped for a faster measured layout. Jobs 1580 and 1581 used the same executable hashes on 32 cores each, one node per case. The archived prefixes matched byte for byte, using 5,287 fixed records and 5,316 rigid-rest records. The cancelled fixed job ended before its step 1322 corrector DUAL line. [Execution amendment](vortex_rerun_v2.json)

<!-- replay: python3 tables.py vortex -->

| Motion (Slurm job) | Steps | Final time | Minimum stage density | Minimum stage pressure | Accepted energy injection |
| --- | ---: | ---: | ---: | ---: | ---: |
| fixed (1580) | 6145 | 1 | 0.02885377 | 0.00411502 | 5.209093e-05 |
| rigid-rest (1581) | 6145 | 1 | 0.02876718 | 0.004049291 | 0.0004228956 |

<!-- replay: python3 tables.py checks -->

| Frozen check | Fixed | Rigid-rest |
| --- | --- | --- |
| accuracy_fields | fail | fail |
| corrected_endpoint_budget | pass | pass |
| corrected_stage_budget | pass | pass |
| endpoint_volume | pass | pass |
| gcl | pass | pass |
| limited_face_divergence | pass | pass |
| magnetic_spectrum | fail | fail |
| normalized_mean | pass | pass |
| positive_to_endpoint | pass | pass |
| projection | pass | pass |
| raw_endpoint_budget | fail | fail |
| raw_stage_budget | fail | fail |

<!-- replay: python3 tables.py measurements -->

| Measurement | Fixed | Rigid-rest | Limit |
| --- | ---: | ---: | ---: |
| Maximum raw stage budget | 0.0001473169 | 0.001084727 | 1e-10 |
| Maximum corrected stage budget | 8.650122e-14 | 5.449716e-14 | 1e-10 |
| Maximum raw endpoint budget | 0.0001473169 | 0.001084727 | 1e-10 |
| Maximum corrected endpoint budget | 8.448645e-17 | 1.67138e-17 | 1e-10 |
| Limited-face divergence | 0.01691546 | 0.01708483 | 0.1 |
| Bcc1 | 0.04346151 (fail) | 0.04456714 (fail) | 0.03228523 |
| Bcc2 | 0.03726234 (fail) | 0.03840815 (fail) | 0.03224199 |
| Bcc3 | 0.01662122 (fail) | 0.01716038 (fail) | 0.01350046 |
| Etot | 0.02273157 (fail) | 0.02334274 (fail) | 0.01804143 |
| dens | 0.01468721 (fail) | 0.01501694 (fail) | 0.0122581 |
| gas_energy | 0.0247654 (fail) | 0.02545295 (fail) | 0.019951 |
| magnetic_energy | 0.01054903 (fail) | 0.01079037 (fail) | 0.009661286 |
| magnetic_vector | 0.06751642 (fail) | 0.06942841 (fail) | 0.05387458 |
| mom1 | 0.01915267 (fail) | 0.01959329 (fail) | 0.01496891 |
| mom2 | 0.01879531 (fail) | 0.0191955 (fail) | 0.01690639 |
| mom3 | 0.009034613 (fail) | 0.009228675 (fail) | 0.007675576 |
| press | 0.01594584 (fail) | 0.01634247 (fail) | 0.01443836 |
| spectrum | 0.005063022 (fail) | 0.005266745 (fail) | 0.003333951 |

The magnetic spectrum and per-field values use the registered CT128 endpoint on the common 16³ grid. The raw budget includes thermal energy injected by the entropy closure. The corrected budget subtracts accepted injection. The per-motion records include checksums, timings and remap coverage. [Fixed](evidence/accelerated-vortex/fixed.json) · [Rigid-rest](evidence/accelerated-vortex/rigid-rest.json)

![Stage pressure and energy budgets](evidence/accelerated-vortex/vortex-stage-history.png)

![Common-grid magnetic energy](evidence/accelerated-vortex/vortex-magnetic-midplanes.png)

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
