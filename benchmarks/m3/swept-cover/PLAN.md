# Exact distance exclusion for the moving Voronoi support proof

17 December 2026 UTC · [M3](../../../docs/ROADMAP.md) · [Control](../owner-slopes/README.md)

A site that can touch the moving owner cell at any time has initial
periodic separation at most $2R + 4M$. Here $R$ bounds the initial
cover radius and $M$ bounds each displacement after removing common
translation. Each point remains within $R+M$ of some generator and
the two generators can move by at most $2M$ relative to one another.

Keep the broad candidate bins from $d^2 \le 8R^2+32M^2$. Within
these bins form $q=d^2-4R^2-16M^2$. Keep the image when $q\le0$
or $q^2\le256R^2M^2$. The positive branch squares two nonnegative
numbers. This avoids square roots and retains equality in exact
dyadic arithmetic. A site stays if any periodic image qualifies.
The exact kinetic predicates then check the remaining real sites.
The configured plane budget applies to this smaller inventory.

## Checks and reporting

* Test the equality boundary and a single dyadic increment on either
  side. Include rigid translation, periodic corner ties, input order,
  wrapping, a collision, a topology event and insufficient budget.
* Compare `--owner-slopes` against the same path with `--tight-path`
  before the restart reader. Use the same irregular 4³ and 8³ Lloyd
  shear, two-rank prefix and 14 resumed updates as the control.
  Preserve every accepted native file, physical and clock diagnostic
  and all magnetic work counters. Confirm rank-local site counts on
  every reopening. Reject any increase, changed active population or
  loss of an owner. Check a fresh run against the preceding build.
* After the build, replay and corruption checks, repeat the four
  paired timings on each layout in the same order as the control.
  Report offsets, regressions and order effects. These single-host
  runs do not establish inter-node scaling. The full catalogues
  of sites, velocities and surface metrics remain replicated.
