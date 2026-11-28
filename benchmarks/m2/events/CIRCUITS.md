# Detecting a moving five-site circumsphere event

On a linear generator trajectory, a Voronoi neighbour can appear and disappear even when the two endpoint meshes have the same faces. The Rust circuit predicate isolates every time in a single proposed interval when five specified periodic-image sites are cospherical or otherwise make the lifted determinant singular. This implements one of the augmented four-row minors in the [certified event design](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md#4-exact-root-isolation-event-identities-and-validation).

Use normalized time $s\in[0,1]$ and physical step $h$. Relative to the first site's real periodic lift, set

$$
d_j(s)=(x_j-x_0)+(n_j-n_0)L+s\,h\,(w_j-w_0),\qquad
P(s)=\det\begin{bmatrix}
d_{1x} & d_{1y} & d_{1z} & d_1\cdot d_1\\
d_{2x} & d_{2y} & d_{2z} & d_2\cdot d_2\\
d_{3x} & d_{3y} & d_{3z} & d_3\cdot d_3\\
d_{4x} & d_{4y} & d_{4z} & d_4\cdot d_4
\end{bmatrix}.
$$

The image offsets are integers and $L$ is the box width on each axis. All binary64 inputs are interpreted as exact dyadics. Three determinant columns are linear and one is quadratic, so $P$ has degree at most five. One common velocity, position offset or integer lift cancels. An odd row permutation reverses the sign.

## Exact isolation

The implementation forms a Sturm chain with positive-scaled pseudo-remainders in the existing bounded dyadic arithmetic. At a boundary root, the first nonzero Taylor coefficient gives the one-sided sign. The number of distinct roots strictly inside a bin is the one-sided variation difference $V(l^+)-V(r^-)$. Dyadic endpoint roots and exact midpoint roots are recorded separately. Repeating the Sturm construction on its last nonconstant member computes successive derivative gcds. A root occurring in $m$ chains has multiplicity $m$. An identically vanishing polynomial has a separate persistent result.

A single numerator identifies an exact clock point. Two successive numerators enclose a root strictly inside an open dyadic bin. Input clocks allow 1–60 fractional bits. Two distinct roots in a bin at the requested resolution, or exhaustion of the exact arithmetic budget, cause an explicit error. Persistent and coplanar configurations require subsequent halfspace classification.

## Registered comparison

Run the three algebraic controls and five trajectory controls individually on REANA. They cover a degree-five moving tetrahedron with a root at $1/3$, double roots without sign changes, roots at both interval endpoints, unresolved nearby roots, exact large periodic lifts, and invalid trajectories.

For each of the original 108 S20 paths, independently run the Rust executable on the original A–E positions, velocities, lifts, box widths and physical timestep. The executable receives 48 clock bits and only these trajectory words. Keep the independent root and presence certificates outside the solver inputs. Require exactly two interior simple roots, both original rational root enclosures entirely contained in the corresponding Rust intervals, correct oriented signs, and a bracket width below $10^{-8}$ of the independently certified positive contact duration. The six axis permutations must give equal root brackets within each of the 18 path groups. Each comparison uses one CPU and 2 GiB.

This comparison supplies predicate times for the specified five-site circuit. A general topology-changing MHD step still needs a complete owner/image and halfspace inventory, simultaneous-root and cell classification, compulsory physical samples inside every accepted event, and the flux-exposure comparisons. [Original 69-generator clipped-face reference](README.md) · [Integrated face area](AREA.md).

## Measured contact times

The Rust predicate found two simple roots in every trajectory. All 216 brackets enclose the independently calculated root bounds. The physical contact occupied between 0.01151% and 8.3293% of the outer step. Even for the shortest contact, one bracket was at most $3.09\times10^{-11}$ of the contact duration. All six coordinate permutations gave identical intervals in each of the 18 groups.

![The three shortest contact intervals fall between ordinary time samples, with coverage counts for three contact depths at seven grid resolutions](../../../tests/reference/m2_kinetic_circuits/afda062c3f/clock-coverage.png)

The 36 narrowest paths all missed a sample at 4,096 equal subdivisions and all contained one at 8,192. The two wider contact families each contained a sample even at 256 subdivisions. The count uses the strict interior of the certified brackets at each actual shift. A physical step still needs a positive-area polygon and an accepted flux evaluation inside the interval.

The record contains one native build, eight independently selected controls and 108 original REANA path executions. A separate REANA reduction matched the offline replay byte for byte. [Measured summary](../../../tests/reference/m2_kinetic_circuits/afda062c3f/summary.json) · [Original outputs](../../../tests/reference/m2_kinetic_circuits/afda062c3f/evidence.tar.gz) · [Reduction receipt](../../../tests/reference/m2_kinetic_circuits/afda062c3f/reduction.json)

To reproduce the comparison and figure from the repository root, run

```sh
p=tests/reference/m2_kinetic_circuits/afda062c3f
python3 benchmarks/m2/events/review_circuit.py "$p" tests/reference/m2_transient_face /tmp/m2c-circuit-summary.json
cmp "$p/summary.json" /tmp/m2c-circuit-summary.json
python3 benchmarks/m2/events/plot_circuit.py "$p" tests/reference/m2_transient_face /tmp/m2c-circuit.png
```
