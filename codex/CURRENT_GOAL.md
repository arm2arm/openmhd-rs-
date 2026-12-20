# OpenMHD-RS current engineering goal

Adopted 20 December 2026 · [Roadmap](https://github.com/arm2arm/openmhd-rs-/blob/main/docs/ROADMAP.md) · [Baseline measurements](https://github.com/arm2arm/openmhd-rs-/blob/4004c9063c502e1fed37d0f8ff13b3a122f17e00/paper/AI_ASSISTED_DEVELOPMENT_DRAFT.md#where-development-time-went)

Complete M2–M5 and deliver a scientifically validated moving Voronoi mesh MHD solver in Rust with distributed MPI storage, Rayon, self-gravity and hierarchical individual timesteps. Target **2–3× the weekly rate of scientifically validated development** by shortening the time from identifying a problem to integrating its verified solution. Preserve all scientific acceptance thresholds and historical failures.

## Parallel work

| Priority | Track | Outcome |
| --- | --- | --- |
| P0 | M2 · Numerical methods | Diagnose magnetic reconstruction error at initialization, then qualify divergence, wave convergence and changes of mesh topology. |
| P0 | M3 · Distributed computing | Distribute accepted geometry and synchronized state, verify recovery across rank layouts and measure memory and scaling across nodes. |
| P1 | M4 · Adaptive gravity | Advance TreePM, local kicks, adaptive refinement and gas plus dark matter collapse wherever independent of M2 and M3. |
| Continuous | M5 · Engineering and release | Automate validation, profile bottlenecks, accelerate CI and archive reproducible evidence as work lands. |

Use independent parallel agents in isolated Git worktrees for non-overlapping tasks. Agree on shared interfaces before concurrent implementation. Keep the M0 and M1 references under regression tests. Defer unrelated applications, visualization projects and additional physics until the core is qualified.

## Weekly engineering scorecard

| Measure | Baseline | Target |
| --- | ---: | ---: |
| Scientifically validated development throughput | 1× | 2–3× |
| Median PR open to merge | 63.6 min | ≤30 min |
| Median duration of final CI | 25.7 min | ≤15 min |
| Median end of CI to merge | 31.7 min | ≤10 min |
| Repetitive status queries | Baseline rate | 80% fewer |

These figures are targets to test. Record the baseline period and compare like-for-like work. Count independently verified solver improvements and roadmap criteria completed each week alongside PR statistics. Use consistent definitions for status queries and distinguish useful checks from repeated polling. Report the time from a reproducible failure to a verified fix. Retain failed trials and explain changes in workload or infrastructure that affect comparisons.

## Execution

- Diagnose root causes before parameter sweeps and profile before optimizing. Run targeted regression tests first. Reuse compatible binaries, dependency caches, fixtures and verified checkpoints with recorded provenance.
- Run independent tests concurrently. Use nnewl2 first (two nodes, 96 CPU cores), then REANA for overflow and independent validation. Respect available resources, preflight dependencies, checkpoint requirements and failure stops.
- Automate scheduling, dependency tracking, failure detection, verified recovery and result collection. Prefer event-driven monitoring. Continue independent work during simulations. Record elapsed time, memory, communication and scaling.
- Keep fast PR checks and expensive HPC campaigns separate while preserving every required gate. Keep PRs small, coherent and independently tested. Resolve failures and conflicts promptly and integrate passing changes within owner authorization. Keep main reproducible.
- Minimize duplicated work, redundant documentation and unnecessary branch chains. Maintain concise handoffs and a roadmap linked to evidence.

## Completion

Require conservation, convergence, independent divergence checks, restart across rank layouts, distributed correctness, multi-node scaling and adaptive gas and dark matter evolution with multilevel timesteps. Preserve reproducible configurations, reference data and result tables. Close a criterion only when its registered evidence passes.

During autonomous execution, continue through M2–M5 and escalate genuine scientific, infrastructure or authorization blockers. Report progress by milestone, implemented functionality, running and completed experiments, diagnosed failures, measured engineering improvements and remaining dependencies.
