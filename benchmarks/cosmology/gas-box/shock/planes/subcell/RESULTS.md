# A conservative split identifies the jump but fails the pressure-work test

**Stop before feedback.** The [registered comparison](PROTOCOL.md) fails on
both sides of all six isolated gas collisions. At 64 layers the split
sharpens the four profiles, but the pressure correction raises the work
error. At 128 and 256 it misses every sampled crossing and increases the
specific internal energy error by 18–20%. The smaller total work error
on those grids comes entirely from pressure changes one layer upstream.

This is a fixed-path diagnostic on archived one-dimensional states. No
modified pressure was fed into a solver. The [inertia trial](../inertia/RESULTS.md)
still fails the radius (+47.54% against 30%) and total heat (+11.67%
against 10%) at a = 1.20 on both clocks. Its pre-fold heating increase
also stands. The C2 shock stays open. This test has no magnetic field.

## What the coarse gas data can represent

At each epoch, integrate the fine states on either side of the measured
half-speed crossing inside its 64-layer mass interval. The fraction f
is the downstream mass in that interval divided by the interval mass.
The observable split was supported on both sides at every epoch.
Its volume-based f is identical to the estimate using exact coarse
momentum and variance. Both place too much mass downstream.

| Fine layers | a | Interval from zero | Measured f | Estimated f | Variance between pieces | Primal budget | Observable budget |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2048 | 1.20 | 11 | 0.43373 | 0.52593 | 97.33% | 85.85% | 29.76% |
| 2048 | 1.35 | 14 | 0.43239 | 0.50891 | 97.24% | 89.47% | 30.63% |
| 2048 | 1.50 | 16 | 0.52282 | 0.57260 | 96.91% | 95.27% | 33.22% |
| 4096 | 1.20 | 11 | 0.43691 | 0.52435 | 98.86% | 88.87% | 29.95% |
| 4096 | 1.35 | 14 | 0.43695 | 0.50678 | 98.91% | 92.63% | 30.81% |
| 4096 | 1.50 | 16 | 0.52771 | 0.57018 | 98.52% | 98.06% | 33.19% |

The variance column is the fraction of fine kinetic variance in the
difference between the two measured bulk velocities. Each budget is
available kinetic variance energy divided by the energy required for
the full *inferred* neighbour velocity jump in that representation.
The two denominators differ because the neighbour speeds differ.
The observable estimate uses a linear velocity between the two dual
averages. Its available energy is only about a third of the inferred
requirement. The speed limiter respects that deficit. The independent
fine energy never enters the observable split. See the [earliest
4096-layer record](rows/gas-4096-1.20.json) for the individual
mass, volume, momentum, heat and kinetic integrals on each side.

## Isolated Mach-two collision

The entries are percentage changes in summed absolute errors relative
to the archived parent. Negative means smaller error. The profiles are
integrated in material mass over the inner 5/16 on each side at 32
times. Work is integrated over the same mass on just the steps ending
at those times. The numbers agree to the shown precision on both sides,
which are scored independently. Counts are per side. The [decision](rows/verdict.json)
includes each failure, the signed changes, the pressure ranges and the
sample phases. The [case files](rows/) give the underlying errors.

| N | Rate | Density | Velocity | Heat | Pressure | Work | Changed on crossing / 32 | Changed elsewhere |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 16 | −31.79% | −13.41% | −13.88% | −29.71% | +2.63% | 15 | 17 |
| 64 | 32 | −31.79% | −13.41% | −13.88% | −29.71% | +2.82% | 15 | 19 |
| 128 | 16 | −2.69% | 0.00% | +20.31% | −2.49% | −1.13% | 0 | 32 |
| 128 | 32 | −2.69% | 0.00% | +20.31% | −2.49% | −1.22% | 0 | 32 |
| 256 | 16 | −2.96% | 0.00% | +18.44% | −2.39% | −0.99% | 0 | 32 |
| 256 | 32 | −2.96% | 0.00% | +18.44% | −2.39% | −1.07% | 0 | 32 |

The four algebra controls passed. All 198 original saved transitions
passed the independent balance audit. The largest recombination or
moment error across the measured cases was 4.44 × 10⁻¹⁶. The
largest residual between the work of the opposite trial impulses and
the thermal change was 1.96 × 10⁻¹⁷. Both are below 10⁻¹².
The audit holds the observed velocities fixed and cannot establish
kinetic energy closure under feedback.

## The endpoint matters

At sample j the exact front is at jN/128 intervals from the plane.
At N = 64 this alternates between a half interval and a boundary. Of
the 16 halfway samples, 15 changed pressure on the true interval.
The omitted one is the innermost interval. Every change on the true
crossing lowered pressure, by 0.096–0.173 in code units. The absolute
work error summed over true crossings rose by 7.16% and 7.23% on
rates 16 and 32. The heat profile improved at half intervals and
worsened at the boundaries.

At N = 128 and 256 all 32 samples end at a boundary. The inner stencil
is unavailable once at N = 128. The reversible-compression guard
rejects the other 31 crossings there and all 32 at N = 256. At each
sample the next upstream interval instead receives a pressure change,
with magnitude up to 0.060. This sampling does not determine the
response at half crossings on the fine grids. It suffices to reject
the registered rule.

Even the exact two-state mixture encounters this guard. Along its
straight line in volume and internal energy, de/dV = −(pD+pU)/2.
For an ideal gas the sign of the entropy change is the sign of
de + p dV. Late in compression the mixed pressure exceeds the
secant pressure, so the single mixed state loses entropy while a
parcel crossing the physical shock gains entropy. The sharp control
therefore falls back at fractions 3/4 and 7/8 in all three velocity
frames. The physical entropy ratio across the pure states is 1.19763.

A useful next isolated experiment would track upstream and downstream
entropy and kinetic variance separately through a complete crossing
and compare the work of the same opposite face impulses with the
energy of both pieces. Sample fractional positions at every resolution
before considering feedback. Keep the existing entropy guard and
all earlier failures in force. No further evolution was started.

[Inputs, workflow IDs and replay](REPLAY.md)
