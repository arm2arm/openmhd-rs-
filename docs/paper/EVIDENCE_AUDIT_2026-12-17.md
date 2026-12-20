# Evidence audit for the OpenMHD-RS methods paper

**Opened 17 December 2026 · Revised 20 December 2026 UTC**

The [initial register](https://github.com/arm2arm/openmhd-rs-/blob/944b31b11e4a490d3d348a0f1e87644987de730a/docs/paper/EVIDENCE_AUDIT_2026-12-17.md) proposed seven figures. The current [manuscript](AI_NATIVE_METHODS_DRAFT.md) uses four figures and a [supplement](../../paper/AI_ASSISTED_DEVELOPMENT_DRAFT.md). This register distinguishes the archived measurements from the additional analyses performed for the draft.

## Correction to the restart comparison

The first draft assigned the serial-replay baseline to the layout that **wrote** the checkpoint. That reverses the interpretation. At a fixed **96 ranks × 1 worker**, the median wall time went from **125.457 s to 26.087 s**. At a fixed **8 ranks × 2 workers**, it went from **119.802 s to 37.658 s**. Each comparison contrasts the two replay algorithms on separate allocations. The prefix was produced on the other layout. The [registered protocol](../../benchmarks/m3/restart/PLAN.md) and [12 continuations](../../benchmarks/m3/restart/README.md#measurements-on-two-nodes) include the allocation order and individual observations.

The paper verifier uses the [restart reader](../../benchmarks/m3/restart/replay.py) to check the Open MPI archive and the separate REANA MPICH controls. It reconstructs the table by resume rank and replay mode and checks the abstract against the labelled 96-rank rows. Restore time excludes the subsequent advance. The follow-up study of [distributed parent reconstruction](../../benchmarks/m3/restart/geometry/README.md) has its own controls and timings.

## Claim and figure register

| Item | Source record | Evidence boundary |
| --- | --- | --- |
| Figure 1, proposed agent workflow | [Diagram and attribution rules](../../paper/FIGURE_AGENT_WORKFLOW.md) | No verified link from an individual model session to the encounter |
| Figure S1, development history | [Graph and generator](../KNOWLEDGE_GRAPH.md) at [06e7300](https://github.com/arm2arm/openmhd-rs-/tree/06e7300112cfc8618f83dab0951f4be5394245b8) | New event counts use Git committer times. Citation edges cannot establish who read a paper |
| Periodic 2.5D reference | [Decision at 2bdcea0](../../tests/reference/m1_final_acceptance/acceptance.json) | Named iterative profile on fixed or rigidly translating cells only |
| Static geometry | [Decision at ea6b219](../../tests/reference/m2a_static_geometry/acceptance.json) | Preserve the nine exceptional strict comparisons with certified zero-area contacts |
| Figure 2, smooth helix | [04013e0 experiments and plotter](../galaxy/M2C_SPATIAL_REFINEMENT.md), [results](../galaxy/results/m2c_spatial/04013e0b2e/results.json) | The paper reducer matches six per-case reductions to the joint receipt and recomputes orders. It does not reintegrate the flow |
| Oblique wave accuracy | [Error definitions and plots](../../tests/reference/m2c_oblique_wave/b01-errors-w92-20261216/README.md) | Window 92 of 128, errors normalized by perturbation amplitude. Gauge and mean tests cannot certify the field |
| Athena++ comparison proposed in the original draft | [C03 recovery at bdeda42e1f](../../benchmarks/m2/c03/RECOVERY.md#drift-28-case-review), [frozen limits](../../benchmarks/m2/c03/recovery/selection-drift.json) | Quantitative comparison in section 4.3. No new matched code-to-code figure or general equivalence claim |
| Section 5.3, magnetic row imports | [Seven exchanges](MAGNETIC_LOCALITY.md), [reduction and figure](locality.py), [corruption tests](test_locality.py) | The 8³ eight-rank restart sent 99.83% of the vector-potential rows in a full exchange. The percentages count remote rows separately for each channel. |
| Figure 3, strong and weak scaling | [92d54e5 two-node measurements](../../benchmarks/m4/moving-bins/owners/scaling/README.md), [replay](../../benchmarks/m4/moving-bins/owners/scaling/replay_scaling.py), [plotter](../../benchmarks/m4/moving-bins/owners/scaling/plot_scaling.py) | 36 MPI trials and two single-run serial controls. Weak efficiency of 14.5–36.2% limits extrapolation |
| Section 5.3 and [Figure S2](paired-times.svg), fixed-layout timing | [Plotter](plot_rounds.py), [order checks](rounds.py), [36 trials](../../tests/reference/m3_swept_cover/f01c45d557/rounds.json), [24 trials](../../tests/reference/m3_trajectory_halo/7ddb26ba78/rounds.json) | Native serial and prefix checkpoints, per-rank reference traces, trial digests, fit counts, order and timings. One allocation per study and layout. These data cannot estimate variation across hosts |
| Geometry and magnetic reconstruction | [Lloyd geometry](../../benchmarks/m4/moving-bins/owners/scaling/compact/SCALING.md), [owner gradients](../../benchmarks/m3/owner-slopes/README.md), [reduced search](../../benchmarks/m3/swept-cover/README.md), [trajectory halos](../../benchmarks/m3/trajectory-halo/README.md) | The 16³ Lloyd rebuild fell from 5.612 to 3.816 s and 208.0 to 175.6 MiB on eight ranks. It isolates one rebuild. The 32³ trajectory test measures an index, not full solver memory |
| Section 5.4, storage and setup | [Face deliveries and synthetic request timings](../../benchmarks/m3/peer-faces/README.md), [face clocks and magnetic predictions](../../benchmarks/m3/incident-clocks/README.md) | The counts apply to the specified arrays and loops. The timing uses synthetic labels on one worker. Neither experiment measures inter-node scaling. |
| Section 5.5, Table 4 and [Figure S3](validation-latency.svg) | [Wave releases, reviews and recovery](VALIDATION_LATENCY.md#table-4-and-figure-s3) | One interrupted chain. Time between attempts includes more than downtime. The reviews do not establish full-period accuracy. |
| Companion Tables S2–S3 | [CI, gas clocks and aggregate assistant timings](VALIDATION_LATENCY.md#table-s2-and-the-ci-rows-of-table-s3) | Overlapping samples. Raw cluster and assistant logs remain private. No attribution of time to an individual. |
| Figure 4, isolated encounter | [Experiment and renderer](../../benchmarks/galaxy/isolated-merger/README.md), [original run](../../tests/reference/isolated_merger/40499f827a/review.json), [continuation](../../tests/reference/isolated_merger/40499f827a/continuation.json) | The paper checks 501 unique frame digests including the restart overlap. No fresh evolution, raw-frame replay or simulation-to-image authentication |
| Adaptive and expanding boxes | [Split and merge results](../../benchmarks/m4/adaptation/RESULTS.md), [two-fluid box](../../benchmarks/cosmology/coupled-box/RESULTS.md) | Separate controls with different physics. No integrated adaptive cosmology qualification |

## Graph inventory

| Metric | 30 Nov | 12 Dec | 16 Dec |
|---|---:|---:|---:|
| Reachable commits | 731 | 1,587 | 2,657 |
| Rust lines in crates/applications | 58,389 | 92,566 | 138,694 |
| 3D mesh/MHD lines | 25,631 | 51,624 | 81,934 |
| Works plus named methods | 56 | 74 | 79 |
| Tracked components | 27 | 37 | 42 |

The [graph inventory](../KNOWLEDGE_GRAPH.md) distinguishes 69 works cited in repository material from ten contextual named methods. The graph replay matched 2,921 selected text files. These counts describe the source archive.

## Open authorship and reproducibility questions

The original drafts report hosted development and local operation as distinct activities. Confirm historical product identifiers, versions and operator roles before attributing any individual change. Obtain permission and redact any session excerpt before release. Missing session evidence can remain missing if the claims are limited to the public software record.

The proposed two-by-two evaluation of agent systems and graph access has no outcome data. Freeze the held-out tasks and register the study before scoring them. Author roles, metadata and figure reuse rights need human confirmation before submission.
