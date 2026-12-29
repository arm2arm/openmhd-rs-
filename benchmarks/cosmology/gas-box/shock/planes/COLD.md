# A compatible material control for the cold pancake

Registered 29 December 2026 UTC before any execution of this example.
The [3D half-mass series](../HALF.md) failed. Even halving its steps
misses density, thermal profile and particle fold (6943ebedf).
Hold the continuum initial wave fixed. Ask how much error survives in a
calculation that cannot lose mass resolution near the plane and
resolves the work of passing dark sheets. This changes the force,
pressure and representation together relative to 3D. No inference
about a single cause from that comparison.

## Discretization

Use the [unit box and epochs](../PROTOCOL.md), canonical velocities,
f64, periodic boundaries, gamma 5/3. Use N equal gas mass intervals
with faces at displaced q=i/N and N collisionless sheets at displaced
q=(i+1/2)/N. Initial gas K is uniform at the specified mean sound
speed. Each gas boundary carries half of each adjacent mass in both
the inertia and the unsmoothed plane force. Gas never changes its
mass interval. No remap, floor, entropy switch, or steering.
For separations d in one period the pair potential is
0.75 m_i m_j (|d| − d²). Integrate its derivative along linear paths,
using the exact fraction of the interval on each side of a crossing.
Apply opposite impulses. The work then telescopes against the change
of this discrete potential even at a particle crossing.

Use the midpoint velocity for drift and energy, the exact EdS drift D
and total kick K, and the adiabatic secant pressure with the same
quadratic stress choices as in the coupled material studies (local
closing speed or speed above shared strain). The pressure impulse
and signed change of internal energy use the same pressure. Bound
the log step by 0.002 and D by 0.1 times each width over sound speed
plus closing speed. Halve both for the fine clock. Accept the full
candidate only on a maximum velocity change ≤5e-13 in 32 trials.
Recheck the momentum equation on the accepted drift. No retries.

## Registration

Build the locked Linux release, format and strict example Clippy.
Run each Rust method separately on REANA first, including the pair
work through an exchange, boost, compression and equilibrium checks.
Then launch all independent one-dimensional cases together on REANA,
one CPU/thread and 2 GiB each, 1800 s maximum. For each of local and
strain run N = 32, 64, 128 at the standard rate and 64 at twice that
rate. The 128 **layers** are a small independent control (256 moving
points). No 128³ simulation. Keep all finished and failed results.
No later escalation from a failed comparison.

Require positive pressures, widths, no entropy loss (1e-10 relative
allowance stepwise and cumulative), net momentum ≤1e-10, impulse error
and |Δ(kinetic + heat) + K/D Δpotential| ≤1e-11 per interval. Report
cumulative expansion work separately. Apply all applicable
[shock limits](../PROTOCOL.md) as diagnostic screens including both
clocks at 64, profile improvement at each epoch, energy, momentum,
repeat count and final jump, using the original 4096-layer profile and
the stricter of the tabulated and coded front mass bounds. Use the
original 16 bins on each side with the mean bounding velocity and
true layer width. Test every gas layer for entropy loss individually.
Report the fold from the same parabola on the dark labels. This
one-dimensional solver cannot qualify the 3D Voronoi box, the
multi-rank test, or a full Rankine–Hugoniot jump.
