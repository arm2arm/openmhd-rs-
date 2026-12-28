# Can the closing correction be confined to periodic face pairs?

Registered 28 December 2026 after the [centered flux split](TRANSPORT.md)
and before the following reduction. Use all 256 frozen face-work steps.
Hold the opening kick, mass, magnetic state and accepted MHD transfers
fixed. Keep direct gravity everywhere except the normal component
of the closing impulse in pairs across the periodic gas boundary.
This changes **no core impulse**. It is an algebraic question on the
existing states. No later trajectory can be inferred.

In one coordinate, an opposite-side cell pair has two raw closing
impulses Iᵢ and Iⱼ. Define u = (Iᵢ−Iⱼ)/2. Subtract t u from the first
and add it to the second, with t between 0 and 1. This preserves
the common part and can remove at most the entire antisymmetric
part. The extra impulses are opposite and parallel to the actual
line of centres, preserving both linear and angular momentum.
At edges and corners the directions are orthogonal. No cell and
coordinate participates in two distinct pairs.

Let v be the original post-kick velocity. The exact kinetic energy
saved relative to raw gravity is

    S(t) = a t − b t²
    a = u (vᵢ−vⱼ)
    b = u² (1/mᵢ + 1/mⱼ) / 2.

Maximize each concave polynomial independently on [0,1]. For b > 0
the maximizing t is a/(2b) restricted to this interval. For b = 0
the impulse is unchanged. The sum of maxima is the exact capacity
of this class. Any positive saving up to the capacity is attainable
by multiplying all maximizing fractions by one common factor in
[0,1]. Recover the smallest such factor by bisection and check the
energy by direct subtraction of the new and old kinetic energies.

The required saving is the previously measured K − W. Require all
native digests, the original deficit to 10⁻¹⁰, all 3N² seam pairs
and an admissible positive thermal state after restoring kinetic
work. With a 10⁻¹⁰ guard, classify a capacity shortfall as excluded,
a positive margin with a constructive witness as feasible, otherwise
as unresolved. Report counts and margins, retaining any failures.
Only consider a live test of this restricted rule if all 256 steps
are feasible. No relaxation of the entropy or energy limits follows
from this diagnostic.
