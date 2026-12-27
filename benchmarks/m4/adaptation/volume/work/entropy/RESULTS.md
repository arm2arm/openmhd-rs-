# The local entropy balance depends on the face estimate

**The observer preserved all twelve endpoint states, including the
live particles.** Over four synchronized intervals the mass-weighted
log entropy increased by about 5.15 × 10⁻⁸ in each case. Subtracting
the donor transport left 40 negative residuals among 256 cell updates.
Subtracting the centred transport left 112. Those counts were the
same with both force meshes and with the force set to zero.

| Gravity | Total change | Sum of absolute donor residuals | Sum of absolute centred residuals | Sum of absolute differences |
| --- | ---: | ---: | ---: | ---: |
| Off | 5.1472783 × 10⁻⁸ | 6.6658683 × 10⁻⁸ | 1.4039816 × 10⁻⁷ | 1.2185320 × 10⁻⁷ |
| PM 4³ | 5.1470465 × 10⁻⁸ | 6.6656793 × 10⁻⁸ | 1.4039728 × 10⁻⁷ | 1.2185257 × 10⁻⁷ |
| PM 8³ | 5.1469516 × 10⁻⁸ | 6.6656023 × 10⁻⁸ | 1.4039696 × 10⁻⁷ | 1.2185249 × 10⁻⁷ |

Each row sums over 64 moving owners and four steps of 2⁻²⁰ in
code units. The last column takes the absolute difference **within
each update**, then sums. The two signed residual sums agree with
the total change because each oriented transport cancels between
owners. With PM 8³ the donor residuals range from −5.23 × 10⁻¹⁰
to 9.52 × 10⁻¹⁰. The centred range is −9.54 × 10⁻¹⁰ to 1.32 × 10⁻⁹.
The sum of absolute changes in the two kicks is at most 5.11 × 10⁻¹⁶.
Unity is the seed pressure. Recovering pressure after the magnetic
curl gives initial values from 0.997861 to 1.002404.

## What was measured

The [protocol](PROTOCOL.md) fixes the gas resolution, clock, field
and particle inventory. The [driver](../../../../../../crates/cosmology/examples/adaptive_gravity/entropy.rs)
compared the full native gas checkpoint and binary particle records
against the existing synchronized transfer path after each closing
kick. The comparison ran inside the executable. The text captures
contain the two digests and the rates used for the independent
[face calculation](REPLAY.md).

Every interval has the same 537 image keys. Across 6,444 face
updates there were no reversals between the two stage mass rates.
The two-stage donor switch is therefore covered by the analytic
control alone. The maximum absolute replay discrepancy was
1.74 × 10⁻¹⁸ or less. Shifting the entropy zero by three changed the
cell residual by at most 1.37 × 10⁻¹⁷. The largest absolute swept
volume adjustment was 5.31 × 10⁻¹⁸. Its contribution here is small
compared with the absolute comparison tolerance. The text replay
uses the recorded volume adjustment and independently calculates
its mass and entropy contributions.

The choice of transported value matters more to these short local
balances than switching between the two force meshes. Neither
passive estimate isolates irreversible heat. These measurements
leave the [gas work discrepancy](../README.md), mixed clocks, changes
of support, expansion and shock resolution open.

## Reproduction on 27 December 2026 UTC

The [first ledger build](ledger-controls/provenance.json) passed
seven tests. The [repeated ledger tests](ledger-final/provenance.json),
[three driver tests and three live comparisons](rows/provenance.json)
all used Rust source `171c5e855b`. The [four reader preflights](controls/provenance.json)
passed before the three runs. During review we extended the independent
reader to check shifted residuals after summing incident faces, reject
self images and support changes in this fixture, and check total mass
across intervals. All [six controls on the extended reader](replay-controls/provenance.json)
passed. The physical experiment and its limits were unchanged.

From this directory run `python3 -B transport.py rows | cmp - results.json`
to compare with the [recorded reduction](results.json) on the original
Python runtime. The step records separate opening and closing kicks.
