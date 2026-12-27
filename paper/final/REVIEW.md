# Review of version 25, 27 December 2026

The GADGET-4 comparison replaces item R8 on the matched box. The version 5 review
below keeps its original wording. Three points stay open for this comparison: the
softening runs over the full history, the differences in halo membership, for
which no limit was registered, and any comparison with gas or more particles.

Before submission the authors must still supply the author list and contributions,
the BMFTR grant number, the ErUM-Data-Hub reference and a target journal. At 88 pages
the draft probably needs shortening. The build and number checks are not peer review.

# Review of version 24, 27 December 2026

Table 16 uses the same slab definition for two matched pairs. The
100–500 Myr window was added after the initial expansion was evident.
The original full interval remains the primary measurement. Sampling,
the random realisation and the force scale change together. Tracking
individual trajectories and repeating the pairs with independent starts
remain open. Neither pair establishes escape or numerical convergence.

The [fivefold archive](../../benchmarks/galaxy/stellar-winds/fivefold/README.md)
includes a separate direct-light movie. The revised populations, scattering
and camera measurements in §7.8 still refer to the original pair.
The editorial and scientific limitations below continue to apply.

# Review of version 23, 27 December 2026

The fivefold repeat is registered separately. All wind and light results
here describe the original matched pair. The thickness of the measurement
layers limits the flow estimate. The two feedback cases also differ in
their thermal regulation. No escape measurement follows from this comparison.

The Hubble integration checks, the remaining Johnson absolute offset, the
incomplete nebular energy budget and the 250 pc packet maps are documented
in §7.8. The comparison with a nearby spiral is an aperture measurement.
Independent transfer validation, other spirals and convergence in spatial
and wavelength resolution remain open. No source control in §5.5 qualifies
a resolved cosmological galaxy. Version 22 supersedes the older note below
about the unfinished fine gas disc. The roadmap inventory remains dated.

The author list, contributions, grant number and journal format still
need author review. These build and measurement checks do not constitute
scientific peer review.

# Review of version 20, 26 December 2026

The new figures in §8 use a schematic and two saved states from the original
unmagnetised runs. The geometry checks test those renderings. They do not
establish convergence of the dust thickness. The width and energy failures remain.

The 128³ gas box and the finer pair of barred galaxies are in version 18.
Version 19 adds the full oblique wave matrix, magnetic timings and the dust-layer study.
The high-resolution gas-only disc (B) is still running. Its resolution comparison
remains open. The development statistics describe the dated 16 December catalogue.

Before submission the authors must confirm the author list and contributions and
supply the BMFTR grant number and ErUM-Data-Hub reference. The manuscript uses
a plain article layout. The checks in [README.md](README.md) cover the build,
cross-references and selected quoted numbers. They do not constitute scientific peer review.

## Earlier reviews

# REVIEW — version 17, 25 December 2026

Open points before submission:

| Point | Who |
| --- | --- |
| Author list and contributions (title page) | Author |
| BMFTR grant number and ErUM-Data-Hub reference (acknowledgements) | Author |
| Oblique waves at 64³ on deforming cells | When the runs end |
| Box with gas and dark matter at 128³, disc run B, finer pair of barred galaxies | When the runs end |
| The development statistics of §9 still describe 16 December | Next refresh of the knowledge graph |

New numbers were taken from the result pages listed in Appendix A, and the galaxy numbers from the
run histories with `summary.py`. The review of version 5 follows unchanged.

# REVIEW — final manuscript (paper/final)

Review date: 2026-12-19. Scope: finalization pass from the v4 draft
(`openmhd-rs-paper/`, untouched) into `paper/final/` (all edits live here).
Original draft, data files, figures and bibliography files are unchanged; no bibliography
entry was added or removed (`main.bbl` has the same 92 entries as the v4 build).

## 1. Format decision and constraint set

**Format: plain LaTeX `article` class** (11pt, a4paper), publisher-neutral, suitable as an
arXiv preprint or for later re-formatting to a journal class. Per the user's decision the
earlier RAS Techniques and Instruments (RASTI) targeting was dropped; no journal-specific
class or content requirements are assumed. A previously fetched copy of the journal class
remains, unused, in `journal_template/` for reference only.

No publisher is chosen at this stage. When one is chosen, the only expected work is a class
swap (content requirements — abstract length, keywords, statements — are already satisfied
in a plain-format way).

**Constraints applied in this pass** (bracketed placeholders resolved as stated):

| Constraint | Value used | Result |
|---|---|---|
| Abstract word limit | ≤ 250 words (self-imposed, held from the earlier RASTI pass) | **240 words** by LaTeX-source count; **245 tokens** by rendered-PDF text count (math tokens counted); one paragraph; no `\cite` command in the abstract |
| PDF page limit | **N = 55 pages** (internal cap; no publisher page limit applied) | **54 pages** (main text through Data Availability: pp. 1–38; Appendix A–E and References: pp. 38–54) |
| Build | no LaTeX errors | 0 errors (`main.log`), 0 undefined references/citations, 0 overfull hboxes |
| References | all figure/table/citation references resolve | 128 labels, 71 `\ref` uses, 0 unresolved; 92 cited keys, 92 `\bibitem`s, 0 unresolved |
| Numbers | text agrees with tables/figures | see §3 |
| Bibliography | no bib entries added | 92 cited keys before and after (`references.bib`, `references_kg.bib` copies unchanged) |

