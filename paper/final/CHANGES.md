# Changes in version 25, 27 December 2026

- §3.7 and the new Table 5 report the [adaptive histories](../../benchmarks/cosmology/nonlinear-clock/MATCHED.md)
  of the 64³ dark matter box. All 12 power bands agree with GADGET-4 within 0.24%
  and both halo counts are within their limits. The failed runs with shared steps
  stay in the same table.
- The abstract, findings, Table 7, §5.1, limitations, conclusions and provenance
  now state this result and its scope: one box, one softening, few haloes, no gas.
- §7.7 is a new section on the orbits of the stars in the bars, with the definition
  of the classes, the tests of the program, all ten shares (Table 17) and their
  change over time (Figure 38). Before, five sentences in §7.6 covered this.
- Figure 37 shows the finer pair without and with a black hole at four times, and
  Figure 39 maps the stars of four orbit types. `figures/make_bar_maps.py` draws both.
- Corrected: no star follows an x2 orbit only after 2 Gyr. While the bars form,
  up to 18% are classified as x2 in one galaxy. The bar report has the same change.
- Later sections, tables and figures move up by one to three numbers.
- The roadmap count is 132 of 142, up from 120. The table in Appendix E shows
  the counts of 26 and 27 December side by side.
- The token counters end at 21:00 UTC on 27 December: 21.37 billion tokens in
  124,482 responses. Every complete earlier day is unchanged.
- Not updated: core-hours (morning of 25 December) and the knowledge graph,
  its catalogue and the timeline (26 December).

# Changes in version 24, 27 December 2026

- §7.7 and Table 16 add the [fivefold pair](../../benchmarks/galaxy/stellar-winds/fivefold/README.md).
  The full mean outward rate in the kinetic model rises by a factor of 4.2.
  The component above 50 km/s changes by less than 5%. An early expansion
  precedes the first kick. Table 16 also reports the later 100–500 Myr window.
- Both bars appear later at finer sampling. Their order reverses. The new
  runs retain the same mass profiles and change both the particle sampling
  and gravitational softening. §7.8 still describes the original images.

# Changes in version 23, 27 December 2026

- §5.5 reports 25 short [stellar and black hole controls](../../benchmarks/cosmology/k08/README.md)
  in an expanding box. The earlier nonradiative volumes retain their original scope.
- §7.7 compares feedback in two isolated discs over 500 Myr. The estimate
  of outward flow rises about 24-fold. Inward motion dominates, and most
  of the estimate comes from cells wider than the measurement layer.
- §7.8 follows the light through the gas. It separates the direct-beam
  movie from the revised populations, scattering, thermal emission and
  [camera counts](../../benchmarks/galaxy/stellar-winds/detector/COMBINED.md).
  The [comparison with NGC 3184](../../benchmarks/galaxy/stellar-winds/photometry/README.md)
  uses matching Sloan filters. Both original dusty models are too red.
- Two tables rebuild from archived rows. Figures 37–39 show the mock
  detector, diffuse transfer and measured colour profiles. The dated
  development inventory and existing failure records are unchanged.

# Changes in version 22, 26 December 2026

- §3.8, Table 5 and Figure 15 compare four periodic MRI methods over the
  same four time blocks, two seeds and two grids. The heat correction
  preserves the cells and reduces the worst original energy residual by
  a factor of 65. The grid and time criteria never pass together.
  The original discretisation with the corrected heat sum remains the
  periodic reference. [Rebuild the table and compare the trials](../../benchmarks/discs/magnetic-disc/RECOVERY.md).
- §3.9 and Figures 16–17 give the [stratified magnetic tests](../../benchmarks/discs/stratified-magnetic/README.md).
  The finest linear growth rate is 0.74986 Ω. The short 3D response
  agrees within 2.65% between the two finest meshes. The archive retains
  the stopped channel and the coarse grid's incorrect sign of the change.
- The two stratified gas checks bring the roadmap to 120 of 142.
  Table 24 retains the earlier count of 118 at its stated cutoff.
  M6a remains at five of ten. No saturated turbulence, dust coupling
  or wind is inferred from the stratified magnetic gas tests.
