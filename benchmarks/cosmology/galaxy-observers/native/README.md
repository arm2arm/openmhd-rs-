# Native G3 and K08 observer controls

30 December 2026 UTC · [Item 10](../../../../docs/ROADMAP.md#c3--galaxy-formation-in-large-scale-structure)

**Four short manufactured runs passed the registered observer checks.**
The stored packets now include all nine accepted source steps, 576 stellar
birth records, 13 live catalogues including the initial states, five
restarts and the native checkpoint bytes. Across the nine evolved outputs
the largest absolute fractional baryon residual from live carriers was
**1.74 × 10⁻¹⁶**. The high-loading control shows why summing kicked mass
as another component would nearly triple the inferred inventory.

The periodic 4³ fixture contains 64 offset dark particles. Its largest
DM friends-of-friends group contained just **one** particle at each
output. No group met the existing 64-member floor. The observer correctly
returned empty pair tables and all coeval baryons as field material.
**No stellar-to-halo mass relation or physical cosmic star formation
history was measured.** The previous [archive-only results](../README.md)
remain on record, as does the [C1 failure](../../nonlinear-clock/softening/histories/overlap/RESULTS.md).
There is no C2 or C3 release, MPI comparison, zoom or production evolution.

[Registration](PROTOCOL.md) · [Reader](observer-dense.rs) ·
[Driver wrapper](run.py) · [Audit](measure.py) · [Full results](report.json)
· [Reproduction and hashes](REPLAY.md) · [Inventory](SHA256SUMS)

## Recovered histories

All cases use the existing nonmagnetic [zero-UV driver](../../../../docs/galaxy/COSMIC_STARS.md)
with prepared cold clouds, starting at a = 0.01. The [active hole](../../../../docs/galaxy/COSMIC_BLACK_HOLE.md)
uses the 245 physical kpc/h host selection. The frozen seed uses 1 kpc/h.
These are different source configurations and integration intervals,
unsuitable for interpreting differences between rows as feedback effects.

Time-averaged densities below use solar masses per proper year per
comoving Mpc³. Each rate uses the whole periodic (50/0.678)³ Mpc³
volume. Gross is smooth formation before instantaneous recycling.
Expected locked mass is 90% of gross. Actual retained mass is the sum
of long-lived particles in the live catalogue. All eligible cells drew
particles in this forced sampling regime, so expected and sampled rates
agree here. No per-particle gross rate is inferred.

| Packet | Final a | Proper seconds | Gross | Smooth return | Expected locked | Sampled locked |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Dense](controls/dense.tar.gz) | 0.0100002 | 1.640126e10 | 2.115907 | 0.211591 | 1.904316 | 1.904316 |
| [Frozen seed](controls/seed.tar.gz) | 0.0100002 | 1.640126e10 | 2.663003 | 0.266300 | 2.396703 | 2.396703 |
| [Active](controls/active.tar.gz) | 0.010102 | 8.385893e12 | 2.609044 | 0.260904 | 2.348140 | 2.348140 |
| [Forced launch](controls/launch.tar.gz) | 0.0100002 | 1.640126e10 | 3.447578 | 0.344758 | 3.102820 | 3.102820 |

The [observer](../INTERFACE.md) uses native elapsed seconds and cumulative
transfers. An independent calculation integrates the flat ΛCDM age with
the difference of inverse hyperbolic sines and uses native locked SFR,
the return fraction and the individual birth masses. Maximum relative
interval differences were 2.38e-16 for proper time, 2.74e-15 for gross
density and 8.59e-16 for sampled density. The registered relative
criterion was 1e-10, with 1e-12 absolute near zero.

## Transfers and inventories

Masses below are **10¹⁰ Msun/h**. Initial baryons were 167178.752309787
in each box, checked against Ωb = 0.0482 and the driver gravitational
constant. The final gas, stars and hole columns use independent sums
over the checkpoint catalogues. Gas includes kicked cells, clouds and
gas metals. The last column uses the largest absolute difference at
any output between gas plus cumulative births plus seed plus accretion
and the initial mass, divided by that initial mass.

