# Could exact cell averages account for the observed entropy?

This is a follow-up calculation on the saved [entropy runs](PROTOCOL.md).
It was specified after seeing their first entropy budgets, before
calculating the following bounds. It changes no registered decision.

At a discontinuity, the pressure recovered from the average
conserved state includes unresolved kinetic energy. A large
p/ρ^γ alone need not imply a numerical error. Test the most generous
upper bound on this effect in the nearest 128 labels. Allow an exact
planar control volume to sample either or both incoming streams,
even if the actual cell shape could only sample one. The planar
reference neglects the fixture's tiny gravity and distant returns.

With unit incoming density and downstream density r, the observed
density ρ fixes the downstream volume fraction f = (ρ − 1)/(r − 1).
Keep values outside [0,1] separate. For the other cells, the volume
mean gas pressure is (1−f) p₀ + f p*. Incoming speeds have magnitude
one and downstream gas is at rest. The largest possible unresolved
kinetic energy density is (1−f)/2, attained for equal volumes of
both streams and zero mean momentum. The gas energy here excludes
the field. Allow even the magnetic variance of the exact tangential
field to turn into heat as an additional upper bound. Its energy
density is f(1−f) (Bz* − B₀)²/2. Hence

    p_max = (1−f) p₀ + f p* + (γ−1)/2 [(1−f) + f(1−f) B₀²(r−1)²].

Report the fraction above p_max from the archived p and ρ and the
mean and range of p/p_max − 1 at each nearest-pair event. Count as
above only if the fractional margin exceeds 10⁻¹⁰. Report the two
meshes and both incoming fields separately with all counts. A
violation rules out an exact volume average of these three planar
states as a full explanation. Falling within the bound cannot show
that a particular Voronoi cell actually samples the required volumes.