- The 81-page draft has 128 cited keys. The [editorial review](REVIEW.md)
  still lists open author, contribution and funding questions.

# Changes in version 21, 26 December 2026

- §3.8 and Tables 5–6 separate the linear MRI result from the failed
  saturation test. All five runs reached Ωt = 60. The two finer energy
  budgets and both ratios between grids exceed the registered limits.
- §8, Table 17 and Figure 36 include the completed finer gas disc.
  The balance passes but the sound speed differs by 26.4% against 10%.
  Table 19 compares the published vertical equilibrium with two
  calculations and identifies the exploratory normalisation.
- §9, Figures 41–43 and Appendix E use the public graph snapshot at
  `8ed8270a`. Tables 20–22 and 24–25 and the catalogue rebuild from the
  archived counters and graph. The roadmap has 118 of 142 items checked.
  The 19.318 billion tokens and estimated 88,400 core-hours have different
  cutoffs. The graph covers 105 cited works, ten named methods and 54 components.
- The 78-page draft has 128 cited keys. The author, contribution and funding
  questions in the [review](REVIEW.md) remain open.

# Changes in version 20, 26 December 2026

- §8 defines the initial sound length H₀, shows the three boundary conditions and
  distinguishes the moving fluid cells from the regular gravity grid.
- Figures 38 and 39 show the dust columns of D and W at Ωt = 100, with the
  actual sections of their Voronoi cells. The text reports cell sizes by gas
  density, generator offsets, edge checks and the projection mass error.
- The [dust-layer measurements](../../benchmarks/discs/dust-layers/README.md)
  and both failed limits from version 19 are unchanged.

# Changes in version 19, 26 December 2026

- §3 and the wave figure now include all 48 C4 periods, the stopping rule for C3,
  field convergence and the three divergence operators. The paired checks pass.
  The original raw RMS rule fails in eight families. The separate strong wave and
  gauge failures remain. See [the full archive](../../benchmarks/m2/deforming-ladder/c4/README.md).
- §4.1 adds [18 short magnetic timings](../../benchmarks/m2/shared-solve/README.md)
  and distinguishes reuse of earlier projections from the full-period solver.
  On displaced, deforming 64³ cells, reuse gives 3.02× speedup on eight nodes.
- §8 gives the [dust profiles](../../benchmarks/discs/dust-layers/README.md),
  the fit to three resolved layers and the failed width and energy checks. The gas
  and dust runs have no magnetic field. The higher-resolution gas control remains open.
- Updated the abstract, findings, verification table, limitations, conclusions and
  provenance. The statements on exact-field divergence, the finer barred galaxy
  pair and the coverage of the public archive are more precise.

# CHANGES — version 18, 26 December 2026

**New**

- §4.2 and its figure: the box, the galaxy merger and the disc of gas and dust on 1 to 256 processes. The processes now divide the gas, the
  particles and the trees. This replaces the last paragraph of §4.1, whose times (28 s and 15 s per step of the 128³ box) belong to a program in
  which every process held all gas. Sources: `benchmarks/cosmology/gas-box-ranks`, `benchmarks/galaxy/node-scaling`,
  `benchmarks/discs/node-scaling`. Drawn by `figures/make_ranks.py`.
- §5: the box with 128³ gas cells and as many dark matter particles has reached z = 0 within all registered limits. The maps, the curves and the table
  now compare 32³, 64³ and 128³ cells.
- §7: a pair of barred galaxies with four times as many particles, with and without a black hole. The bar is again stronger and slower with the black hole. Source: `benchmarks/galaxy/bar`.

**Changed to match**: abstract, findings, limitations, conclusions and provenance. The limit that every rank stores the whole mesh now holds for the
magnetic solver only.

No limit or verdict changed.

# CHANGES — version 17, 25 December 2026

A review of the whole text against the result pages of the repository. The paper has 69 pages instead of 70, and about 1,300 fewer words.

**Corrected numbers and statements**

