# Replacement of the invalid fixture, before another execution

The 8³ constructor in dbcec0edc failed with "Gaussian force cutoff
must fit the periodic half-box" on REANA during preparation, malformed
input setup and both reorder tests. No step comparison was submitted.
The driver uses two PM cells per side interval. The constructor in
`crates/cosmology/src/split.rs` needs 8 × 1.5 PM cells strictly inside
half the box, before the shorter octree cutoff can be selected. A
16-cell PM side cannot work. Do not change gravity.

Replace 8³ by **16³** with GROUP 8 (32³ PM and 0.125 softening), the
smallest supported matched CLI case. Keep the fixture counter, clocks,
resource requests and every [original check](PROTOCOL.md). Repeat all
Rust controls after moving the opt-in parse away from concurrent driver
edits. The Python methods passed and their inputs do not change.
Strengthen the second tied-key comparison by deliberately choosing an
inverted pair of IDs in the old order. Check that the seam is actually
crossed on both passes. Proceed to the original three-way one-step
comparison only after successful preflight.
