# Figure 1. Researcher decisions, computational work and validation

```mermaid
flowchart TD
  R["Researcher defines a physical question and acceptance criteria"] --> T["Task and frozen inputs"]
  T --> A["Coding assistant and researcher"]
  G["Literature, source map and dated knowledge graph"] --> A
  A --> S["Reviewed code and run configuration"]
  S --> J["REANA workflow or Slurm allocation"]
  J --> O["Measurements, checkpoint and execution record"]
  O --> V{"Independent checks pass?"}
  V -->|No| F["Preserve failure and diagnostic"]
  F --> R
  V -->|Within tested scope| D["Versioned result and limitations"]
  D --> R
  H["Reported Hermes session with a local model"] -.->|Unverified attribution| M["Isolated encounter run"]
  M --> P["Archived frame digests and selected media"]
```

**Caption.** Solid arrows in the upper loop show the proposed workflow. They describe the evidence a reproducible task should generate. The separate dashed arrow marks an unverified relationship. The researcher reported Hermes with a locally served DeepSeek V4.1 Flash model. The archives do not establish its exact version, quantization or role in the encounter. The reported hosted development systems are discussed separately in the [main article](../docs/paper/AI_NATIVE_METHODS_DRAFT.md).

## Encounter evidence

![Encounter at 4.06 Gyr, with planar gas and three-dimensional collisionless halos](../docs/images/isolated_merger_20261213/snapshot-203.png)

**Figure 4 source.** The [first-passage still](../docs/images/isolated_merger_20261213/snapshot-203.png) is an existing repository figure at output index 203. It belongs to the [isolated encounter](../benchmarks/galaxy/isolated-merger/README.md), separate from the [collisionless experiment](../docs/images/nbody_merger_100/particles-density-voronoi.png). Each model galaxy has 10,000 isothermal gas cells and 10,000 halo particles. The 780 kpc starting separation and imposed approach velocity describe an idealized bound pair. The gas is planar and uses two fixed 1 Myr pressure substeps per shared 2 Myr gravity step. There are no stars, magnetic fields or cooling network.

| Segment | Layout | Time interval | Frame records |
| --- | --- | --- | ---: |
| [Original run](../tests/reference/isolated_merger/40499f827a/review.json) | 2 MPI ranks × 48 workers | 0–7.70 Gyr | 386 |
| [Continuation](../tests/reference/isolated_merger/40499f827a/continuation.json) | 2 MPI ranks × 24 workers | 7.70–10 Gyr | 116 |

The two lists share the frame at step 3,850. The [reproduction utility](../benchmarks/galaxy/isolated-merger/reproduce.py) compares a rerun with the 501 unique snapshot digests. The [renderer](../benchmarks/galaxy/isolated-merger/render.py) and [versioned movie](../docs/images/isolated_merger_20261213/merger.mp4) are available separately. The raw snapshot checksums do not authenticate the rendered pixels.

## Evidence needed to remove the dashed edge

A redacted session record would need to bind the model identifier and serving configuration, the reviewed source and input digests, the scheduler submission and the resulting output hashes. Preserve any manual launch, intervention or restart. Until those records can be joined, the calculation remains unattributed to an agent.
