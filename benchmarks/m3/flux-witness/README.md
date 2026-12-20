# Bounded flux storage at a Lloyd close

20 December 2026 UTC · [Earlier single-writer protocol](../../m4/moving-bins/owners/scaling/compact/LLOYD_CLOSE.md)

The optional distributed Lloyd close uses the final fluxes to verify a
native restart. The next window computes new rates and face fluxes.
Use consecutive intervals of at most 512 canonical face ordinals. Each
left owner contributes one sealed packet per interval, including an
empty packet for an idle producer. The interval identity includes the
clock, owner cut, state commitment and both bounds.

The writer walks the geometry in order and consumes each row from its
expected owner. It streams the native field, rates and face records
through the existing SHA-256 implementation. Every rank votes on the
decode and packet digests before another exchange. A failed trial drops
the partial digest. The final receipt and checkpoint format are unchanged.

## Checks fixed before the comparison

Use the [irregular Lloyd shear](../incident-clocks/PLAN.md) in a periodic
unit cube with binary64 ideal MHD, γ = 5/3 and unit permeability. Keep
the original schedule, conservation, positivity, divergence and projection
checks. Compare the dense witness against widths 1, 37, 512 and the full
mesh. Exercise signed zeros, noncontiguous owners, idle senders, missing
or stale packets and a resealed finite change. On four MPI ranks reject
a missing second packet after a successful interval and require exact
parent restoration and retry after migration.

On Slurm, build the serial and MPI examples together. Compare every
scientific tick and final native file against serial on 4³ and 8³.
Restart a two-rank pending image with the last rank as reader on a new
layout. Check the original solver's native payload separately, allowing
the executable identity and enclosing checksums to differ across builds.

The `FLUXBLOCKS` record lists rank, step, rounds, largest row count and
peak combined sealed packet bytes for a single interval. Each row has
72 bytes and each envelope including metadata has 120 bytes. The writer
counts all packets including its own. Other ranks count their outgoing
packet. Compare with the corresponding unpartitioned exchange. Retain
the added traffic and collective rounds. These counts exclude the
already resident incident rows, the accepted mesh, field and rate
arrays, hash scratch space, transport buffers and allocator overhead.
They do not measure total memory savings or establish M3 scaling.
