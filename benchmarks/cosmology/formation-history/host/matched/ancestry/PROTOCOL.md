# A parent map for the two expanding boxes

Registered on 30 December 2026 after the [spatial check](../README.md)
at `06ffadaf4`. Existing information includes the
[initial eight-to-one reduction](../../../../cooling-tables/coupled/parents/PROVENANCE.md),
the z = 0 count audit at `51fbcbc3e`, the native 16³ dark-ID controls
at `debeb45f0` and the [AREPO comparison](../../../../gas-box/arepo/README.md).
The native 32³ and 64³ z = 4 states predate dark-ID preservation.
The reference run has particle IDs. Freeze the following tests before
opening its particle tables. No new evolution or acceptance decision.

## Identity

Use all 32³ and 64³ grouped dark rows at z = 63 in the 50 comoving
Mpc/h periodic gas boxes. The two unrefined AREPO inputs of
`351aa811` come from [this conversion](../../../../gas-box/arepo/start.py)
of the `24caf2695` OpenMHD inputs. For N grouped rows the dark IDs
must be the permutation N+1 through 2N. Verify all dark masses,
positions and converted velocities against the original native
files by this ID, and the half-spacing initial gas offset in each
axis. Require exact native to HDF5 conversion and offset error at
most 10⁻¹² comoving Mpc/h. Require equal dark mass within each grid.

Recover a proposed coarse parent for each initial row by undoing
the baryon split and the matter-era growing mode as in the earlier
initial check. Verify the resulting partition directly on the
*original* coordinates, masses and velocities. Require all 32,768
coarse sites once, exactly eight children each, relative mass error
at most 10⁻¹², absolute coordinate and canonical velocity errors at
most 10⁻¹² Mpc/h and 10⁻¹² km/s. A shifted parent array must fail.
The map relates these grouped starts only. It cannot certify raw
128³ particle IDs or the identity of any gas cell.

For HDF5 read only unrefined reference snapshots 004 (target a = 0.2)
and 011 (a = 1). Require the correct count, periodic box, ID permutation
and dark mass, the original code revision, and |Δ ln a| ≤ 0.005 from
the requested epoch and between the two runs. Keep each actual epoch.
For native output, require a valid `DXID0001` companion as defined at
`8f1bc4620`, binding both full native snapshots and the complete ID
permutation. Check the original 16³ reordered fixture. Reject missing,
mismatched and malformed companions. Never transfer identities from the
reference code to later native rows. Never reconstruct ancestry from
evolved distances, equal masses or the row number after a sort.

## Measurements

Construct dark friends-of-friends components with the closed periodic
link 0.2 initial mean spacings. Key each component by its lowest dark ID.
Check all memberships with a second implementation. At output 011 require
the registered reference counts at 64 and 100 particles, the exact ten
largest sizes and the common 64/512 and 100/800 selections. Repeat with
the higher binary64 floor, using integer ceilings. For each cut:

1. Assign each fine ID to the pair of its own group and its coarse
   parent's group. Sum the full linked and unlinked mass over this table.
   The row and column sums must reproduce 8 times each coarse count
   and each fine count exactly. Cross-check all overlaps by a separate
   reduction. Report a match only for strictly more than half of
   *both* memberships and with both groups above the applicable floor.
2. Report both unmatched populations, matched roster and per-pair
   deficit (fraction of the coarse group's children outside the fine
   group) and interloper fraction (fraction of the fine group from other
   coarse groups). Split interlopers into parents above and below the
   cut. Include unmatched material in both selection totals. These
   fractions quantify membership disagreement in two uniform boxes.
   They cannot measure low-resolution particle contamination in a zoom.
3. At 004 separately diagnose the source location. In **each** reference
   box select the nearest dark particle to the registered original
   [z = 4 anchor](../../dense/evidence/z4.json), breaking ties by lowest
   ID. Measure the overlap of their groups whether eligible or not.
   Follow each group's persistent dark IDs to 011, reporting the most
   common destination, the second count and the fractions retained and
   contributed. Do not select any pair by proximity at 011 or classify
   a below-cut group as resolved.

All new calculations, controls, extraction and compression run on
REANA. Stage raw inputs and inspect receipts locally. Run independent
controls concurrently in separate workflows and require each before
measurements. Cover corrupt IDs and source bindings, rank-independent
row permutations, bad groupings, tied or one-way majorities, omitted
parents, exact cut boundaries, spatial seams and epoch drift. Use
separate workflows for the initial pair, each snapshot and the final
join. Request a single CPU, one thread and at most 4 GiB per case with
a 900 s command limit. Preserve interruptions, failures and unsupported
inferences. All earlier limits continue to apply.
