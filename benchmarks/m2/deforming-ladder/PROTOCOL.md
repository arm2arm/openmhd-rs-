# Full-period waves on deforming cells with a coarse event clock

Registered 21 December 2026 UTC, before the first measurement.

## Why

The deforming 8³ waves of B01 have no spatial ladder. Two properties of
that campaign, both recorded earlier, limit what it can show.

* Its four-width curl returns 0.66% of this wave on the opening 8³
  [cubes](../alfven/moving_modes/README.md). The 69% magnetic error is
  present at time zero on **regular** cells. It does not measure an effect
  of deformation. The 2.5-width curl starts at
  [12.93%](../../../tests/reference/m2c_oblique_wave/compact-split-20261215/README.md).
* Every window of T/128 takes at least 256 intervals because the event
  clock starts at level 8. The 648 archived reviews average 257, so changes
  of neighbours account for about one interval per window.

## Method

`certified_coarse_branch` follows the unchanged certified plan on a base
grid of 2^b intervals, b = 3 to 7. The birth, death and compulsory sample
of every certified face component remain nodes on the same exact quantum.
A component shorter than a few base strides is divided into at least
2^(b−1) parts, down to the clock quantum. A longer one uses the base
stride. The old rule filled each lifetime with level 8 nodes. The volume
identity, compulsory face samples, solve, positivity and CFL checks are the
existing ones. Levels 8, 9 and 10 and every default are unchanged.

The [driver](../../../crates/mhd-vector-pot/examples/moving-wave-ladder.rs)
uses the 2.5-width quadratic periodic metric curl and the projected opening
throughout. `limited` pairs it with resolved limiters and the ordinary
screen, `averages` with compact cell averages and the mesh-scaled screen of
the scoped C02 profile. Deforming generators follow the registered shear
0.05 (sin 2πy₀, sin 2πz₀, sin 2πx₀). The gas is periodic ideal MHD in
binary64 with γ = 5/3 and unit permeability. The wave has k = (1, 2, 3)
and T = 1/√14.

## Stage A, the clock at 8³

Take one macro interval of T/16 for both profiles and waves, with
b = 3, 4, 5 and the original level 8. Compare each coarse endpoint with
level 8. The clock passes for a profile if at b = 3 the largest component
difference in density, velocity, pressure and magnetic field is at most
1e−4 in code units, the existing event refinement limit, and if the
difference falls from b = 3 to b = 4. Keep both profiles' results. A
profile that fails here does not enter Stage B.

## Stage B, the ladder

Evolve one full period at 8³, 16³ and 32³ with b = 3 and 2N macro
intervals, a cap of T/(16N). Run deforming and fixed regular meshes with the
same curl, so that their difference isolates the motion. Report the
volume-weighted magnetic L1 over 0.1, the transverse gain, and the raw,
analytic and paired RMS of all three divergence operators.

The C02 criteria stay as registered: order at least 1.8 on the finest three
grids of 8³–64³ and at most 2% at 64³. This stage stops at 32³ and
cannot pass C02. It is **encouraging** if both deforming waves have a
16³ to 32³ order of at least 1.8 and a 32³ error at most 1.5 times the
fixed-mesh error. Otherwise it is a failure of this profile, to be recorded
as such. No divergence criterion is changed here.

Keep all failures. The jittered deforming family is outside this stage: its
contacts occur at distinct times and their number grows with the cell count.

## Stage C, uniform steps and the complete C02 matrix

Registered 22 December 2026 UTC. Two things were known at that time. The
regular 8³ and fixed 16³ waves of Stage B had finished. One trial on an
unregistered displaced 8³ mesh had compared uniform steps with the certified
branch over T/16: the largest difference was 4.6e−6 with 8 intervals, against
112 certified ones. The runs below are new.

On displaced cells contacts occur at distinct times. The certified branch puts
a node on each one, and their number grows with the cell count, so a displaced
32³ period would need about 10⁵ global intervals. `sampled` follows the same
prescribed path on 2^b uniform intervals. Both stages use exact cells and the
volume correction closes every cell. It does not locate contacts and makes no
claim about their exposure. The certified branch stays available and unchanged.

**C1, accuracy of uniform steps.** On registered regular and displaced 8³ cells,
both waves, take one interval of T/16 with b = 3, 4, 5 and compare each endpoint
with the certified branch at b = 5. Repeat the standing displaced case at 16³
over T/32 with b = 3 and 4 against certified b = 3. The mode passes if at b = 3
no component of density, velocity, pressure and magnetic field differs by more
than 1e−4, the existing event refinement limit, and if the largest difference
falls from b = 3 to b = 4 on every 8³ case.

**C2, the matrix.** One executable, profile `averages`, b = 3 and 2N macro
intervals, a cap of T/(16N). Two waves × regular or displaced sites × fixed,
rigid or `sampled` deforming motion at 8³, 16³ and 32³. Displaced sites are the
registered catalogue, key 20261122. Rigid meshes move at (2, −1, 0.5) and are
evolved in their rest frame. The C02 criteria are unchanged: order at least 1.8
on the finest three grids of 8³–64³, magnetic error at most 2% at 64³, budgets
within 1e−10 and positive states. No family can pass before its 64³ run. Runs
of a day or longer need the owner's approval first.

**Amendment to C2, 22 December 2026, before any 32³ period had finished.** The
matrix restarts from 8³ with a faster executable, so that one build can cover
all sizes up to 64³. The first build finished all 24 periods at 8³ and 16³;
they are kept as a cross-check, and its unfinished 32³ periods are stopped.
The new build uses the correction `MeshScaledResidualOnePass`. It reads the
projection matrix once per solver iteration and groups the sums of the
transpose differently, so results may differ from the first build by rounding. The
equations, solver, tolerance, time steps and criteria are unchanged.

**Second amendment to C2, 22 December 2026.** At 32³ both displaced `sampled`
waves stopped after 52 of 64 macro intervals with `periodic cloud recenter`. A
site drifted from just above the lower face of the box to just below it, where
its wrapped position has no exact binary64 value. 8³ and 16³ sites never reach
the face. At 64³ regular sites would reach it too. `sampled` now rounds that
position once, by at most 2⁻⁵⁴. Every position accepted before is unchanged, and
certified branches keep the exact rule. The same build corrects the remainder of
the swept volumes. One graph solve left a volume defect of 3.6e−14, 1.6e−13 and
9.9e−13 on regular 8³, 16³ and 32³ cells, so 64³ would probably miss the limit
of 1e−12. Up to two more solves now follow, only where the first one misses that
limit. The limit and every result within it are unchanged. The matrix restarts
from 8³ with this build, because C2 requires one executable. The stopped runs
are kept. The equations, solver, tolerance, time steps and criteria are
unchanged. Before any 64³ run, `path` moves the 64³ meshes through a period. It
evaluates the sites of every stage, and builds cells and closes volumes on every
stage of the first macro interval and at the end of each later one.

**C3, 64³, registered 22 December 2026 before any 64³ run.** The owner approved
the long runs on this day. All twelve families run at 64³ with 128 macro
intervals and the executable of the second amendment, unchanged. The 32³ matrix
was still running. The `path` check concerns meshes that deform: a displaced or
regular `sampled` case starts only after the 64³ `path` of its mesh has finished.
Fixed and rigid meshes do not move in the frame of the evolution, so they start
without it. Two displaced or deforming cases share a node with 24 threads each.
A case resumes from its last macro interval at a time limit. A case that reports
an error stops and is not retried. The C02 criteria are unchanged.