| Case | Gross formed | Gas | Stars | Star count | Hole | Transfer residual |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense | 0.02990339 | 167178.72539674 | 0.02691305 | 128 | 0 | 1.22e-15 |
| Frozen seed | 0.03763531 | 167178.71643801 | 0.03387178 | 128 | 0.002 | 1.04e-15 |
| Active | 18.85286957 | 167161.78272694 | 16.96758261 | 192 | 0.002000231905 | 3.48e-16 |
| Forced launch | 0.04872344 | 167178.70845869 | 0.04385110 | 128 | 0 | 1.57e-15 |

* The seed stayed frozen in its small empty stellar aperture. The active
  run latched at a = 0.0101 and gained 2.319050675e-7 across two later
  accretion steps. Both heat transfers agreed with 0.005 ΔMacc c².
  Summing coeval stars within 0.245/a comoving Mpc/h reproduced
  7.01815355, 7.08818318 and 7.15819891. The last aperture holds
  only part of the 16.96758261 stellar mass in the full box.
* Both ordinary kinetic runs banked energy and had zero kick events.
  The preregistered supplement used the project's artificial loading of
  10⁸, solely to force whole-cell launches. The cumulative event counts
  were 32 then 64, with 5.73337546e48 J spent and 6.94600457e49 J
  pending at the end. The measured debit agrees with the event mass
  times the credited energy per expected stellar kg divided by loading.
  Cumulative kicked mass was 4.93152565e15 **Msun**, or 1.99999961
  times the initial baryons. It counts repeated interactions. Adding it
  again would imply 2.99999961 times the initial budget. No wind escape
  or recycling flux through a surface is measured.
* Gas, stellar and hole metals together match initial metals plus
  the smooth yield, with maximum absolute residual 5.31e-14 in box
  units. Returned gas and swallowed thermal energy are excluded from
  mass losses. There is no late stellar mass loss or BH radiative
  rest-mass loss in this model.

## Identity, replay and scope

The historical test binaries delete their temporary tables. The new
measurement-only example stages the unmodified driver alongside a
read-only exporter in an isolated build archive. The loader verifies
each checkpoint's SHA-256, rebuilds the state, and requires byte-identical
serialization before export. Gas uses wrapped mass centroids. Stars use
current positions. Namespace-zero counters are 0–63 for gas, 64–127 for
dark matter and 128 onward for stars. Each star's full 32-digit hex ID,
parent, birth step, scale factor, elapsed seconds, mass and metals matched
the native birth row exactly. The single otherwise unlabelled BH uses
namespace 1 counter 0 in the export only. Independent runs have distinct
run labels even when counters repeat.

Every invocation ended on its requested epoch. Its restart matched the
checkpoint bytes, and later histories preserved earlier prefixes exactly.
Replaying the overlapping prefixes once per accepted step reproduced the
single-history result. This checks restart accounting at prescribed
endpoints. It does not compare a different unsplit time schedule.

REANA preflights `c1a30-densepre01-compile.1` and
`c1a30-densepre02-launchpre.1` verified input hashes, Python compilation
and binary startup. Workflows `c1a30-densecases01-dense.1`,
`c1a30-densecases01-seed.1`, `c1a30-densecases01-active.1` and
`c1a30-densecases02-launch.1` each ran one case. The first three were
submitted concurrently. The initial start request for seed failed after
upload. Starting the same still-created workflow succeeded without
resubmission or a second execution. The supplement followed its own
registration and build. Each workflow requested one CPU and 4 GiB,
with single-threaded libraries. Receipts show nproc 1, memory.max
4294967296 and cpu.max `max 100000`. The latter does not prove a hard
CPU limit. No solver sources, defaults or scientific thresholds changed.
