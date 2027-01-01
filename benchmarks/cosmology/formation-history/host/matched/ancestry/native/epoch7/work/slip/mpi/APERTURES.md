# Where does the work change inside the matched haloes?

Secondary diagnostic registered 1 January 2027, before the first
live MPI measurements. Run only on a passing [partition test](PROTOCOL.md).
Reuse the corresponding original z = 1.5 gas state and the eight
fixed [common-ID centres](../../../RADIAL.md) at each resolution.
One independent REANA reduction per resolution with one CPU, 4 GiB
and 900 s. Do not select or refit any group based on the work values.

Check all eight opening spheres at 50, 100, 200, 400 and 800
physical kpc/h against their saved gas counts, masses, thermal
energies and signed deferred work. Use periodic distance to the
opening gas centroid and check inclusion against an independent
periodic neighbour query. Require exact counts and sums within
10⁻¹² of the respective absolute totals. Require every single-rank
record to match its digest from the MPI comparison, with a complete
sequence of cell indices. Cross-check both posted work values by
dotting the stored vectors with the opening acceleration and
multiplying by the recorded strength. Require agreement within
10⁻¹² of the product of vector norms and strength.

For each sphere measure the absolute and signed change relative
to opening heat, as well as the absolute change relative to absolute
default work. Compare 200 and 800 kpc/h, keeping all radii and
reporting empty spheres or zero denominators separately. Report
the largest per-cell absolute change divided by the corresponding
cell's opening heat. Keep cell identity fixed through the one gas
step with no sorting. The selected cells move and exchange mass.

Separate the closing deferred work D into the gravity contribution W
of this gas step and a residual D − W, using the fact that the final
kick leaves this tracer unchanged. Compare their absolute sums and
the signed totals, in the same scaled units as opening heat. Recheck
the sum against the saved D within 10⁻¹² of the sum of magnitudes.
The residual includes both advection and thermal bookkeeping. It
does not by itself identify an entropy switch. Include independent
whole-box totals, since apertures can overlap. No inferred long-term
energy drift or halo profile response follows from this one step.