## 2. Major issues ranked by importance (fixed / open)

| # | Severity | Issue | Status | Resolution / next action |
|---|---|---|---|---|
| R1 | High | Author list and contributions are not final ("Coauthors to be confirmed"). | **OPEN (needs author)** | `[TODO: confirm the final author list and contributions before submission.]` placed in the title footnote. No coauthors invented. |
| R3 | High | Manuscript was framed and formatted for a specific journal (RASTI) in the previous pass; the user asked for a plain article format instead. | **Fixed** | Header comment, date line and format notes in `main.tex` re-worded to a generic article format; date line now "Manuscript draft — 19 December 2026 (v5)". The RASTI class files were moved out of the build path into `journal_template/` (unused; optional to delete). Content kept: 240-word single-paragraph abstract (still ≤ 250), Key words line, Conflict of Interest, Data Availability. |
| R4 | High | Abstract exceeded the 250-word cap in v4: 430 words, structured with `\textbf{Context.}`–`\textbf{Scope.}` blocks and a `\citet` citation. | **Fixed** | Rewritten to a single 240-word paragraph with no citation command; all numbers retained (214/58; 252; 2.57; 7.66→0.216; 2.63–2.97; 36; 4.09×; 14.5–36.2%; 87.5%; 125.46→26.09 s; 4.4×10⁻¹⁵; 1.82×10⁻¹⁶; 96 ranks; 10 Gyr). Section: abstract (front matter). |
| R5 | Medium | Funding acknowledgement has no grant number / project ID. The workspace records a BMFTR number only for the separate QC4ErUM project (05D25PH1), which is not PhysicsLLM; using it would be wrong. | **OPEN (needs author)** | Sentence names the PhysicsLLM project, BMFTR, ErUM-Data initiative and ErUM-Data-Hub; `[TODO: insert the BMFTR grant number and the ErUM-Data-Hub project reference before submission]` added. No grant number invented. |
| R6 | Medium | One numeric boundary claim in v4 disagreed with the measured value: the text reports a maximum cross-layout difference of 1.82×10⁻¹⁶ (§5.1), but five summaries said "better than 1.8×10⁻¹⁶" (false for 1.82×10⁻¹⁶). | **Fixed** | Aligned the five summaries to "at or below 1.82×10⁻¹⁶" (abstract; §1.2 finding 7; Table 5; Figure 16 caption; §9 conclusion 4). The measured value itself (1.82×10⁻¹⁶) is unchanged. |
| R7 | Medium | The 64³ 25 Mpc/h ΛCDM run was incomplete at the stated snapshot: 34 of 36 epochs written (snapshot 33, z = 0.190; 18 Dec 2026 23:42 UTC). Fetching newer state would need new data. | **OPEN (needs new data — STOPPED)** | Text states the state at the stated time and calls it "run in progress". Not updated; no number changed (see §4). |
| R8 | Medium | Open scientific gates remain: 3D oblique-wave accuracy (68.8% error at 8³), matched-box gravity (6/12 bands, 1/12 timestep at 64³), F01 strict gate, distributed accepted state. | **OPEN (needs new experiments — STOPPED)** | Reported honestly in the draft and in Table 5; no claim altered. Closing them is new work, outside this pass. |
| R9 | Medium | Page budget: 54 pages total (38 main text + 16 appendix/references); no publisher limit applied. | **OPEN (editorial)** | Internal cap N = 55 met. Editorial option: move Appendix E (literature catalogue, ~8 pp) to online supplementary material; not required and not done. |
| R10 | Low | Title-page date/version text was stale ("revised edition, v3") and then carried a journal label. | **Fixed** | Now "Manuscript draft — 19 December 2026 (v5)". |
| R11 | Low | A table of contents was present (v4) and is unnecessary for a plain article manuscript. | **Fixed** | `\tableofcontents` removed. Section numbering and all `\ref`s unaffected (0 unresolved). |
| R12 | Low | Back-matter statements (Key words, Conflict of Interest, Data Availability) are journal-style extras in a plain article. | **Kept deliberately** | They are short, standard in astronomy preprints, and required by most target journals if one is chosen later. The `\addcontentsline` lines from the older TOC build are harmless (an unused `.toc` file). |
| R13 | Low | `journal_template/` holds the unused official `rasti.cls`/`rasti.bst` copy from the earlier targeting pass. | **OPEN (editorial)** | Not referenced by the build; delete before submission if you want a clean directory. |
| R14 | Low | Keywords chosen ad hoc (RAS keyword taxonomy not available). | **OPEN (author check)** | Five generic keywords supplied; optional in article format; the author may replace them at submission. |

