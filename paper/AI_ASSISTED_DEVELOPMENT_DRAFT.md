# OpenMHD-RS: AI-Assisted Development of Scientific Simulation Software Under Expert Guidance

**Working manuscript — 16 December 2026**  
**Target journal:** RAS Techniques and Instruments (RASTI)  
**Authors:** A. Khalatyan (Leibniz Institute for Astrophysics Potsdam) et al. (coauthors to confirm)  
**Status:** Research draft. Not submitted. Numerical claims are scoped to cited repository records.

## Abstract

Frontier language models and coding agents can implement increasingly sophisticated numerical software, but their capacity to deliver scientifically reliable computational physics remains an empirical question. We investigate this question through OpenMHD-RS, an independent Rust implementation of vector-potential magnetohydrodynamics on moving Voronoi meshes. Our central question is not whether AI replaces scientific researchers, but how expert scientific direction, traceable literature use, and automated validation interact with AI implementation capability. We analyze a version-controlled prompt history, Git development, a published literature-to-code knowledge graph, and numerical acceptance records. The repository records a progression from static three-dimensional geometry validation through computational bottlenecks to a scoped moving-field convergence experiment. At a documented revision, the relative magnetic-field L1 error on a smooth separable periodic deformation decreased from 7.66% at 8³ cells to 0.216% at 32³ cells, with measured spatial order 2.57. We propose an event-based analysis of development plateaus, researcher redirections, and the transition to concurrent REANA validation. We distinguish code growth and test activity from accepted scientific progress, and avoid attributing algorithmic decisions to agents without supporting records. This case study outlines a reproducible approach for evaluating human–AI collaboration in scientific software engineering.

## 1. Introduction and research questions

Numerical astrophysics requires scientific formulation, robust algorithms, verification, and high-performance engineering. The challenge for AI-assisted development is not merely to generate compilable source code, but to produce implementations whose physical scope, failure modes, and numerical accuracy are independently assessable.

OpenMHD-RS uses Rust 2024, MPI and Rayon to explore an independent implementation of the moving-mesh vector-potential ideal-MHD approach described by Springel, Mayer & Pakmor (2026). The repository explicitly disclaims equivalence to AREPO or full reproduction of that paper.

We ask: (RQ1) Which complex numerical methods can AI-assisted development implement and validate? (RQ2) How do expert researcher interventions affect development direction and escape from repeated local optimization? (RQ3) How do concurrent validation, executable reuse and computational efficiency influence the development feedback cycle? (RQ4) Can a knowledge graph and prompt-to-commit-to-test provenance make these contributions auditable?

Our hypothesis is that AI implementation capability and researcher expertise are complementary. The researcher selects meaningful scientific objectives, knows the relevant literature, prioritizes bottlenecks, and judges physical validity; agents can accelerate implementation, test construction and iteration.

## 2. Sources and provenance methodology

We use the immutable public snapshot `06e7300112cfc8618f83dab0951f4be5394245b8` (16 December 2026, 16:47 CET) as the baseline. Its knowledge-graph report records 2,657 reachable commits (including 292 merges), 79 works and named methods, 42 tracked components and 138,694 lines of Rust in crates and applications. These are activity and inventory metrics, not validation metrics.

The graph catalogues literature references found in source, documentation and specifications. It distinguishes repository-cited works from historical named-method references included for context. A link between a publication and a source file does **not** by itself prove that an agent read, understood or used that publication in a particular change.

The `prompt.md` log records an initial backfill of 275 distinct human submissions from 3–28 November 2026 across Codex CLI, Claude Code and Orca. Later prompt entries and the completeness of the agent-side transcripts must be audited. We propose an evidence chain: timestamped human prompt → agent session or task → commit/diff → implementation component → independent validation record → scoped acceptance or failure. Missing links remain explicitly unattributed.

### 2.1 Intervention coding and event study

