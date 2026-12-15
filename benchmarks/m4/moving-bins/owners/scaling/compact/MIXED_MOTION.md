# Cell and face motion on individual timesteps

## Scope

The opt-in topological owner Lloyd path can compute scalar motion
rates on the rank that uses them. This path requires incident polygon
support, owner columns and either validated peer halos or a single
rank. The original complete calculation still handles synchronized
ticks, uniform-volume FFT candidates and layouts without peer halos.
The reference trajectory, timestep decisions and physical methods
are unchanged.

## Dependencies

On each eligible tick the rank uses the owned cells and builds
the static curl and screened correction on the same local rows.
It differentiates the exact polygon moments only for incident faces.
It also evaluates the normal speed on every face assigned to this
rank for the Riemann solve, including faces with two remote endpoints.
The right incidence supplies the lifted separation even for a
periodic self-image. Volume and first moment rates use the original
compensated incidence order.

The completed screened matrix supplies both directions of the
subscription graph. The row contains every sample needed by the two
donor fits, including structural zeros. Its transpose identifies
the ranks that need each owned value. A rank integrates each local
cell once and sends four binary64 values per subscribed cell,
the volume derivative and the three centroid velocity components.
The MPI caller checks peer identities before transferring data.
A malformed or repeated exchange fails before installing any rows.
The time derivative of the curl then reads local and imported
samples. Extra fits used solely by limiters and flux traces have
no time derivative on this rank.

## Reading the counters

Each `SCALAR` line reports the rank, tick, count of owner integrals,
remote sends, imported rows and scalar face rates. Each remote
row costs 32 bytes. The peer key check costs 32 more bytes per
remote rank and exchange. The measured receive counter omits
separate agreement collectives and transport protocol overhead.
The two rollback fixtures also charge the first two advances that
were rejected and replayed.

## Two-node measurements

The [archived comparison](../../../../../../tests/reference/m3_mixed_motion/edd5d603e2/README.md)
covers the 16³ switching wave with 16 ticks, 12 of them at mixed
clocks. The two executables used identical physical settings and
the same rank placement within each job. Serial job 5141 provided
an independent image for each executable. Jobs 5158 and 5159 each
ran three pairs in alternating order on eight unshared CPUs.
Times below are medians over three executions of each build.
The advance time uses the slowest rank in each execution.

| MPI × workers | Wall seconds, control → trial | Advance seconds, control → trial | Wall change | Extra bytes received |
| --- | ---: | ---: | ---: | ---: |
| 4 × 2 | 29.359 → 30.009 | 22.472 → 23.164 | +2.21% | 2,664,960 |
| 8 × 1 | 34.525 → 34.279 | 27.466 → 27.229 | −0.71% | 4,469,760 |

The mixed ticks require 12 × 4,096 = 49,152 cell integrations per
trajectory when each cell is integrated once. The dense reference
performs this work on every rank. Each of the new runs measured
exactly 49,152 across all ranks. The corresponding totals for face
rates include assigned producers outside the local incidence list.

| MPI × workers | Dense cell evaluations | Measured cell evaluations | Dense face evaluations | Measured face evaluations | Imported cell rows |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 × 2 | 196,608 | 49,152 | 589,824 | 203,280 | 83,136 |
| 8 × 1 | 393,216 | 49,152 | 1,179,648 | 250,842 | 139,008 |

The dense counts follow from 4,096 cells and 12,288 faces per rank
on each of the 12 mixed ticks. The receive increase matches
32 × (imported rows + 12 × ranks × (ranks − 1)) bytes per run.
All 17 REANA histories and all paired Slurm comparisons matched
the control after the new charges were accounted for. The timings
show no consistent speedup across layouts. These two equal-core
jobs do not determine strong or weak scaling.

## Remaining work

Each rank still holds the accepted geometry, global ordinal maps,
the velocity catalogue and the synchronized parent. Restricting
motion rates alone cannot establish distributed mesh scaling.
The next step is to reconstruct only the geometry needed by local
face producers, stencils and sweep checks, including at a change of
ownership. The final strong and weak scaling tests need the complete
distributed path.
