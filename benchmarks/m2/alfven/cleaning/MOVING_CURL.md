# Moving curl at fixed sample values on the W40 trajectories

15 December 2026 UTC. Registration before data comparison. Use the
original six W40 [screen](SCREEN.md) streams, [physical flux](FLUX.md)
and [transport](DONOR.md) inputs. Keep their 8³ periodic unit cube,
γ = 5/3, code units, unit permeability, binary64 states, exact ticks
and both old and predicted Heun stages. The test holds the potential
values attached to cells constant when differentiating the operator.

Calculate the derivative by surface transport. Avoid solving for the
velocity of each individual Voronoi vertex. Subtract the common boost
from the chart throughout. For a face with unit normal n and normal
speed s, the rate of the integral of a fixed polynomial P is

    integral_face s (n · grad P) dS + integral_boundary t P dl.

For a bounding bisector with outward normal m and speed u the outward
edge speed in the face is t = (u − (n · m) s) / |n × m|. Match
oriented edges to adjacent owner bisectors, requiring incidence of
both endpoints to 2e−13 in unit box lengths. Retain every edge.
Edges of zero represented length have zero weight in the line
integral. Count them separately. Apply Simpson quadrature to the
cubic edge integrand and the independent second moments to the
surface integral. Also differentiate the normal and receiving volume.

Recover centroid and volume rates from Reynolds surface moments.
Differentiate the quadratic fits using the differentiated weighted
least-squares stationarity condition and independent SVD factors.
Hold the local basis scale fixed at each evaluation, while
differentiating the volume-dependent physical weight radius.
The residual of the fit contributes to the coefficient derivative.
Use periodic lifts and real owner values, including repeated lifts.

Require full rank, positive volumes and areas, complete face and
edge inventories and finite values. Require absolute component errors
at most 2e−12 on the curl, its measured geometric derivative and
the assembled periodic integrated derivative. Check the differentiated
constant-field closure at 2e−12. Record sensitivities to omitting
the fitted-coefficient derivative, the motion of the surface, and
the receiving volume rate. Require analytic, deformation and corruption
controls, then one stage pair on every frame before the complete
comparison. Preserve stops. The experiment measures instantaneous
stage derivatives. It cannot certify finite jumps or full-period
accuracy by itself.