Classify human prompts as (a) routine continuation/status, (b) scientific redirection or literature/method choice, (c) algorithmic diagnosis, (d) priority or milestone decision, and (e) infrastructure/testing policy. Code each intervention against timestamped commits, validation runs and milestone acceptance. Measure changes over pre-specified time windows and compare with non-intervention periods, reporting sensitivity to window length and overlapping interventions.

Define **scientific progress** by independently recorded accepted milestones or satisfied preregistered checks, rather than commits or code volume. Report daily commit counts, lines changed, test throughput, wall-clock time, failures, reruns and accepted milestones separately. Avoid causal claims without controls for code maturity, task difficulty, parallel compute capacity, and agent/model changes.

### 2.2 Knowledge graph and timeline

Use the published radial knowledge graph, six-hour development animation, and timeline with implementation bands and milestone stars. The timeline includes first appearance of cited works, code growth by subsystem, and commits per day. A component tick records a changed matching file, not a successful scientific test. Overlay dated interventions and validated milestones without retroactively modifying the source data.

### 2.3 Reproducible validation

Each reported numerical result should identify the exact revision, case specification, immutable inputs, environment, workflow identity, independent reference, acceptance criteria and recorded failures. REANA is used for concurrent scientific benchmark workflows. Scientific checks and operational workflow success are separate verdicts.

## 3. Case study: 3D Voronoi geometry to moving magnetic fields

The static 3D geometry reference at revision `ea6b219` passed 252 independent irregular/difficult geometry comparisons, with eleven metrics per comparison, and a maximum case of 512 cells and 4,063 shared faces. The record retains failures and repairs in clustered-contact and periodic-seam cases.

An initial 512-cell moving-field run terminated after 207.93 seconds due to the geometry predicate-operation budget; it produced no accepted evolution steps. Revision `04013e0` introduced a specialized Cartesian-product periodic Voronoi geometry path, a sparse grounded graph solver, regression tests and moving-solver integration. For overlapping small cases, the specialized path was compared with the original all-pairs implementation.

In the registered smooth periodic magnetic-helix refinement, relative final magnetic-field L1 error fell from 7.65559% at 8³ to 1.03379% at 16³ and 0.215881% at 32³, with fitted spatial order 2.57. The result applies to this particular smooth separable deformation and is not a general demonstration of fully accurate nonlinear moving-mesh MHD. The repository's later oblique-wave status retains unresolved full-period physical accuracy.

These commits establish the technical sequence, not the identity of the person or agent who proposed the algorithmic correction. Prompt/session attribution remains to be linked.

## 4. Scientific steering and local optimization loops

The prompt history shows substantive researcher interventions. On 8 November the researcher proposed moving long laptop tests to REANA, asked about concurrent execution, and challenged long tests that did not inform a fix. On 9 November prompts distinguished physics errors from programming errors and directed investigation of established AREPO/Athena approaches and Springel's formulations. The repository's agent instructions subsequently formalized a policy to run independent cases concurrently on REANA and preserve frozen scientific gates.

We hypothesize that some flat portions of the development timeline correspond to repeated local fixes and expensive feedback loops, while scientific redirection or infrastructure changes preceded faster progress. This is a **hypothesis**, not a demonstrated causal result. A plateau can also represent necessary validation, and a surge of commits can represent documentation or parallel branches rather than new scientific capability.

The paper will compare pre/post intervention intervals using accepted milestone events, failed-versus-passed scientific gates, test turnaround and concurrent workflow counts. In particular, the effects of human steering and parallel validation must be analyzed separately.

## 5. Discussion and limitations

The study illustrates a potentially useful model of scientific work: expert researchers guide the selection of physical methods and acceptance criteria, while AI agents assist with implementation and testing. The relevant contribution is not autonomous science without researchers, but auditable human–AI collaboration.

This is an observational single-project case study. Prompt backfill coverage, unobserved agent reasoning, changing compute resources, evolving task difficulty, and codebase maturity limit attribution and causal inference. Independent reviewer agreement is not equivalent to physical validation. A passing regression is not evidence of validity outside its registered scope.

## 6. Planned figures and analyses

