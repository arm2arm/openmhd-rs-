# Evidence audit for AI-native OpenMHD-RS manuscript (17 December 2026)

This register separates documented repository observations from interpretation and future experiments. Sources are paths in this repository; measurements should be reproduced from archived configurations before journal submission.

## Figure 2: Development and knowledge graph

Source: `docs/KNOWLEDGE_GRAPH.md`, snapshot of main at `06e7300112cfc8618f83dab0951f4be5394245b8` (16 December 2026, 16:47 CET).

| Metric | 30 Nov | 12 Dec | 16 Dec |
|---|---:|---:|---:|
| Reachable commits | 731 | 1,587 | 2,657 |
| Rust lines in crates/applications | 58,389 | 92,566 | 138,694 |
| 3D mesh/MHD lines | 25,631 | 51,624 | 81,934 |
| Works plus named methods | 56 | 74 | 79 |
| Tracked components | 27 | 37 | 42 |

The graph snapshot distinguishes 69 cited works from ten contextual named methods. The replay reproduced 2,921 selected text files byte for byte. Existing figure assets: `docs/images/knowledge_graph/development_timeline.png`, `knowledge_graph.png`, and `knowledge_graph_evolution.gif`. These are measures of code and literature evolution, **not** direct measures of AI contribution, scientific correctness, or agent autonomy. Do not infer AI authorship from commit frequency.

## Figure 3: Numerical acceptance boundaries

Source: `HISTORY.md` and its linked M1 acceptance archive. The named fixed/rigid 2.5D M1 reference was accepted on 22 November 2026 after 214 fresh cases, 58 checks, 238 input identities, 99 boost pairs, and eight spatial gates. The default remained `paper-global-v2`. Deforming/full-3D MHD, gravity and galaxy-merger validation were explicitly outside this acceptance boundary. The 16 December knowledge-graph snapshot describes 3D moving-MHD tests with remaining full-period wave-accuracy problems; it reports magnetic errors reaching 68.84% and 68.71% of perturbation amplitude in 8³ tests. The manuscript must retain both the positive acceptance result and these limitations.

## Figure 5: HPC measurements

Source: `docs/M3_PARALLEL_RESULTS.md` and linked benchmark records.

* Two-node moving-MHD campaign (14 December): 36 MPI trials reproduced serial reference diagnostics and final checkpoint. On a 16³ case, four MPI ranks with eight workers each advanced in 12.36 s versus 50.51 s serial: 4.09× case-specific speedup. Weak efficiency at fixed cells per core was 14.5–36.2%. Figure asset: `benchmarks/m4/moving-bins/owners/scaling/scaling.png`.
* Restart study (17 December): 8³ Lloyd shear with 128 pending cells. Median full resume time was 125.46 s on eight ranks and 26.09 s on 96 ranks, a 4.81× reduction for the measured configuration. State restoration alone fell from 104.81 s to 6.28 s. All 12 timed runs reproduced serial diagnostics and final bytes. Do not conflate rank-count change with ideal strong scaling: this is a small restart workload with replicated state and different execution layouts.
* Geometry-only experiment: at 16³ on eight ranks, median maximum-rank Lloyd rebuild time fell from 5.612 to 3.816 s, and maximum process memory from 208.0 to 175.6 MiB. This is **not** full-solver scaling.

## Figure 1 and Figure 7: Agent provenance — evidence required

Collect immutable run identifiers, exact DeepSeek model version and quantization, Hermes version, prompt/tool traces, allowed shell and scheduler operations, human interventions, Git commit IDs, Slurm job IDs, environment, initial conditions, checkpoint hashes, diagnostics and plots. Until available, describe Milky Way–Andromeda execution as a reported case study, not independently established scientific validation.

## Suggested manuscript paragraph: Development as an auditable process

The OpenMHD-RS repository provides an unusually detailed public record of scientific-software evolution. At the frozen 16 December 2026 snapshot, its knowledge-graph pipeline reconstructed 2,657 reachable commits and reproduced 2,921 selected text files byte for byte. Between 30 November and 16 December, tracked Rust source grew from 58,389 to 138,694 lines, while the component inventory expanded from 27 to 42 and the literature-and-method catalogue from 56 to 79 entries. The accompanying timeline, citation network and animated graph make this evolution inspectable. These counts establish the scale and traceability of repository development, but do not by themselves establish how many changes were authored autonomously by an AI agent. Attribution requires linked execution traces, task records and human-review events.

## Suggested manuscript paragraph: Performance with scope

Hybrid MPI/Rayon execution has been tested for both numerical reproducibility and case-specific performance. In a two-node 16³ moving-MHD test, four MPI ranks with eight workers each completed the measured advance in 12.36 s, compared with 50.51 s in serial, while the 36-run campaign reproduced the serial reference outputs. A separate 8³ checkpoint-resume experiment reduced median end-to-end time from 125.46 s on eight ranks to 26.09 s on 96 ranks, with matching final bytes across the timed runs. Neither result establishes general strong scaling for large production problems: global mesh and accepted-state replication remain identified bottlenecks.

## Next audit

1. Link each manuscript figure to source commit, generator script, raw data, machine details and reproducibility command.
2. Retrieve Hermes run traces before quantifying agent autonomy or validating the merger claim.
3. Run matched Athena++ comparisons with explicit solver choices, initial conditions, norms and resolution ladders.
4. Design controlled tasks comparing agent-only and agent-plus-knowledge-graph conditions, with success, time, tool calls, test regressions and human corrections measured.
