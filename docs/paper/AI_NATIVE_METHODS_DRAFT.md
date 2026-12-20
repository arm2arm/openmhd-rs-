# OpenMHD-RS and the limits of evidence in AI-assisted astrophysical software development

**Working manuscript · 20 December 2026 · RAS Techniques and Instruments**

A. Khalatyan, Leibniz Institute for Astrophysics Potsdam (AIP). The author list and contributions await confirmation. This draft has not been submitted.

## Abstract

What can a public software repository establish about scientific work performed with coding agents? We examine OpenMHD-RS, an independent Rust implementation of vector-potential magnetohydrodynamics on moving Voronoi meshes. We connect a development history to three different tests of reliability. First, a specialized geometric construction allowed a previously stalled magnetic-helix experiment to reach 32³ cells. The final relative magnetic error fell from 7.66% to 0.216% over three resolutions on a separably deforming mesh. Independent oblique waves retained substantial errors despite passing gauge and mean-field checks. Second, distributed replay reduced the median time to resume and finish a small moving-mesh case from 125.46 to 26.09 seconds at a fixed 96 MPI ranks, with identical final checkpoints. In a separate campaign, the interval between attempts after a storage error exceeded the time required for the preceding 50 simulation windows combined. Third, the direction of changes in commit counts around two researcher interventions depended on the observation window. These records support specific numerical and computational claims. Estimating the effect of expert guidance or model choice requires additional evidence. We describe a controlled replication study that crosses model deployment with access to a frozen literature and code graph.

## 1. What can be reconstructed?

A successful build can coexist with a poor magnetic solution. A simulation movie can survive after the record of who launched it has been lost. The first problem requires a physical reference, the second a trace linking a request to an execution. We ask three questions about the [OpenMHD-RS record](../../HISTORY.md).

1. Which scientific claims can a reader check independently of the development conversation?
2. Which changes in computational work survive comparison at fixed numerical output and resource layout?
3. How much of the path from an expert decision to a result can the public history identify?

