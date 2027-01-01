# The material gauge removes rigid drift but fails earlier in the box

**Reject the alternative.** On 1 January 2027 Newton job 8180 at 32³
hit the unchanged magnetic-pressure guard. Its [last printed row](history.tsv)
is step 477, a = 0.368849, with peak 80.82 million seeds, maximum
magnetic to thermal pressure ratio 0.87025 and 49 cumulative linear
fallbacks. A subsequent watch found a ratio above one and [stopped
the solver](stop.txt). The failing step, cell and value above one are
not printed. Both restart files equal the last snapshot at a = 1/3.
Job 8168 had reached step 567 and a = 0.442320 before its own stop.
There is no z = 0 measurement for either trial.

## Where the growth starts

The [matched histories](matched.txt) first differ magnetically at the
first noninitial row, step 3. Peak field in 8168 is 0.24% higher
while the pressure ratio is lower. At the first saved post-start
epoch a = 1/21 a near readout alone takes the original peak from
1.219 to 1.304 seeds, close to the evolved 1.310. At step 140 the
peak first exceeds twice the baseline at equal printed a.
At a = 1/6 the [crossed fits](probe.txt) give 3.92 wide and 17.44
near on the original state, against 4.87 wide and 53.51 near on
8168. Thus both the stencil and accumulation during evolution matter.
By a = 1/4 even a wide readout of 8168 peaks at 264 against 32.2
originally. This growth starts before the first recorded fallback
or appreciable magnetic pressure. Pressure peaks initially occur
elsewhere. At a = 0.4 both extrema in 8168 occur in cell 12183.
These are saved extrema, not a trajectory linking one cell to the stop.

In a [rigid translation](PLAN.md) with no force, expansion or shear,
the explicit gauge term alone advances longitudinal A by u dt ∇Aₓ.
The local derivative gives a larger increment with a small cross term.
After 96 steps the local potential RMS is 1,116 times its initial
value and the reconstructed field RMS rises from 0.0155 to 35.97
for an exactly curl-free mode. The wide fit gives 3.58 times the
initial potential RMS. The transverse control stays fixed to roundoff.
This isolates an instability independent of gas feedback.

## The discriminating change

The [registered trial](MATERIAL.md) retains the rejected near fit and
uses the direct pullback of the periodic potential, keeping the
uniform-field term. The [standalone patch](material.patch) preserves
the historical default and has its own restart tag. It changes no
guard or physical control. On the original 1/8 state the change in
the field under rigid translation drops from 0.0321 to 3.89e-15 seeds
RMS. The [synthetic and archive controls](material-boost.txt),
[affine test](affine.txt) and [five paired release tests](waves.txt)
pass. The material run starts from the same gas and dark state as 8168
by SHA-256. Against the older baseline the only [start differences](initial.json)
are the previously reported 21 entropy values at roundoff.

| a | Original peak | 8168 peak | 8180 peak | 8180 max pressure ratio |
|---:|---:|---:|---:|---:|
| 1/8 | 2.35 | 4.24 | 4.15 | 1.03e-6 |
| 1/6 | 3.92 | 53.51 | 50.46 | 1.87e-6 |
| 1/5 | 7.20 | 57.47 | 120.0 | 2.61e-6 |
| 1/4 | 32.20 | 3,669 | 4,117 | 3.41e-6 |
| 1/3 | 53.90 | 271,543 | 6,738,342 | 0.0496 |

At 1/3 the material peak occurs at 167 times mean density. The volume
mean reaches 56.19 seeds. The linear and arithmetic-face divergence
ratios are 1.051 and 0.985. The [eight-epoch trace](trace.json) gives
a 0.1–0.32 median at z = 3 of 0.535, near 8168's 0.532, compared
with the original 0.619, AREPO 0.499 and frozen 0.458. The thinnest
bin is still empty. An interim improvement cannot qualify the run.

## Decision

The rigid gauge instability is sufficient in the controlled example.
Removing it leaves the box unstable. Direct pullback couples A to
errors in velocity gradients, and both trials retain the near fit
for interpolation on moving cells. The present comparison cannot
separate these effects or exclude subsequent force feedback. The next
decision is whether to authorize a prescribed deforming-flow replay
holding gas trajectories fixed and separating the transport fit from
the curl readout. No further variant or grid was run.

The [audit](audit.txt) reproduces the [original](../original.json)
six internal passes and ten of thirteen AREPO passes. Failed factors
remain 1.72 and 1.55 against 1.25 in the first two bins, and 2.04
against 2.0 at 100–320. No candidate endpoint gate is evaluable.
Keep C2 open and the separate mhd-vector-pot question independent.
See [reproduction](REPLAY.md) and [costs and revisions](JOBS.md).
Total through this stop and audit is 17.011 allocated core hours.
