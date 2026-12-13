# Mixed time bins on moving 3D cells

[Numerical method](METHOD.md) · [Measured results and replay](RESULTS.md)

Prospective controls, 13 December 2026 UTC. This is a new integration
test of #14. The C02, C03 and B01 registrations remain separate.

Test the release library filter `moving3::local_steps::` before using its
example [moving-bins](../../../crates/mhd-vector-pot/examples/moving-bins.rs).
The periodic unit cube uses f64, mu0 = 1, gamma = 5/3 and no gravity.
The independent diagnostics are the linear least-squares trace, divergence
of arithmetic face means and divergence of limited face values of the
reconstructed B, all divided by their actual cell volume where applicable.
Report their volume-weighted RMS in code units. No zero-divergence claim.

## Initial tests

Source `a0a4da8027` on Newton passed 11 of 12. The two-bin compressive
plane test split clocks at z = 1/2, transverse to x. It failed the 1e-11
transverse velocity check. Keep its original IC, cap, bins and tolerance.
Plane-constrained motion now integrates pressure and the other conserved
fluxes on the common fine face clock. The transverse test remains mandatory.
This costs additional postings. Independent and prescribed motion use the
faster of each pair of neighbouring clocks. Record actual work in all cases.

## First comparison

Run one case per REANA workflow with two CPU threads, 5 GiB and scalar
BLAS. Use 8³ cells, t = 1/128. Where specified use eight equal intervals
or eight macro intervals with the x < 1/2 cells twice as fast. Restart
the mixed runs at the first event with outstanding flux. Require bitwise
identical direct and resumed traces. The boosted chart adds (1, -1/2, 1/4)
to gas, mesh and reference, with the corresponding origin and gauge.
Subtract the boost velocity and translation before comparing.

* `free` uses uniform gas and B = (1/8, -1/16, 1/4) on prescribed
  sinusoidal plane velocities of amplitude 0.06, 0.05 and 0.04. Run
  mixed, resume, boosted mixed, and four requested levels (`deep`).
  Require a nonzero volume range and all gas and field errors below 1e-11.
* `gas` starts with rho = P = 1, B = (1/8,0,0) and
  vx = 0.12 sin(2 pi x). Use projected fluid velocities, one Lloyd iteration
  and a vector cap of 0.1 times the minimum sound speed. Run equal, mixed,
  resume, boosted mixed. Require density contrast > 1e-3 and relative
  volume spread > 1e-3.
* `wave` uses the travelling oblique C02 initial integrals, compact
  cell averages, projected initial B and mesh-scaled residual on the same
  prescribed path as `free`. Run equal, mixed, resume, boosted mixed.
* `cfl` uses the gas setup with pressure 1 + 0.85 cos(2 pi x).
  Use automatic cell CFL bins through 1/16 with cap 1/16. Require at
  least two mixed intervals. Report the actual bin populations.

Require all ticks finite and ordered, positive density and pressure,
normalized periodic budgets ≤ 1e-10, corrected volume residual ≤ 1e-12,
solve residual ≤ 1e-9, exact endpoint, no pending flux at synchronization,
and actual mixed face postings on each forced mixed interval. Compare
rest and boost using maximum absolute differences ≤ 1e-8 for density,
pressure and velocities, 1e-9 for B. Require equal/mixed maximum differences
≤ 0.005 in all these variables. Report work separately from accuracy.

## Time refinement

After the first comparison passes, repeat the prescribed wave without
boost for 16 and 32 mixed intervals against a 128-interval synchronous
reference. Keep end time, mesh path and bin ratios fixed. Compare
volume-weighted mean absolute errors of density, pressure and vector
norms of velocity and B against the reference by owner. Require both
successive orders ≥ 1.8 above a 1e-11 absolute floor and all finest
errors ≤ 0.005. This estimates temporal error only. A complete period,
spatial convergence and topology changes are additional tests.

## MPI restart across both Newton nodes

