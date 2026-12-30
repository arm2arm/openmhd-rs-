# How many hosts can the archived boxes sample?

**30 December 2026 UTC · Item 10 remains open.** At fixed minimum
dark-matter mass the 32³ and 64³ snapshots have **29 and 30 groups**
in each code. At fixed minimum particle count OpenMHD-RS instead
has **29 and 178**. Most of the extra groups enter because the
minimum mass drops eightfold. Even at fixed mass, the gas sampling
differs considerably between the codes.

These are nonradiative, nonmagnetic boxes. None of their 26 saved
outputs contains a cell above the G3 density threshold. Neither
the counts nor the densities establish which haloes would form
galaxies with cooling. No production or zoom run was made.

[Registration](PROTOCOL.md) · [Reproduction and hashes](REPLAY.md) ·
[OpenMHD-RS](outputs/ours.txt) · [AREPO](outputs/arepo.txt) ·
[Flow summaries](outputs/flow.txt) · [C1 subvolumes](outputs/c1.txt)

## A common selection changes the interpretation

The unrefined, periodic 50 comoving Mpc/h archives pair Collapsing
at 24caf2695 with AREPO at 351aa811. Gas and DM each start with
N³ elements. At z = 0 we reconstructed periodic DM friends-of-friends
groups with linking length 0.2 initial mean spacings. All four
counts at ≥100 and the ten largest sizes of each catalogue exactly
reproduce the [published records](../gas-box/arepo/README.md).
The two mass cuts come from the observer's 64-member floor and
the existing comparison's 100-member statistic. Neither defines
adequate resolution for star formation.

| Minimum DM count at 32³ | DM mass floor (Msun/h) | Code | 32³ | 64³, same count cut | 64³, same mass cut | 64³ native sample below common floor |
|---:|---:|---|---:|---:|---:|---:|
| 64 | 1.75996e13 | OpenMHD-RS | 36 | 260 | 39 | 221 |
| 64 | 1.75996e13 | AREPO | 35 | 254 | 38 | 216 |
| 100 | 2.74994e13 | OpenMHD-RS | 29 | 178 | 30 | 148 |
| 100 | 2.74994e13 | AREPO | 29 | 168 | 30 | 138 |

The fine cuts are 512 and 800. The last two rows give 2.32e−4
and 2.40e−4 groups per (comoving Mpc/h)³ at the shared mass.
The 30 groups account for 55.85% and 56.87% of the DM mass in
the respective ≥64-member catalogues at 64³. Equal counts do
not demonstrate identity, mass convergence or completeness. The
absolute abundance below the retained range is unknown here.
Nominally equal mass floors differ by −1.16e−15 fractionally from
rounding in the IC masses. Using the higher exact floor requires
513 and 801 at 64³. No group lies on either affected boundary.

### Gas sampling inside those groups

Use the smallest radius containing 90% of a group's DM mass around
its centre in the shortest periodic bounding intervals. The table
uses medians over the common ≥100/800 selections. Per group, n_eff
is (Σm)²/Σm² of the gas cells with centroids inside or on R90.
This describes mass concentration among samples. It is not a count
of statistically independent degrees of freedom. The length ℓ is
the median cube root of gas cell volume in that aperture.

| Code | N | Cells | n_eff | R90 / ℓ | R90 / softening |
|---|---:|---:|---:|---:|---:|
| OpenMHD-RS | 32 | 60 | 32.73 | 2.54 | 13.13 |
| AREPO | 32 | 59 | 53.28 | 2.57 | 14.37 |
| OpenMHD-RS | 64 | 794 | 405.73 | 6.18 | 23.54 |
| AREPO | 64 | 1,049.5 | 988.74 | 7.42 | 24.69 |

If the 64³ cut stays at 100 particles, OpenMHD-RS has a median
of only 60 gas cells and n_eff = 29.02. AREPO has 58 and 52.15.
A single particle-count rule changes the host population being
compared. Apertures can overlap. Their masses must never be summed
as a cosmic inventory. The centres and R90 use A's geometry at
34762b2a8, with local row indices only. No temporal identity or
individual host pairing is inferred.

### When do these samples exist?

Actual a values differ slightly. The pairs below share an output
index. Both columns use 64³, showing counts above 100 and 800
particles respectively. All twelve saved epochs per code appear
in the linked reports.

| a, OpenMHD-RS / AREPO | OpenMHD-RS ≥100 / ≥800 | AREPO ≥100 / ≥800 |
|---|---:|---:|
| 0.16667 / 0.16678 | 1 / 0 | 0 / 0 |
| 0.25000 / 0.25034 | 29 / 0 | 32 / 0 |
| 0.33333 / 0.33266 | 68 / 1 | 67 / 1 |
| 0.50000 / 0.49932 | 136 / 12 | 128 / 12 |
| 0.83333 / 0.83297 | 161 / 29 | 156 / 28 |
| 1 / 1 | 178 / 30 | 168 / 30 |

Using each epoch's physical volume, h = 0.678 and the ionized
zero-UV G3 threshold 2.86736e−22 kg/m³, the largest cell density
in any saved 64³ output reached **62.46%** of threshold in
OpenMHD-RS at a = 1/6 and **9.59%** in AREPO at a = 0.25034.
At z = 0 these maxima were 17.88% and 1.02%. The 32³ endpoints
reached 2.34% and 0.166%. This is a whole-volume check of the
recorded states, including field gas. Nothing here determines
unsaved maxima or the response to radiative cooling.