| Where | Before | Now | Source |
| --- | --- | --- | --- |
| Restart (§4, findings) | From 125.46 s on eight ranks to 26.09 s on 96 | Both times are on 96 ranks, with the earlier and the new program. On eight ranks: 119.80 to 37.66 s | `benchmarks/m3/restart` |
| Oblique waves at 64³ | Four families pass (0.17–1.43%), eight running | Eight on fixed and rigid cells meet the limits (0.17–1.96%), four on deforming cells have no result. Figure redrawn. The gate stays open | `benchmarks/m2/deforming-ladder` |
| Orders of the kinematic transport F01 | 2.63–2.97 | 2.48–2.97. The rigid families were left out | `low-dissipation-point-v1/f01-qualification.json` |
| Bodies in the larger planar encounters | 2×10⁵ per galaxy, 4×10⁵ in total | 10⁵ per galaxy, 2×10⁵ in total (twice that for the largest run) | `isolated-merger.rs` |
| Halves of the longer window of disc run A | 0.108 and 0.103 | 0.105 and 0.101, by the definition of the check (mean stress over mean pressure). The old values averaged the ratio itself. Also corrected in the result page | `gravitoturbulence/rows/a-long.tsv.gz` |
| Knowledge graph and timeline figures | Pictures of 12 December (74 works) under captions of 16 December (79 works) | Pictures of 16 December | commit `9fdd66e0` |
| Caption of the thread scaling figure (§4) | Described MPI weak scaling | Describes the panels shown: threads, and four cores divided between ranks and threads | the figure |
| Moving-mesh MHD in AREPO (§1) | Called constrained transport | Source terms (Pakmor & Springel 2013). Constrained transport is by Mocz et al. | the cited papers |

**Out of date**: the finer merger is complete and no longer a next step. The parallel milestone is closed with the limit that every rank stores the whole
mesh. The boxes with gas are on the main branch. Validation also runs on Slurm clusters, not only on REANA.

**New**: rows for the merger, the bars and the disc in the status table; the speed of the galaxy and of the 128³ gas box on several nodes
(`benchmarks/galaxy/node-scaling`, `benchmarks/cosmology/gas-box-nodes`); the still of the finished merger film with both resolutions
(`scripts/films/merger.py`); the still of the wide bar film with the share of each orbit type (`benchmarks/galaxy/bar/wide.py`); the milestone count of 25 December.

**Shorter or moved**

- §1: a reading guide replaces the list of contributions. The findings are nine short items.
- §4 starts with the runs on several nodes. The small tests follow.
- §6: the account of single jobs is shorter.
- §9 no longer repeats the acknowledgements.
- §§10–11 no longer repeat all results. The limitations are a list, and six conclusions remain.
- The provenance table ran off its page and now breaks across pages. Figures stand closer to their text, and every figure is cited.

**Symbols**: one velocity and one clock for the expanding box in §2 and §5; separate letters for quantities that shared one; α, β and ε defined
where they change meaning.

No limit or verdict changed.

# CHANGES — version 16, 25 December 2026

**New**: §7 describes the black hole model, its tests and three pairs of barred galaxies with and without a black hole. There is a still from the film and a figure with
the strength, the pattern speed and the types of the orbits. By the rule fixed beforehand, the black hole makes the bar stronger and slower and puts more stars on orbits along it.
Source: `benchmarks/galaxy/bar`, drawn by `figures/make_bar.py`.

**Changed to match**: findings, conclusions, provenance and the two-page overview.

# CHANGES — version 15, 25 December 2026

**New**: §7 compares the merger of two galaxies with a run of four times as many cells and particles, with one figure. The orbit and the total
mass of new stars agree. The starburst has not converged: it is 22% higher and shorter in the finer run. Source: `benchmarks/galaxy/merger-3d`,
drawn by `figures/make_finer_merger.py`.

**Corrected**: the surname Rendon Restrepo in the references.

**Changed to match**: conclusions, provenance and the two-page overview.

# CHANGES — version 14, 25 December 2026

**New**: §8, a box in a cooling disc of gas and dust. It gives the equations of the shearing box, the cooling, the gravity of a
layer and the dust, the tests with known solutions, and three runs with two figures. The balance of stress and cooling failed in the first window of
runs A and C and passes in the longer one. The finer run B is not finished. Source: `benchmarks/discs/gravitoturbulence`, drawn by `figures/make_disc.py`.

