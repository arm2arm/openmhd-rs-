# Owner-local instantaneous mesh motion

Registered 15 December 2026 UTC. Repeat the 12 [supported geometry
comparisons](SUPPORTED.md) in the same dimensionless periodic unit cube.
Keep the original site, cut, winding and affinity rules. Use the same
source for the reference and the rank-local calculation. Pass only the
owned generator velocities to the local path. Reuse an endpoint exchange
plan across the three fields below.

For zero-based generator index i and component multiplier m in (17,23,29),
use (((i+1)m mod 61) − 30)/256. Then add (1/2, −1/4, 1/8) to that field.
Finally use only this constant translation. All calculations use binary64.
The local and replicated S3–S4 branches must give identical normal speeds,
speed gradients, integrated volume and central moment fluxes, cell volume
derivatives and centroid velocities, including across winding and rank cuts.

Require the absolute total volume derivative, the face normal boost
residual, the volume derivative change and centroid velocity boost
residual to be at most 2e−12 in code units. Apply the same bound to the
constant translation with zero volume derivative. This diagnostic is
specific to instantaneous kinematics. It cannot certify finite-time
sweeps, induction, shocks or a complete timestep.

Test three collective errors before the comparison. Reject a shortened
cut, a velocity missing on one producer and a nonfinite row on one
producer. Require the original plan to remain usable after the two
velocity errors, including with empty ranks. Audit one 32-byte subscription
digest per remote rank and three binary64 components per unique remote
endpoint per field. Recheck all cell, face and certificate counts against
the previous archive. Keep the integrated solver unchanged.
