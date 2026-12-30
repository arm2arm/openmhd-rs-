# Seven identified groups explain the failed C1 count

**29 December 2026 UTC · [#66](https://github.com/arm2arm/openmhd-rs-/issues/66) · C1 remains open.**
At ε = 0.02 comoving Mpc/h, changing only the local step criterion
moves seven reciprocal matches up through 256 particles. Five started
within nine particles of the edge. Two join substantial pieces of
previously separate groups. All 35 coarse groups already in 256–511
stay there. The reference has 42, so **7 exceeds 6.4807406984**.
The [original verdict](../RESULTS.md) stands. The complete replay
reproduced its output byte for byte, including 144/144 power comparisons
and 23/24 halo comparisons passing. The largest power difference was
0.42147% and minimum coherence 0.9999159.

## Which groups changed?

At a = 1, every entry below gives the smallest particle ID in a group
and its size. Matches use shared particle IDs, never equality of
leaders. Each row follows the reciprocal best match of the coarse
group directly on each other clock. The final column counts common
IDs between coarse and local. Matching the local groups directly to
fine and joint finds the same counterparts for the seven entries.

| Coarse ID / size | Fine ID / size | Local ID / size | Joint ID / size | Shared |
| ---: | ---: | ---: | ---: | ---: |
| 742 / 234 | 741 / 344 | 741 / 306 | 741 / 210 | 190 |
| 5580 / 182 | 1549 / 285 | 1550 / 280 | 1679 / 185 | 165 |
| 14165 / 253 | 14165 / 251 | 14165 / 263 | 14165 / 256 | 237 |
| 54604 / 249 | 54604 / 267 | 54604 / 257 | 54604 / 256 | 227 |
| 72249 / 252 | 72249 / 254 | 72185 / 272 | 72188 / 294 | 232 |
| 194481 / 252 | 190324 / 293 | 194480 / 270 | 194480 / 280 | 227 |
| 195230 / 247 | 195230 / 263 | 195230 / 264 | 195230 / 262 | 234 |

* Coarse 234278 contributes 79 of its 82 particles to local 741.
  Coarse 1549 contributes 84 of 99 to local 1550. The contributors
  account for 269 of 306 and 249 of 280 particles respectively.
  The two local objects split into 210 + 96 and 185 + 90 on joint.
  Both coarse pairs also join on fine. These are same-epoch FoF
  signatures across calculations, without a physical merger history.
* The [fixed-ID follow-up](BRIDGES.md) counts direct links between
  the two sets of contributors shared with each local object.
  For 741 and 1550 the closest distances on coarse are 0.33456 and
  0.45952 Mpc/h, above the 0.3125 link length. Neither has a chain.
  On local they are 0.05967 and 0.11668 with 70 and 15 direct links.
  Fine has 50 and 104, joint 58 and 45. Even with distinct dominant
  groups on joint, some IDs from each set end up together. A single
  cross-set contact cannot tell us whether the bulk populations join.
  [Closest ID pairs and shortest paths](bridges.json).
* The neighbouring 128–255 count falls by eight. Four reciprocal
  entries through 128 cancel four exits there. Seven leave through
  256. The remaining loss is coarse 51619 (174), which sends 149
  members to local 31457 (809). That object's reciprocal match
  is coarse 31457 (664). Thus summing adjacent bins hides real
  changes in connectivity.

## Both edges and every clock at ε = 0.02

Changes run left to right. Arrows in the edge columns count reciprocal
upward and downward crossings. All six pairs have zero unpaired groups
in 256–511 on either side. The two rightmost columns cover **all**
retained groups (≥64). A split or merger can also contribute a
crossing. No best-overlap tie arose on these six pairs.

| Pair | Counts | 256 ↑ / ↓ | 512 ↑ / ↓ | Net | Spatial SE | Splits / mergers | Unpaired left / right |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| coarse → fine | 35 → 41 | 6 / 0 | 0 / 0 | +6 | 2.51 | 0 / 2 | 13 / 11 |
| coarse → local | 35 → 42 | 7 / 0 | 0 / 0 | +7 | 1.81 | 3 / 3 | 11 / 16 |
| fine → joint | 41 → 41 | 3 / 2 | 1 / 0 | 0 | 3.02 | 3 / 1 | 11 / 15 |
| local → joint | 42 → 41 | 2 / 2 | 1 / 0 | −1 | 2.80 | 3 / 1 | 11 / 8 |
| coarse → joint (diagnostic) | 35 → 41 | 7 / 0 | 1 / 0 | +6 | 2.93 | 1 / 0 | 8 / 10 |
| fine → local (diagnostic) | 41 → 42 | 2 / 1 | 0 / 0 | +1 | 1.81 | 2 / 1 | 11 / 18 |

The upper crossing is joint 1335 with exactly 512 particles, matched
to coarse 1335 (499), fine 1398 (483) and local 1335 (507). Joint also
gains coarse 2608 (242 → 267) and 150986 (232 → 261) through 256.
Equal counts on fine and joint therefore conceal six boundary crossings.
The [event index](events.tsv) lists all 128, 256 and 512 crossings,
each split and merger contributor and every unpaired group's best
counterpart, including those below cut. The anchor column identifies
the side of the first ID. See the [complete ledger](ledger.json.gz)
for both directions, ties, second overlaps, fractions and bin balances.

The frozen count limit uses max(0.15 × 42, √42) with a resolved radius
of 5.388 fine PM cells. The separate square-root counts are 5.92 and
6.48. These runs share their initial phases. The paired octant changes
are **+2, 0, +1, +1, 0, +1, +1, +1** (x, y, z as low to high bits).
Omitting any one region leaves a raw gap of 5–7. The [paired spatial
jackknife](PROTOCOL.md) gives SE 1.81 in this bin and 4.78 in the lower
one. Eight correlated regions of a single realization cannot quantify
cosmic variance or give a significance test for an integration bias.
None of these diagnostics changes a tolerance.

## What the square isolates

* **Time integration.** Coarse and local share the initial state, PM
  512³, force law, ε and 1,664 PM intervals of at most 0.0025 in ln a.
  Reducing η from 0.00125 to 0.0003125 halves the allowed local width
  at fixed acceleration. Mixed intervals rise from 976 to 1,230 and
  scheduled pair kicks from 77,879,417,387 to 152,157,336,715.
  The [bin rule and reciprocal kicks](../../../../../../crates/cosmology/src/block.rs)
  use starting accelerations and the faster member of each pair.
  Halving the PM cap alone gains six groups, compared to seven
  from local refinement alone. Refining both gains six. Effects
  interact. Neither single change reproduces the joint membership.
  Peak relative momentum drift over these four histories was
  5.96 × 10⁻¹⁴ or less, below 10⁻¹⁰.
* **Softening.** At ε = 0.005 and 0.01 coarse → local gives +2 in
  each case. At fixed clock, ε = 0.01 → 0.02 gives −4, +3, +1, +3
  for coarse, fine, local and joint. The preselected η ε stays fixed
  across softenings at each clock. Changed accelerations can still
  change bins. The clocks have no common monotone response. No new
  cross-ε gate applies.
* **Force resolution.** At ε = 0.01 the 256³ → 512³ joint comparison
  gives 41 → 38, with 1 up and 3 down at 256, 2 up and 1 down at
  512. This also changes the physical Gaussian split. There is no
  second PM resolution at ε = 0.02. No opening approximation was
  used. These data cannot isolate a PM interaction at the largest ε,
  establish force convergence inside haloes or extend the short
  opening-angle evidence to full histories.

## Decision and C2

Keep the item open. The count mismatch is reproducible with independent
FoF code. No bookkeeping error or demonstrated integrator defect
justifies a solver patch or an identical 5–13 hour evolution. The
[registered square](../PROTOCOL.md) prohibits choosing a replacement
clock after seeing the results. Joint (cap 0.00125, η ε = 0.00000625)
remains a useful **control**. The [middle-softening matched result](../../../MATCHED.md)
and the two refinements into joint support its use for comparison,
without validating a new production schedule.

The owner can retain strict scope and require a separately frozen
numerical change tested against the entire original matrix, including
coarse, or explicitly close the investigation with one failed limit
on record and scope any use to the already passed comparisons.
The latter would be an administrative decision, never a pass of this
square. **No new C2 authorization follows.** Independent gas and MHD
controls keep their own gates. A matched C2 box, magnetic convergence,
refinement and downstream C3 receive no qualification here.

## Evidence

[Reproduction commands](REPLAY.md) · [SHA-256 inventory](SHA256SUMS)
· [Registration](PROTOCOL.md) · [Original campaign](../PROTOCOL.md).

Recovered all 13 REANA archives using the [eight outer](../full/provenance.json)
and [five middle](../../../../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/full/provenance.json)
workflow records. The ledger records each exact workflow name, packet
and final snapshot hash. The four affected names are
`om26-sah27f-eps020-{coarse,fine,local,joint}.1`.
The original release solver was built by job 612791 from
`1d7e6b3b4644b535b36dd5622f53b03e8a318333`, LTO off, 16 codegen units,
SHA-256 `58a99bfebb103e970ad027705fd43fb08f2125a7c108b4aa394e99b9d18335d9`.
Original full-reader stdout SHA-256
`242b1dcc2ddc1148b38232356ffa2398356555e9f5f4acca0a4f801c81a75616`,
exit 1 as expected. The replay used archived data only.

All [seven ledger](controls/synth01.json) and [three connectivity](controls/bridge01.json)
synthetic methods passed in separate REANA workflows.
[REANA c1a30-square01-eps020.1](controls/square01.json) rebuilt all
four FoF partitions from lossless ID and position extracts using a
periodic cell list and union-find. Its [four partition and six ledger
hashes](controls/eps020.txt) match the SciPy reconstruction. Both
paths use the same matching rules. All 27 pair ledgers balance,
including the eight adjacent-softening comparisons and one mesh pair.
No evolution, Rust change, or new acceptance test was introduced.
