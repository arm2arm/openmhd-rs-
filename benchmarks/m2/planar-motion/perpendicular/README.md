# Perpendicular shocks with the coupled 3D vector-potential solver

**The centroid-regularized moving mesh passes the registered
perpendicular shock test.** At 64 axial cells its relative L1 errors
are 1.37% in density, 2.13% in gas pressure and 1.68% in Bz.
All three decrease at both refinements.

**The fixed mesh fails.** Every primary error grows between 32
and 64 axial cells, even though all three fall below 5% at 64.

Two opposing streams drive fast shocks through a transverse field
Bz = 0.8. The initial magnetic pressure is 0.32 against a gas pressure
of 0.6. The [coupled 3D solver](../../../../crates/mhd-vector-pot/src/moving3.rs)
includes the field in its face fluxes and evolution. The [previous
planar Sod runs](../README.md) used a dynamically inactive axial
field. The [separate carried-field study](../../../galaxy/stellar-winds/magnetic/shock/README.md)
used gas Riemann fluxes plus magnetic forcing. Its failures stand.

The [independent jump calculation](REPRODUCE.md) gives shock
speed 1.14240866 and downstream density 1.87534351, gas pressure
1.93699641 and Bz 1.50027481. At t = 3/32 the two exact fronts
are 0.10710081 either side of the midpoint. The comparison uses
exact cell averages taken on each measured mesh within a window
clear of the rarefaction at the periodic seam.

![Fixed and moving transverse shock profiles and errors](perpendicular.png)

## Profile errors at the registered time

The [protocol](PROTOCOL.md) requires density, gas pressure and Bz
relative L1 to decrease at **both** refinements. At N = 64 all three
must also be at most 5%, both fronts within one initial spacing h
and the peak Bz above 1.0. Positive front offsets point outward.

| Mesh | N | Density % | Pressure % | Bz % | Left / h | Right / h | Peak Bz |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 16 | 4.745 | 12.807 | 5.786 | −0.714 | −0.714 | 1.5476 |
| Fixed | 32 | 1.381 | 2.746 | 0.652 | −0.427 | −0.427 | 1.5019 |
| Fixed | 64 | 1.966 | 3.262 | 2.226 | +0.146 | +0.146 | 1.5129 |
| Moving | 16 | 6.697 | 9.880 | 7.716 | −0.026 | −0.026 | 1.4857 |
| Moving | 32 | 3.191 | 3.197 | 3.383 | −0.163 | −0.163 | 1.5345 |
| Moving | 64 | 1.368 | 2.132 | 1.684 | +0.262 | +0.262 | 1.5305 |

The other L1 errors use the same intervals and are also in percent.
The velocity scale is the unit inflow speed. Total pressure includes
the magnetic pressure. The exact field-to-density ratio is 0.8.

| Mesh | N | Axial velocity | Total energy | Total pressure | Bz/(0.8ρ) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | 16 | 11.754 | 10.336 | 12.079 | 1.091 |
| Fixed | 32 | 4.535 | 1.541 | 1.702 | 0.819 |
| Fixed | 64 | 3.825 | 2.498 | 3.229 | 0.915 |
| Moving | 16 | 12.108 | 8.496 | 10.820 | 2.108 |
| Moving | 32 | 3.053 | 2.968 | 3.829 | 0.878 |
| Moving | 64 | 1.893 | 1.577 | 2.030 | 0.942 |

The moving-mesh gain has limits. The front offsets grow in absolute
units of h with each refinement. Both remain within the single-cell
limit at N = 64. The normalized Bz-to-density error also grows from
0.878% to 0.942% on the finer pair. The [full replay log](rows/analysis.txt)
includes every increase in L1 and absolute signed bias.

## Where does the error grow?

A [follow-up analysis](localize.py) of the same observations splits
the final error by the **exact** front positions. These are additive
percentage points of the Bz L1 above. No regional gate was added.

| Mesh | N | Fully downstream | Cut by front | First upstream | Farther upstream |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | 16 | 1.315 | 2.639 | 1.831 | 0.000 |
| Fixed | 32 | 0.284 | 0.080 | 0.245 | 0.043 |
| Fixed | 64 | 0.609 | 0.475 | 0.928 | 0.214 |
| Moving | 16 | 3.515 | 3.999 | 0.202 | 0.000 |
| Moving | 32 | 1.913 | 1.240 | 0.177 | 0.054 |
| Moving | 64 | 0.754 | 0.165 | 0.585 | 0.180 |

On the fixed mesh the first whole upstream cells account for more
than the net increases in density and gas pressure L1. Their
contributions grow from 0.220 to 0.896 and from 0.245 to 1.377
percentage points respectively. These cells have excess gas density,
pressure and magnetic field. At N = 64 their 0.928 points of Bz
excess split into 0.896 from compression and 0.032 from the
departure of Bz from 0.8ρ. Both use the same integrated Bz reference.
This identity localizes the error without determining its cause.

On the moving mesh, Bz error drops sharply in compressed gas and
in cells intersected by the exact front. Upstream it grows in both
regions on the last refinement. A small whole-profile error can
therefore coexist with excess upstream field.

At the preceding saved time, 7/8 of the way through the run,
fixed Bz L1 falls from 5.009% at N = 32 to 3.289% at N = 64.
The endpoint reversal warrants checking the dependence on where a
shock falls within a cell. It does not settle the asymptotic order.

## Conservation and scope

Across the 1,792 shock steps and the uniform and restart controls,
the minimum density and pressure were 0.3392 and 0.1324. Maximum
relative mass and total energy drift were 8.33e-15 and 2.21e-14.
The largest momentum drift divided by initial mass and unit speed
was 2.00e-16. The largest mean-field error, geometric conservation
residual and projection residual were 1.21e-14, 7.50e-15 and 9.99e-12.

Maximum V^(1/3) |div B| / 0.8 over all accepted states was
3.46e-14 for the linear least-squares trace, 3.46e-14 for the
arithmetic face flux and 5.11e-14 for the limited face flux.
The bound was 1e-10 on each. Planar symmetry suppresses these
errors and leaves the accuracy of the jump as a separate question.

All five controls passed, including independent shock-frame fluxes,
uniform magnetized flow and exact restart on both meshes. The six
profiles used the same executable in six independent concurrent
REANA workflows on 30 December 2026. A separate [analysis job](rows/analysis.txt),
`om26-pms-report-8632fee1.1`, produced identical tables, logs and
PNG in two passes. The [replay guide](REPRODUCE.md) covers the
receipts, exact solution, methods and CSV exports. Formatting,
strict Clippy for the test and workspace Clippy passed. The full
workspace test suite was not run.

This is a planar shock on actual periodic N × 4 × 4 Voronoi cells
with synchronized steps. It exercises transverse magnetic pressure
in a single process. It leaves oblique shocks, tension, unrestricted
3D motion, individual clocks, MPI and magnetic galaxy applications
unqualified. No production default or prior limit changed.