## What the coarsest volume and finest grid can tell us

The [older Flow boxes](../gas-box/README.md) use the same nominal
mass sampling but a different mesh motion. These budget estimates
use their printed initial gas inventories. Spacing, PM interval and
softening are comoving kpc/h. Shells count the ten measured radial
bins with nonzero gas mass about each run's own density peak.

| N | Mean initial gas (Msun/h) | DM (Msun/h) | Spacing / PM / ε | R200 / ε | Nonempty shells |
|---:|---:|---:|---:|---:|---:|
| 32 | 5.102e10 | 2.750e11 | 1562.5 / 781.25 / 62.50 | 12.73 | 7 |
| 64 | 6.377e9 | 3.437e10 | 781.25 / 390.63 / 31.25 | 26.81 | 10 |
| 128 | 7.972e8 | 4.297e9 | 390.63 / 195.31 / 15.625 | 52.97 | 10 |

At 128³ the nominal common cuts become 4,096 and 6,400 particles.
The peak profile cannot reveal the number of such groups. No
128³ unrefined pair or per-host 128³ census is in this record.

C1 supplies a separate collisionless 100 comoving Mpc/h box of 64³
particles carrying **total** matter, each 3.26013e11 Msun/h.
Across twelve clock and softening choices the registered 128–255 and
256–511 bins contain 9–11 and 1–2 groups at a = 0.35355, 37–43
and 17–22 at a = 0.59460, then 66–75 and 35–42 at a = 1.
The groups are not the gas-box hosts. At z = 0, ε = 0.02 Mpc/h,
the four retained catalogues match all seven full-box bins exactly.

We cut each catalogue into eight 50 Mpc/h subcubes at eight shifted
origins. Each entry below gives the mean and range over 64 placements.
The last column counts placements reaching the existing C1 comparison's
20-reference-group minimum in each bin. This only illustrates sample
size and imposes no C3 limit.

| Clock | 128–255 | 256–511 | Placements ≥20, lower / upper |
|---|---:|---:|---:|
| coarse | 9.375 (1–20) | 4.375 (0–11) | 1 / 0 |
| fine | 8.375 (1–17) | 5.125 (0–12) | 0 / 0 |
| local | 8.375 (1–19) | 5.250 (0–12) | 0 / 0 |
| joint | 8.250 (2–16) | 5.125 (0–12) | 0 / 0 |

All tilings recover each full count. Their overlap and common long
modes preclude treating placements as independent realizations.

## Item 10 dependencies

The [item 9 audit](../source-transfer/GATES.md) and [isolated source results](../source-transfer/RESULTS.md)
remain controlling. No scientific requirement was waived.

* **C1 fails one count.** The 35 versus 42 result still exceeds the
  allowed difference of √42. Subdivision does not change it.
* **C2 remains open.** The separate plane's early front overshoots
  by 47.82% against 30%. The [moving magnetic work defect](../volume-expansion/magnetic/power/RESULTS.md)
  changes sign with spatial refinement. The nonmagnetic AREPO verdict
  remains 5/7 with 7.74% mass and 12.94% temperature differences
  against 5% and 10%. B's follow-up 0f3f41746 finds excess temperature
  already at z = 2 in the linked progenitor. Similar counts above a
  mass floor cannot cure these failures. A matched magnetic volume,
  work, gauge, shock and convergence evidence remain necessary.
* **C3 item 9 has only scoped passes.** G3 passes its one-zone checks.
  The two nonmagnetic G4 disc resolutions pass the one-Gyr window.
  The isolated G3 transfer check agrees across MPI ranks and restart.
  Magnetic isolated stability and coupled sources in a validated
  moving C2 solver remain unqualified.
* **The observations need the same simulation.** A's observer at
  198c1198f and native follow-up 0b0dbbe52 can account for live
  carriers. The four prepared 4³ cases have 576 birth records, but
  their largest DM group contains one particle. The 50 Mpc/h
  archives used here have groups but no stellar physics. Combining
  those catalogues would fabricate a stellar-to-halo mass relation.
  The parent tools at 34762b2a8 use uniform resolution. A parent
  match alone cannot measure coarse-particle contamination.

After qualification, register a shared physical host selection,
coverage versus a finer reference, required time and spatial controls,
sample sizes and independent volumes before any population claim.
Save full proper-time source histories, coeval DM memberships, living
stellar positions and masses, gas and other carrier inventories with
persistent identities. Distinguish an empty selected population from
missing data. Compare SFR density, stellar versus halo mass including
zero-star hosts, and closed baryon inventories across resolutions.
Only then select a parent and follow a real multiresolution particle
map to assess the zoom and coarse mass fractions. None of those
physical outcomes is measured here.

## Execution evidence

The [protocol](PROTOCOL.md) was frozen at d680edace with the precision
note at 37631719d. Eighteen independent, single-thread REANA jobs
used one CPU and 1 GiB each. Two Python compile preflights and all
[nine sampling](controls/provenance.json) and [three reduction checks](checks/provenance.json)
passed before the [four archive reductions](outputs/provenance.json).
The checks include a synthetic case in which a changing mass cut
alone changes counts, a missing low tail and exact boundary cases.
No solver was built or evolved. The input snapshots were read only.
All 24 64³ digests also matched B's independent archive at 3230ac371.
All four REANA output logs reproduce byte-for-byte from the committed
inputs. Workflow IDs, source, image, input and output hashes and the
full extraction procedure are in the [replay instructions](REPLAY.md).
