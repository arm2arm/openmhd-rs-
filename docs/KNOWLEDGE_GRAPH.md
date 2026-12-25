# Knowledge graph and development record

This [25 December 2026 snapshot](https://github.com/arm2arm/openmhd-rs-/tree/cb8a0cadc1d5cf2c44f0b51c21d5b8f0089839a4)
covers the public `main` branch through `cb8a0cadc1` at 00:34 CET.
Its 3,398 reachable commits include 482 merges. All source links point to that same revision. The history replay reproduced all 3,529 selected
text files byte for byte.

[Interactive knowledge graph](https://arm2arm.github.io/openmhd-rs/knowledge-graph/) ·
[Development report and simulations](https://arm2arm.github.io/blog/openmhd-rs-development-progress-report.html) ·
[Roadmap and open checks](DEVELOPMENT_STATUS.md)

![OpenMHD-RS with 81 cited works and ten named methods across seven areas](images/knowledge_graph/knowledge_graph.png)

Larger, closer circles indicate more files citing a work, with extra
weight for Rust files and primary-source records. Dark rings mark
citations in Rust. Hollow circles identify named methods whose origins
are included for context. The method paper occupies the central spoke.

## Changes since the previous graph

| Measurement | 30 November | 12 December | 16 December | 24 December | 25 December |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reachable commits | 731 | 1,587 | 2,657 | 3,311 | 3,398 |
| Lines of Rust in crates and applications | 58,389 | 92,566 | 138,694 | 181,908 | 188,431 |
| 3D mesh and MHD lines | 25,631 | 51,624 | 81,934 | 101,642 | 102,214 |
| Works and named methods | 56 | 74 | 79 | 81 | 91 |
| Components tracked | 27 | 37 | 42 | 42 | 47 |

The main paper appears in 160 files and Miyoshi & Kusano's HLLD solver
in 237. The main paper and 27 other works have references in Rust.

Ten works are new. They cover the gas solver for galaxies (Pakmor et al. 2016;
Toro, Spruce & Speares 1994; Einfeldt 1988), its tests (Sod 1978; Evrard 1988;
Yee et al. 2000), the model galaxies (Freeman 1970; Hernquist 1990, 1993) and
the expected number of dark matter halos (Sheth & Tormen 1999).

Five components are new on the map: self-gravity on a refining mesh, magnetic
waves in orbital shear, 3D galaxies with gas, stars and feedback, the rank-owned
TreePM with its 128³ box, and gas with dark matter on a moving 3D mesh. The
equilibrium galaxy models moved from specification to implemented.

**Correction.** Earlier versions of the growth chart counted `galaxy-ism` as part of
the 2.5D MHD solver. It now belongs to gravity and galaxies, together with the new
`galaxy-sim`. The totals in the table above are not affected.

Component paths can overlap. A tick records a change
to a matching file. Acceptance requires a separate numerical review.

## Scientific status at the snapshot

The [roadmap](ROADMAP.md) records **84 of 92** checks for M0–M5 and
**101 of 142** overall. These are counts of equally weighted checklist
items.

| Milestone | Done | Still open |
| --- | ---: | --- |
| M2, moving 3D MHD | 36 of 39 | Accuracy of a wave over a full period, evolving gauge, shared-face curl |
| M3, parallel execution | 15 of 16 | Distribute the complete cell geometry |
| M4, refinement and gravity | 13 of 15 | Sustained refinement with distributed updates; the item for the magnetorotational instability and magnetic collapse waits for the full-period M2 wave |
| M5, release | 4 of 6 | Repeatable result tables, release tag |

| Development | Result | Remaining work |
| --- | --- | --- |
| [Strong waves on cells that follow the gas](../benchmarks/m2/flow-mesh/README.md) | All accuracy limits pass. One divergence limit fails: 1.61e-2 in a single cell at 32³, limit 1e-2. | Full-period accuracy at 64³ is running. |
| [Scaling over 1–8 nodes](../benchmarks/m3/node-scaling/README.md) | The states are identical on every node count. A step of 256³ dark matter particles is 5.4 times faster on 8 nodes than on one. | Moving MHD gains little beyond 4 nodes. |
| [Memory of moving MHD](../benchmarks/m3/own-fits/README.md) | The largest process on 8 nodes holds 25 GB instead of 71 GB. | Every process still stores the mesh. |
| [Refinement with individual time steps](../benchmarks/m4/wave-clocks/README.md) | The largest wave error at 32³ is 1.51%, limit 2%. | No time is saved, because the magnetic solve is global. |
| [Magnetic waves in orbital shear](../benchmarks/m4/orbital-wave/README.md) | The instability grows at a rate of 0.7494. Theory gives 0.7500. | Only the linear stage, without variation along the orbit. |
| [Magnetic collapse](../benchmarks/m4/magnetic-collapse/README.md) | The largest error at 32³ is 1.77%, limit 3%. | Gas streaming through a mesh almost at rest is not qualified. |
| [3D galaxies with star formation and feedback](../benchmarks/galaxy/merger-3d/README.md) | One galaxy passes all checks over 1 Gyr at two resolutions. | The merger is running. The gas has no magnetic field. |
| [Dark matter box](../benchmarks/cosmology/treepm/box128/README.md) | 128³ particles reach the present day within all limits. | Comparison with an independent code. |
| [Gas and dark matter box](../benchmarks/cosmology/gas-box/README.md) | 32³ and 64³ cells reach the present day within all limits. | The 128³ box is running. No cooling or star formation yet. |

![Development timeline: milestones, lines of Rust by subsystem, commits per day, implementation map and the first appearance of each work](images/knowledge_graph/development_timeline.png)

The timeline panels share one time axis: milestones recorded in the repository, lines of Rust by subsystem,
commits per day, an implementation map of 47 algorithm and physics components, and the first appearance of each
work. In the map, each tick is a commit that touches the component, the band runs from its first to its last
commit, a hollow band is a specification without code, and a star marks the accepted milestone that covers it.

## Computing time

![Core-hours per day on two clusters, REANA and GitHub, and the running total of about 88,000 since 3 November 2026](images/knowledge_graph/compute_hours.png)

From 3 November to the morning of 25 December 2026 the project used about
88,000 core-hours. That is reserved cores multiplied by running time.
Time spent by language models is not included.

| System | Core-hours | Source |
| --- | ---: | --- |
| Cluster nnewl4 | 62,200 | Slurm accounting |
| Cluster nnewl2 | 14,400 | Start, end and CPU count of each job in the scheduler log, from 3 December |
| REANA | 7,200 | Running time of about 20,200 workflows and the cores they requested |
| GitHub tests | 4,600 | Estimate from up to 12 runs per day, scaled to all 3,395 runs, with four cores per job |

- Reserved cores are not always busy. Finished jobs on nnewl4 recorded about
  51% of their reserved time as CPU work.
- Each job is spread over the days it ran. Jobs still running on 25 December
  count up to that morning, so the last bar is incomplete.
- Not counted: work on a laptop, 373 REANA workflows that were stuck for days
  and then stopped, a few early REANA runs without a recorded core count
  (66 hours of running time), and tests of the nnewl2 cluster itself.

[Daily values](data/knowledge_graph/compute_hours.csv) ·
[Plot script](../scripts/knowledge_graph/plot_compute.py)

## Token usage

![Tokens per day processed and written by Codex and Claude, and the running total of about 18.8 billion since 3 November 2026](images/knowledge_graph/token_usage.png)

From 3 November to the morning of 25 December 2026 the coding agents processed
about 18.8 billion tokens on this project: 17.0 billion by Codex and
1.8 billion by Claude.

- An agent sends its context again with every step. About 98.6% of the input
  was therefore read from a cache. The second panel shows only what the models
  wrote.
- Some Claude logs from 3 to 28 November were deleted. Their 0.41 billion tokens
  are known only as a sum. They are missing from the daily bars and enter the
  running total on 28 November.
- Days are in UTC. The last bar ends on the morning of 25 December.
- The numbers come from the usage counters in the session logs on one computer.
  Sessions elsewhere would be missing.

[Daily values](data/knowledge_graph/token_usage.csv) ·
[Counting script](../paper/final/data/token_usage.py) ·
[Plot script](../scripts/knowledge_graph/plot_tokens.py)

## Animation and interactive version

![Animation: the knowledge graph and the code growing together from 3 November to 25 December 2026](images/knowledge_graph/knowledge_graph_evolution.gif)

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
  authors and DOIs of the 53 arXiv works were checked against arXiv metadata ([records](data/knowledge_graph/arxiv_meta.json)).
- **Named methods.** Voronoi, Heun, HLL, Rusanov, Brio–Wu, Orszag–Tang, Lloyd, Plummer, Morton order and
  Neumaier summation are named in the code without a citation. Their original papers are added for context;
  they are not citations made by the repository.
- **Strength.** The number of files that cite a work, with Rust source counted three times, primary-source
  records (inventories of PDFs that were downloaded, hashed and read page by page) twice, and docs, scripts and
  configs once. A method name that exists only because of one paper counts toward it (HLLD, HLLC, Athena++, GalIC),
  and the `paper-*` profile names count toward Springel, Mayer & Pakmor. Frozen evidence copies, third-party
  licence texts, `prompt.md` and this record's own files are excluded.
- **History.** Replay all reachable changes in topological order, recording
  the resolution of each merge against every parent. Sample at six-hour
  author-time intervals. The replay reproduced all 3,529 selected text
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
scripts/knowledge_graph/refresh.sh cb8a0cadc1d5cf2c44f0b51c21d5b8f0089839a4
```

The script reads git objects only and rewrites `docs/images/knowledge_graph/` and `docs/data/knowledge_graph/`
from the selected Git tree. For a development snapshot, set `KG_PUBLIC_REF`
to a public ancestor. Review the dated status block in `template.html`
along with the following checks before committing a refresh.

1. Add every `uncatalogued identifier` that the script reports to `catalog.py`, then run it again.
2. Add new milestones to `EVENTS` in `viz_common.py` and update the component statuses in `extract.py`.
3. Update the snapshot and the numbers on this page. To recheck the arXiv metadata, run
   `python3 scripts/knowledge_graph/check_arxiv.py docs/data/knowledge_graph/arxiv_meta.json` (needs network).
4. Extend `compute_hours.csv` from the job accounting of each system and `token_usage.csv` with `paper/final/data/token_usage.py`, then update both sections.
   The script draws this file but cannot collect it.

## Files

| Path | Content |
| --- | --- |
| [`images/knowledge_graph/knowledge_graph.png`](images/knowledge_graph/knowledge_graph.png) | Radial knowledge graph |
| [`images/knowledge_graph/development_timeline.png`](images/knowledge_graph/development_timeline.png) | Development timeline |
| [`images/knowledge_graph/compute_hours.png`](images/knowledge_graph/compute_hours.png) | Computing time per day |
| [`images/knowledge_graph/token_usage.png`](images/knowledge_graph/token_usage.png) | Tokens per day |
| [`images/knowledge_graph/knowledge_graph_evolution.mp4`](images/knowledge_graph/knowledge_graph_evolution.mp4), [`.gif`](images/knowledge_graph/knowledge_graph_evolution.gif) | Animation |
| [`images/knowledge_graph/index.html`](images/knowledge_graph/index.html) | Interactive page |
| [`data/knowledge_graph/data.json`](data/knowledge_graph/data.json) | Per-work counts and citing files, the replayed history and the component activity |
| [`data/knowledge_graph/compute_hours.csv`](data/knowledge_graph/compute_hours.csv) | Core-hours per day and system |
| [`data/knowledge_graph/token_usage.csv`](data/knowledge_graph/token_usage.csv) | Tokens per day and agent |
| [`data/knowledge_graph/arxiv_meta.json`](data/knowledge_graph/arxiv_meta.json) | Metadata for the 53 works with arXiv records |
| [`../scripts/knowledge_graph/`](../scripts/knowledge_graph/) | Catalogue, extraction, figures, animation, page builder and `refresh.sh` |
