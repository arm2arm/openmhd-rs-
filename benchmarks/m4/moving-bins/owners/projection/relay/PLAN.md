# Avoid duplicate inter-node sends in the screened curl

14 December 2026 UTC · [Preceding comparison](../README.md) · M3 and M5

The 8³ switching wave with 48 ranks used 639 MiB of repeated vector
payload in a 724 MiB advance. Determine which of those bytes cross
shared-memory domains. Test a transport change only. Preserve the
Peano–Hilbert cuts, cell and face work, timestep schedule, correction,
deterministic reductions, failure stops and native checkpoint format.

For each sparse vector row and each remote MPI shared-memory domain
select one of the actual subscribers. Send the value to that rank once.
Forward within its local communicator to all other subscribers. Leave
the scalar reduction and sparse one-time exchanges alone. Measure the
direct remote subscriptions, distinct (row, remote domain) pairs and
actual cross-domain payload. Count double values, excluding collective
control, framing, and network protocol overhead. Check that the total
received payload and every destination remain unchanged. Reject invalid
inputs collectively before returning even on ranks with no rows.

## Tests

1. Test the routing plan on interleaved, uneven domain membership,
   empty receivers, local traffic and several destinations per row.
   Exercise inconsistent inputs and retry across two nodes. Preserve
   the existing failure controls, correct results and old CLI defaults.
2. On nnewl2 compare direct and forwarded delivery on the switching
   8³ wave before scaling. Compare all 16 serial ticks and complete
   native final files, including a split run changing MPI layout with
   pending flux. Stop on any difference, a rejected trial, nonpositive
   gas density or pressure, budget above 1e-10, geometric residual
   above 1e-12 or projection residual above 1e-9.
3. Double the linear size to 16³ for the same four windows. Keep the
   reference method and switch at the same time. Measure resident
   memory, time and payload, including a shared magnetic solve control.
   Repeat paired timings in alternating order at fixed core count on
   two nodes. Record the CPU masks and check overlap. Retain all
   results including slowdowns. No general scaling or release claim.
