# Expert guidance during the development of OpenMHD-RS

**Companion analysis to the [methods manuscript](../docs/paper/AI_NATIVE_METHODS_DRAFT.md) · 20 December 2026 UTC**

A. Khalatyan, Leibniz Institute for Astrophysics Potsdam (AIP). Working draft for author review. The [original manuscript](https://github.com/arm2arm/openmhd-rs-/tree/d6f30f57605aea0e7d2bd3589aab891a7f4138cd/paper) proposed studying expert steering, local optimization and the move to concurrent validation. Here we test how sensitive the descriptive part of that analysis is to the definition of activity.

## 1. Questions and evidence

Does activity increase after a researcher redirects a task? Does a change appear on the branch that integrates the results? Can we connect such a change to an improvement in the scientific solution?

The [human request log](https://github.com/arm2arm/openmhd-rs-/blob/06e7300112cfc8618f83dab0951f4be5394245b8/prompt.md) includes an initial backfill of 275 submissions over 3–28 November 2026. Its interface labels comprise 116 Codex CLI, 53 Claude Code and 106 Orca submissions. They identify where a request was made. They cannot identify the model that implemented it. Repeated requests count separately.

The [knowledge graph](../docs/KNOWLEDGE_GRAPH.md) fixes the analysis at [06e7300](https://github.com/arm2arm/openmhd-rs-/tree/06e7300112cfc8618f83dab0951f4be5394245b8), 16 December at 15:47 UTC. The graph records 69 cited works, ten contextual named methods, 42 components and 138,694 lines of Rust across crates and applications. The history replay reproduced 2,921 selected text files byte for byte. A citation in a file cannot show that an agent read that source when making a particular change.

![Development timeline at the frozen graph revision](../docs/images/knowledge_graph/development_timeline.png)

**Figure S1.** The [graph and timeline](../docs/KNOWLEDGE_GRAPH.md) describe the growth of the repository. The counts below are recomputed from commit objects reachable from the frozen tip, independently of the timeline rendering.

## 2. Three interventions

We selected the three events retrospectively from the researcher's earlier account. On 8 November the researcher proposed moving lengthy laptop tests to REANA. On 9 November a prompt asked for an established AREPO formulation. On 11 November the researcher requested one concurrent REANA workflow per independent job. The first and last events concern test infrastructure. The middle event concerns numerical method choice. These are individual examples, not a random sample of interventions.

For each event at UTC time $t$ we count commits in $[t-h,t)$ and $[t,t+h)$. Use the Git committer timestamp, which can differ from authorship, execution and integration time. Count a reachable commit once regardless of how many paths reach it. A merge has at least two parents. The first-parent chain follows only the first parent at each step from the frozen tip. These three populations overlap. The full graph has 2,657 commits, 292 merges and 465 first-parent commits.

**Table S1.** Each entry is the count before → after the request. The width applies separately on either side. The [reducer](../docs/paper/history.py) matches the date, timestamp and a short public phrase before counting. The [aggregate file](../docs/paper/history.json) contains only dates, times, counts and the snapshot identifier. Dates omitted from the daily series have zero reachable commits in the observed interval.

<!-- activity -->
| Intervention (UTC) | Hours per side | Reachable | Merges | First parent |
| --- | ---: | ---: | ---: | ---: |
| Remote tests, 2026-11-08 11:24:47 | 12 | 0 → 0 | 0 → 0 | 0 → 0 |
| Remote tests, 2026-11-08 11:24:47 | 24 | 0 → 19 | 0 → 1 | 0 → 1 |
| Remote tests, 2026-11-08 11:24:47 | 48 | 0 → 65 | 0 → 1 | 0 → 1 |
| Method guidance, 2026-11-09 11:16:44 | 12 | 19 → 8 | 1 → 0 | 1 → 0 |
| Method guidance, 2026-11-09 11:16:44 | 24 | 19 → 46 | 1 → 0 | 1 → 0 |
| Method guidance, 2026-11-09 11:16:44 | 48 | 19 → 46 | 1 → 0 | 1 → 0 |
| Parallel campaigns, 2026-11-11 11:53:56 | 12 | 0 → 3 | 0 → 0 | 0 → 0 |
| Parallel campaigns, 2026-11-11 11:53:56 | 24 | 0 → 5 | 0 → 0 | 0 → 0 |
| Parallel campaigns, 2026-11-11 11:53:56 | 48 | 45 → 8 | 0 → 0 | 0 → 0 |
<!-- activity -->

## 3. Interpretation

The first remote testing request has no nearby commits at the 12-hour scale. The positive 24-hour difference includes one first-parent merge. The change around the numerical guidance switches from −11 commits at 12 hours to +27 at 24 hours. Around the concurrent campaign request it switches from +5 at 24 hours to −37 at 48 hours. No first-parent commits appear within 48 hours on either side of the latter request. Changes on development branches can therefore dominate a short-term comparison.

The first two requests are less than 24 hours apart. Some windows include other interventions and even the same commits. Rewrites can move committer timestamps, and a long interval between commits can contain expensive validation. These overlapping observations support neither independent significance tests nor a causal estimate. In particular we cannot infer a reduction in test latency from commits per hour.

### Where development time went

To examine delays directly we used a second, later selection, the [60 merged pull requests numbered 251–310](../docs/paper/latency/reviews.csv) on 16–20 December. We measured the last successful continuous integration (CI) workflows on the head commit that reached the main branch. Some requests were drafts, depended on earlier branches or awaited authorization. Time after CI includes these effects. It cannot be assigned to an individual reviewer or used to estimate agent idle time.

**Table S2.** Median elapsed minutes per pull request, except counts. Final CI spans the first creation to the last successful update of the observed workflows on the merged head. Open-to-merge time also includes any earlier revisions. Medians need not add. The 20 requests in the middle group merged within 12 min 11 s. We report that batch separately because averaging across the integration event obscures the long waits.

<!-- ci-latency -->
| Merged PRs | Count | Open to merge | Final CI | After CI | Over 1 h after CI |
| --- | ---: | ---: | ---: | ---: | ---: |
| #251–289 | 39 | 29.3 | 24.9 | 1.8 | 10 |
| #290–309 | 20 | 280.5 | 26.4 | 254.5 | 16 |
| #310 | 1 | 26.4 | 21.5 | 4.8 | 0 |
| #251–310 | 60 | 63.6 | 25.7 | 31.7 | 26 |
<!-- ci-latency -->

The [HPC interruption in Section 5.5](../docs/paper/AI_NATIVE_METHODS_DRAFT.md#55-where-validation-lost-time) affected a different part of development. Where the scientific test required six consistent checkpoints, a single unavailable output prevented the experiment from advancing. In contrast, development on other branches continued during integration delays. Neither elapsed time can be inferred from commit frequency.

**Table S3.** Selected measurements from the [timing supplement](../docs/paper/VALIDATION_LATENCY.md). The first three rows concern serial CI on requests 290–309. The next three compare two gas clocks on the same fixed 32³ mesh with eight workers. The last two summarize a single development thread. Measurements span different workloads and overlap in wall time.

<!-- cost-samples -->
| Sample | Measurement |
| --- | ---: |
| Serial CI runner queue, median | 8 s |
| Workspace test step, median | 20.7 min |
| Workspace test step, share of serial execution | 78.5% |
| Equal gas clocks, two runs | 197, 177 s |
| Mixed gas clocks, two runs | 886, 958 s |
| Ratio of mean elapsed times, mixed to equal | 4.93 |
| Context summaries and preceding intervals | 148 events, 4.64 h |
| Tool calls matching status patterns | 4,179 of 36,820 |
<!-- cost-samples -->

The workspace step includes compilation and testing. The gas measurements include launch, output and verification. The local-clock experiment used a 2:1 gas schedule with the same fastest step and physical endpoint as the equal-clock control. It measured higher elapsed time under these conditions. It does not establish a general performance penalty for individual timesteps. The assistant counts describe operational activity. The intervals preceding context summaries can include service latency, and some queries also performed useful checks. We cannot convert either measure into recoverable hours.

The case motivates recording distinct timestamps for input readiness, allocation, execution, archival, review and integration in prospective studies. For high-performance computing, record when a failed dependency becomes visible and when a verified restart becomes possible. This would separate the effects of adding compute capacity, improving storage availability and shortening the response to failure.

## 4. A separate scientific outcome

The [serial geometry decision](../tests/reference/m2a_static_geometry/acceptance.json) and [moving-field experiment](../docs/galaxy/M2C_SPATIAL_REFINEMENT.md) support a more specific development sequence. A 512-cell calculation exhausted its predicate budget before advancing. A Cartesian-product construction and sparse correction solver then allowed the helix to run through 32³ cells. The primary three-level magnetic error order was 2.574. The [main manuscript](../docs/paper/AI_NATIVE_METHODS_DRAFT.md) compares that result with a different moving-wave family whose physical errors remain large.

This sequence establishes a technical change and an outcome. The public records do not connect the November requests to a particular implementation session for that repair. We leave those edges unassigned.

## 5. Design for a follow-up study

Before measuring effects, two independent reviewers should label all prompts as routine continuation or status, scientific redirection, algorithmic diagnosis, priority change, or infrastructure policy. Permit multiple labels, retain disagreements and publish the adjudication rules. Bind a documented task to its starting commit, intended gate, agent session when available, execution receipt, review and final decision. Preserve failed attempts and unresolved tasks.

Measure elapsed time from a task's first eligible attempt to a passing frozen criterion. Report queue delay, active runtime, reruns, concurrent jobs and human interventions separately. Compare similar tasks at the same stage and with comparable resources. Treat unfinished tasks as censored and report missing traces. The three events here are exploratory examples and should be excluded from a confirmatory evaluation.
