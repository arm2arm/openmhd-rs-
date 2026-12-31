# A compact face comparison for expanding compression

30 December 2026 UTC. The [limited linear comparison](../RESULTS.md)
underpredicts the gas fundamental and reverses the magnetic effect on
both paths, even when integrating exact cell volumes. Is the face
method sufficient to recover growth on this geometry?

Repeat the [same experiment](../PROTOCOL.md) with the existing
`CompactCellAveragesHlld` traces on both paths. This method fits
quadratic curvature, refits a compact gradient, and uses the full
HLLD weight with its normal HLL fallback. It supports nonuniform
cells. This change tests reconstruction and flux together. Preserve
the original fixed Cartesian Drift and failed linear results. Use
`--fixed-compact` and `--planes-compact` with distinct checkpoint and
record identities. All other physical inputs, clocks, resources and
limits carry over exactly. Require the registered centroid growth
decision even if the integrated result is closer. Also report the
sign and size of the guide contrast against the two-fluid prediction.

Check formatting, targeted Clippy, all example tests and motion
reader controls. Then require four homogeneous solutions, then the
eight 8³ warm cases, and only after those pass the eight 16³ warm
cases. One REANA workflow per test or case, concurrent peers, a single
Linux release and one CPU per workflow, 2 GiB for Rust, 1 GiB for
Python. A failure stops escalation. Keep all failed cases.