**Corrected**: the introduction still called the merger of two galaxies unfinished.

**Changed to match**: abstract, findings, conclusions, provenance and the two-page overview.

# CHANGES — version 13, 25 December 2026

**New**: a section on computing time (about 82,600 core-hours from 3 November through 24 December 2026) with a table, and a figure with
computing time and tokens per day. Source: `data/compute-hours.csv` and `data/token-usage.csv`, drawn by `figures/make_usage.py`.

# CHANGES — version 12, 25 December 2026

**New**: the merger of two star-forming galaxies is complete (2.5 Gyr). §7 gives the final numbers, and two figures were redrawn. The
burst peaks at 13.8 solar masses per year, 8.8 times two isolated galaxies. Source: `benchmarks/galaxy/merger-3d`.

**Corrected**: version 11 gave a peak of 4.7. It was written while the centres were still merging.

**Changed to match**: abstract, status table, the conclusion on star-forming galaxies and the two-page overview.

# CHANGES — version 11, 25 December 2026

**New**: the section on AI-assisted development counts the tokens that Codex and Claude Code processed for the project from 3 November through 24 December 2026:
18,681,793,879 in 107,214 responses. Source: `data/token-usage.csv`, made by `data/token_usage.py`, which reads only the usage
counters of the session logs. The same script reproduces the Codex count published on 20 December (15,435,341,693).

**Corrected**: the workflow figure named Hermes as the coding agent. The session logs of this project are from Codex and Claude Code. The
limits of the attribution now say for how many responses the model is known.

# CHANGES — version 10, 25 December 2026

**New**: §5.1 shows the 128³ dark matter box down to redshift 0, with its power spectrum, the growth of its largest waves and its
halos against Sheth & Tormen (1999). The largest waves end 25% below linear growth, which the text says. Source: pull request 403.

**Changed to match**: abstract, findings, status table, discussion, conclusion 5, provenance and the two-page overview. The second
solver is now called the older solver of the project, since it is not an independent code.

# CHANGES — version 8, 24 December 2026

**New**: §4.5 shows how the box is divided along the Peano–Hilbert curve, with a three-dimensional figure for eight processes and a
comparison of the work with equal volumes and equal numbers of particles. Source: `benchmarks/cosmology/treepm/owner-map`.

# CHANGES — version 7, 24 December 2026

**New**: §5.2, gas and dark matter on a moving mesh in three dimensions. It gives the equations, the tests with known
solutions, including two failed versions, and the 32³ box to redshift 0, with two figures and one table. The code is in pull request 406.

**Changed to match**: abstract, findings, status table, limitations, next steps, conclusion 5, provenance and the two-page
summary. They said that such a box did not exist yet. The abstract lost a few words elsewhere to stay below 250.

**Unchanged**: all other results. The planar run and the fixed-grid control stay.

# CHANGES — version 6, 24 December 2026

Version 6 adds the results of 19–24 December and corrects two errors of version 5.

**Corrected**

- §3.1 called a failed boost pair a "3D configuration" at 256³. It is a 2.5D wave at N = 256 with the
  intermediate profile `bulk-frame-signal-v1`. The accepted profile passes all 32 pairs.
- §1.2 said that the 25 Mpc/h box reached z = 0. It had reached z = 0.19. The box is now removed.

**New**

- §3.4: the twelve families of oblique waves, the strong wave with its failed divergence limit, and the
  failed gauge check. They replace the text on the 8³ campaign.
- §3.6: gravitational waves with refinement and individual clocks, and the magnetorotational wave.
- §4.5 and §4.6: dark matter divided among the ranks, and measurements on one to eight nodes.
- §7: three-dimensional galaxies with cooling, star formation and feedback, including the wrong first
  result. The finer galaxy and the encounter were still running. The code is in pull request 396.
- §8.3: that wrong result as an example of what registered limits miss.
- Nine figures, three tables and five references. The status and provenance tables have new rows.