Use the [shared fixture](../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
for the same wave and gas in 8³ cells, t = 1/512 and two intervals.
Use a single executable for the serial and MPI paths. Compare the complete
native checkpoint at the first event with outstanding flux and at the
endpoint. Use four ranks with 24 threads to write the pending checkpoint,
then 96 ranks with one thread to resume. Also run the full trajectory on
96 ranks for both equal and mixed clocks. Require byte equality to serial,
nonoverlapping 48-core masks per node, identical rank diagnostics, positive
pressure and the same budget, GCL and solve gates as above. Count exactly
1,536 owner face computations per evaluation. Equal steps use four
distributed sweeps, mixed steps eight with two before restart. Initial
conditions, Lloyd prediction, velocity restaging, geometry and projections
remain replicated and replay is serial on each rank. These are agreement
and transport tests. See [parallel.sh](parallel.sh) and [parallel.py](parallel.py).

### Four-level fixture correction

The first campaign at `de9d7a3a59` passed 20 of 21 comparisons. The
deep test requested 0,0,1,1,2,2,3,3 along x. Across the periodic seam
this puts a bin-3 neighbour next to a bin-0 cell. The 2:1 limiter correctly
refined both bin-0 cells. Populations were 0,192,192,128 and the check
requiring all four bins failed. Repeat all cases with the deep fixture
mirrored to 0,1,2,3,3,2,1,0. Require all four levels again and preserve
the limiter and the original uniform-gas tolerance.

## Gravity window

Use the [magnetic gas blob](../../gravity/gas-blob/MAGNETIC.md) with its
original EOS, units, initial cell quadrature, B, PM force and boundary.
Take four shared kick-drift-kick intervals of 1/512 with the force evaluated
on actual gas masses and centroids at both ends. Use the same one-iteration
plane-constrained rule as the gas control. Compare synchronized hydro against
a half-box split at twice the rate, a split restart after interval two, and
a split control with zero force. Require four mixed intervals for each
split trajectory, exact restart including the final checkpoint digest, eight
force calls and the stage gates above. Independently check the kinetic
work against integrated mass times acceleration dotted into mean velocity,
scaled absolute error ≤ 1e-12. Require conservation including work within
1e-10 and mean guide-field error ≤ 1e-9. Require the mixed gravity run to
exceed the zero-force inward speed by 1e-4 and relative volume spread by
1e-6. Require the two gravity clocks to agree to 0.005 absolute in core
mass, inward speed and relative volume spread. Measure all three volume
RMS divergence diagnostics. These tests do not check potential energy,
asynchronous gravity or resolved collapse.

## Zero-field work control

For serial total-energy moving midpoints with exactly zero A, phi, guide
field and reconstructed B, use the same validated face-frame signals to
bound the timestep on passive faces. Assemble the Riemann fan only on
faces sampled at this tick. Reject a magnetic trace in the shortcut and
require exactly zero induction terms before skipping a screened correction.
Keep full solves at synchronization, in the MPI comparison, for coupled
magnetic states and for the Drift normal-speed shift.

Compare each event and all checkpoint bytes against the complete face
sweeps of a local two-thread rank layout. Use the 4³ compressive fixture
with a half-box split. The prescribed path requires 304 midpoint face
samples and 192 final faces. The constrained plane path requires 384
midpoint samples and 192 final faces. Both full comparisons perform 768
solves after velocity restaging. Require identical pending restart and
all clock, projection-residual and physical diagnostics, with only the
work counters exempt. Include the same restaging work in overall costs.
These are operation counts on a specific fixture.

## Independent 3D generator motion

For the additional `irregular` fixture use 64 sites with
coordinates perturbed by 0.027 sin(123.456 (i+1) + 34.567 k), where i
is the zero-based site number and k the axis. At each generator set
v[k] = 0.08 sin(2 pi x[k+1]) + 0.04 sin(2 pi x[k]) cyclically. Start
at unit density and pressure, B = (1/8, −1/16, 1/4) and zero A and phi.
Use the affine velocity from the accepted gas plus one independent Lloyd
correction capped at 0.1 times each cell's sound speed. Use the indexed
vertex-support proof, limited linear traces and total energy.

Run equal, mixed, resume and boosted mixed with four 2^-20 macro intervals
and eight threads each. Apply the same positivity, residual, budget, 2:1,
pending restart, boost and equal/mixed tests as above. Independently
check generator displacement against each accepted velocity within
1e-12, and the Lloyd cap with an absolute 1e-11 roundoff allowance.
Require volume, density and field variation above 1e-10 from the
initial state and relative volume-weighted mean-field error ≤ 1e-9.
Check every synchronized state and compare the two charts in the
unboosted coordinates. These short intervals test the full 3D control
path within one topology. They cannot establish accuracy over a crossing.

## Analytical wave and shock with mixed clocks

Reuse the [displaced planes, EOS, guide field, initial cell quadrature
and exact solutions](../../m2/planar-motion/README.md) with the
[local scheduler](../../../crates/mhd-vector-pot/examples/planar_motion/bins.rs).
Use the moving-bin solver's limited linear traces and topological magnetic
stencil, one plane-constrained Lloyd iteration capped at 0.1 and the
original 8N macro intervals. The old cubic midpoint example stays
available as a separate experiment. Run the four example tests before
evolving the new cases.

At each of N = 16, 32, 64 use N × 4 × 4 cells with four threads and
5 GiB per workflow. Compare equal clocks with mixed clocks whose central
half of the initial owners close twice per interval. Thus both Sod
discontinuities start at a clock boundary. Repeat the two mixed N = 16
cases from a pending checkpoint during interval 64. Require identical
numerical streams. At every synchronization require the exact clock,
all 16 transverse copies in agreement within 1e-10, the original
planar budgets and positivity gates, GCL ≤ 1e-12, maximum guide-field
error ≤ 1e-10 and actual exchange on all 32 cross-bin faces twice in
each mixed interval. Record solves and the largest pending population.

Apply the original [analytical comparison](../../m2/planar-motion/compare.py)
to all 33 frames, with actual Voronoi widths. Require density L1 relative
to the exact integrated mass to decrease on each refinement, reaching
less than 0.1% for the wave and 5% for Sod at N = 64. For both schedules
require the finest wave peak and outward shock within one initial width
of their exact positions. These are planar gas tests. The axial magnetic
field is constant in the analytical solution.

## Synchronization before and after independent event review

Use the [27-cell compression fixture](../../../crates/mhd-vector-pot/tests/m2c_coupled/event.rs)
with the existing oblique guide field, constant gas, generator velocities
and dyadic duration 1/256 per window. Bracket the three-branch event
solver with two mixed intervals having nine fast and 18 slow owners.
Require outstanding flux and 36 commits per mixed interval, no pending
flux at the boundaries, and a byte-exact rollback after a declined
review. Check all 256, 512 and 1,024 accepted intervals for actual
clock endpoints, step limits, GCL ≤ 1e-12 and preservation of uniform
primitive variables within 1e-10. Require exact agreement with the
reviewed fine checkpoint and identical completion after restart. This
tests the control transfer with smooth geometry. Face creation and
destruction need their own exposure and exchange reference.
