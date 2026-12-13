# Knowledge graph and development record

Which papers OpenMHD-RS is built on, how much the repository relies on each, and how the code and its literature grew together.
The **12 December 2026 development snapshot** at `0de1662a25` (23:53 CET)
has 1,587 commits since 3 November, including 96 merges. The graph
distinguishes the local review branch from [public source at 4b28fa13](https://github.com/arm2arm/openmhd-rs-/tree/4b28fa13ce6e40949d78d58c4911cbbcb298ae51).
It links only files that are identical there. The owner requests each refresh.

[Interactive knowledge graph](https://arm2arm.github.io/openmhd-rs/knowledge-graph/) ·
[Development report and simulations](https://arm2arm.github.io/blog/openmhd-rs-development-progress-report.html#december-2026) ·
[Roadmap and open checks](DEVELOPMENT_STATUS.md)

![OpenMHD-RS with 64 cited works and ten named methods across seven areas](images/knowledge_graph/knowledge_graph.png)

Larger, closer circles indicate more files citing a work, with extra
weight for Rust files and primary-source records. Dark rings mark
citations in Rust. Hollow circles identify named methods whose origins
are included for context. The method paper occupies the central spoke.

## After the snapshot

The [integrated solver](https://github.com/arm2arm/openmhd-rs-/pull/107)
and [adaptive cells](https://github.com/arm2arm/openmhd-rs-/pull/108)
are now on `main`. The [earlier timestep archive](../benchmarks/m4/mhd_local_steps/README.md)
preserves the original #100 experiments. For new evidence, follow the
[moving timesteps](../benchmarks/m4/moving-bins/RESULTS.md),
[3D transfers and MPI work](../benchmarks/m4/adaptation/RESULTS.md)
and [gravity on the changing mesh](../benchmarks/m4/adaptation/GRAVITY.md).
The historical
counts and graph below remain pinned to the original snapshot.

## What changed since 30 November

| Measurement | 30 November | 12 December |
| --- | ---: | ---: |
| Reachable commits | 731 | 1,587 |
| Lines of Rust in crates and applications | 58,389 | 92,566 |
| 3D mesh and MHD lines | 25,631 | 51,624 |
| Works and named methods | 56 | 74 |
| Components tracked | 27 | 37 |

The main paper appears in 155 files. Miyoshi & Kusano's HLLD solver
appears in 201. Nine additional works have citations in Rust. The
new entries include GADGET-4, supercomoving gas variables, Voronoi
particle forces, disk dynamics and the halo model. Cosmology now
counts toward gravity and galaxies. Edits to the component list and
code classifications affect the breakdown. None of these counts
measures physical validation.

## Scientific status at the snapshot

| Development | Measured scope | Remaining work |
| --- | --- | --- |
| [3D MHD recovery](../benchmarks/m2/c03/RECOVERY.md) | All six missed checks passed together on the 28-case opt-in Drift build. | Deforming grids, further wave and topology checks. |
| [Individual clocks](../benchmarks/m4/drift-steps/README.md) | Prescribed two-level clocks achieved magnetic orders near two. Both initial fluid-selected schedules failed the no-retry rule. | Both [reserved-width repeats](../tests/reference/m4_drift/0de1662a25/cfl.json) subsequently passed. Qualify longer runs, moving volumes and mixed clocks across ranks. |
| [MPI face solves](../benchmarks/m4/drift-steps/slurm/README.md) | All four small synchronized 3D restarts matched serial bytes across a rank layout change. | Distribute state, projection and reconstruction. |
| [Planar gas and matter](../benchmarks/cosmology/planar-gas/README.md) | A 50 Mpc/h square reached redshift zero, from 4,096 to 4,918 moving gas cells with 4,096 particles. | Validate 3D coupling and expansion work. |
| [TreePM](C1_TREEPM.md) | The static 64³ particle field agreed across 96 ranks. Small particle trajectories exercised block clocks. | Matched 3D power and timestep tests are unresolved. The 64³ gas plus 64³ matter target is open. |
| [Isolated galaxy pair](../benchmarks/galaxy/isolated-merger/README.md) | An exploratory encounter with planar gas and live 3D halos is registered. | The subsequent run met the sampled coalescence criterion at 7.70 Gyr. At 10 Gyr the strongest secondary aperture held 1.15% of the gas. Strong contraction in isolation limits interpretation. |

![Development timeline: milestones, lines of Rust by subsystem, commits per day, implementation map and the first appearance of each work](images/knowledge_graph/development_timeline.png)

The timeline panels share one time axis: milestones recorded in the repository, lines of Rust by subsystem,
commits per day, an implementation map of 37 algorithm and physics components, and the first appearance of each
work. In the map, each tick is a commit that touches the component, the band runs from its first to its last
commit, a hollow band is a specification without code, and a star marks the accepted milestone that covers it.

## Animation and interactive version

![Animation: the knowledge graph and the code growing together from 3 November to 12 December 2026](images/knowledge_graph/knowledge_graph_evolution.gif)

One frame per six hours. [MP4 version](images/knowledge_graph/knowledge_graph_evolution.mp4).

[`images/knowledge_graph/index.html`](images/knowledge_graph/index.html) is the interactive version: a time
slider, area filters, search, details for each work with links to publicly available matching files, the linked
code-growth chart and implementation map, and a sortable table of every work. GitHub shows its source; download
the `images/knowledge_graph/` folder and open the page in a browser. It loads D3 from cdnjs and fonts from Google Fonts.

## How it is measured

- **Works.** A work is included when the repository cites it by arXiv identifier, DOI, ADS bibcode, a link to
  its text, an author–year citation, or a short source ID defined in the specifications (P26, TY13, SH03 and so on).
  Works mentioned only to say they are not used, such as Dedner cleaning or Powell source terms, are left out.
  The catalogue and its match patterns are in [`catalog.py`](../scripts/knowledge_graph/catalog.py). Titles,
  authors and DOIs of the 45 arXiv works were checked against the arXiv API ([records](data/knowledge_graph/arxiv_meta.json)).
- **Named methods.** Voronoi, Heun, HLL, Rusanov, Brio–Wu, Orszag–Tang, Lloyd, Plummer, Morton order and
  Neumaier summation are named in the code without a citation. Their original papers are added for context;
  they are not citations made by the repository.
- **Strength.** The number of files that cite a work, with Rust source counted three times, primary-source
  records (inventories of PDFs that were downloaded, hashed and read page by page) twice, and docs, scripts and
  configs once. A method name that exists only because of one paper counts toward it (HLLD, Athena++, GalIC),
  and the `paper-*` profile names count toward Springel, Mayer & Pakmor. Frozen evidence copies, third-party
  licence texts, `prompt.md` and this record's own files are excluded.
- **History.** Replay all reachable changes in topological order, recording
  the resolution of each merge against every parent. Sample at six-hour
  author-time intervals. The replay reproduced all 1,923 selected text
  files byte for byte with zero extra paths. The endpoint reads the Git
  tree directly. Intermediate samples combine work on parallel branches.
- **Implementation map.** Components are sets of path patterns. Their statuses and the milestone dates are
  curated from the roadmap and acceptance records in [`extract.py`](../scripts/knowledge_graph/extract.py) and
  [`viz_common.py`](../scripts/knowledge_graph/viz_common.py).

## Refreshing on request

The record is refreshed when the owner asks, not automatically (owner decision, 30 November 2026). From a
checkout with `python3` (matplotlib and numpy) and `ffmpeg`:

```sh
git fetch origin
scripts/knowledge_graph/refresh.sh origin/main
# Reproduce this review snapshot in a checkout containing both commits.
KG_PUBLIC_REF=4b28fa13 scripts/knowledge_graph/refresh.sh 0de1662a25
```

The script reads git objects only and rewrites `docs/images/knowledge_graph/` and `docs/data/knowledge_graph/`
from the selected Git tree. For a development snapshot, set `KG_PUBLIC_REF`
to a public ancestor. Review the dated status block in `template.html`
along with the following checks before committing a refresh.

1. Add every `uncatalogued identifier` that the script reports to `catalog.py`, then run it again.
2. Add new milestones to `EVENTS` in `viz_common.py` and update the component statuses in `extract.py`.
3. Update the snapshot and the numbers on this page. To recheck the arXiv metadata, run
   `python3 scripts/knowledge_graph/check_arxiv.py docs/data/knowledge_graph/arxiv_meta.json` (needs network).

## Files

| Path | Content |
| --- | --- |
| [`images/knowledge_graph/knowledge_graph.png`](images/knowledge_graph/knowledge_graph.png) | Radial knowledge graph |
| [`images/knowledge_graph/development_timeline.png`](images/knowledge_graph/development_timeline.png) | Development timeline |
| [`images/knowledge_graph/knowledge_graph_evolution.mp4`](images/knowledge_graph/knowledge_graph_evolution.mp4), [`.gif`](images/knowledge_graph/knowledge_graph_evolution.gif) | Animation |
| [`images/knowledge_graph/index.html`](images/knowledge_graph/index.html) | Interactive page |
| [`data/knowledge_graph/data.json`](data/knowledge_graph/data.json) | Per-work counts and citing files, the replayed history and the component activity |
| [`data/knowledge_graph/arxiv_meta.json`](data/knowledge_graph/arxiv_meta.json) | arXiv API records for the 45 arXiv works |
| [`../scripts/knowledge_graph/`](../scripts/knowledge_graph/) | Catalogue, extraction, figures, animation, page builder and `refresh.sh` |
