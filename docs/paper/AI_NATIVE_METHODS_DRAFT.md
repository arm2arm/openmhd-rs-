# OpenMHD-RS: Toward AI-Native Development and Validation of Astrophysical Simulation Software

**Working manuscript — 17 December 2026**  
**Lead author:** A. Khalatyan (AIP); coauthors to be confirmed.  
**Status:** Evidence-led draft, not a claim of completed production readiness.

## Abstract (draft)
Can an AI coding agent, backed by a locally hosted language model, contribute to the development, verification, and operation of an astrophysical magnetohydrodynamics solver? We examine OpenMHD-RS, an independent Rust implementation of vector-potential magnetohydrodynamics on Voronoi meshes. We describe its numerical methods, automated verification and reproducible execution, and the role of agent-accessible documentation and a developing knowledge graph. Repository evidence includes selected periodic 2.5D reference tests, three-dimensional geometry and wave tests, moving-mesh individual-timestep experiments, distributed restart and MPI/Rayon performance studies. In a documented restart benchmark, 96 MPI ranks completed a restarted case in a median 26.09 s, compared with 125.46 s for eight ranks; this is a case-specific result, not a general strong-scaling claim. We propose an auditable evidence model linking agent activity, code revisions, tests, scientific plots and computational resources. The broader goal is to assess where AI-assisted scientific software engineering is reliable, where human validation remains indispensable, and what further experiments are needed for autonomous scientific operation.

## 1. Research question and contributions
The central research question is whether contemporary AI agents and locally hosted language models can help construct and operate complex numerical astrophysics software under explicit scientific validation constraints. The contribution is methodological, not a claim that AI-generated code is automatically correct. We investigate (i) numerical and physical verification, (ii) an agent-accessible Rust code and knowledge architecture, (iii) HPC execution and restart reproducibility, (iv) provenance linking scientific requirements to code and outcomes, and (v) the limits of autonomous operation.

## 2. Numerical framework
OpenMHD-RS implements an independent ideal-MHD approach using a cell-centred vector potential and Voronoi mesh geometry, with conservative gas dynamics. Discuss governing conservation equations, magnetic reconstruction, divergence diagnostics, moving-face fluxes, Lloyd regularisation, dyadic individual timesteps, gravity and adaptive split/merge operations. Distinguish validated 2.5D reference configurations from selected 3D tests and still-open coupled cosmological capabilities. In particular, sustained nonlinear deformation and cosmological collapse with adaptive gas and dark matter remain open according to the current README. Do not describe them as fully validated.

## 3. AI-native development methodology
Describe the human-agent-model loop: research objective → task specification → source and knowledge retrieval → code modification → compilation and unit tests → reference benchmarks → scientific review → commit/provenance record. Hermes and the locally hosted DeepSeek model are part of the intended case study; exact model identifier, prompts, tool permissions, execution logs and human interventions must be sourced before quantitative claims. The knowledge graph should record requirements, papers, algorithms, commits, tests, configurations, figures and outcomes, with typed edges and immutable identifiers. An agent-vs-agent-plus-graph controlled experiment is proposed, not yet demonstrated.

## 4. Verification and validation
Group evidence by numerical claim: fixed/rigid periodic 2.5D reference tests; selected 3D geometry, operators and waves; moving Voronoi meshes with individual clocks; conservation and restart; adaptive gas and gravity. Report test definitions, reference solutions, tolerances, resolutions and failure cases. The README reports a 28-case REANA recovery campaign in which six previously failing checks passed for a specific opt-in method; do not generalise beyond that scope. Comparisons to Athena++ require matched initial conditions, reconstruction, solver settings and error metrics; mark plots as pending audit until located.

## 5. HPC parallelism and reproducibility
Explain Rust 2024, Rayon worker teams, MPI spatial ownership and current global mesh-storage constraints. Include strong/weak scaling only with full hardware, problem-size, rank/thread and timing metadata. A repository-described restart experiment reports an eight-rank checkpoint resumed at 96 ranks and a case-specific median reduction from 125.46 s to 26.09 s. This is approximately 4.81× faster for that restart workload, not 12× efficiency or evidence of universal scalability. The README also reports matching checkpoints for serial, eight and 96 ranks in an 8³ Lloyd shear. Reuse repository plots only after tracing their provenance.

## 6. Autonomous scientific execution case study
Proposed Milky Way–Andromeda merger case: reconstruct the exact input physics, initial conditions, code revision, agent transcript, scheduler commands, resources, checkpoints, outputs and independent validation. Until logs and outputs are linked, present this as a reported demonstration requiring archival verification rather than a peer-reviewed production result.

## 7. Development history and knowledge graph
Construct a milestone graph from HISTORY.md, docs/KNOWLEDGE_GRAPH.md and commit metadata. Each node should link to a commit SHA, agent/human actor when documented, test run, figure and scientific status. Avoid attributing commits to AI solely from author names or commit messages. Quantify development progression only where event logs and definitions are available.

## 8. Discussion and limitations
Separate code generation from scientific correctness; benchmark selection bias; incomplete provenance of agent activity; incomplete 3D/cosmological validation; performance limits due to replicated mesh state; costs of test execution; dependence on human scientific judgment. Acknowledge the solver is an independent implementation and is not derived from AREPO source.

## Figure and evidence register
| Figure | Claim | Candidate source | Status |
|---|---|---|---|
| 1 | Agent–knowledge–code–validation loop | New schematic and execution traces | Schematic ready to design; logs needed |
| 2 | Development milestones and knowledge graph | HISTORY.md; docs/KNOWLEDGE_GRAPH.md; git log | Audit needed |
| 3 | Moving mesh, waves and MHD verification | docs/images/moving-clocks-profiles.png; benchmark result pages | Existing examples; scientific scope to audit |
| 4 | Comparison with Athena++ | Matched reference runs and plotting scripts | Not yet verified |
| 5 | MPI/Rayon scaling and restart | docs/M3_PARALLEL_RESULTS.md; benchmarks/m3/restart/README.md | Existing documented results; full metadata needed |
| 6 | Adaptive gas/gravity and cosmological status | benchmarks/m4/adaptation/RESULTS.md; benchmarks/cosmology/coupled-box/RESULTS.md | Partial validation; limitations required |
| 7 | Agent-run galaxy merger | Agent log, scheduler record, snapshot metadata | Evidence not yet verified |

## Immediate evidence checklist
- Extract dated milestones and commit SHAs from repository history.
- Verify exact benchmark configurations and plot provenance before reproduction.
- Obtain Hermes/DeepSeek run transcripts and human intervention records.
- Confirm whether the merger run is physically and numerically validated.
- Define a controlled agent-with/without-knowledge-graph study.
- Replace placeholders with citations and reproducible experiment identifiers.

## Repository sources reviewed for this initial draft
- [README.md](../../README.md), current main-branch content accessed 17 December 2026.
- [Parallel results](../M3_PARALLEL_RESULTS.md)
- [Development history](../../HISTORY.md)
- [Knowledge graph](../KNOWLEDGE_GRAPH.md)
- [Restart benchmark](../../benchmarks/m3/restart/README.md)
