# Which haloes change the 256–511 count? (#66)

Registered 29 December 2026 UTC at f9f670a61 before reducing the new
overlaps. The [full history verdict](../RESULTS.md) is already known.
This is a diagnostic of that failure. Keep the entire
[protocol](../PROTOCOL.md), all four clocks and all three softenings.
Do not replace a clock, change a force, choose a preferred softening,
tune a bin edge or use an uncertainty estimate as a new limit.

* Download the eight om26-sah27f and five om26-adpf26 REANA trajectory
  packets by the names in the two full provenance files. Check SHA-256
  of each packet and its files against the workflow records. Reapply the
  full reader to the twelve primary runs including power, with the
  registered limits. Retain the original failed decision. Use the extra
  256³ mesh case for a final force-resolution diagnostic only.
* At a = 1 rebuild FoF from native positions on the periodic 100 Mpc/h
  cube with linking length 0.2 initial mean spacings. Check equal masses
  and identical ordered IDs. Use all six unordered clock pairs per ε in
  coarse, fine, local, joint order. Also compare adjacent softenings
  from small to large for each clock and mesh → joint at ε = 0.01.
  The two time diagonals, mesh and softening edges are diagnostic.
  Reconcile all available registered counts, limits and membership.
* Use the [existing ID overlap rules](../../../ADAPTIVE_OVERLAP.md).
  Here the arrow runs from candidate to reference and the reported
  change is **right minus left**. A split has multiple retained right
  groups each drawing a strict majority from one retained left group.
  Reverse this for a merger. Keep ties, all nonreciprocal groups, their
  best counterparts including below cut, and reciprocal crossings of
  128, 256 and 512 in both directions. Count a jump over both edges at
  both, with cancelling signs. Reconcile each bin exactly. Use direct
  pairwise links to locate the failed-edge events on both other clocks,
  without assuming transitive matches. No link establishes a physical
  merger in time.
* For both tested bins give the original reference-based limit, raw
  square-root count scales and the eight equal spatial octant counts.
  Assign each retained group to its mean position unwrapped about its
  smallest-ID member then wrapped into [0,100), split each axis at 50.
  Use the same omitted region on both sides. For octant differences d
  report the full-volume delete-one jackknife standard error
  sqrt((7/8) Σ ((8/7)(d − mean(d)))²). This measures spatial
  sensitivity within one correlated realization. It does not estimate
  integration bias, give independent Poisson samples or modify a verdict.
* Run synthetic tests individually on REANA first, one CPU, one thread
  and 1 GiB per method. Then independently replay the affected four-clock
  final comparison as one coupled REANA reduction (one CPU, one thread,
  4 GiB). Use lossless ordered ID and binary64 position extracts from
  the verified files and an independent periodic cell list and union-find.
  Require identical partitions by ID and identical overlap accounting to
  the original SciPy-based reconstruction. Local work is read-only
  reanalysis of archived outputs. Any discrepancy blocks interpretation.

Only a demonstrated implementation error would warrant a separately
registered solver correction and dependent runs. The failed full-history
gate blocks further production escalation. Agreement of refined clocks
can inform a future validation design but cannot remove the failed edge.