We use the [16 December graph](../KNOWLEDGE_GRAPH.md) as a fixed sampling frame for development activity. We use the [19 December integration](https://github.com/arm2arm/openmhd-rs-/commit/0acf02198d9d9192ae975f766b146f8eb431e4cf) as a reference and include separately identified experiments through 20 December 2026. Each experiment retains its own source revision. The archived results span several executables and cannot be pooled as repeated runs of one solver.

## 2. Numerical framework

### 2.1 Moving control volumes and magnetic field

The project follows the moving Voronoi approach of [Springel (2010)](https://arxiv.org/abs/0901.4107) and studies the vector-potential formulation of [Springel, Mayer & Pakmor (2026)](https://arxiv.org/abs/2609.35989). The [equation and stencil map](../PAPER_IMPLEMENTATION_SPEC.md) records the source PDF digest, derivations and engineering decisions. The following description applies to the named OpenMHD-RS experiments. The independent implementation makes no claim of equivalence to AREPO.

For a cell $i$ of volume $V_i$, let $U=(\rho,\rho\mathbf v,E)$ contain density, momentum density and total energy density. With permeability one, $E=p/(\gamma-1)+\rho|\mathbf v|^2/2+|\mathbf B|^2/2$ and $p_t=p+|\mathbf B|^2/2$. For a face with outward normal $\mathbf n$, area $S_f$ and normal speed $w_n$, the ideal gas and magnetic stresses enter the moving control-volume balance through

$$
\frac{d(V_i U_i)}{dt}=-\sum_f S_f\left[F_n(U,\mathbf B)-w_n U\right]_f,
\qquad
F_n=\begin{pmatrix}
\rho v_n\\
\rho v_n\mathbf v+p_t\mathbf n-B_n\mathbf B\\
(E+p_t)v_n-(\mathbf v\cdot\mathbf B) B_n
\end{pmatrix}.
$$

Here $v_n$ and $B_n$ denote normal components. The numerical face solve supplies one oriented exchange shared with opposite signs by the two cells. Swept volumes must reproduce the change in cell volume. An incorrect face orientation can violate this condition even when the primitive states are uniform.

In the [smooth 3D experiment](../galaxy/M2C_SMOOTH_STEP.md), the magnetic cell average is the prescribed harmonic mean plus the shared-face curl of a cell-centred vector potential. The two-stage scheme transports the potential separately, reconstructs the cleaning scalar and auxiliary velocity, and corrects induction using a screened solve that includes the changing curl operator. The correction leaves extensive total energy fixed. Pressure recovery therefore tests consistency after the field changes. The implementation uses binary64 arithmetic in code units. The periodic cube examples below have $\gamma=5/3$.

### 2.2 Individual clocks and moving neighbours

The [moving midpoint experiment](../../benchmarks/m4/moving-bins/METHOD.md) uses a separate integration scheme. At synchronization the fluid option predicts cell positions and applies Lloyd centroid corrections, with an optional cap on the change in mesh velocity. Neighbouring timesteps differ by at most a factor of two. At a common evaluation time the solver reconstructs both sides using committed quantities, pending integrals and partial intervals. A face generally follows its faster neighbour. A slow cell accumulates its share and consumes it when due. In a separate plane-constrained control all faces follow the finest clock.

We require the registers to empty at synchronization. The ordinary smooth path checks vertex supports over the interval. A successful construction at the endpoint cannot exclude an intervening change of neighbours. Unsupported events invalidate the trial window. A separate path handles reviewed events. Consequently a restart partway through a window tests more information than the cell averages at synchronization.

## 3. Evidence and expert guidance

The researcher reports using hosted OpenAI Astra and Anthropic Claude Opus systems during development. Public prompts identify interfaces and requests. They do not establish which model version generated a patch, who proposed an algorithm, or how much scientific review occurred. We therefore assign outcomes to a source revision, configuration and execution. Attribution to an agent additionally requires a session record that joins these objects.

[Figure 1](../../paper/FIGURE_AGENT_WORKFLOW.md) distinguishes this chain from a reported local Hermes and DeepSeek operation trial. We found no verified session-to-run link for that trial in the cited archives. We exclude it from counts of development work.

The [companion analysis](../../paper/AI_ASSISTED_DEVELOPMENT_DRAFT.md) reconstructs 2,657 reachable commits, including 292 merges and 465 commits on the first-parent chain. It uses three timestamped interventions chosen retrospectively. Around the 9 November request to check established numerical formulations, activity changed from 19 to 8 commits in adjacent 12-hour windows and from 19 to 46 commits in adjacent 24-hour windows. Only one first-parent commit precedes the request in either comparison and none follows it. A branch can accumulate work well before integration. This sensitivity rules out interpreting the apparent acceleration as a measured effect of expert steering.

## 4. Which numerical improvements survived validation?

### 4.1 Geometry and the reference configuration

The [22 November reference decision](../../tests/reference/m1_final_acceptance/acceptance.json) applies to one process, fixed or rigidly translated periodic cells and two spatial derivatives with three vector components. The accepted configuration uses `bulk-frame-heun-quadratic-v1`, iterative projection, screening 1, `hlld-pressure` and `smooth-extrema`. The campaign recorded 214 fresh cases, 58 checks, 238 input identities, 99 boost pairs and eight spatial ladders. The binary default remained `paper-global-v2`.

In the [static 3D geometry decision](../../tests/reference/m2a_static_geometry/acceptance.json), the serial half-space oracle covered bounded cuboids and periodic boxes up to 512 cells and 4,063 shared faces. Eleven metrics and 252 independent comparisons were recorded. Of 240 registered pairs, 231 passed the strict comparison. The other nine had certified zero-area contacts. Retaining those exceptions matters when a later implementation uses face identity to transfer pending work.

### 4.2 A geometric bottleneck and a measurable solution

The [original 512-cell run](../galaxy/M2C_SPATIAL_REFINEMENT.md) exhausted its geometry predicate budget after 207.93 seconds and took no accepted step. For a periodic Cartesian product of generator planes, nearest-site distance separates by axis. Revision [04013e0](https://github.com/arm2arm/openmhd-rs-/commit/04013e0b2e6baed912fa4bee774a0800461540dc) constructs the rectangular cells directly and adds a sparse solve for large swept-volume corrections. On overlapping 27- and 64-cell controls the largest absolute difference in the compared output columns was $6.21\times10^{-17}$ in code units. Agreement with the expensive calculation still left large errors on those small meshes.

The force-free helix of amplitude 0.05 translates at $(1,1/2,-1/4)$ through a periodic unit cube. Its phase is $2\pi(x+y+z-5t/4)$. Each generator plane moves axially, keeping the neighbour sequence fixed. At $t=1/32$ we compare with the analytical field averaged over each actual moving cell, using

$$
e_1=\frac{\sum_i V_i\left|\mathbf B_i-\langle\mathbf B_{\rm exact}\rangle_i\right|}
{\sum_i V_i\left|\langle\mathbf B_{\rm exact}\rangle_i\right|}.
$$

The primary runs double the step count when doubling linear resolution. A further doubling at each resolution tests sensitivity to the timestep. The registered thresholds were a fitted order of at least 1.8 and finest relative error at most 0.1.

<!-- helix -->
| Planes per axis | Steps | Relative L1 (%) | Half-step L1 (%) | Adjacent order |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 16 | 7.65559 | 7.65533 | — |
| 16 | 32 | 1.03379 | 1.03387 | 2.889 |
| 32 | 64 | 0.21588 | 0.21591 | 2.260 |

Fitted order over the three primary resolutions was 2.574.
<!-- helix -->

![Spatial convergence of the translating helix and differences on halving the timestep](../galaxy/results/m2c_spatial/04013e0b2e/convergence.png)

**Figure 2.** The left-hand diagnostic measures error against analytical cell averages. The paired timestep comparison measures the difference between two numerical solutions. [Case records and plotting instructions](../galaxy/M2C_SPATIAL_REFINEMENT.md#reproduce-the-measured-ladder-and-figures).

At 32³ with 64 steps the RMS divergence in code units was 0.00393 for the cell least-squares estimator, 0.01054 for arithmetic face averaging and 0.00765 for limited face reconstruction. The discrete curl does not force any of these independent estimates to vanish.

### 4.3 A control that still fails to establish accuracy

In [deforming 8³ oblique waves](../../tests/reference/m2c_oblique_wave/b01-errors-w92-20261216/README.md), the largest volume-weighted error over three velocity frames was 68.84% of perturbation amplitude for the standing wave and 68.71% for the travelling wave after 92 of 128 windows. Both began at 69.26%. A large error was already present at initialization. The [gauge and mean-field replay](../../tests/reference/m2c_oblique_wave/b01-gauge-w92-20261216/README.md) passed through that point. These tests use a different normalization from the helix. The remaining period and refinement checks are essential to any claim of wave accuracy.

The [28-case blast and vortex campaign](../../benchmarks/m2/c03/RECOVERY.md#drift-28-case-review) recovered six earlier failures with `--projected-initial-v1 --cartesian-drift-hlld-v1` on regular fixed or rigid-rest coordinates. For example, the fixed and rigid 64³ vortex spectrum errors were 0.00142332 and 0.00305937 against a limit of 0.00333395. The [Athena++ CT128 comparison](../../benchmarks/m2/c03/RECOVERY.md#drift-28-case-review) measures differences on a common comparison grid. It supplies a finite-resolution reference with its own discretization error. The original failures remain part of the record. None of these experiments establishes accuracy for arbitrary moving topology, self-gravity or gas and dark matter in an expanding universe.

## 5. What did parallelism change?

### 5.1 Fixed-layout restart comparison

A [two-node restart experiment](../../benchmarks/m3/restart/README.md) begins with an 8³ Lloyd-regularized shear. After two ticks, 128 of 512 cells have pending exchanges. A conventional reader reconstructs the parent and replays the pending work in serial on every rank. The distributed reader verifies the stored state, exchanges the parent and clock data, and replays the pending work on the new Peano–Hilbert partition. The designated reader checks the reconstructed bytes before any rank proceeds. Both versions in this comparison rebuild the entire accepted mesh on each rank.

Each row below gives the MPI ranks × Rayon workers per rank used to write the prefix and to resume. The two prefixes were byte-identical. Each matched pair used consecutive, separate Slurm allocations. The order reversed in the second pair. The designated reader rotated among the last, first and middle ranks. Wall time includes launch, restart, the remaining 14 updates, output and exit. Restore time is the largest sum of restart phase times on one rank. Received traffic sums application counters over all ranks and excludes protocol overhead. Each summary column reports the median of three trials within one row.

<!-- restart -->
| Prefix | Resume | Replay | Three wall times (s) | Median wall (s) | Restore (s) | Received (MiB) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 96 × 1 | 8 × 2 | Serial per rank | 119.802, 122.313, 119.353 | 119.802 | 91.322 | 247.38 |
| 96 × 1 | 8 × 2 | Distributed | 37.708, 37.658, 37.558 | 37.658 | 9.364 | 285.40 |
| 8 × 2 | 96 × 1 | Serial per rank | 125.457, 125.836, 118.629 | 125.457 | 104.810 | 1885.77 |
| 8 × 2 | 96 × 1 | Distributed | 25.803, 26.753, 26.087 | 26.087 | 6.276 | 2193.39 |
<!-- restart -->

The ratios of median wall times were 3.18 at eight ranks and 4.81 at 96 ranks. Each ratio compares readers at the same resume layout. Distributed replay increased received traffic in both layouts. The three pairs describe these particular allocations and provide little information about performance variability on other machines.

A [follow-up test](../../benchmarks/m3/restart/geometry/README.md) split the clipping and face solves across ranks while still assembling a full parent. In that separate series the median at 96 ranks changed from 25.81 to 24.63 s. Its control allocations differ from those in the table.

All twelve continuations in the table matched their serial trajectory diagnostics and final checkpoint within the same executable. A [separate MPICH series](../../benchmarks/m3/restart/README.md#checks-and-reproducibility) tested continuations on REANA. Compiler and MPI builds can change seals and rounding. Equality across builds was assessed on selected physical quantities, with residual differences retained.

### 5.2 Scaling the advance

The [moving-wave study](../../benchmarks/m4/moving-bins/owners/scaling/README.md) holds a 16³ problem fixed and varies the execution layout. Two nodes with Intel Xeon Gold 6252 processors at 2.10 GHz ran 16 fine ticks across four windows. The fast half of the grid changes at tick 9. The code checks predicted work on each window boundary, changing ownership only at tick 9 for this experiment. Gravity is disabled and the duration is 1/512 in code units.

![Two-node moving-wave advance times and weak efficiency](../../benchmarks/m4/moving-bins/owners/scaling/scaling.png)

**Figure 3.** A serial advance took 50.51 s. Four MPI ranks with eight workers each took 12.36 s (range 12.35–12.39 s), a factor of 4.09. Each MPI point uses the median of three maximum-rank advance times, against a single serial control per size. The corresponding whole-job times were 55.15 and 19.14 s. The [36 MPI trials](../../benchmarks/m4/moving-bins/owners/scaling/README.md#timings-and-memory) matched their respective serial trajectories and checkpoints.

Increasing the cell and core counts together by a factor of eight yielded efficiencies of 14.5% to 36.2%. Geometry, replication and communication limit extrapolation.

### 5.3 Separating magnetic reconstruction from the neighbour search

Which part of an optimization reduced elapsed time? We used two fixed-layout experiments on REANA. Each resumed a two-rank checkpoint of the 8³ Lloyd shear with 128 pending cells. The 14 remaining ticks include three window reopenings. Within each build every run reproduced the reference per-rank histories and the serial final checkpoint digest.

* At [f01c45d](../../tests/reference/m3_swept_cover/f01c45d557/rounds.json), S shares face metrics. M adds [owner-limited magnetic slopes](../../benchmarks/m3/owner-slopes/README.md), reuses fits at an unchanged geometry and bounds the work to update moving samples. T adds a [tighter distance bound](../../benchmarks/m3/swept-cover/README.md) for the trajectory search. We ran each permutation of S, M and T once per layout. Each mode occupied each position twice.
* At [7ddb26b](../../tests/reference/m3_trajectory_halo/7ddb26ba78/rounds.json), T retains the complete trajectory index. H exchanges trajectories near each rank’s cells. Each mode ran first in three of six pairs per layout.

A separate [analysis of the archived restart](MAGNETIC_LOCALITY.md) counted imports across four closes and three reopenings. On 8 ranks at 8³, the gas stencil accounted for 20,069 of 20,533 remote magnetic-field rows (97.74%). The ordered review added 148 rows and the writer added 316 (1.54% of the total). The field imports amounted to 81.84% of a full exchange. The cleaning scalar required 90.51% and the vector potential required 25,046 of 25,088 possible remote rows (99.83%). These counts exclude the time spent waiting for the writer.

Each row compares modes within one allocation. We report the median of six maximum-rank advance times per mode, including rebalancing and excluding startup, checkpoint loading and file output. The paired change is the median of the six within-round percentage changes. It can differ from the ratio of the two medians. The last column counts rounds in which the second mode finished sooner.

| MPI × workers | Modes | First mode (s) | Second mode (s) | Paired change | Shorter rounds |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 × 2 | S → M | 25.472 | 25.002 | -1.9% | 6/6 |
| 4 × 2 | M → T | 25.002 | 13.716 | -45.1% | 6/6 |
| 4 × 2 | S → T | 25.472 | 13.716 | -45.9% | 6/6 |
| 8 × 1 | S → M | 23.933 | 23.828 | +2.1% | 2/6 |
| 8 × 1 | M → T | 23.828 | 12.466 | -47.5% | 6/6 |
| 8 × 1 | S → T | 23.933 | 12.466 | -47.0% | 6/6 |
| 4 × 2 | T → H | 13.091 | 13.147 | -1.0% | 4/6 |
| 8 × 1 | T → H | 13.472 | 13.654 | +0.9% | 3/6 |

![Six paired changes in advance time for each MPI layout and each of four comparisons](paired-times.svg)

**Figure S2.** Each point compares the maximum rank time in the second mode with that in the first mode in the same round. The change is 100 × (second / first − 1). The upper row shows changes around zero. The lower row uses a different vertical scale to resolve the reductions from the tighter search. The comparisons S → M, M → T and S → T reuse the same three timings in a round. A round number records execution order within one allocation. It does not pair different layouts or studies.

On eight ranks M reduced drift fits from 49,714 to 27,902. The median paired change was −1.9% on four ranks and +2.1% on eight. The more selective search in T reduced candidate visits from 158,382 to 52,860 and shortened all twelve comparisons with M. The distributed index in H still needed all 512 trajectories on every rank at this size. On eight ranks it increased recorded receives by 1.32 MiB per continuation.

Each experiment used one eight-core, 8 GiB allocation per layout, with MPICH 4.3.2. The 60 continuations represent four allocations. Balancing run order controls for position in the sequence. Host load, inter-node behaviour and larger coupled meshes remain sources of uncertainty. The T measurements in the two experiments used different builds and allocations. We keep the comparisons separate. The [reduction script](rounds.py) checks all 60 histories against the archived references.

In the [trajectory halo experiment](../../benchmarks/m3/trajectory-halo/README.md) at 32³ and eight ranks, the largest search index contained 10,400 of 32,768 sites. That experiment exercised geometry alone. The coupled 8³ run retained all 512 sites on its busiest rank. The application still has global storage for accepted geometry, fluid velocities and synchronized data. A smaller search index alone cannot establish scalable memory use for the full solver.

### 5.4 Storage and setup costs

In a [separate comparison](../../benchmarks/m3/peer-faces/README.md), the 8³ Lloyd restart on eight MPI ranks used at most 19,488 bytes per rank for the moving face delivery lists. The previous owner array and per-face headers alone required at least 129,952 bytes. Both versions assigned one solve per face and reproduced the serial final checkpoint within each build. A single-process test on an 8³ periodic grid grouped magnetic sample requests by receiver. With 96 synthetic receiver labels the median time per plan changed from 2983.51 to 458.59 µs (-84.62% median paired change over eight rounds). This measurement excludes MPI communication, numerical fits and the advance. The label count describes the request graph. Inter-node performance still requires a distributed run.

The [individual timestep comparison](../../benchmarks/m3/incident-clocks/README.md) counted visits in two loops that apply committed and predicted fluxes. For the 8³ restart on eight MPI ranks, each loop visited at most 1,042 of 4,061 faces per rank and tick. The rank histories and the numerical contents of the checkpoints were unchanged. The global list of endpoints is still needed to construct the schedule.

On the same eight-rank layout, the peak allocation per rank for the [magnetic sample delivery lists](../../benchmarks/m3/incident-clocks/README.md#magnetic-samples) was 14,208 bytes. The earlier global owner array and recipient headers alone required 16,384 bytes. This counts the lists used to transfer the vector potential and cleaning scalar between synchronizations. It excludes planning buffers and the underlying gas and mesh data.

### 5.5 Where validation lost time

High-performance computing (HPC) affected how quickly a numerical change could be evaluated. We examined 50 consecutive windows of an 8³ moving-mesh Alfvén-wave experiment. Each window ran one standing and one travelling wave in each of three reference frames, with all six runs eligible to execute concurrently. The next window required both families to pass their checkpoint reviews. We measured wall time between successive releases from the [stored timing records](VALIDATION_LATENCY.md). This interval includes scheduling, execution, file operations and review.

**Table 4.** Elapsed time in the wave campaign. Windows 45–94 each contribute one interval. The two observations for window 95 describe a single interruption and its recovery.

<!-- wave-latency -->
| Measurement | Elapsed time |
| --- | ---: |
| 50 consecutive windows, 45–94 | 32.46 h |
| Per window, median (range) | 41.6 min (30.4–44.6) |
| Later review to next release, median | 4 s |
| Window 95, first release to second release | 100.53 h |
| Window 95, second release to window 96 | 33.6 min |
<!-- wave-latency -->

![The two attempts at window 95 began 100.53 hours apart. The preceding 50 windows took 32.46 hours in total.](validation-latency.svg)

**Figure S3.** Panel a shows elapsed hours between the three releases and marks the first recorded storage error. Panel b shows the 50 consecutive window durations and the completed retry, each ending at the next release. The gap in panel a includes the interrupted attempt.

After the first release of window 95, a review process recorded a storage input/output error. The interval between attempts was 3.10 times as long as all 50 preceding windows combined. Before resuming, we verified the input and output checksums for all six trajectories at window 94 and regenerated the six sets of window 95 inputs identically. Both reviews passed on the second attempt. These checks establish continuity of the calculation. Full-period wave accuracy remains a separate question.

This example identifies a dependency of AI-assisted development on reliable storage, observable job dependencies and restartable HPC workflows. All six outputs had to be readable before the next window could start. Additional cores alone could not supply a missing checkpoint. The interval includes a reported cluster outage, detection and recovery. Historical scheduler accounting was unavailable, so we cannot partition the delay or estimate the effect of adding nodes. The [companion analysis](../../paper/AI_ASSISTED_DEVELOPMENT_DRAFT.md#where-development-time-went) separates this event from build, integration and assistant activity.

## 6. Can a simulation be attributed to an agent?

The [isolated encounter](../../benchmarks/galaxy/isolated-merger/README.md) illustrates the difference between reproducing an output and attributing an action. Each progenitor starts with 10,000 isothermal moving Voronoi gas cells constrained to a plane and 10,000 collisionless halo particles moving in three dimensions. The initial separation is 780 kpc. Both gas pressure substeps of 1 Myr run on all cells within each shared 2 Myr gravity step. Two MPI ranks with 48 workers each ran to 7.70 Gyr. Two ranks with 24 workers each continued to 10 Gyr. The two published frame digest lists agree at the shared restart, giving 501 distinct outputs.

![First passage of the two model galaxies at 4.06 Gyr](../images/isolated_merger_20261213/snapshot-203.png)

**Figure 4.** First passage in the [isolated model](../../paper/FIGURE_AGENT_WORKFLOW.md#encounter-evidence). Gas and halo centre separations were 31.75 and 31.34 kpc. The combined proximity and secondary-aperture criteria held from 8.14 Gyr. The aperture test was added after the original stop. Both final separations were below the 1.1 kpc softening scale, so the endpoint cannot resolve the core separation.

The encounter omits magnetic evolution, stars, radiative cooling and vertical gas motion. It provides an idealized example of operational reproducibility. The digest lists alone cannot identify the operator or attest that the published image was generated by a particular agent. The [3D adaptive-cell tests](../../benchmarks/m4/adaptation/RESULTS.md) and [gas and dark matter expansion tests](../../benchmarks/cosmology/coupled-box/RESULTS.md) are distinct. The latter use fixed comoving gas sites, zero magnetic field and one clock. Combining these ingredients into a production cosmological run remains an open problem.

## 7. Prospective replication study

A controlled study could separate the utility of graph access from the choice of model system. We propose crossing two systems (one hosted and one self-hosted) with two retrieval conditions (a dated repository alone or the same repository plus a graph reconstructed at that date). A system contrast combines model weights, serving and tool integration. It cannot isolate the effect of hosting location.

For each task we would freeze the last pre-solution tree, prompt, available literature, tool permissions, hardware allocation, inference and wall-time budgets, and an independent acceptance test. Examples include identifying a mislabeled timing comparison, repairing a periodic seam and resuming a checkpoint after repartitioning. The exposed tasks in this paper can serve as pilots. Scored tasks must be held out, with later history, fixed patches, solutions in documentation and graph edges to future commits removed from both arms. Public training contamination may remain possible.

Before opening the held-out results we would register the task set, replication counts, seeds where supported, allowed interventions and stopping rules. Randomize run order within task and use isolated sessions. Count an attempt as successful only if it meets every frozen scientific check within budget without an unplanned human rescue. Keep timeouts, failed builds and invalid physical states in the denominator. Blind the outcome reviewer to the system and retrieval condition. Report paired differences by task with uncertainty across tasks, as well as time to first valid result, resource cost, retries and expert interventions. This design has yet to be run.

## 8. Discussion

The geometric specialization changed whether a convergence study could be performed. The field errors and coarse controls then determined its scientific scope. The restart experiment used exact same-build replay to separate a change in algorithm from a change in output. The history experiment exposed how branch structure can reverse the apparent direction of progress. Each conclusion depends on a different observable.

In the wave experiment, the median wait for the next release after both reviews finished was four seconds. The long interruption occurred before a complete set of results could be reviewed. For this class of dependent calculation, a useful measure of HPC performance is time to the next verified checkpoint, including recovery from a failed attempt.

The case study selected well-documented results from one project. Missing agent traces, incomplete physical validation and retrospective selection preclude an estimate of autonomous development success. A useful next experiment would compare successful and failed tasks under the same validation budget, with separate records of researcher intervention, queue delay and computation.

## Data and software availability

The [reproduction guide](README.md) links the Git revisions, acceptance decisions, benchmark scripts, archived reductions and checks for the four main tables and three supplementary tables. The [evidence register](EVIDENCE_AUDIT_2026-12-17.md) distinguishes checks on published records from new simulations. The encounter archive includes frame digests and selected media. Reproducing the raw frame sequence requires the documented rerun. The [timing supplement](VALIDATION_LATENCY.md) provides redacted timestamps and aggregate counts. Raw cluster logs, private session records and model-serving records are outside the public dataset.

## AI use and author review

The project used coding assistants to implement and test software. Codex also helped prepare this draft, reconcile source records and write the table checks. The figures come from the cited repository experiments. Exact historical model versions and individual contributions remain unverified. The authors must review the numerical interpretations, attribution and disclosure before submission.