- §5: the 128³ dark matter box to z = 1, and dark matter next to gas on the moving mesh of the planar run.

**Removed at the author's request**: the ΛCDM boxes with gas at 32³ (100 and 50 Mpc/h) and 64³ (50 and 25 Mpc/h), with
their six figures and the section on their movies. Their gas used a fixed grid and not a moving mesh. The
Orszag–Tang refinement picture went too, because its fluxes were evolved on a fixed grid. The 8³ control stays without its
figure and is labelled as a fixed grid.

**Rewritten**: abstract, findings 5–7 and 10, limitations, conclusions and next steps. The internal cap of 55
pages no longer holds. The paper has 57.

**Unchanged**: the older equations and measurements, and both `[TODO]` items for the author.

# CHANGES — finalization pass to paper/final (v4 draft → v5, plain article format)

Baseline: `openmhd-rs-paper/main.tex` + `sections/` (18 Dec 2026, v4). Target: `paper/final/`.
All edits below were made only inside `paper/final/`; the original draft and data are untouched.
No equations were changed; no reported measurement was changed (one wording alignment, C8).
No bibliography entries were added or removed (92 cited keys before and after).

| # | Section | Before (v4) | After (v5, paper/final) | Reason |
|---|---|---|---|---|
| C1 | Abstract (front matter) | 430-word structured abstract with bold run-ins `\textbf{Context.}` … `\textbf{Scope.}` and a `\citet{springel2026moving}` citation | Single-paragraph 241-word abstract (247 tokens in rendered PDF), no citation commands; same claims and numbers (214/58, 252, 2.57, 7.66→0.216%, 2.63–2.97, 36, 4.09×, 14.5–36.2%, 87.5%, 125.46→26.09 s, 4.4×10⁻¹⁵, 1.82×10⁻¹⁶, 32³/64³, 96 ranks, 10 Gyr) | Self-imposed abstract cap ≤ 250 words, single paragraph, no references (issue R4) |
| C2 | Front matter, after abstract | No keywords | Added `Key words: magnetohydrodynamics (MHD) -- methods: numerical -- methods: data analysis -- galaxies: interactions -- software: development` | Standard astronomy front matter; optional in article format (issues R3, R14) |
| C3 | Title page, author footnote | `Coauthors to be confirmed.` | `Coauthors to be confirmed; [TODO: confirm the final author list and contributions before submission.]` | No coauthors invented; submission needs final list (issue R1) |
| C4 | Title page, date line | `Working manuscript --- 18 December 2026 (revised edition, v3)` | `Manuscript draft --- 19 December 2026 (v5)` | Version/date bookkeeping, no journal label (issues R3, R10) |
| C5 | Front matter | `\tableofcontents` present (2 pages) | Table of contents removed | Not needed in a plain article manuscript; reduces length (issue R11) |
| C6 | Back matter | No conflict-of-interest statement | Added `Conflict of Interest` section: "The author declares no conflict of interest." | Standard statement; kept from the earlier pass (issue R12) |
| C7 | Back matter, section heading | `\section*{Data and software availability}` (+ matching `\addcontentsline`) | `\section*{Data Availability}` (+ matching `\addcontentsline`); body text unchanged | Standard "Data Availability" naming (issue R12) |
| C8 | Abstract; §1.2 finding 7; Table 5 (gates); Figure 16 caption (§5.1); §9 conclusion 4 | Summary phrase "better than $1.8\times10^{-16}$" (and `<1.8×10⁻¹⁶` in Table 5) | "at or below $1.82\times10^{-16}$" (`\le1.82\times10^{-16}` in Table 5) | Consistency with the measured maximum 1.82×10⁻¹⁶ quoted in §5.1; the measured value is unchanged (issue R6) |
| C9 | Acknowledgements | Funding sentence ended "…ErUM-Data initiative and the ErUM-Data-Hub." | Inserted `[TODO: insert the BMFTR grant number and the ErUM-Data-Hub project reference before submission]` after that sentence | No grant number available/verified for PhysicsLLM; not invented (issue R5) |
| C10 | Build / metadata files | article-class v4 build only | Added `verify_checks.py`; `journal_template/` holds the unused official `rasti.cls`/`rasti.bst` copy with a README | Reproducible checks; leftover reference material only (issue R13) |
| C11 | Document class / target framing | `article` 11pt (v4); previous pass had targeted a journal class | `article` 11pt, plain publisher-neutral format; header comment describes generic article constraints only; the class-file conversion attempt (which failed upstream under TeX Live 2023) is dropped | User asked for a simple article format (issue R3) |
| C12 | Start of `main.tex` (comment block) | Comment block said "prepared for submission to RAS Techniques and Instruments (RASTI) … RASTI content conventions" | Comment block now reads "Final manuscript in plain LaTeX article format (11pt, a4paper) …" with the self-imposed constraints listed | Same as C11 (issue R3) |

