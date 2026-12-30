# Raw outputs outside Git

The roadmap runs since 26 December 2026 wrote 493 raw text and binary
outputs larger than 100 kB, 1,229 MB in total. They are attached to the
[release](https://github.com/arm2arm/openmhd-rs-/releases/tag/roadmap-evidence-2026-12-27)
instead of being stored in Git. Code, result tables, plots, receipts and
smaller outputs are in the repository.

From the repository root, download all of them or only one folder:

```sh
python3 benchmarks/raw_outputs.py fetch
python3 benchmarks/raw_outputs.py fetch benchmarks/discs/sheet-cooled
python3 benchmarks/raw_outputs.py check
```

Files go back to the paths that the scripts and result pages use. The
[list](raw-outputs.json) gives the size and SHA-256 of every file and
archive. The tool checks both before writing, and never replaces a file with
other content. Only Python 3 is needed.

**Fetch the outputs before you run a replay that reads them.** That includes
[the verifier](roadmap-20261227/verify.py) and
[the recent replay](roadmap-20261227/replay_recent.py). Without them these
programs stop at the first missing file. The table replay that runs for every
pull request does not need them.

| Archive | Files | MB |
| --- | ---: | ---: |
| [`raw-cosmology-coupled-box.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-cosmology-coupled-box.tar) | 100 | 208.6 |
| [`raw-cosmology-magnetic-expansion.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-cosmology-magnetic-expansion.tar) | 20 | 32.5 |
| [`raw-cosmology-nonlinear-clock.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-cosmology-nonlinear-clock.tar) | 2 | 1.6 |
| [`raw-cosmology-strain-sheet.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-cosmology-strain-sheet.tar) | 11 | 73.6 |
| [`raw-cosmology-strain-velocity.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-cosmology-strain-velocity.tar) | 7 | 4.2 |
| [`raw-cosmology-volume-expansion.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-cosmology-volume-expansion.tar) | 14 | 3.8 |
| [`raw-discs-dust-flux.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-discs-dust-flux.tar) | 6 | 1.0 |
| [`raw-discs-sheet-balance.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-discs-sheet-balance.tar) | 27 | 16.7 |
| [`raw-discs-sheet-cooled.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-discs-sheet-cooled.tar) | 30 | 12.6 |
| [`raw-discs-sheet-onset.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-discs-sheet-onset.tar) | 120 | 282.4 |
| [`raw-discs-sheet-turbulence.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-discs-sheet-turbulence.tar) | 12 | 6.5 |
| [`raw-discs-square-12.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-discs-square-12.tar) | 12 | 49.9 |
| [`raw-discs-square-18.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-discs-square-18.tar) | 13 | 89.2 |
| [`raw-discs-square-6.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-discs-square-6.tar) | 12 | 24.3 |
| [`raw-gravity-blob-surface.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-gravity-blob-surface.tar) | 6 | 21.4 |
| [`raw-gravity-collapse-radial.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-gravity-collapse-radial.tar) | 50 | 51.0 |
| [`raw-m2-c03.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-m2-c03.tar) | 10 | 15.2 |
| [`raw-m2-inclined-tube-induction-512.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-m2-inclined-tube-induction-512.tar) | 6 | 4.4 |
| [`raw-m2-inclined-tube.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-m2-inclined-tube.tar) | 30 | 328.8 |
| [`raw-m4-adaptation.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-m4-adaptation.tar) | 3 | 1.7 |
| [`raw-reference-c1-nonlinear-clock.tar`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/raw-reference-c1-nonlinear-clock.tar) | 2 | 0.3 |

## Commit names

Leaving the files out changed the names of the 479 commits on that branch.
Their messages, dates and other files are the same. Four original names
appear in the run records:

| Name in the records | Commit in this repository |
| --- | --- |
| `b618ec963189` | `e394be653c90` |
| `bde164496658` | `dcb4e23f54ee` |
| `be302b8fad62` | `706060127eb1` |
| `be8059b30b3d` | `75d19243e8da` |

[`commit-map.txt`](https://github.com/arm2arm/openmhd-rs-/releases/download/roadmap-evidence-2026-12-27/commit-map.txt) lists all 479.
