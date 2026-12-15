# Compact Lloyd prediction on two nodes

15 December 2026 UTC · [Plan](../../geometry/opening/COMPACT.md) · [Measured times and bytes](../../../../../../tests/reference/m3_compact_lloyd/0f57653762/slurm-summary.json) · [Build receipts](../../../../../../tests/reference/m3_compact_lloyd/0f57653762/checks.json)

The optional `--potential --sync-rows --compact-lloyd` route
reduced prediction traffic by **45.21%** on the 64-cell irregular
gas fixture. Total nonlocal receive bytes fell by **7.57%**. All
16 scientific ticks and the final native image matched serial.
A two-rank checkpoint at tick 2 resumed on four ranks with 32
pending cells. Its next 14 ticks and terminal image also matched.

## What changes during an opening

The [temporary tessellation](../../../../../../crates/moving-mesh/src/three_d/oracle/certified.rs)
returns validated geometry by value. It skips collecting the support
sets needed only for derivatives and keeps the original predicate
budget. For up to 1,024 retained planes, each vertex uses three
10-bit indices in one 32-bit word. Larger inventories keep the
full indices. Both paths verify plane bounds, packet mode, source
generation, owner, winding, paired polygons and closure. Accepted
drifts, physical operators, checkpoints, timestep bins and
Peano–Hilbert ownership keep their original definitions.

On this fixture each of the four openings launches two predictions.
For a prediction with N clips on R ranks, the global nonlocal receive
count includes R−1 copies of the sealed bodies, 17 bytes per clip
and 8 bytes per rank for framing in each copy. All 1,089,792 saved
bytes were accounted for by the shorter predictions. Both paths
received 110,592 bytes in the potential halo. The four-rank
[control](../../../../../../apps/openmhd-mpi/examples/moving-face-faults.rs)
also rejected differing modes, bad checksums, resealed stale epochs,
damaged path verdicts and damaged drift packets. Retrying preserved
the serial pending checkpoint.

## Matched trials

Each pair ran once on the same cores, with four MPI ranks, two
workers per rank and two ranks per node. The [irregular model](../../geometry/opening/README.md)
uses periodic code units, γ = 5/3, binary64 and unit permeability,
one Lloyd correction bounded at 0.1 times the sound speed and no
gravity. Both inputs kept their original clocks and physical limits.

| Case | Prediction bytes | All received bytes | Motion s | Advance s | Wall s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4³ irregular, original | 2,410,560 | 14,397,732 | 3.816 | 29.193 | 34.275 |
| 4³ irregular, compact | 1,320,768 | 13,307,940 | 4.236 | 27.109 | 32.013 |
| 8³ switching wave, original | 0 | 140,145,396 | 0.00057 | 5.298 | 9.349 |
| 8³ switching wave, compact | 0 | 140,145,396 | 0.00056 | 5.531 | 9.553 |

Motion is the maximum over ranks of that rank's cumulative motion
time. Advance is the slowest rank. Wall time includes startup and
file output. Gas wall time fell 6.60% in this pair while its motion
time rose 11.00%. The wave bypassed irregular prediction entirely.
Concurrent jobs shared the nodes. These observations establish a
payload saving here. A speedup claim needs repeated timings. The
site catalogue and reconstructed geometry remain replicated.

## Verification and limitations

The release driver used Rust 1.97.1 and Open MPI 5.0.10 on nnewl2,
with source `0f57653762d9fdbea5b13a9491b7b3251f740e9c`.
The first test compared all-pairs work counts with indexed counts.
Those searches visit different candidates. The corrected test requires
identical geometry across searches, and identical quality and work
for each supported and compact pair using the same search.

Job 3848 passed five geometry, 28 MPI and 198 library tests plus
strict MPI Clippy. Its additional strict library lint failed on
five existing range loops in moving-mesh. Job 3850 compared all
library diagnostics with `de2327a8470d89f20125e2ef476098c6f848de00`
under that same compiler. Both reported the same 23 range-loop
warnings across the two libraries. The [comparison](../../../../../../tests/reference/m3_compact_lloyd/0f57653762/verified.json)
retains the failed strict result. On REANA the pinned Rust 1.85.1
formatting and strict all-feature workspace lint passed. The
workspace ran 961 tests successfully. The [ten separate release cases](../../../../../../tests/reference/m3_compact_lloyd/0f57653762/release.json)
also passed, including both rigid wraps and second-order bounded
and periodic volume-rate checks.

Jobs 3851–3853 supplied the fault probe and both serial references.
Job 3854 stopped in the analysis reader because Python 3.9 lacks
strict zip pairing. Dependent jobs 3855–3857 were stopped while
pending. The rerun used Python 3.12 with the same solver, data and
thresholds. Jobs 3858–3861 completed the wave, gas, prefix and
restart. Job 3862 checked the native files, anonymized rank receipts
and ten archive controls.

From the repository root with Python 3.10+ run

```sh
d=benchmarks/m4/moving-bins/owners/scaling/compact
python3 -B "$d/review_compact.py"
python3 -B "$d/test_compact.py" -v
```

The [retained traces](../../../../../../tests/reference/m3_compact_lloyd/0f57653762/slurm.json.gz)
include logical node indices and CPU bindings. The original hostnames,
native files and absolute paths are external. For another Slurm
allocation, stage the driver and fault examples, launch wrapper,
site setup, checksum lists and the scaling scripts as in the
[synchronized comparison](../synchronized/README.md), then use
[submit_compact.py](submit_compact.py) with the two hostnames and
the successful build job. Use `PYTHON` to select an installed 3.10+
interpreter if Python 3.12 is unavailable.
