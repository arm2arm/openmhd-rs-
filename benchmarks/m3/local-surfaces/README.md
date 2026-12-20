# Accepted face storage

Measure the accepted geometry itself before changing its representation.
Every shared face stores a tensor pointer and an inline optional fallback
chart. Only faces with uncertified triangle weights need that chart.
Remote faces have no polygon, and only incident and assigned flux faces
retain a tensor in the owner-slope route.

## Registered controls

* Instrument `b5c28e49` to count face slots and their actual size,
  resident tensors and fallback charts, and allocated polygon and
  exact-chart array bytes at each profiled acceptance. Compare all
  allocation components, including changed local overhead. Report
  request sizes separately from allocator overhead and process RSS.
* Test ordinary, missing and exact-chart records. Check a fully retained
  mesh, a clipped incident fan and a flux-only transfer. Keep the dense
  oracle, reciprocal geometry, closure, winding and missing-row checks.
* Repeat the [synchronized owner controls](../owner-witness/README.md)
  on both sources. Run serial 4³ and 8³ trajectories, two-rank pending
  prefixes and two-node four- and eight-rank continuations. Bind one
  worker to each rank. Use binary64 ideal MHD in code units, γ = 5/3,
  unit permeability and the same irregular periodic Lloyd fixture.
  Keep the last-rank reader, parent audit and four-rank rejection test.
* Require byte-exact serial and resumed checkpoints within each build.
  Compare scientific payloads across builds and all physical ticks,
  positivity, geometric conservation 1e-12, budget 1e-10, projection
  1e-9, halo traffic and full owner inventories. Compare process
  high-water RSS and slowest rank time without changing any threshold.
