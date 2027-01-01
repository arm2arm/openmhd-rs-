# C2 carried-field run ledger

1 January 2027, Europe/Berlin (CET). Newton pilot, [account redacted], one
node and one task per job. Queue and available CPU checks before
submissions found no duplicate C2 boxes. The two pilot nodes each
had 48 cores. Independent work used spare cores, with no MPI or
nested BLAS/OpenMP threads. Caps are Slurm wall time in minutes.
Costs use Slurm RunTime times allocated CPUs, inclusive of setup
and failed jobs. Accounting storage was disabled. The times were
read from scontrol during the session.

| Job | Work | CPUs | GiB | Cap | Seconds | Core seconds |
|---:|---|---:|---:|---:|---:|---:|
| 8156 | Setup, failed before log creation | 1 | 2 | 3 | 2 | 2 |
| 8157 | Compute mount probe | 1 | 0.5 | 1 | 3 | 3 |
| 8158 | Verify input and install analysis wheels | 1 | 2 | 3 | 9 | 9 |
| 8159 | Archive diagnostic stopped at output time check | 4 | 8 | 8 | 6 | 24 |
| 8160 | Complete archive diagnostic | 4 | 8 | 8 | 15 | 60 |
| 8161 | Format and offline dependency preflight | 2 | 4 | 3 | 8 | 16 |
| 8162 | Release binary and test executables | 16 | 32 | 12 | 244 | 3904 |
| 8163 | Original verdicts and malformed inputs | 1 | 2 | 2 | 2 | 2 |
| 8164 | Package Clippy, warnings denied | 8 | 16 | 6 | 16 | 128 |
| 8165 | [Five paired release controls](waves.txt) | 32 | 32 | 15 | 303 | 9696 |
| 8166 | Affine and smooth curl | 4 | 4 | 2 | 1 | 4 |
| 8167 | Static native replay including build | 8 | 12 | 5 | 16 | 128 |
| 8168 | Trial 32³, pressure guard, exit 1 | 48 | 48 | 35 | 379 | 18192 |
| 8169 | Nine trial and 13 original snapshots | 4 | 8 | 8 | 24 | 96 |
| 8170 | Initial bytes, restart pair and historical verdicts | 1 | 2 | 2 | 5 | 5 |
| 8171 | Patch comparison and archive replay | 1 | 2 | 2 | 4 | 4 |

The first setup used an archive mount absent on pilot nodes. Job 8157
identified the shared pilot volume. Only copies were used there.
Job 8159 stopped at the second AREPO snapshot. The initial reader
wrongly assumed absolute epoch agreement to 1e-4. The AREPO log
records quantization on its time grid. Commit a8890a2e6 checks within
its configured log step 0.005 and records both times. This corrects
a reader assumption before any candidate evaluation. No physical
limit or reference changed. The first format check identified style
differences and the second passed after formatting on Newton.

The formatted build tree of job 8162 was staged from
ed6b15a5354de0ca274d77a276a18ff516928c70, then formatted in job 8161.
The formatted source is committed at
2b2b74b8087cd685b87c49c2ffe336d149a3d725 on main base
25c466285035d64c9b2282d6bdf58d132b077ba0. Binary SHA-256
`008d680354d8a4081f478f0a665a1522caa16afe46e095768ef0e1565656655c`.
Original failures replayed with
932b164e01c9948f49959abbc5447eebeda465c1. The setup, formatting,
lint, replay and affine jobs were expected to take under a minute each.
The 32³ diagnostic and evolution estimates were recorded in
[DIAGNOSTICS.md](DIAGNOSTICS.md), [REFIT.md](REFIT.md) and
[CANDIDATE.md](CANDIDATE.md).

## Coarse launch decision

At 12:59 CET the five release controls passed, as did the
[affine and smooth test](affine.txt). The controls were run directly
from the executables printed by Cargo. The wave log lists historical
then local results. Cumulative cost before the evolution is 13,976
core seconds (3.882 allocated core hours). The shared-clock solver
uses a single 48-thread team. Use 48 GiB and a 35-minute cap,
estimated 12–20 minutes from launch. The fixed-A result in the third
bin is a reason for caution in applying the admission rule.

At 12:59 CET origin/main remained 25c466285035d64c9b2282d6bdf58d132b077ba0
and PR 574 was unmerged with its workspace test still running.
Freeze the above tested executable for the trial. A later branch
integration cannot retroactively qualify that source.

## Stop

Job 8168 ran from 13:00:22 to 13:06:41 CET. Job 8169 was expected
to take under a minute from 8160 and the two small audits a few
seconds each. The total including all failures is 32,273 allocated
core seconds, **8.965 core hours**. There is no outstanding job.
No fine run was submitted. No full workspace test was run for
this bounded package experiment.

The evolution was admitted at 424595680247af09799fe370f7e0f4d52576f635.
The partial reader is at 9c7b8a41c and the initial audit at 9c804c5d3.
After the unsuccessful run, 77d4629dc retained the failed source and
tests as a patch against the original base and restored the solver.
PR 574 landed on main as fb9f8e036cbe49faf24d5a9dc1de7af5d99ba7f7
after the trial. Local merge 2f3385d6a5bc464819afc2109ead302e3830ecdf
integrated that main with both UTC histories. Its changes include
the magnetic driver, fits, checkpoint and MPI paths. The original
protocol, field, frozen and table readers and reference rows were
unchanged. The final [audit](audit.txt) on
b747c8c5fb03e8b74ac6694b58e5b53d6bc46484 checked the replay after
integration. No candidate evolution used the later MPI code.
