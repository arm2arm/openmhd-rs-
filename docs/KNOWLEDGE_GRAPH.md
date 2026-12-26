# Knowledge graph and development record

The [26 December 2026 source snapshot](https://github.com/arm2arm/openmhd-rs-/tree/8ed8270a9ae947f515d785060a74e11124b1068a)
at 14:17 UTC combines the development branches for the disc measurements
and the project record. All source links point to this public revision.
Its 3,714 reachable commits comprise 3,143 changes and 571 merges.
The history replay reproduced all 3,693 selected text files byte for byte,
with no extra paths.

[Interactive knowledge graph](https://arm2arm.github.io/openmhd-rs/knowledge-graph/) ·
[Development report and simulations](https://arm2arm.github.io/blog/openmhd-rs-development-progress-report.html) ·
[Roadmap and open checks](DEVELOPMENT_STATUS.md)

![OpenMHD-RS with 105 cited works and ten named methods across seven areas](images/knowledge_graph/knowledge_graph.png)

Larger, closer circles indicate more files citing a work, with extra
weight for Rust files and primary-source records. Dark rings mark
citations in Rust. Hollow circles identify named methods whose origins
are included for context. The method paper occupies the central spoke.

## Changes since the previous graph

| Measurement | 30 November | 12 December | 16 December | 24 December | 25 December | 26 December |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reachable commits | 731 | 1,587 | 2,657 | 3,311 | 3,398 | 3,714 |
| Lines of Rust in crates and applications | 58,389 | 92,566 | 138,694 | 181,908 | 188,431 | 204,568 |
| 3D mesh and MHD lines | 25,631 | 51,624 | 81,934 | 101,642 | 102,214 | 106,329 |
| Works and named methods | 56 | 74 | 79 | 81 | 91 | 115 |
| Components tracked | 27 | 37 | 42 | 42 | 47 | 54 |

The method paper appears in 160 files and Miyoshi & Kusano’s HLLD solver
in 240. The method paper and 42 other works have references in Rust.
The catalogue contains 96 papers, one book, three technical notes, three
software records, two standards and ten named methods. All 105 cited works
have matching files. The 24 additions include sources for shear, cooling
discs, dust, galaxy bars and black holes. Some were already cited in older
files. The map tracks seven more components.

The 3D category now includes 1,805 lines in the shared shearing and magnetic
disc modules. Earlier columns retain their recorded values. An earlier
correction moved `galaxy-ism` from 2.5D MHD to gravity and galaxies alongside
`galaxy-sim`. Neither classification change alters the total lines of Rust.
A component tick records a change to a matching file. Component paths
can overlap. Numerical acceptance requires separate tests.

## Scientific status at the snapshot

The [roadmap](ROADMAP.md) moved from **101 to 118 of 142 items** (83.1%).
Each checklist item has equal weight. The 17 newly closed items include
eight in M2–M5 and nine in the disc programme. The 24 remaining items
divide between discs (11) and cosmology (13). A closure can retain a
failed numerical limit. See the [development review](DEVELOPMENT_STATUS.md)
for the scope of each decision.

| Milestone | Checked | Change | Evidence and remaining work |
| --- | ---: | ---: | --- |
| M0 · method | 7/7 | 0 | Equations and implementation choices recorded separately. |
| M1 · serial reference | 9/9 | 0 | Periodic 2.5D fixed and rigid reference, 214 cases. |
| M2 · moving 3D MHD | 39/39 | +3 | All twelve [full-period families](../benchmarks/m2/deforming-ladder/c4/README.md) meet the field limit. Eight fail the original raw divergence rule. Gauge and nonlinear failures remain on record. |
| M3 · MPI and Rayon | 16/16 | +1 | Each magnetic rank still stores the full cell state and measures. |
| M4 · refinement, gravity and clocks | 15/15 | +2 | Linear MRI and adaptive slab within scope. Stronger collapse and magnetic speedup with individual clocks remain unresolved. |
| M5 · source release | 6/6 | +2 | [m5-science-v1](M5_RELEASE.md) covers eleven offline benchmark families. The separate macOS replay difference is recorded. |
| M6a · thin magnetic discs | 5/10 | +5 | Shear, gravity and cooling controls pass. Explicit transport and nonlinear comparisons remain open. |
| M6b · stratified gas and dust | 4/10 | +4 | Vacuum gravity and drag controls pass. Width and gas resolution checks fail. |
| C1 · dark matter | 4/10 | 0 | Check forces, time convergence and matched power and halo statistics. |
| C2 · gas and dark matter | 13/18 | 0 | Non-magnetic boxes reach redshift zero through 128³. Gas heating, sampling and magnetic expansion need validation. |
| C3 · galaxy formation | 0/2 | 0 | Star formation and feedback have been tested in isolated galaxies. Their cosmological coupling and convergence remain open. |

The [coupled magnetic box](../benchmarks/discs/magnetic-disc/README.md)
gives linear growth within 0.27% of theory. [Saturation fails](../benchmarks/discs/magnetic-disc/SATURATION.md)
because the two grids disagree and both fine runs exceed the energy limit.
The [gas disc](../benchmarks/discs/gravitoturbulence/README.md) fails its
sound-speed comparison between resolutions. The [wider box](../benchmarks/discs/dust-layers/README.md)
fails both height comparisons. The [vertical equilibrium comparison](../benchmarks/discs/vertical-equilibrium/README.md)
keeps the printed normalisation and the exploratory change separate.

![Development timeline: milestones, lines of Rust by subsystem, commits per day, implementation map and the first appearance of each work](images/knowledge_graph/development_timeline.png)

The timeline panels share one time axis: milestones recorded in the repository, lines of Rust by subsystem,
commits per day, an implementation map of 54 algorithm and physics components, and the first appearance of each
work. In the map, each tick is a commit that touches the component, the band runs from its first to its last
commit, a hollow band is a specification without code, and a star marks the accepted milestone that covers it.

## Computing time

![Core-hours per day on two clusters, REANA and GitHub, and the running total of about 88,400 since 3 November 2026](images/knowledge_graph/compute_hours.png)

From 3 November to the morning of 25 December 2026 the project used about
88,400 core-hours. That is reserved cores multiplied by running time.
The estimate excludes language-model compute and subsequent simulation and CI work.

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

![Daily input and output and cumulative usage through 14:00 UTC on 26 December](images/knowledge_graph/token_usage.png)

From 3 November through **14:00 UTC on 26 December 2026** the recorded
total grew to **19,318,486,686 tokens**, up 499,468,297 from the partial
25 December snapshot. The counts come from local session usage counters on
one computer. They measure processing including repeated context. They
cannot determine cost, scientific productivity or work on other computers.

| Counter | Codex | Claude | Combined |
| --- | ---: | ---: | ---: |
| Responses | 102,014 | 8,353 | 110,367 |
| Cached input | 16,870,302,521 | 2,122,157,477 | 18,992,459,998 |
| Uncached input | 224,106,129 | 43,798,513 | 267,904,642 |
| Generated output | 47,494,822 | 10,627,224 | 58,122,046 |
| Total tokens | 17,141,903,472 | 2,176,583,214 | 19,318,486,686 |

Cached reads account for 98.61% of input. Uncached input and generated
output together total 326,026,688 tokens. Model names were recorded for
66,512 responses. The deleted Claude logs from 3–28 November contribute
408,701,668 tokens known only as an aggregate. These enter the cumulative
line once on 28 November and are absent from the daily bars. Days are UTC.
The last day is partial.

[Counter totals](data/knowledge_graph/usage.json) ·
[Daily values](data/knowledge_graph/token_usage.csv) ·
[Counting script](../paper/final/data/token_usage.py) ·
[Plot script](../scripts/knowledge_graph/plot_tokens.py)

## Animation and interactive version

![Animation: the knowledge graph and the code growing together from 3 November to 26 December 2026](images/knowledge_graph/knowledge_graph_evolution.gif)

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
  authors and DOIs of the 60 arXiv works were checked against arXiv metadata ([records](data/knowledge_graph/arxiv_meta.json)).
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
  author-time intervals. The replay reproduced all 3,693 selected text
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
scripts/knowledge_graph/refresh.sh 8ed8270a9ae947f515d785060a74e11124b1068a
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
   The graph script draws the usage counters but cannot collect them.
5. Rebuild the paper tables with `python3 -B paper/final/data/update_record.py` and verify them with `--check`.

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
| [`data/knowledge_graph/usage.json`](data/knowledge_graph/usage.json) | Usage totals, coverage and cutoffs |
| [`data/knowledge_graph/arxiv_meta.json`](data/knowledge_graph/arxiv_meta.json) | Metadata for the 60 works with arXiv records |
| [`../scripts/knowledge_graph/`](../scripts/knowledge_graph/) | Catalogue, extraction, figures, animation, page builder and `refresh.sh` |