| C13 | §5 Cosmological experiments, opening paragraph | Section went straight into §5.1 (no statement of scope or resolution) | Added a bold "Scope and resolution caveat" paragraph: the box runs are low-resolution demonstrations (cell width = softening length: 1.56 / 0.78 Mpc/h at 32³/64³ in 50 Mpc/h; 96³/192³ PM; 453 / 701 steps to z=0; no convergence study; smoothed display maps) and support no quantitative clustering statement; references the matched-box gravity failures in §3.6 | Author's assessment (19 Dec) that the box simulations are under-resolved in smoothing and evolution (issue R2) |
| C14 | §5.1 first sentence; §5.2 first sentence | "Before any realistic initial condition ..."; "The first realistic pilot used the fixed comoving grid with 32³ gas cells ..." | "Before any cosmological initial condition ..."; "The first box pilot used the fixed comoving grid with 32³ gas cells ..." | "realistic" overstated what the low-resolution boxes show (issue R2) |
| C15 | Figure 21 caption (§5.4, 25 Mpc/h snapshot) | "The higher resolution in physical units resolves smaller filaments and nodes than the 50 Mpc/h boxes." | "Its cell width (0.39 Mpc/h) is half that of the 64³ 50 Mpc/h box; the resolution caveat stated at the start of this section applies equally." | Removes a resolution overclaim (issue R2) |
| C16 | §5.6 item (iv) | "32³ truncates most of the linear variance of a ΛCDM field: phases and morphology are meaningful, the amount of small-scale structure is not." | "the boxes are under-resolved: ... at 32³ and 64³ the cell width equals the softening length, and neither the growth amplitude nor the amount of small-scale structure is converged; the panels illustrate the pipeline and morphology only." | States that 64³ is under-resolved too, and that growth amplitude is not converged (issue R2) |
| C17 | §8 limitation (iii); §9 conclusion 4; §1.2 finding 7; §1.1 bullet 3; abstract | Claimed "production-capable at 64³", "ΛCDM boxes reach z=0"; no resolution caveat in the summaries | §8 adds one sentence on under-resolution (softening = cell width, no convergence test, smoothed maps, no cosmological result claimed); §9 item 4 heading now "conservative and runs at 64³" plus one caveat sentence; §1.2 finding 7 and §1.1 carry "low-resolution ... demonstrations, not converged cosmological results"; abstract says "low-resolution 32³ and 64³ ΛCDM boxes" | Same as C13; applied consistently to every summary that quoted the box runs (issue R2) |

## Not changed (deliberate)

- Equations (62 numbered), figures (27), tables (11), algorithm floats (4).
- All reported measurements, scopes, limitation statements and `[TODO]`-free claims.
- `references.bib`, `references_kg.bib`, `kg_keys.json`, `figures/` (identical copies).
- Section prose, including the "Principal findings" list (§1.2) and the six numbered
  conclusions (§9), save the boundary phrase in C8 and the scope/caveat wording in C13–C17.

## Verification after changes

`python verify_checks.py` (inside `paper/final/`): 0 LaTeX errors, 0 undefined
references/citations, 0 overfull boxes, 54 pages (cap 55), abstract 241 source words,
128 labels / 70 refs / 0 missing, 92 citations / 92 bibitems / 0 missing.
