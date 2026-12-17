# OpenMHD-RS: Toward AI-Native Development and Validation of Astrophysical Simulation Software

**Working manuscript — 17 December 2026**  
**Lead author:** A. Khalatyan (AIP); coauthors to be confirmed.  
**Status:** Evidence-led draft, not a claim of completed production readiness.

## Abstract (draft)
Can contemporary AI coding agents contribute to the development, verification, and operation of an astrophysical magnetohydrodynamics solver, and can the resulting workflow provide a reproducible baseline for evaluating future open-weight, self-hosted models? We examine OpenMHD-RS, an independent Rust implementation of vector-potential magnetohydrodynamics on Voronoi meshes. We describe its numerical methods, automated verification and reproducible execution, and the role of agent-accessible documentation and a developing knowledge graph. Repository evidence includes selected periodic 2.5D reference tests, three-dimensional geometry and wave tests, moving-mesh individual-timestep experiments, distributed restart and MPI/Rayon performance studies. In a documented restart benchmark, 96 MPI ranks completed a restarted case in a median 26.09 s, compared with 125.46 s for eight ranks; this is a case-specific result, not a general strong-scaling claim. We propose an auditable evidence model linking agent activity, code revisions, tests, scientific plots and computational resources. The broader goal is to assess where AI-assisted scientific software engineering is reliable, where human validation remains indispensable, and what further experiments are needed for autonomous scientific operation.

## 1. Introduction, research question and contributions
The rapid development of large language models and autonomous coding agents offers new ways to implement, test and maintain scientific software. Yet scientific simulation codes require more than syntactically correct programs: they demand physical fidelity, numerical convergence, conservation, reproducible execution and scalable performance. Astrophysical magnetohydrodynamics is a demanding test of whether AI-assisted development can satisfy these requirements.

We present OpenMHD-RS, an independent Rust moving-mesh MHD research implementation, as a case study in auditable AI-assisted scientific software engineering. **The initial development described here used frontier hosted models and coding agents, not locally hosted open-weight models.** The reported development setup included OpenAI Astra and Anthropic Claude Opus models; exact version numbers, agent identifiers, relative contributions and run provenance will be added after verification against execution records. The local-model experiments are a **future evaluation objective**, not evidence of how the present code was created.

Our broader aim is to establish a reusable research platform and benchmark for astrophysical software development. Its versioned tasks, source history, numerical reference tests, scientific outputs, computational resource records and evolving knowledge graph can provide a fixed comparison framework in which open-weight, self-hosted models are subsequently asked to reproduce selected implementations, repairs and simulation workflows. Such comparisons must hold task definitions, tools, budgets and acceptance criteria constant and report both successful and unsuccessful attempts.

The primary contribution is methodological: (i) explicit scientific verification and validation boundaries; (ii) an agent-accessible code, documentation and knowledge architecture; (iii) reproducible HPC execution and restart tests; (iv) traceable provenance linking requirements, code changes, tests and results; and (v) a prospective protocol for evaluating how model capability and resource scale affect reproducibility. Neither the volume of commits nor the presence of passing tests alone proves autonomous authorship or general scientific correctness.

The central research question is therefore two-stage: how reliably can current hosted AI coding systems contribute to a complex astrophysical code under independent scientific validation, and to what extent can future self-hosted open-weight models reproduce comparable results using the same platform and acceptance criteria?

## 2. Numerical framework
OpenMHD-RS implements an independent ideal-MHD approach using a cell-centred vector potential and Voronoi mesh geometry, with conservative gas dynamics. Discuss governing conservation equations, magnetic reconstruction, divergence diagnostics, moving-face fluxes, Lloyd regularisation, dyadic individual timesteps, gravity and adaptive split/merge operations. Distinguish validated 2.5D reference configurations from selected 3D tests and still-open coupled cosmological capabilities. In particular, sustained nonlinear deformation and cosmological collapse with adaptive gas and dark matter remain open according to the current README. Do not describe them as fully validated.

## 3. AI-native development methodology
Describe the human-agent-model loop: research objective → task specification → source and knowledge retrieval → code modification → compilation and unit tests → reference benchmarks → scientific review → commit/provenance record. The initial code-development phase relied on hosted frontier AI systems (reported OpenAI Astra and Anthropic Claude Opus), not on a locally hosted DeepSeek model. Hermes with locally hosted DeepSeek belongs to a distinct prospective operation/replication evaluation unless execution records establish otherwise. Verify exact agent and model names, versions, prompts, tool permissions, execution logs and human interventions before quantitative attribution. The knowledge graph should record requirements, papers, algorithms, commits, tests, configurations, figures and outcomes, with typed edges and immutable identifiers. An agent-vs-agent-plus-graph controlled experiment is proposed, not yet demonstrated.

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
- Obtain hosted-model development-agent transcripts, model/version identifiers and human intervention records; separately archive any Hermes/DeepSeek operational trials.
- Confirm whether the merger run is physically and numerically validated.
- Define controlled hosted-versus-self-hosted replication tasks, including a separate with/without-knowledge-graph study.
- Replace placeholders with citations and reproducible experiment identifiers.

## Repository sources reviewed for this initial draft
- [README.md](../../README.md), current main-branch content accessed 17 December 2026.
- [Parallel results](../M3_PARALLEL_RESULTS.md)
- [Development history](../../HISTORY.md)
- [Knowledge graph](../KNOWLEDGE_GRAPH.md)
- [Restart benchmark](../../benchmarks/m3/restart/README.md)