1. **Knowledge graph:** cited works, contextual named methods, and source-file links, with explicit legend for evidence levels.
2. **Development timeline:** daily commits, Rust code growth, first literature appearances, milestone acceptances and researcher intervention markers.
3. **Intervention event study:** pre/post rates of accepted milestones, test throughput and feedback latency, with uncertainty and confounders.
4. **Moving-field validation:** 8³–32³ magnetic-helix convergence and representative field/error panels.
5. **Infrastructure transition:** REANA concurrent jobs, reusable binaries, elapsed validation time and scientific gate outcomes.

## Primary repository evidence

- [Knowledge graph methodology and snapshot](https://github.com/arm2arm/openmhd-rs-/blob/06e7300112cfc8618f83dab0951f4be5394245b8/docs/KNOWLEDGE_GRAPH.md)
- [Interactive knowledge graph](https://arm2arm.github.io/openmhd-rs/knowledge-graph/)
- [Human prompt log](https://github.com/arm2arm/openmhd-rs-/blob/main/prompt.md)
- [Agent instructions and REANA execution policy](https://github.com/arm2arm/openmhd-rs-/blob/main/AGENTS.md)
- [Static 3D geometry acceptance](https://github.com/arm2arm/openmhd-rs-/blob/main/docs/galaxy/M2A_FINALIZATION_STATUS.md)
- [Moving-field convergence](https://github.com/arm2arm/openmhd-rs-/blob/main/docs/galaxy/M2C_SPATIAL_REFINEMENT.md)
- [Geometry repair commit](https://github.com/arm2arm/openmhd-rs-/commit/ea6b21952dfd152f7a3152973131dcf044cf0497)
- [Specialized geometry and sparse solver commit](https://github.com/arm2arm/openmhd-rs-/commit/04013e0b2e6baed912fa4bee774a0800461540dc)

**Editorial TODO:** verify prompt-to-commit attribution; extract complete daily time series and intervention timestamps; compute event-study statistics; freeze figures; add full bibliography and journal LaTeX formatting; confirm coauthors and their contributions.


## 3A. Physics, numerical algorithms, and agent-oriented software design

OpenMHD-RS is a modular Rust 2024 research code for astrophysical fluid and particle dynamics. Its core numerical approach combines conservative finite-volume gas dynamics on Voronoi meshes with magnetic evolution through a cell-centred vector potential, from which magnetic fields are reconstructed by discrete curl operators. The implementation includes approximate Riemann solvers (including HLLD), reconstruction and limiting, moving-face flux exchanges, geometric conservation corrections, periodic boundary handling, and Lloyd-type mesh regularization. The discrete divergence diagnostic is operator-dependent; representing the field as a curl does not automatically guarantee zero divergence under every unstructured-mesh estimator.

The software extends this numerical foundation with three-dimensional Voronoi geometry, cell splitting and merging, dyadic individual timesteps, checkpoint/restart with pending face fluxes, collisionless particle gravity, direct and tree/particle-mesh gravitational solvers, and selected cosmological expansion and coupled gas–dark-matter experiments. MPI distributes selected face and particle work, while Rayon provides threaded CPU execution. These capabilities have different validation scopes: static geometry, prescribed moving-field tests, fixed/rigid 2.5D MHD, local-clock pilots and coupled cosmological controls must not be presented as a single fully qualified production solver.

The codebase is designed to be accessible to AI coding agents through explicit agent instructions (`AGENTS.md`), staged milestone specifications, named numerical acceptance gates, version-controlled researcher prompts (`prompt.md`), reproducible REANA workflows, and machine-readable test receipts. These features make tasks, constraints, failures and scientific decisions discoverable and auditable. We use *agent-oriented engineering* to describe this organization, not to imply that AI agents can autonomously certify physical correctness.

### Agent-guided simulation demonstrations and limits

An exploratory isolated Local Group-scale encounter is documented in `benchmarks/galaxy/isolated-merger/README.md`. It uses two idealized galaxies, each with 10,000 planar isothermal moving-Voronoi gas cells and 10,000 collisionless halo particles, coupled to live three-dimensional gravity. The experiment adopts a separation of 780 kpc and is motivated by the Milky Way–Andromeda encounter, but is not a calibrated prediction of that event. It omits stars, cooling, magnetic fields, full 3D gas dynamics and several other physical processes. The reproducibility guide records a two-MPI-rank execution; its original 96-core allocation comprised two ranks with 48 Rayon workers each. This is evidence of execution on 96 cores, **not** a demonstrated 96-rank strong-scaling curve or a general claim of efficient scaling.

A separate 3D collisionless merger with 100 particles per galaxy documents core mixing and conservation diagnostics; its Voronoi visualization is reconstructed after the gravitational calculation and must not be mistaken for coupled moving-mesh MHD evolution.

The researcher reports using the Hermes agent with a locally hosted DeepSeek V4.1 Flash model at AIP to guide submission and execution of simulations. This is a relevant workflow claim, but the present repository documents examined here do not yet establish the model's exact identifier, Hermes session provenance, execution receipts linking that agent to the encounter, or a matched-accuracy scaling measurement. Those claims should be supported by agent logs, model-serving configuration and workflow IDs before being promoted from reported practice to measured results.

**Suggested figure:** a compact architecture diagram linking researcher → Hermes/local LLM → Git-tracked task and code → REANA/Slurm execution → numerical validation and review. Mark the Hermes/DeepSeek link as reported pending provenance. Pair with a measured merger snapshot and the actual two-rank/96-worker configuration, not an unverified scalability curve.

**Evidence:** [agent instructions](https://github.com/arm2arm/openmhd-rs-/blob/main/AGENTS.md); [merger experiment](https://github.com/arm2arm/openmhd-rs-/blob/main/benchmarks/galaxy/isolated-merger/README.md); [collisionless merger](https://github.com/arm2arm/openmhd-rs-/blob/main/docs/galaxy/NBODY_MERGER_100.md); [scientific roadmap](https://github.com/arm2arm/openmhd-rs-/blob/main/docs/ROADMAP.md).


## Figure: researcher–agent–simulation–validation loop

The [figure source and captions](FIGURE_AGENT_WORKFLOW.md) provide a Mermaid architecture diagram and links to the published isolated-encounter movie, reproducibility protocol, and a separate 3D collisionless-merger still. The architecture is conceptual pending Hermes/DeepSeek session-to-run evidence. The encounter uses two MPI ranks and up to 96 Rayon workers in total; no strong-scaling efficiency is inferred. The figure panel should be rendered and a reproducible still extracted from the published movie before journal submission.


### Hybrid MPI/Rayon scaling evidence and figure

![Measured strong scaling, MPI rank layouts and weak scaling for moving MHD](https://raw.githubusercontent.com/arm2arm/openmhd-rs-/main/benchmarks/m4/moving-bins/owners/scaling/scaling.png)

**Figure caption (draft).** Measured hybrid MPI/Rayon parallel performance for the moving-MHD wave benchmark, showing strong-scaling, rank-layout and weak-scaling results from the 14 December Slurm campaign. All 36 MPI trials reproduced their serial wave reference, including divergence diagnostics and final checkpoint. At 16³ cells, four MPI ranks with eight workers each required 12.36 s to advance, compared with 50.51 s for the serial configuration (4.09× measured speedup for that comparison). At fixed cells per core, weak efficiency ranged from 14.5% to 36.2%. The replicated geometry and rollback state limit scaling. These measurements establish reproducibility across tested layouts and scoped acceleration; they do not establish ideal strong scaling, fully distributed state, or validated full-period MHD accuracy.

**Source:** [Hybrid parallel validation](https://github.com/arm2arm/openmhd-rs-/blob/main/docs/M3_PARALLEL_RESULTS.md) and [figure](https://github.com/arm2arm/openmhd-rs-/blob/main/benchmarks/m4/moving-bins/owners/scaling/scaling.png). The scaling campaign is separate from the exploratory 96-core isolated-galaxy encounter; do not combine their timings into one scaling curve.
