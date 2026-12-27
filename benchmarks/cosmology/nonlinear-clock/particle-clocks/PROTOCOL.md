# How concentrated is the response to each clock setting?

Supplement to the [matched adaptive histories](../ADAPTIVE.md) for
[#66](https://github.com/arm2arm/openmhd-rs-/issues/66), 27 December
2026 UTC. This analysis was specified **after** the coarse, fine and
local runs completed and before reducing the particle differences.
It is descriptive. All previously registered comparisons and failures
stand. No new experiment, pass threshold or halo classification is added.

Use the same 512³ particle mesh and 0.01 comoving Mpc/h softening in
every pair. Require the registered launch record, compact clock checks,
all synchronized native file hashes, full trajectory audit and matched
ID and mass arrays. Compare all 262,144 particles at each of the three
registered scale factors. Keep the 256³ mesh case out of this comparison.

| Response | Final state minus baseline at each epoch |
| --- | --- |
| Halve maximum Δ ln a | fine − coarse |
| Quarter local η | local − coarse |
| Halve maximum Δ ln a at tighter η | joint − local |
| Quarter local η at smaller Δ ln a | joint − fine |
| Interaction | (joint − fine) − (local − coarse) |

The first two rows form the three-history report. The last three
require the joint history and a separate four-history report. Measure
minimum-image position displacements in the periodic 100 comoving
Mpc/h cube and peculiar velocity differences in km/s. Count particles
whose raw subtraction needs a periodic correction. Use the negative
branch at an exact half box. Reapply the minimum image to the
interaction. Check that differencing along the other axis gives
the same interaction to binary64 rounding.

Report RMS Euclidean length, median, 95th and 99th percentiles (linear
interpolation), maximum and its smallest particle ID. Sort by decreasing
length and then increasing ID. Measure the share of the squared norm
from the largest 2,622 responses (the upper 1% rounded up). Report
the dot-product cosine between the first two vector fields and the
number of common IDs in their upper tails, separately for displacement
and velocity. Mark relative quantities undefined when a denominator
vanishes. These are endpoint sensitivities. The stored clock histograms
cannot identify individual particles' historical bins. Neither the
short-restart thresholds nor the full-history power decisions apply to
these statistics.
