# Distributed search for moving endpoints

## Where the change applies

For the optional owner Lloyd solver with topological reconstruction,
a non-product opening mesh now uses distributed site discovery on
both mixed and synchronized ticks. The existing Cartesian shortcut
and serial reference are unchanged. Timesteps and the physical
discretization are unchanged.

Each rank drifts its own generators from the original wrapped sites
and windings at the common elapsed time. The ranks agree on the
path, velocities, elapsed time, support policy and ownership before
clipping. The [periodic directory](NARROW_SITES.md) supplies a
certified 2R neighbourhood for each owner. R is the covering radius.
Only the owner clips. The rank checks imported generators bit for bit
against the path and preserves the exact predicate and closure checks.

All ranks still receive the compact clipping certificates. To recover
a remote cell, the decoder resolves active planes by global ordinal.
It uses the local index when available and otherwise evaluates the
original trajectory at that ordinal. The two sides of each face are
checked against generators in the ordered cell output. Derivative
supports are restricted only when the existing mixed-clock rules
allow it. Full and incident catalogues have distinct generations.

## Irregular geometry on two nodes

Slurm jobs 5119–5121 compared one endpoint of a sheared periodic mesh
with the complete search. Every cell, incidence, face, signed winding
and required support agreed. The cube has unit width, a one-box
translation and alternating shear of 1/(128 n) in x with uniform
motion of −1/(128 n) in y. The initial jitter and shear keep one
generator in each bin. The partitions follow the Peano-Hilbert curve.
These are geometry checks, with no fluid or magnetic update.

| Endpoint | MPI × workers | Max indexed / total | Global faces | Most supports on a rank | Received bytes, trial / control |
|---|---|---:|---:|---:|---:|
| 4³ incident, one idle rank | 4 × 2 | 64 / 64 | 510 | 256 | 297,388 / 286,416 |
| 16³ full | 8 × 1 | 1,728 / 4,096 | 32,746 | 32,746 | 43,574,216 / 42,897,232 |
| 16³ incident | 8 × 1 | 1,728 / 4,096 | 32,746 | 4,955 | 43,574,216 / 42,897,232 |

At 16³ all eight ranks had 512 owned and 1,216 imported generators.
The index contained 57.8% fewer sites than the complete index.
The receive counter increased by 676,984 bytes, or 1.58%. These
counts exclude MPI protocol overhead and the separate hash agreements.
The idle rank stored no sites or derivative supports. It still
received the complete geometry certificates.

The maximum rank times were 5.916 s versus 6.090 s with full
supports and 5.724 s versus 5.692 s with incident supports. Each
case ran once, trial first. These times cannot establish a speedup.
The [dense polygon comparison](SYNCHRONIZED_POLYGONS.md) covers a
different operator and workload.

## Coupled checks

The [archived cases](../../../../../../tests/reference/m3_drift_sites/029c57b509/README.md)
compare 17 new REANA runs with the previous polygon reference. The 4³ gas fixture exercises the new search,
including a pending two-to-four rank restart and forced ownership
changes. It is too small to shrink the halo. At 8³ and 16³ the
switching wave exercises the Cartesian bypass. The physical histories,
divergence diagnostics and all checkpoint payloads agree after
independent validation of the build identities and seals.

The 4³ cut has no idle ranks. For P ranks and m remote generators,
each rank receives 185(P−1) + 4m bytes of bin announcements and
128(P−1) + 56m bytes of coordinate messages per drift. The latter
includes the direct-exchange size words. There is one extra packet
producer per rank per tick. The rejection fixtures at three and
eight ranks also charge the first two drifts before rolling back and
replaying them. The audit checks each charge separately
from the older solver traffic. All timings and resident set sizes are
excluded from the equality check.

## Remaining M3 work

The current path keeps the initial generator and velocity maps, the
global ID directory, the ordered output mesh and synchronized fields.
It still gathers certificates from every rank. The next comparison
should reconstruct only incident geometry for a mixed tick and then
check the screen, field rows, fluxes and restart against these records.
The final two-node strong and weak scaling campaigns require that
integrated path.
