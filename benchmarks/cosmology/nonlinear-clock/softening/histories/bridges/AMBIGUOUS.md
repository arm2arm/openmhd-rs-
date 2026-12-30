# A common time for each unresolved case

30 December 2026 UTC, after the [kinematic bounds](KINEMATICS.md).
The joint graph for 742 and local graph for 5580 give different answers
on their persistent and possible edges. Coarse separates both, local
joins 742 and joint separates 5580 throughout. The PM-only bounds have
yet to return. Retain the original bounds in every case.

For each ambiguous result only, take the previously measured critical
ID pair. If the majority groups are separate, choose the time of minimum
linearized distance for that pair. If joined, choose the time of maximum
distance. Use the same signed shift for every particle within the same
PM cap as before. Break equal endpoint distances toward the negative
offset. Reconstruct the graph at 0.3125 comoving Mpc/h. A reversal
gives one example of a common shift. An unchanged answer still leaves
the full interval unresolved. Do not retry at another time.

For transport, select all connected components touching any original
contributor in this pair through the full velocity search radius,
computed on the ordered periodic catalogue with SciPy. A particle
outside cannot connect for any allowed offset by the triangle
inequality. Record the input digest. Require the persistent, possible
and unshifted group identities, sizes and overlaps to agree with the
full REANA job before interpreting a shift. Check a periodic crossing
and the two opposite time choices in separate concurrent synthetic
REANA jobs. Then run one workflow per ambiguous pair as each verified
bound becomes available. Each uses one CPU, one thread and 1 GiB.
