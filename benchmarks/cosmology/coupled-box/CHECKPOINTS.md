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

## Gravity identity on resume

The [coupled reader](../../../crates/cosmology/examples/coupled/restart.rs)
now distinguishes `c2-treepm-face-work-v2` and `c2-layer-face-work-v2`.
The paired layer impulse and TreePM without face work retain their v1
tags. Native source and executable checks still run first. They already
prevented a restart across separate binaries. The new tags also protect
the shared code when a single executable supports both force laws.

For same-build `c2-fixed-face-work-v1` metadata, the old layer controls
were `crossing`, PM 64, θ = 0, 192 or 384 steps, and either 8³ or 16³
with ε in {1/8, 1/16, 1/32}, or 32³ with ε = 1/16. In that set, the
limited-linear face policy identifies layer gravity. The Drift policy
could mean either law, so both readers reject it and require a fresh
run. Outside that set only Drift TreePM is accepted. These rules do
not migrate historical files across builds or change the archived
comparisons above.

[All 18 REANA controls](restart-law/provenance.json) passed on
`18ab22f8cb`. Each exact test ran with four CPU threads and 6 GiB
in its own workflow. Both example harnesses checked the two force
tags, ambiguous legacy metadata, clock, reconstruction, softening,
inventory, kick work and continuation between scheduled outputs.
The sheet harness also checked paired and unpaired impulses and
output path collisions. These tests exercise the reader. They
leave the measured heating and entropy failures unchanged.
