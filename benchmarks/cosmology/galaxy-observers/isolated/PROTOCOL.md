# Isolated populated-host archive check

30 December 2026 UTC, before reading any particle rows. Use only the
original and fivefold thermal and kinetic stellar-winds endpoints at
frame 100 (500 Myr), the common time covered by all four final restarts.
The merger-3d rows alone have no coeval particle catalogue. No synthetic
objects, new simulation, cosmological selection or new physical limit.
Skip unavailable files and identify them. Preserve any failure.

* Bind each run to the existing evidence.json workflow, final restart
  SHA-256, frame index, native history and worker receipt. Require the
  restart footer and layout, time, counters, gas count and mass ledger.
  Check global u64 uniqueness and range across current bodies and cells,
  the full initial collisionless ID range and component counts, birth
  times, next-name, adaptive split and merge accounting. Report holes
  in the live ID set instead of replacing lost IDs. Check young mass
  against cumulative drawn, and total component mass against native
  history to relative 1e-10. No across-resolution particle correspondence.
* Count dark, old disc, bulge, new stars, holes and gas separately.
  Use double-precision body coordinates and masses, and the original
  mass-weighted bulge centre. Compare stellar aperture counts and masses
  at 2, 10 and 30 physical kpc. Use the paired MWflow01 frame for
  gas centroids only (f32 bulge-relative), cross-check row order using
  the f32 masses and internal energies and compare its disc and young
  stars with the restart. Report gas boundary uncertainty from rounding.
  Include all current gas, counting launched mass only as an event ledger.
* Independently link actual DM particles within 0.2 × 500 / Ndm^(1/3)
  physical kpc, isolated Euclidean distances, and retain every group
  with at least 64 members. The 500 kpc gas box sets an explicit scale,
  not a cosmic mean density. Reuse parent-halo geometry and the observer
  on these groups in a translated coordinate frame large enough that
  no minimum-image shortcut is possible. Require the largest DM FoF
  mass as primary (tie by lowest leader), report separation from bulge
  and whether closest, and require the complete exclusive R90 assignment
  and field accounting to agree with an independent Euclidean reduction
  at 1e-10 relative or 1e-12 absolute in native units. Include overlap
  counts. Expose ambiguous and absent hosts. No single object establishes
  a population, cosmic SFR density, host completeness or convergence.
* Quantify the four single-realisation endpoints without fitting or
  claiming causation. These are read-only reductions on archived outputs.
