# How long does a Voronoi face have positive area?

A brief Voronoi face can transmit gas between its two cells even when the face is absent at the endpoints of a timestep. The five-generator sphere test gives candidate event times. A nearby sixth generator can clip the triangle or remove it altogether. This test checks the complete continuous trajectory of one nominated face against every competing plane. [Five-generator timing](CIRCUITS.md) · [Whole-path plane inventory](PLANES.md) · [Independent pointwise polygon comparison](CONTACT.md)

## Exact vertex and halfspace tests

Work in the chart of one real generator. If its displacement to an image is $d(s)$, the bisector row is $(a,b)=(2d,d\cdot d)$ for $a\cdot y\leq b$. The dimensionless time $s$ ranges from zero to one. Bounded wall rows use a fixed positive reference length times the outward unit normal and the relative wall offset. The registered unit box uses reference length one. An axial own image retains the full bisector coefficients including its box length.

For an ordered triple of planes let $\Delta=\det A$ and let $N_k$ be the determinant with column $k$ replaced by the offsets. The candidate vertex is $N/\Delta$ when the rank is three. Its slack numerator against another plane is

$$
P_j=b_j\Delta-a_j\cdot N.
$$

The physical slack has sign $\operatorname{sign}(P_j)\operatorname{sign}(\Delta)$. These unnormalised polynomials have degrees at most three for $\Delta$, four for $N_k$ and five for $P_j$. Output stores their exact signed dyadic coefficients in ascending powers of $s$. An empty list records a persistent zero. The public API also computes lower-order augmented minors and signs at isolated real roots, including tangencies. Exact polynomial gcd and Sturm counts settle common roots. Refusing an unresolved non-common pair at the 60-bit clock limit preserves its uncertainty.

## A certificate for the triangular contact

For the nominated DE bisector, take the projected normals of the three proposed ABC side planes in cyclic order. The three oriented triple determinants with DE give their planar pair orientations. If all three keep one common nonzero sign on the whole interval, their positive span covers the plane and the prospective triangle has no unbounded recession direction. Each vertex is formed by intersecting DE with a cyclic pair of sides. A cyclic permutation of the other three rows preserves the four-row determinant. The omitted-side slacks therefore have the same physical sign at all three vertices. A positive sign gives a nonempty triangle, zero gives a single concurrent point, and a negative sign makes those four constraints infeasible.

Require negative omitted-side slack at both macro endpoints and two distinct, simple interior roots. For each remaining physical plane require strictly positive slack at every one of the three moving vertices **throughout the closed outer enclosure** of those roots. The entire triangle then lies inside every competitor by convexity. The enclosed projected three-side problem is empty outside the two roots. This proves exactly one positive-area interval for this face. The implementation rejects an occluding guard, a persistent tangency, a singular side pair or an unresolved enclosure for this certificate. Other shapes require their own active subsets. [Registered determinant and clock definitions](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md#3-polynomial-certificates-and-a-completeness-argument)

## Registered comparisons

Use the original 69-site trajectories at depths $2^{-9},2^{-16},2^{-28}$, all three centre shifts, six coordinate permutations and both boundary conditions. Each case starts from its original binary64 words. In both owner charts publish the three complete Cramer vertices, every retained constraint key, every slack polynomial, the two isolated roots and their multiplicities. Require the two opposite charts to certify the same algebraic birth and death. Each bracket must enclose the independent 384-bit reference and be at most $10^{-10}$ of the step and $10^{-8}$ of the certified positive-contact width.

Independently reconstruct the complete plane set from the literal trajectory. At six distinct exact rational times compare each native polynomial to a direct determinant of the independently evaluated halfspace rows. Six samples determine equality for degree at most five. Compare every omitted-side root with the existing all-competitor whole-interval reference. Retain the gate count, coefficient checks, determinant signs, exposure and differences under all six permutations. The negative control adds a genuine sixth site inside the prospective contact.

Run every native regression as a separate REANA workflow. Calibrate with the original periodic $2^{-28}$ unshifted path first, using one CPU, 4 GiB and one hour per native path and separate one-CPU independent comparisons. The remaining 107 cases depend on a successful calibration. This calculation covers one named face, with a prescribed constant generator velocity on each path. An accepted evolving MHD step still needs the other physical faces, an event clock and stage-weighted fluxes.
