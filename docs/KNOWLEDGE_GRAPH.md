# Knowledge graph and development record

Which papers OpenMHD-RS is built on, how much the repository relies on each, and how the code and its literature grew together.
Snapshot: `main` at `33fcc76` (30 November 2026, 13:15 CET), 731 commits since 3 November 2026.
The record is refreshed only on request; see [Refreshing on request](#refreshing-on-request).

![Radial knowledge graph: OpenMHD-RS at the centre and 56 works around it, grouped in seven research areas](images/knowledge_graph/knowledge_graph.png)

The code sits at the centre and each work sits in its research area. A work is closer to the centre and
larger when more repository files cite it. Hollow circles are classic methods that the code names without
citing them; their original papers are shown for context. A dark ring marks works that are also cited inside
Rust source.

## What the record shows

- Springel, Mayer & Pakmor (2026), the method being implemented, is cited in 150 files. The most referenced
  other work is Miyoshi & Kusano (2005), the HLLD Riemann solver, in 172 files.
- Seven other works are cited inside Rust source: the HLLD solver (Miyoshi & Kusano 2005), the shock-only
  contact-speed correction (Minoshima & Miyoshi 2021), the pressure-ratio blend exponent (Simon & Mandal 2018),
  positive Laplacian stencils (Seibold 2008), the constrained-transport comparator (Mocz, Vogelsberger &
  Hernquist 2014), predictive Lloyd mesh motion (Mocz et al. 2015) and the benchmarked `meshless_voronoi` crate.
  Every other work is cited in specifications, reviews or primary-source records.
- 24 works were cited before 22 November, mostly for the 2.5D solver. 30 entered on 22 November, the day the
  galaxy-merger goal was set: gravity, galaxy models, ISM physics, 3D geometry and boundary conditions.
- The eight ISM cooling and star-formation papers, the bounded-domain MHD sources and the equilibrium-galaxy
  sources have no Rust citations yet. Those components are specifications.
- Of 58,389 lines of Rust, 25,631 are 3D mesh and MHD code written since 22 November; the 2.5D MHD solver has 20,080.

![Development timeline: milestones, lines of Rust by subsystem, commits per day, implementation map and the first appearance of each work](images/knowledge_graph/development_timeline.png)

The timeline panels share one time axis: milestones recorded in the repository, lines of Rust by subsystem,
commits per day, an implementation map of 27 algorithm and physics components, and the first appearance of each
work. In the map, each tick is a commit that touches the component, the band runs from its first to its last
commit, a hollow band is a specification without code, and a star marks the accepted milestone that covers it.

## Animation and interactive version

![Animation: the knowledge graph and the code growing together from 3 to 30 November 2026](images/knowledge_graph/knowledge_graph_evolution.gif)

One frame per six hours. [MP4 version](images/knowledge_graph/knowledge_graph_evolution.mp4).

[`images/knowledge_graph/index.html`](images/knowledge_graph/index.html) is the interactive version: a time
slider, area filters, search, details for each work with links to the files that cite it, the linked
code-growth chart and implementation map, and a sortable table of every work. GitHub shows its source; download
the `images/knowledge_graph/` folder and open the page in a browser. It loads D3 from cdnjs and fonts from Google Fonts.

## How it is measured

- **Works.** A work is included when the repository cites it by arXiv identifier, DOI, ADS bibcode, a link to
  its text, an author–year citation, or a short source ID defined in the specifications (P26, TY13, SH03 and so on).
  Works mentioned only to say they are not used, such as Dedner cleaning or Powell source terms, are left out.
  The catalogue and its match patterns are in [`catalog.py`](../scripts/knowledge_graph/catalog.py). Titles,
  authors and DOIs of the 29 arXiv works were checked against the arXiv API ([records](data/knowledge_graph/arxiv_meta.json)).
- **Named methods.** Voronoi, Heun, HLL, Rusanov, Brio–Wu, Orszag–Tang, Lloyd, Plummer, Morton order and
  Neumaier summation are named in the code without a citation. Their original papers are added for context;
  they are not citations made by the repository.
- **Strength.** The number of files that cite a work, with Rust source counted three times, primary-source
  records (inventories of PDFs that were downloaded, hashed and read page by page) twice, and docs, scripts and
  configs once. A method name that exists only because of one paper counts toward it (HLLD, Athena++, GalIC),
  and the `paper-*` profile names count toward Springel, Mayer & Pakmor. Frozen evidence copies, third-party
  licence texts, `prompt.md` and this record's own files are excluded.
- **History.** Development ran on branches that were merged later, so the first-parent chain of `main` skips
  most of November. The history replays every commit merged into `main`, with merges as first-parent diffs, in
  topological order, and cuts it at six-hour steps of author time. The replayed final state matches the snapshot
  in 1,545 of 1,553 text files; the last point is the snapshot itself.
- **Implementation map.** Components are sets of path patterns. Their statuses and the milestone dates are
  curated from the roadmap and acceptance records in [`extract.py`](../scripts/knowledge_graph/extract.py) and
  [`viz_common.py`](../scripts/knowledge_graph/viz_common.py).

## Refreshing on request

The record is refreshed when the owner asks, not automatically (owner decision, 30 November 2026). From a
checkout with `python3` (matplotlib and numpy) and `ffmpeg`:

```sh
git fetch origin
scripts/knowledge_graph/refresh.sh origin/main
```

The script reads git objects only and rewrites `docs/images/knowledge_graph/` and `docs/data/knowledge_graph/`
in about a minute and a half. Before committing a refresh:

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
| [`data/knowledge_graph/arxiv_meta.json`](data/knowledge_graph/arxiv_meta.json) | arXiv API records for the 29 arXiv works |
| [`../scripts/knowledge_graph/`](../scripts/knowledge_graph/) | Catalogue, extraction, figures, animation, page builder and `refresh.sh` |
