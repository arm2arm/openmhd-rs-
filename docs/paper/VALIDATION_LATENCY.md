# Validation latency and recovery

**Methods supplement · 20 December 2026 UTC**

[Section 5.5](AI_NATIVE_METHODS_DRAFT.md#55-where-validation-lost-time) · [Companion analysis](../../paper/AI_ASSISTED_DEVELOPMENT_DRAFT.md#where-development-time-went) · [Figure S3](validation-latency.svg)

The observations below answer different questions. Their intervals overlap. Adding them would double-count time. The [reducer](latency.py) checks file digests, counts, ordering and dependencies. Its [tests](test_latency.py) compare the three tables and the generated figure with the drafts. Use the [reproduction commands](README.md#reproduce-the-tables) from a checkout.

## Table 4 and Figure S3

The [wave series](latency/waves.csv) covers the six 8³ trajectories in the [B01 campaign](../../tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214/README.md). A window is a segment of a simulation, with the next segment starting from its verified predecessor. Each group contains three reference frames. Both the standing and travelling groups must pass before the next release.

We read the modification times of the Slurm release and review logs to whole seconds in UTC. We required a completion marker, the expected window number, and two successful reviews with three jobs and two frame comparisons each. The timestamps measure the end of each logging operation. They cannot resolve individual queue waits or the CPU cost of a review.

Windows 45–94 form one uninterrupted series from 15 December 00:38:45 to 16 December 09:06:23. For each window subtract its release time from the following release time. The handoff starts at the later of the two reviews. Figure S3 shows release times to the minute. The plotted durations and Table 4 use the original seconds.

The [recovery record](latency/recovery.csv) separates the first release of window 95, the native review log reporting an I/O error, verification of the previous checkpoints and regenerated inputs, the second release, and release of window 96. The last row of the wave series describes the **second** attempt. The original, incomplete outputs were excluded from the restart. The 100.53-hour interval includes the first attempt and time before recovery. The outage was reported by the operator. Its start and end cannot be established from the available logs. Neither a hardware diagnosis nor a cluster failure rate follows from this observation.

## Table S2 and the CI rows of Table S3

We matched [PR and workflow timestamps](latency/reviews.csv) to the second parent of each first-parent merge in the [20 December snapshot](https://github.com/arm2arm/openmhd-rs-/tree/21351b815ee48be34ebe832fe1a7eb8f5095e152). The 60 heads have 60 serial workflows and 47 MPI workflows. Each run ID links to a public Actions record under the project, for example [PR 290](https://github.com/arm2arm/openmhd-rs-/pull/290) and [its serial run](https://github.com/arm2arm/openmhd-rs-/actions/runs/50562062759). Open PRs were excluded.

For a given head, take the earliest creation time and latest update time among successful pull-request workflows observed before merge. This spans parallel workflows once. Time before those runs includes earlier revisions. We use job creation to start as a queue proxy, and start to completion for execution. The workspace share divides the sum of workspace test-step times by the sum of serial execution times for PRs 290–309. The job-level columns cover PRs 290–310. The earlier blanks indicate unavailable step measurements for this extraction.

## Solver and assistant rows of Table S3

[Thirty gas runs](latency/gas.csv) span three grid sizes and three timestep subdivisions. The [fixed-grid protocol](https://github.com/arm2arm/openmhd-rs-/blob/6cb03b518728848b96621efff0ef5bca4ce1bc76/benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/motion/crossed/TIME.md) specifies the configuration at solver revision [a90db3a](https://github.com/arm2arm/openmhd-rs-/tree/a90db3a17baf3813403f0f94432b2ed5671bd147). The table selects the two repeats per clock at 32³ and 16 subdivisions. From creation of the job record, measure elapsed seconds to the final trace write and to the digest manifest after verification. Both intervals exclude queueing. The four measurements predate further solver optimization. Concurrent load and execution order were uncontrolled. Neither the speed ratio nor this timing sample certifies magnetic accuracy.

The [assistant series](latency/assistant.csv) covers one project thread from 11 December until 20 December at 13:44 UTC. Each summary has an adjacent usage record. Sum the intervals from the event before that record to the summary, retaining intervals up to 300 s. This estimates associated elapsed time, including possible service delays. Match tool calls to replies by ID, retaining durations from 0 to 300 s. Count status patterns in the first 220 characters of the invocation, excluding explicit waits and sleeps. Patterns include status and progress queries, scheduler checks and calls to resume commands. These approximate labels can include mixed-purpose operations or miss indirect queries. Only daily counts and durations are shared. Dates without records are omitted.

The public files support checking the arithmetic and internal consistency. Independent re-extraction of the cluster and assistant series would require private source logs. No prompt text, host addresses, account identities or raw session logs are included in these five files.
