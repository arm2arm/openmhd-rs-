# Compare sealed states from different binaries

The first [capacity comparison](SCALE64.md) on 7e65652123 reproduced
the three scalar histories. Its six comparisons of the complete
checkpoint hashes failed. Preserve the [original decision](../../../tests/reference/c2_coupled_box/7e65652123/sealed-digests.json).

The [writer](../../../crates/mhd-vector-pot/src/moving3/checkpoint.rs)
and [envelope](../../../crates/mhd-io/src/lib.rs) bind every restart to
the executable SHA-256. An identical file would be wrong for distinct
executables. For the present schema, compare all state bytes directly
after checking each sealed file. Require the exact 16-byte magic,
format, length, Drift method words, source fingerprint and executable
field length. Verify both whole-file digests against their own original
receipts and both footer digests. Require bytes 104–135 inclusive to
match each actual release binary hash. Compare all remaining bytes
except the already verified 32-byte footer, including metadata, full
particle catalogue, gas fields and derived witness. No numerical
tolerance, binary patching or cross-build resume. Require all six
state comparisons and all original scalar and physical checks before
submitting the 64³ tests. Preserve same-build byte-exact restart checks.

This correction was written after inspecting the original file layout
and one end-state pair. It changes the comparison procedure only.
