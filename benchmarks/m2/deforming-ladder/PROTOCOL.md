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
