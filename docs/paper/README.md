# OpenMHD-RS methods paper

**Working material for scientific review · 20 December 2026 UTC**

Read the [main manuscript](AI_NATIVE_METHODS_DRAFT.md) for the numerical and computational results. The [companion analysis](../../paper/AI_ASSISTED_DEVELOPMENT_DRAFT.md) studies expert guidance using the public development history. The [workflow figure](../../paper/FIGURE_AGENT_WORKFLOW.md) and [evidence audit](EVIDENCE_AUDIT_2026-12-17.md) document which claims remain open.

This review combines the [16 December expert-guidance draft](https://github.com/arm2arm/openmhd-rs-/commit/d6f30f57605aea0e7d2bd3589aab891a7f4138cd) and the [17 December methods draft](https://github.com/arm2arm/openmhd-rs-/commit/944b31b11e4a490d3d348a0f1e87644987de730a). They address one research question from different angles. The revisions preserve both histories. No solver configuration or scientific acceptance decision changes with the manuscript.

The [interval opening profile](OPENING_COSTS.md) separates path certification, motion and restaging in five archived MPI runs. Run `python3 -B docs/paper/opening_costs.py` to print its table. The timing tests below also verify this reduction.

The [validation timing supplement](VALIDATION_LATENCY.md) documents the interruption and restart in Section 5.5. It distinguishes cluster events from CI execution, integration and assistant activity. The paper reports elapsed times without assigning the full interruption to a hardware fault.

## Reproduce the tables

Run from the repository root with Python 3.11 or newer. The archive checks use only the standard library. No MPI installation, simulation allocation or external service is needed to read the archived results.

```sh
python3 -B docs/paper/evidence.py
python3 -B docs/paper/test_evidence.py -v
python3 -B docs/paper/locality.py
python3 -B docs/paper/test_locality.py -v
python3 -B docs/paper/rounds.py
python3 -B docs/paper/test_rounds.py -v
python3 -B docs/paper/latency.py
python3 -B docs/paper/test_latency.py -v
python3 -B benchmarks/m3/peer-faces/test_faces.py -v
python3 -B benchmarks/m3/incident-clocks/test_incident.py -v
python3 -B benchmarks/m3/restart/test_restart.py -v
python3 -B benchmarks/m4/moving-bins/owners/scaling/test_scaling.py -v
```

For a full Git clone containing [06e7300](https://github.com/arm2arm/openmhd-rs-/tree/06e7300112cfc8618f83dab0951f4be5394245b8), also recount the development history.

```sh
python3 -B docs/paper/evidence.py --from-git
```

* [history.py](history.py) matches the three timestamped selections in the frozen prompt log, then reads the commit IDs, committer times and parents reachable from the snapshot. It validates graph closure and the first-parent chain. The [saved aggregates](history.json) omit prompt bodies, authors, messages and account identifiers. The default shallow-clone check verifies the frozen aggregate digest. Only the full-history option recounts the graph.
* [evidence.py](evidence.py) checks the selected M1 and M2a decision fields, joins six helix results to the joint reduction by run ID, verifies the summary against its receipt and recalculates the spatial orders. It checks the overlap and uniqueness of the encounter frame lists. These are checks on published records. The [full encounter rerun](../../benchmarks/galaxy/isolated-merger/README.md#reproduce-the-movie-from-a-clean-checkout) is separate.
* The [restart analysis](../../benchmarks/m3/restart/replay.py) validates rank placement, trajectories, checkpoint bytes and the registered run matrix. Paper medians use the **resume** rank count within each replay mode. The [scaling analysis](../../benchmarks/m4/moving-bins/owners/scaling/README.md#reproduce-the-figure-and-verify-the-evidence) uses a separate moving-wave workload.
* The [magnetic exchange supplement](MAGNETIC_LOCALITY.md) separates vector potential, cleaning scalar and physical field imports at the window boundaries. Use [locality.py](locality.py) with `--write-figure` to regenerate the SVG from the archived rank logs.
* [rounds.py](rounds.py) checks the stored timing and work counters against the [six permutations](../../tests/reference/m3_swept_cover/f01c45d557/orders.py.txt) and [six pairs](../../tests/reference/m3_trajectory_halo/7ddb26ba78/orders.py.txt) used on REANA. It verifies all four allocation identities and the hashes of the order and case runners. Each trial retained the hashes of its final checkpoint and per-rank trace. The native reference files are shared with the existing M3 archives. The table compares modes in the same round before taking medians.
* Run `python3 -B docs/paper/plot_rounds.py` to regenerate [Figure S2](paired-times.svg) from those same observations. The tests recompute each percentage from the maximum rank times and compare the entire SVG with the checked-in figure. Three contrasts share the same 36 runs. The fourth uses a separate 24 runs.
* The [incident-clock replay](../../benchmarks/m3/incident-clocks/verify_incident.py) compares the face counts and magnetic delivery lists in Section 5.4 with the rank records, the original clock modes and serial checkpoints.
* [latency.py](latency.py) reconstructs Table 4 and Tables S2–S3 from five anonymized files. Run `python3 -B docs/paper/plot_latency.py` to regenerate [Figure S3](validation-latency.svg) from the release and review timestamps.
* The paper checks compare the rendered Markdown tables and the restart comparison in the abstract. A mismatch fails review. Archived plots retain their original generators and are linked from the [figure register](EVIDENCE_AUDIT_2026-12-17.md).

## Before journal submission

Confirm the author list, contributions, citation details and permissions for any additional material. Keep the unverified agent attribution explicit. Review the data statement and disclose AI assistance in the manuscript and cover letter following the [RASTI instructions](https://academic.oup.com/RASTI/pages/general-instructions). The proposed controlled replication study remains prospective.
