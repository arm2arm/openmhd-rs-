# Accepted operator cells

20 December 2026 UTC · [Earlier compact incidence comparison](../accepted-rings/README.md)

The moving operator already owns a shared immutable geometry through
its face view. It also collected every cell's ID, winding, centroid
and volume into a separate vector at every construction, including
on ranks retaining just a subset of incident faces.

The shared operator now reads a cell by its existing global ordinal.
The centroid remains the sum of generator position and centroid offset
in that chart. Check every ID, centroid, volume and the total volume
in the original order. Dense and imported operators retain their
arrays. An explicit contiguous slice request on the shared operator
materializes the array once for that instance.

## Checks fixed before the comparison

* Compare direct and ordered cell reads with the complete operator,
  including winding and periodic lifts. Exercise the contiguous slice
  from two threads and check that another clone stays unmaterialized.
  Keep the empty, selected and complete ring tests and the invalid
  neighbour controls. Exercise rollback, pending restart and reopening.
* Compare the parent integration `a1521101` with this change using
  [the irregular periodic fixture](../incident-clocks/PLAN.md) and
  [the previous owner-slope controls](../accepted-rings/README.md).
  Retain binary64, ideal MHD in code units, γ = 5/3, unit permeability,
  one worker per rank and all original thresholds. Run serial 4³ and
  8³ trajectories and two-rank prefixes. Resume on two nodes at four
  and eight ranks respectively, reading on the last rank with mesh
  audit. Require exact native checkpoint identity with serial within
  each build, identical scientific payloads across builds and identical
  tick histories. Keep the four-rank rollback faults.
* Require zero extra slots in the shared operator on every profiled
  drift and reopening. `OPCELLS` and `OPENCELLS` report rank, tick,
  global cell count, resident projected slots, bytes per slot and
  shared flag. Derive the previous array payload from the global count
  and measured Rust row width. Report whole-process RSS and time
  separately. The original supported geometry, face catalogue,
  selection masks, winding keys and degree counts are still global.
  This comparison covers one duplicated array per operator.
