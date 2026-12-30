# The central field-per-mass error in a damped shock

**Smaller initial site offsets reduced the error in Bz/ρ by 24.6% at
N = 192.** With the gas-following mesh, the core mean absolute error
fell from 1.305% to 0.984%. It also fell at both coarser spacings.
Keeping the sites stationary, even just while the shock formed, made
the error larger.

There is a tradeoff. Reducing the initial offsets cut the pressure
error from 0.262% to 0.210% in the inner 60% of the shocked gas,
while Bz error rose from 0.094% to 0.147%. In the smaller core the
Bz error rose from 0.092% to 0.205%. This is evidence for a useful
**initial mesh control** in this collision. The solver and the
default choice of motion are unchanged.

![Core and primary errors in five mesh motion tests](startup.png)

## What changed

We used the [guarded rotating return](../precision/README.md) to
reduce the disturbance from the distant periodic field reversal.
Two streams of unit density and speed meet head-on, with gas pressure
0.6, Bz = 0.8 near the collision, γ = 5/3 and μ₀ = 1. The periodic
box is 6 × 8h × 8h, h = 6/N, with dimensionless binary64 states.
The downstream reference has density 1.87534351, pressure 1.93699641,
Bz = 1.50027481 and shock speed s = 1.14240866. In the exact planar
solution F = Bz/(0.8ρ) is one.

The **core** spans |x| < 0.3 s t around the collision. The shoulder
runs from 0.3 to 0.6 s t on both sides. Together they form the
primary window. We sample cell centroids, weighting by cell volume.
A signed mean is the bias. Mean absolute error (MAE) and RMS take
magnitudes or squares cell by cell before averaging.

We used the [registered](PROTOCOL.md) jittered lattice with offsets
up to ±0.20 h in each coordinate. Moving sites follow the gas with
centroid steering. The switches happen just after the first two
spacings of shock travel. At N = 192 that meant t = 0.06140 for the
initially fixed cases and 0.06111 for the initially moving ones.
The quiet start scales all three offsets down to ±0.02 h while
keeping the same seed. The two regional controls below keep the
moving mesh and reduce offsets in only one part of the box.

The first three columns after the case name give core F MAE at
t = 0.6. All other errors are for N = 192. K is the core entropy
proxy p/ρ^γ. K, p and Bz use MAE, with p and Bz measured over the
primary window. All errors are in percent.

| Case | F 96 | F 144 | F 192 | F bias | F RMS | K | p | Bz | Screen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Moving | 2.207 | 1.591 | 1.305 | +0.762 | 2.484 | 2.166 | 0.262 | 0.094 | Reference |
| Fixed | 4.205 | 2.725 | 2.139 | +1.884 | 3.813 | 2.275 | 0.827 | 0.543 | Fail |
| Fixed → moving | 4.473 | 3.112 | 2.270 | +0.733 | 3.647 | 2.372 | 0.555 | 0.521 | Fail |
| Moving → fixed | 3.008 | 2.465 | 1.984 | +1.866 | 2.854 | 2.267 | 0.796 | 0.401 | Fail |
| Less jitter | 1.810 | 1.246 | 0.984 | +0.616 | 2.017 | 1.634 | 0.210 | 0.147 | Pass |
| Central only | 1.918 | 1.397 | 1.151 | +0.734 | 2.083 | 1.814 | 0.256 | 0.138 | Fail |
| Outside only | 2.282 | 1.588 | 1.249 | +0.640 | 2.501 | 2.144 | 0.223 | 0.118 | Fail |

The diagnostic screen requires improvement at all three spacings,
at least 20% at N = 192, no increase in core F RMS at that N and
at most 0.1 percentage point increase in each of the last three
error columns. The three changes to motion each failed every one
of those comparisons. The quiet start's Bz penalty in the primary
window was +0.0533 points. The larger penalty in the core is outside
this screen and matters for interpreting the result.

## Where the error is concentrated

In the original moving case at N = 192, cells within h of the
midplane accounted for 16.3% of core volume and 63.7% of absolute
F error. Core density MAE fell from 1.250% to 0.917% when offsets
were reduced everywhere. The volume-weighted Pearson correlation
between relative density error and F − 1 was −0.9984 originally
and −0.9938 with less jitter. F contains inverse density, so this
correlation alone cannot establish cause.

![Sensitivity to where initial site offsets are changed](location.png)

The [regional follow-up](LOCATION.md) was registered after seeing the
first coarse results. Before adding jitter we marked four columns
on each side of the centre. The two new meshes reduce the offsets
of these 512 sites or of the remaining sites. Their union uses each
unmodified and each reduced-offset site exactly once, checked
[independently](rows/location/controls/sites.txt).

Changing only those eight central columns gives smaller core F MAE
than changing only the outside at every spacing. At N = 192 the
central-only change improved F by 11.8% and the outside-only change
by 4.2%. Neither reached 20%. The outside-only case also worsened
MAE at N = 96 and RMS at N = 192. The shoulder response differs.
Its F MAE at N = 192 was 0.482% originally, 0.480% after changing
the centre and 0.258% after changing the outside.

