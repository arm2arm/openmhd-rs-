# Owner-local geometry during adaptive gas and particle kicks

20 December 2026 UTC · [Gravity schedule and first comparisons](HELD_SLABS.md)

## Timing diagnosis

Slurm jobs 7235–7241 used temporary timers at 7888363b on the
existing first-block driver. Six profiled traces agreed with the
unmodified mixed or fine reference. Native checkpoints also matched
within each schedule for the profiling build. Each rank used one
CPU. At four ranks the slowest process spent 67.32 s advancing 16
gas ticks out of 74.34 s elapsed. Opening took 33.73 s and geometry
during the ticks took 33.18 s. Rebuilding the tessellation accounts
for 32.30 s of the latter. The distributed force calls including
final gathers took 0.057 s in total. The two-rank run without slabs
took 74.22 s. Serial elapsed time was 70.76 s. These single observations
identify where the run spent time. The profiling code is separate
from the following candidate.

## Checks specified before measuring the candidate

The previous gravity path calls `distribute_routed` for the moving
gas at every subinterval. Test the existing `distribute_local_lloyd`
route instead. Keep particle and gas sources, weights, masked
solves, gas caps, Lloyd iterations, geometric certificates, fluxes,
checkpoint encoding and physical acceptance thresholds unchanged.
Use the same 8³ long force on 64 gas cells and 64 particles before
mass edits in the periodic unit cube. Keep the 5/3 ideal gas, G = 1,
binary64, fixed scale factor and interlaced cutoff 3.

1. Check the allocator and full gas endpoint against a serial
   post-split run after rejecting and retrying an unavailable force.
2. On two nodes compare both geometry paths with the same executable
   for the first mixed block at two and four ranks. Include the
   fine-clock control and a serial reference. Require complete
   native bytes and all recorded physical values to match for each
   schedule, including the independent divergence readings.
3. After the opening checks, resume on four ranks from a two-rank
   file through block four. Require the uninterrupted endpoint, each
   owner commit, pending transfers and the original work limits.
   Report elapsed time and rank memory. Retain all failed attempts.
   This test does not qualify long-term gravity or distributed storage
   of the complete synchronized mesh.

## Initial topology stop

The original 4³ unit test in job 7259 split one site on a regular
grid before enabling Lloyd motion. A non-simple vertex stopped the
step before the injected closing force. Slurm 7263 reproduced the same
geometry error on the new route, the original owner route and the
serial path. Each left the post-split parent unchanged. Keep this
failure as a rejection control. Job 7264 used the existing live
benchmark's irregular sites and interval of 2⁻²⁰ with the same
single-site split. The closing callback was reached, the failure
restored the parent and the retry matched four serial events and the
native endpoint. This does not resolve a non-simple moving vertex.

The next pilot used the normal adaptive MPI transport. Jobs 7273,
7275 and 7277 stopped at the direct communication plan check before
any accepted endpoint. The original owner driver enabled peer halos
but selected a dense transport. The local Lloyd path also needs
sparse delivery for its restricted projection. The new selector now
requests both settings, preserving the original routes. No validity
check or physical threshold changed.
