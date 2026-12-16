# Figure proposal: Human–AI simulation and validation workflow

**Status:** manuscript figure source, conceptual workflow. Solid arrows represent intended task/data flow, not proof that the specific Hermes session executed the published merger. The dashed agent-to-run attribution remains unverified.

```mermaid
flowchart LR
  R["Researcher\nscientific objective, literature, priorities"] --> H["Hermes agent\nworkflow orchestration"]
  L["Local AIP LLM\nreported DeepSeek V4.1 Flash"] <--> H
  H --> G["OpenMHD-RS Git\ncode, prompts, frozen configurations"]
  G --> E["Execution\nREANA / Newton MPI + Rayon"]
  E --> V["Validation\nconservation, convergence, restarts, reference tests"]
  V --> D{"Scientific criteria satisfied?"}
  D -->|No| R
  D -->|Yes, within scope| P["Versioned evidence\nresults, hashes, figures"]
  P --> R
```

**Caption (draft):** Proposed researcher-in-the-loop architecture for AI-assisted OpenMHD-RS development and execution. A scientist defines the physical task and acceptance criteria; an agent assisted by a locally served language model can prepare source and run configurations; execution and independent numerical checks produce versioned evidence returned for scientific review. The user reports using Hermes and locally hosted DeepSeek V4.1 Flash, but the specific model ID and the agent-to-run linkage require separate log verification. REANA and Newton are supported execution environments, not necessarily both used for every reported run.

## Figure panel B: measured encounter, not a general MHD merger

![Published encounter evolution: dark matter and moving planar gas Voronoi cells](https://raw.githubusercontent.com/arm2arm/openmhd-rs-/main/docs/images/isolated_merger_20261213/merger.mp4)

The above is a video link rather than a static embedded image. For the manuscript, extract one frame from the versioned movie or use a repository-native still after checking the media manifest and licensing. Do not label a rendered visualization as a full 3D MHD simulation.

- [Published encounter movie](https://github.com/arm2arm/openmhd-rs-/blob/main/docs/images/isolated_merger_20261213/merger.mp4)
- [Reproduction instructions, parameters, 501 unique snapshots and checks](https://github.com/arm2arm/openmhd-rs-/blob/main/benchmarks/galaxy/isolated-merger/README.md)
- [3D collisionless merger figure (distinct experiment)](https://github.com/arm2arm/openmhd-rs-/blob/main/docs/images/nbody_merger_100/particles-density-voronoi.png)

**Proposed caption (encounter panel):** Exploratory Local Group-scale encounter with two planar moving-Voronoi gas disks and live 3D collisionless halos. Each progenitor contains 10,000 gas cells and 10,000 halo particles. The documented run used two MPI ranks, initially with 48 Rayon workers per rank (96 CPU cores total). This experiment omits magnetic fields, stars, cooling and full 3D gas dynamics. It demonstrates a reproducible exploratory calculation rather than validated Milky Way–Andromeda merger predictions or a measured 96-rank scaling result.

## Evidence needed before publication

1. Hermes session or workflow identifier and timestamp tied to the exact run configuration and source revision.
2. Local model-serving record establishing the precise DeepSeek model ID and version.
3. REANA/Slurm receipts, elapsed times, core layout, output hashes, restart comparisons and science verdict.
4. If claiming scalability, a matched-problem strong/weak-scaling series across core counts and nodes, with efficiency and error bars.