The regional changes interact. Subtracting both regional MAEs from
the sum of quiet and original MAEs gives −0.1821, −0.1474 and
−0.1118 percentage points at N = 96, 144 and 192. The initially
central group matters even at N = 192 when it contains only 512 of
12,288 sites. Geometry, the locations where the initial data are
sampled and subsequent adaptive steps all change together. For
example the quiet N = 192 start used 62 outer steps versus 72
originally. These runs cannot isolate any one of these effects.

## On the same gas motion

For each run we froze the first accepted endpoint at or after 0.125
and 0.30. A disposable restart followed the first gas substep.
One passive scalar started at F. A second received half of the
stretching source B · ∇v_z / (0.8ρ) at either end of transport.
The [source estimate](../split/README.md) uses the fitted magnetic
field and an unlimited velocity gradient over face neighbours.
Each restart matched the ordinary gas and field bytes after the
complete outer step.

We evaluated the potential update twice on those exact gas states,
holding the opening impulse and velocity damping fixed. The first
evaluation omits only the explicit potential damping increment.
The second includes it and must match the ordinary potential.
The change in inverse density is split into exchanged mass and cell
volume using the [two-endpoint identity](PROTOCOL.md#frozen-diagnostic).
The fitted curl term includes the change in fit geometry. The
density terms describe real compression as well as numerical error.

![Term magnitudes for the original and quieter moving meshes](transport.png)

The table gives mean absolute changes in percent of the unit F scale
at N = 192. The four signed terms sum to ΔF in every cell. Their
magnitudes do not have to add. The last column is the magnitude of
the difference between ΔF and the stretched tracer change. The
sample and weights are frozen before transport. The different meshes
use their own actual accepted times and timesteps.

| Starts | t | dt | Curl | Mass | Volume | Damping | ΔF | Passive | Stretched | Residual |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Moving | 0.12983 | 0.00219 | 0.04047 | 0.04208 | 0.08540 | 0.00161 | 0.04878 | 0.00067 | 0.01861 | 0.04850 |
| Moving | 0.30141 | 0.00218 | 0.00491 | 0.00661 | 0.00781 | 0.00064 | 0.00689 | 0.00010 | 0.00667 | 0.00430 |
| Less jitter | 0.12642 | 0.00236 | 0.02798 | 0.04877 | 0.03379 | 0.00342 | 0.05955 | 0.00115 | 0.00511 | 0.05972 |
| Less jitter | 0.30570 | 0.00236 | 0.00432 | 0.00924 | 0.01016 | 0.00272 | 0.00529 | 0.00007 | 0.00243 | 0.00457 |

The original moving case had a 4.211% core F error by the first
checkpoint and 2.199% by the second. The explicit potential increment
reduced the MAE by just 0.0013 and 0.0002 percentage points in those
steps. At t = 0.30141 the mass and volume terms have separate
magnitudes 0.00661% and 0.00781%, while their cellwise sum has
mean absolute magnitude 0.0055%. This partial cancellation matters
when interpreting the larger terms.

At the first checkpoint the quiet mesh already had less
error (3.842%) despite a larger tracer residual in the following
substep. The quieter start also had smaller K errors before either
sampled transport. At the first checkpoint, comparing original to
quiet, the mean absolute change in K during transport was 0.0011% versus 0.0014%, and during the
closing force and heat 0.0276% versus 0.0134%. These local replays
cannot measure cumulative damping or its feedback on gas motion.

## Checks and next test

The two binaries passed five and six independent controls on REANA.
All 21 profiles reached the endpoint. The original moving runs
reproduced the five archived snapshots' times and region statistics
exactly at each N. Before the switch, moving and moving → fixed matched
in both restart streams. Fixed and fixed → moving also matched. Across 42 frozen
steps with 15,940 paired cells the largest error in the field budget
was 5.03 × 10⁻¹⁶. The maximum tracer budget residual per total mass
was 4.47 × 10⁻¹⁴. The 21,145 final core cells reproduced the aggregate
moments in all five independently reduced quantities.

No step was retried, no fit failed and no linear fallback occurred.
The largest sampled magnetic to gas pressure ratio was 0.7391
with the automatic stop enabled at 1. Minimum sampled density and
pressure were 0.33485 and 0.11816. Maximum absolute fractional
changes in mass and total energy including the deferred account
were 1.56 × 10⁻¹⁴ and 8.84 × 10⁻¹⁴. Momentum drift in units of
initial mass times incident speed stayed below 3.29 × 10⁻¹⁵.

The maximum of Σ V V^(1/3) |div B| / Σ V |B| was 0.002250 by
neighbour gradient and 0.005131 by arithmetic face flux. In the
original and quiet N = 192 cases the endpoint pairs were
0.001027 / 0.002494 and 0.000460 / 0.000594 respectively.
Transverse RMS speeds in the primary window were 0.1174% and
0.0967% of the incoming speed.

The [reader and rebuild instructions](REPRODUCE.md) cover all
workflow receipts and the two independent divergence measures.
The [earlier undamped failures](../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../DAMPING.md) still apply. The test
covers one seed and a quasi-one-dimensional collision with changing
transverse extent. It gives no general order of convergence.

The next test should vary independent tile seeds at fixed regularity
and follow the first two spacings of shock travel. Compare the
entropy and F residuals on the same initial gas labels before and
after their first crossing of the shock. Keep both the original and
quiet starts and track the central Bz penalty before considering a
change to initialization.