## 3. Checks performed (evidence)

Commands (all inside `paper/final/`):

```
latexmk -g -pdf -interaction=nonstopmode -halt-on-error main.tex   # exit 0
python verify_checks.py
```

`verify_checks.py` output summary (2026-12-19):

| Check | Result |
|---|---|
| LaTeX errors (`!` lines in `main.log`) | 0 |
| Undefined citations/references | 0 |
| Overfull `\hbox` | 0 |
| Pages | 54 (cap 55) |
| Abstract words (LaTeX source, markup stripped) | 241 (≤ 250) |
| Citation commands in abstract | none |
| Labels defined / `\ref`-type uses / missing | 128 / 71 / 0 |
| Cited keys / bibliography items / missing | 92 / 92 / 0 |

Numeric consistency checks (text ↔ tables/figures):

| Claim | Text | Table / figure | Agree |
|---|---|---|---|
| M1 reference scale | 214 cases, 58 checks, 238 identities, 99 boost pairs | Table 2, Table 5 | yes |
| 3D geometry oracle | 252 comparisons, 512 cells, 4 063 faces | Table 5 | yes |
| Helix refinement | 7.66% (8³) → 1.03% (16³) → 0.216% (32³), order 2.57 | Table 3 (`7.65559% / 1.03379% / 0.215881%`), Fig. 9, caption | yes (rounded) |
| F01 qualification | 24 families, 72 endpoints, orders 2.63–2.97, 32³ errors 0.286–0.563% | Table 4 (fixed 0.559–0.563, rigid 0.544–0.545, deforming 0.286–0.400) | yes (range union) |
| MPI/Rayon | 36 trials, 4.09× at 16³, weak efficiency 14.5–36.2% | Fig. 15 caption; §4 text | yes |
| Restart | median 125.46 s (8 ranks) → 26.09 s (96 ranks) | §4 text (no table) | yes |
| Ownership | cell-face storage 7.37 → 0.92 MB, saved 87.5% | Table 6 | yes |
| Coupled 8³ box | 4.4×10⁻¹⁵ mass, 1.82×10⁻¹⁶ cross-layout | §5.1 text, Fig. 16 caption | yes (fixed under R6) |
| Adaptive 2D run | 4 096 → 4 918 cells; 820 / 982 / 1 091 steps | Table 7 | yes |
| Entropy of growth record | 2 657 commits, 138 694 lines, 79 works, 42 components | Table 8 | yes |
| Development checklist | 7/7, 9/9, 34/39, 15/16, 11/15, 4/6, 0/10, 0/10, 4/10, 12/17, 0/2 | Table 10 | yes |

Cross-references: 27 figures, 11 tables, 4 algorithm floats, 62 numbered equations (checked in
the rendered PDF). A full enumeration of every decimal number quoted in the prose is given by
`verify_checks.py`; the curated claim set above is the subset that is also tabulated. Numbers
quoted only in the prose (e.g. run parameters, time-splits) were left untouched.

## 4. Boundary flags — values and equations NOT changed

- **Equations**: not edited (62 numbered equations as in v4).
- **Reported numbers**: not edited, with one exception that was a consistency phrasing fix,
  not a data change: "better than 1.8×10⁻¹⁶" → "at or below 1.82×10⁻¹⁶" (R6), because the
  source measurement quoted in §5.1 is 1.82×10⁻¹⁶.
- **`[TODO: ...]` markers** (2, intentional, no invented data):
  1. title footnote: `[TODO: confirm the final author list and contributions before submission.]`
  2. Acknowledgements: `[TODO: insert the BMFTR grant number and the ErUM-Data-Hub project reference before submission]`
- **Cosmological box claims**: no reported number and no figure was changed; only scope wording was
  added/softened in five places (R2) to reflect the author's assessment that the box runs are not
  converged and support no clustering statement.
- **Newer 25 Mpc/h state**: the workspace watcher directory
  (`openmhd-lcdm-25mpc-64/watcher/`) gained files after the manuscript snapshot time. Per the
  boundary ("don't edit the data"; "stop when new data is required") the text remains at the
  stated 18 Dec 23:42 UTC snapshot (snapshot 33 of 36, z=0.190). Updating this is a data-driven
  decision for the author, not a text fix.

## 5. Files in paper/final

- `main.tex` (v5, plain `article` class), `sections/*.tex`, `figures/` (same 30 assets as
  v4), `references.bib`, `references_kg.bib`, `kg_keys.json`.
- `main.pdf` (54 pp., built here), `build.log`, `main.log`, auxiliary files.
- `verify_checks.py` (reproducible verification script, see §3).
- `journal_template/` — unused copy of the official `rasti.cls`, `rasti.bst` + README (R13);
  not required by this build.
- `REVIEW.md` (this file), `CHANGES.md`.
