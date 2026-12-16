# Knowledge graph and development record

This [16 December 2026 snapshot](https://github.com/arm2arm/openmhd-rs-/tree/06e7300112cfc8618f83dab0951f4be5394245b8)
covers the public `main` branch through `06e7300112` at 16:47 CET.
Its 2,657 reachable commits include 292 merges. All source links point to that same revision. The history replay reproduced all 2,921 selected
text files byte for byte.

[Interactive knowledge graph](https://arm2arm.github.io/openmhd-rs/knowledge-graph/) ·
[Development report and simulations](https://arm2arm.github.io/blog/openmhd-rs-development-progress-report.html#december-16) ·
[Roadmap and open checks](DEVELOPMENT_STATUS.md)

![OpenMHD-RS with 69 cited works and ten named methods across seven areas](images/knowledge_graph/knowledge_graph.png)

Larger, closer circles indicate more files citing a work, with extra
weight for Rust files and primary-source records. Dark rings mark
citations in Rust. Hollow circles identify named methods whose origins
are included for context. The method paper occupies the central spoke.

## Changes since the previous graph

| Measurement | 30 November | 12 December | 16 December |
| --- | ---: | ---: | ---: |
| Reachable commits | 731 | 1,587 | 2,657 |
| Lines of Rust in crates and applications | 58,389 | 92,566 | 138,694 |
| 3D mesh and MHD lines | 25,631 | 51,624 | 81,934 |
| Works and named methods | 56 | 74 | 79 |
| Components tracked | 27 | 37 | 42 |

The main paper appears in 158 files and Miyoshi & Kusano's HLLD solver
in 234. The main paper and nine other works have references in Rust. Five new references
cover global disc winds, thermochemistry, spiral formation and thin-disc
gravity. The [disc methods review](galaxy/M6_DISC_METHODS.md) separates
that literature from the tests planned for M6.

The map adds distributed geometry, owner-local fields and restart, 3D
cell adaptation, local clocks through neighbour changes and gravity
on moving gas. Component paths can overlap. A tick records a change
to a matching file. Acceptance requires a separate numerical review.

## Scientific status at the snapshot

The [roadmap](ROADMAP.md) records **80 of 92** checks for M0–M5 and
**96 of 141** overall. These are counts of equally weighted checklist
items. The five remaining M2 checks include full-period wave accuracy.

| Development | Measured scope | Remaining work |
| --- | --- | --- |
| [Moving 3D MHD](../tests/reference/m2c_oblique_wave/b01-errors-w92-20261216/README.md) | Both waves passed gauge and magnetic-mean checks across three frames through 92 of 128 windows. At 8³ the magnetic errors still reached 68.84% and 68.71% of the perturbation amplitude. | Full-period accuracy, transport, curl and repeated nonlinear changes. |
| [Individual clocks](../benchmarks/m4/topology-clocks/RESULTS.md) | The registered 27-cell paths carry pending gas transfers across certified neighbour changes. | Longer nonlinear sequences, local gravity kicks and a matched-accuracy speedup. |
| [Parallel execution](M3_PARALLEL_RESULTS.md) | Five paired runs matched serial through synchronization. A two-to-four rank restart preserved 32 pending cells. | Distribute the global geometry and remaining gathered stages, then measure memory and time across nodes. |
| [Gas and dark matter](../benchmarks/cosmology/coupled-box/RESULTS.md) | The 3D controls exercise growth and first crossing with fixed comoving gas sites, zero field and one clock. | An expanding, adaptive 64³ gas and 64³ particle calculation with individual timesteps. |
| [Release tests](M5_GEOMETRY_RELEASE.md) | All ten large geometry cases ran twice on Slurm. | Qualify the integrated release and publish its validation report. |

![Development timeline: milestones, lines of Rust by subsystem, commits per day, implementation map and the first appearance of each work](images/knowledge_graph/development_timeline.png)

The timeline panels share one time axis: milestones recorded in the repository, lines of Rust by subsystem,
commits per day, an implementation map of 42 algorithm and physics components, and the first appearance of each
work. In the map, each tick is a commit that touches the component, the band runs from its first to its last
commit, a hollow band is a specification without code, and a star marks the accepted milestone that covers it.

## Animation and interactive version

![Animation: the knowledge graph and the code growing together from 3 November to 16 December 2026](images/knowledge_graph/knowledge_graph_evolution.gif)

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
  authors and DOIs of the 50 arXiv works were checked against arXiv metadata ([records](data/knowledge_graph/arxiv_meta.json)).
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
  author-time intervals. The replay reproduced all 2,921 selected text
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
# Reproduce this public snapshot.
scripts/knowledge_graph/refresh.sh 06e7300112cfc8618f83dab0951f4be5394245b8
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
| [`data/knowledge_graph/arxiv_meta.json`](data/knowledge_graph/arxiv_meta.json) | Metadata for the 50 works with arXiv records |
| [`../scripts/knowledge_graph/`](../scripts/knowledge_graph/) | Catalogue, extraction, figures, animation, page builder and `refresh.sh` |
