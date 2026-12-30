# Do the two redshift-four source locations select comparable hosts?

Registered 30 December 2026 on `0678eb6eb`, after reviewing the
[initial comparison](../../../cooling-tables/coupled/parents/PROVENANCE.md),
the [dense selection](../dense/PROTOCOL.md) and [matched source clocks](../../../ultraviolet/paired/PROTOCOL.md).
The 64³ anchor and its 203-member group, nearest 32³ row, integrated
source results and initial phase checks are already known. Freeze the
following spatial and membership diagnostics before making new measurements.
No new solver runs, thresholds or release decisions.

## Inputs and identity

Use the two source-free a = 0.2 parents and the **direct** synthetic UV
continuations to a = 0.205 recorded in
[lower](../../../cooling-tables/coupled/lower/cases.json) and
[higher](../../../cooling-tables/coupled/higher/cases.json).
They start with exactly the two inputs and locations used for #546.
The later checkpoints are from #547 at 0.05 dex, seed 17, at different
natural step counts. The 27/54-step #546 scratch checkpoints are not
retained by [their driver](../../../ultraviolet/paired/paired_clock.py).
Do not transfer stellar identities, masses or outcomes between histories.
Check file, header, page and concatenated species digests, clocks, motion,
anchor settings, no unexplained trailing bytes and the registered thermal,
matter and volume invariants. Require relative baryon and volume closure
to 10⁻⁹ and positive thermal energies throughout the saved states.

At source-free revision `24caf2695`, the driver sorts gas and dark rows
every 64 steps. No initial particle ID accompanies those seven dark columns.
Matching phases or row numbers cannot establish a common Lagrangian object
at z = 4. In contrast, the C3 continuation at `9f183e1c2` disables the
permutation, uses the imported dark order and keeps the catalogue size.
Use dark row continuity only **within one resolution** from a = 0.2 to
0.205. Verify unchanged dark masses, and compare the anchor's two
components by exact row intersection. If the overlap fails to comprise a
strict majority of each component's mass, report the difference and do
not treat that pair as a continuing component.

## Geometry and selection

Reconstruct periodic friends-of-friends components on dark positions
alone at a closed link of 0.2 times the initial mean spacing. Use a
separate traversal and require identical labels to the existing
[reader](../../../../../scripts/cosmic_groups.py) on every row. Retain the
component containing row 13041 at 32³ and 126830 at 64³ for diagnostics,
regardless of membership count. Recover the exact 64³ opening membership,
gas count, dense gas count, component masses and position in the
[original selection](../dense/evidence/z4.json). Recheck the nearest
opening particle in the 32³ box against the [registered result](../../../cooling-tables/coupled/parents/nearest.json).

At each common epoch assign every dark member in one selected component to
its nearest particle in the other box within 0.15625 comoving Mpc/h, the
finer link. All dark particles are eligible recipients. Break distance ties
by lowest row in the recipient box. Repeat with the larger link 0.3125 as
a sensitivity check. Check the distances by a second periodic method using
27 images, requiring identical choices to within 10⁻¹² Mpc/h in distance.
A local export is sufficient only if its radius encloses every queried
point plus the full larger link. Require an exact mass partition among
the other selected component, other particles and missing neighbours.
Report **reciprocal spatial majority** only when strictly more than half
of each component's mass lands in the opposing component at the finer
link. This is a geometric measure, with many-to-one assignment permitted.
It is neither a particle bijection nor evidence of common ancestry.

Compare native 64-member eligibility and the shared nominal mass floor
of 64 coarse or 512 fine members. Repeat with the larger exact mass
floor after roundoff as in `51fbcbc3e:benchmarks/cosmology/host-resolution/RESULTS.md`.
A lower-count component remains unresolved regardless of proximity.
Report the number of eligible groups throughout each box separately from
the selected pair.

## Baryons and controls

Assign gas sites, live stars and the sink to the closest dark row within
one native link, breaking ties by row. Compare selected memberships to
an independent nearest search and reconcile totals with the saved source
ledger. Report all four mass carriers, gas site count, effective count
(Σm)²/Σm², peak physical gas density relative to the registered threshold,
and the count and mass above it. Repeat inside one common physical aperture
of 245 kpc/h around the logged **opening 64³ anchor position** in both
boxes, using comoving radius 0.245/a. Count points on the boundary.
This fixed location diagnostic does not follow the sink and is separate
from the actual seed algorithm. Never sum aperture and group inventories.

Use independent single-thread REANA jobs for the periodic geometry,
assignment, transfer and selection controls. Include seams and ties,
a chain connecting through the boundary, isolated and underresolved
groups, exact mass or distance boundaries, missing recipients, an
ambiguous overlap and corrupt inputs. After those controls pass, run
one analysis per resolution and epoch concurrently. Only then combine
the four verified outputs in a fifth analysis. Request one CPU and
up to 4 GiB per job for at most 900 seconds, with all thread counts
one. Preserve failures and report any unavailable comparisons. These
two states cannot establish convergence, sustained star formation,
stellar population statistics or the identity of a cosmological zoom
target. All earlier [C3 limitations](../README.md) remain in force.
