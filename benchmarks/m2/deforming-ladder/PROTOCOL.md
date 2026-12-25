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

**C4, the matrix with the shared solver, registered 25 December 2026 before any
of its runs.** Two of the 64³ jobs of C3 need three to four more days, for the
four deforming families. Since C3 was registered, several processes can
[divide one wave](../../m3/near-faces/README.md). One deforming 64³ interval
takes 518 s on two nodes this way, against about 4400 s now. C2 and C3 require
one executable, so their runs continue unchanged and are not mixed with this one.

C4 runs all twelve families at 8³, 16³, 32³ and 64³ from the start with one
executable, `moving-wave-mpi` of revision `a8f3aed2`. Sites, motions, waves,
curl, face averages, 2N macro intervals, b = 3 and the solver tolerance are
those of C2. Two things differ. The linear solver uses the profile `lattice`, and
two nodes with two processes of 23 threads each share one wave. After one 64³
interval both solvers gave the same errors in all printed digits.

The C02 criteria are unchanged: order at least 1.8 on the finest three grids,
magnetic error at most 2% at 64³, budgets within 1e−10 and positive states. All
twelve families must pass. The divergence criteria are those of
[divergence-consistency](../divergence-consistency/PROTOCOL.md). C4 is a second
measurement of the same matrix, not a second chance:

* Results of both stages are reported for every family.
* A family fails if it fails a criterion in either stage.
* If C4 is complete first, its verdict is reported as preliminary for the
  families that C3 has not finished.
* A case resumes from its last interval at a time limit. A case that reports an
  error stops and is not retried.

Also reported, without a limit: the largest difference between the magnetic
errors of the two stages.

**Amendment to C4, 25 December 2026, one hour later.** The program of `a8f3aed2`
stopped in both 8³ cases on regular deforming cells, before the end of the first
interval. Regular cells at rest keep all faces in every process, while the same
cells in motion keep only near faces, and the step between the two refused this
pair. No result was affected: the program stopped with an error. By then seven
8³ cases had finished, and one 64³ case had run for 81 seconds. All jobs
of C4 were stopped and their output is kept.

C4 restarts from 8³ with revision `0d36366c`, which accepts this pair. A unit
test now compares such a path on two and three processes with one process, bit for
bit. The 64³ cases start only after all 36 smaller ones have finished. Nothing
else changes.

**Second amendment to C4, 25 December 2026, 13:31 UTC. The owner decided this
before any 64³ wave on deforming cells had finished in either stage.** Every
interval of C3 on displaced deforming cells takes 75 minutes, and the first cells
cross the edge of the box in interval 53 of 128. From there the program of C3
searches neighbours in larger boxes. At 32³ its intervals became three times
longer at the same point, while those of C4 did not. The two displaced cases of
C3 would end between 6 and 9 January. What changes:

* C4 alone decides the four families on deforming cells: standing and travelling
  waves on regular and on displaced cells. The rule that a family fails if it
  fails in either stage remains for the eight fixed and rigid families.
* All C02 criteria stay as they are, and so do the divergence criteria.
* C3 on displaced deforming cells stops, after 53 of 128 intervals of the
  standing wave and 52 of the travelling one. The last interval of the standing
  wave took 10,128 s. Its output is kept and reported. C3 on regular deforming cells continues. Its result is
  reported and does not decide.
* A C4 case may continue on another number of nodes, processes and threads, and
  on other nodes of the cluster. The executable stays the same. One interval of
  the standing wave was repeated on one node of 96 cores with two, four and eight
  processes on regular cells, and with four and eight on displaced cells. All
  five checkpoints equal those of the running cases, byte for byte.

Known at this time: C3 had finished 64 and more intervals on regular and 52 or
53 on displaced deforming cells, C4 between 23 and 29. The errors of the two stages were
equal in all printed digits wherever both existed.
