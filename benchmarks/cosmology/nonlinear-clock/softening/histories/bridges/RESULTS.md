# The two halo pairs join through different particles on different clocks

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**The full clock comparison still fails.** At ε = 0.02 comoving Mpc/h
the coarse and local runs have 35 and 42 groups with 256–511 particles.
The gap of seven exceeds the limit of 6.48074. [Earlier work](../matched-objects/RESULTS.md)
identified two of those seven entries as large membership changes with
little change in enclosed mass. Here we trace their links at a = 1.
The five smaller crossings are outside this study.

## Which pairs of particles connect the groups?

Take the coarse groups **742 and 234278** (234 and 82 members) and
**5580 and 1549** (182 and 99 members). Track these four ID sets in
every snapshot. For each pair, the critical length is the first
distance at which a single connected group contains more than half
of each original set. This permits paths through any of the 64³
particles in the periodic cube. The registered friends-of-friends
length stays at **312.5 comoving kpc/h**. A negative margin means the
two majorities are connected there. All 14 critical edges were unique.

| Primary | Clock | IDs at the critical length | Length (kpc/h) | Margin (kpc/h) | Indispensable edges at 312.5 |
| ---: | --- | --- | ---: | ---: | ---: |
| 742 | Coarse | 13223–250983 | 334.56 | +22.06 | Separate |
| 742 | PM only | 872–242791 | 266.64 | −45.86 | 0 |
| 742 | Local only | 234470–246757 | 272.65 | −39.85 | 1 |
| 742 | Joint | 242471–246563 | 315.61 | +3.11 | Separate |
| 5580 | Coarse | 1613–30033 | 320.79 | +8.29 | Separate |
| 5580 | PM only | 1612–259723 | 280.45 | −32.05 | 1 |
| 5580 | Local only | 5580–9998 | 292.64 | −19.86 | 3 |
| 5580 | Joint | 10125–17803 | 333.61 | +21.11 | Separate |

PM only halves the maximum Δ ln a to 0.00125. Local only reduces η
from 0.00125 to 0.0003125. Tightening either clock alone joins both
pairs. Tightening both separates both pairs again. Neither coarse
critical edge comes within 312.5 kpc/h on any refined clock. In
particular, making those two edges shorter would miss the paths
responsible for both new memberships.

## When does a single edge matter?

At the original link length we removed each edge of a spanning tree
in turn. Any single edge whose removal splits a group must be in that
tree. We kept each deletion that separated the two majorities. Every
listed deletion brings the primary below 256 particles. These are
independent deletions from the same graph.

| Primary | Clock | Removed IDs | Primary side | Other side |
| ---: | --- | --- | ---: | ---: |
| 742 | Local only | 234470–247015 | 204 | 102 |
| 5580 | Local only | 1868–9998 | 179 | 101 |
| 5580 | Local only | 5580–9998 | 178 | 102 |
| 5580 | Local only | 5580–21900 | 177 | 103 |
| 5580 | PM only | 1612–259723 | 188 | 97 |

For 742 under local refinement the critical edge is already present
on coarse. A **different** edge, 234470–247015, holds the joined
306-particle group together at the registered length. Those IDs are
254.58 kpc/h apart on local, 609.75 on coarse, 747.83 on PM only
and 623.81 on joint. On PM only no single deletion separates the two
majorities.

For 5580, the local connection depends on the chain
**1868–9998–5580–21900**. Only its last edge exists on coarse, only
its first on joint, and none on PM only. The indispensable PM-only
edge lies outside the linking length in all three other Rust snapshots.
The [signed margins](margins.tsv) follow all 18 distinct critical or
indispensable ID pairs across seven catalogues, in comoving Mpc/h.

GADGET-4 connects the 742 pair on all three settings, with no
indispensable edge on any of them. For 5580 the base, time and force
critical lengths are 313.86, 348.02 and 308.97 kpc/h. Only the force
case joins them. It depends on both 1613–259853 and 5581–259853.
These controls use ε = 0.01 and PM 128³. They also change the force law
relative to the Rust clocks above.

## Could one time shift explain the count difference?

**Neither coarse pair can join within one PM cap at the recorded
velocities.** We held the final velocity slope dx/d ln a = v/H₀ fixed
for each particle and allowed a common shift of either sign through
the entire maximum interval. Even combining all edges that can exist
at *any* time in that range leaves both coarse pairs separate. The
shortest distances reached by their two critical edges are 322.62
and 320.68 kpc/h. Both PM-only joins survive even when retaining only
edges present throughout the interval.

| Clock | Maximum shift in ln a | 742 | 5580 |
| --- | ---: | --- | --- |
| Coarse | ±0.0025 | Always separate | Always separate |
| PM only | ±0.00125 | Always joined | Always joined |
| Local only | ±0.0025 | Always joined | Splits at −0.0025 |
| Joint | ±0.00125 | Joins at +0.00125 | Always separate |

The two variable entries required a [common time check](AMBIGUOUS.md)
because the first [bounds](KINEMATICS.md) allow different edges at
different times. At the specified backward offset the local 5580–9998
link reaches 316.10 kpc/h and the group of 280 separates into groups
of 181 and 102. At the forward offset the joint 242471–246563 link
reaches 312.38 kpc/h and the 210 and 96 groups connect in a group of
304. Membership can also change at the outskirts. These examples give
one common offset per case, without measuring the first crossing time.
The [timing table](timing.tsv) gives the length bounds and outcomes.

Every saved snapshot already ends at a = 1. This linear calculation
identifies two sensitive connections. It leaves out acceleration and
the accumulation of integration and force errors. **There is no basis
here for adjusting the last drift or a clock limit.** The coarse
memberships cannot be reconciled with the PM-only ones by any such
shift. To investigate an accumulated error one would need matched
intermediate positions, velocities, forces and active time bins for
these IDs before their paths diverge.

The [original halo failure](../RESULTS.md) and [separate joint match
at ε = 0.01](../../../MATCHED.md) stand. All 24 diagnostic REANA jobs
verified on archived inputs. No trajectories were rerun. See the
[registration](PROTOCOL.md) and [reproduction instructions](REPLAY.md).

The [subsequent clock traces](../link-traces/RESULTS.md) follow these
IDs at both earlier output epochs. They separate inherited differences
in position and velocity from the response to a single clock change.
