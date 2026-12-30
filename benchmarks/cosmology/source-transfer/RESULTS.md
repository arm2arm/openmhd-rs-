# Stellar births in magnetized gas at fixed volume

**30 December 2026 UTC · Item 9 stays blocked.** In an isolated test
using the actual G3 source, every accepted state matched across serial
and MPI owners, including the retry and changed-rank restart. In the
early case the gas retained 1.74 × 10⁴⁵ J of field energy through 29
sampled births. The negative binding change was 4.72140 × 10⁴⁰ J
in magnitude. It is predicted by the change of mass representation.
No field or gravity correction to a volume solver follows from this test.

The [dependency audit](GATES.md) records the failed C1 halo count,
C2 shock, work and AREPO evidence, the one-zone and nonmagnetic
isolated passes, and what item 10 needs. No production C3 run was
made. No population measurements are drawn from this fixture.

## What was measured

[ST1](PROTOCOL.md) was frozen at `b7ecf5b28`. The [Rust example](../../../crates/galaxy-ism/examples/source-transfer.rs)
calls the existing G3 cooling, two-phase, star formation and thermal
feedback implementation on twelve dense cells. The [transaction driver](transfer.py)
stages proposals, commits by immutable parent ID, and retains each
birth interval and activation time. Four one-Myr intervals use the
same SI convention at a frozen epoch. The cases have different
target masses or backgrounds. Comparing dense with early cannot
isolate a redshift dependence.

| Case | Births / 48 | Expected locked mass (kg) | Sampled mass (kg) | Total Q (J) | Change in binding (J) |
|---|---:|---:|---:|---:|---:|
| dense | 48 | 4.47725e33 | 4.47725e33 | −3.899460e45 | −3.649974e40 |
| early | 29 | 4.47493e33 | 5.80000e33 | −3.907377e45 | −4.721398e40 |
| bare | 29 | 4.47493e33 | 5.80000e33 | −3.907377e45 | −4.721398e40 |
| drift | 29 | 4.47493e33 | 5.80000e33 | −3.907377e45 | −4.721398e40 |

Q includes one smooth SN heat input, radiative exchange and removal
of thermal energy at sampled births. In early the source radiated
4.91883e45 J, released 1.04657e45 J of SN heat, and transferred
3.51219e43 J of heat into the unresolved stellar account. It evaporated
7.89640e34 kg and condensed 2.41798e35 kg. The initial density,
temperature and stochastic keys were shared. Removing the field or
applying the boost preserved the source records exactly. The expected
and sampled masses need not agree for one realization.

The [independent reduction](check.py) counts each distinct softened
pair once, including new stars with each other, earlier stars and the
fixed dark point. Co-location leaves each external interaction unchanged.
A birth of mass dm from parent mass m adds one internal pair with
binding −G dm (m−dm)/ε. The raw system change in early was
−3.907425e45 J. The [per-step record](summary.json) retains unadjusted
energies, predicted and measured jumps, corrected drift and source totals.

| Largest normalized error across all cases | Observed | Strict upper limit |
|---|---:|---:|
| Gas plus stellar mass | 2.46e−16 | 1e−12 |
| Expected locked mass | 1.81e−19 | 1e−12 |
| Metals including production | 3.89e−16 | 1e−12 |
| Linear momentum | 1.63e−16 | 1e−12 |
| Angular momentum | 1.47e−16 | 1e−11 |
| Thermal ledger | 1.53e−16 | 1e−10 |
| Heat recovered from conservative energy | 4.42e−15 | 1e−10 |
| Binding jump / initial absolute binding | 2.66e−16 | 1e−10 |
| Raw energy change minus predicted change | 1.57e−16 | 1e−10 |
| Cumulative adjusted energy | 1.30e−16 | 1e−10 |

The table rounds bounds upward. The largest heat recovery error
occurs in the boosted case where subtracting kinetic energy costs
precision. Field energy is unchanged exactly. The retained field
is uniform and harmonic with zero fluctuating potential.

A [post-run calculation](sensitivity.json) registered at `ff3dc0a39`
shows how strongly the early case distinguishes three mistakes.
Omitting the binding jump leaves 3.85643e−6 of the initial energy
scale unexplained. Debiting the same fraction of each parent's field
energy as mass at each birth would lose 8.42514e42 J, or 6.88164e−4
of that scale. Injecting SN heat a second time adds 8.54839e−2.
Each exceeds 1e−10. These are arithmetic contrasts on the measured
states. No incorrect solver was evolved.

## Ownership and restart

ST1 used one and four local worker processes, a late invalid proposal
followed by a fresh retry, and independent midpoint restarts. The
[ST2 extension](ranks.py), frozen at `df525a0b3`, ran the same Rust
kernel under MPICH. Three of four ranks each owned four cells, rotating
on each step. The empty fourth rank took part in the collectives and
wrote the checkpoint. A bad cold mass on rank 1 caused a real Rust
refusal. Every rank rejected the batch and kept the accepted digest.
Repeating the interval succeeded. A fresh two-rank job restored the
midpoint and repartitioned six cells to each rank.

For each case all five four-rank fingerprints and all three two-rank
fingerprints matched the corresponding serial state, including history,
counter keys, stars, gas and fields. [Audit](audit.py) checks the
persisted digests. Empty and invalid batches are handled separately.
The controller uses mpi4py with a serial Rust child per owner.
Accepted state and proposals are replicated. This exercises transfer
and collective failure semantics alone. It does not show production
MPI scaling, distributed gravity, cosmological mesh motion, magnetic
induction, star kicks, stochastic convergence, or displaced births.
The full G-BIRTH-LEDGER and G4 requirements remain broader.

## Reproduction and scope of verification

[Replay instructions](REPLAY.md) identify all build and input hashes.
The 27 separate REANA workflows comprise two Rust and three Python
preflight tests, eight ST1 cases, one MPI preflight, four ST2 cases
and nine execution repeats. The following records include all job IDs,
commands, return codes, resources, input hashes and output SHA-256.

* [Three transaction tests](preflight/provenance.json) and
  [two Rust tests plus serial and local process cases](rows/provenance.json),
  including `c3d29-isoar1-early1.1` and `c3d29-isoar4-early4.1`.
* [MPI preflight and cases](mpi/provenance.json), including
  `c3d29-isompi1-mpiearly.1`.
* [Four-CPU repeats](affinity/provenance.json), including
  `c3d29-isocpu2-mpiearly.1`.

Every job specified 2 GiB and either one or four CPUs with one thread
per numerical process. Initial receipts showed nproc = 1 with
OMP_NUM_THREADS = 1. In every audited repeat the launch affinity was
0–15, nproc without the OpenMP setting reported 16, and cpu.max was
unlimited. These observations do not establish an exclusive reservation. The
complete inner output hashes matched on all nine repeats. Workspace
formatting and all-target, all-feature Clippy passed. The scoped
preflight ran on REANA. The full workspace test suite was not run.
The two read-only archive reductions reproduce the saved JSON exactly
on the recorded analysis interpreter.
