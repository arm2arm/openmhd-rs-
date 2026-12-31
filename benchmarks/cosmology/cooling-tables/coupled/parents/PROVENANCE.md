# Existing C2 parents at redshift four

30 December 2026, #547. Read-only archival checks on REANA.
These two checks use archived data. They started no new trajectories.

## Provenance of the 32³ output

The public C2 archive `opus-box-24caf2695/collapsing-32` supplied
`a-0.2000.bin`, 6,029,360 bytes, SHA-256
`af8461883330280c0d6a83cacc11d2906c5fdd6d6c19edf2608dab7f59af98bf`.
The original simulation workflow ID is unknown. Inspection of
available REANA workflow metadata found no run in the December 29
origin window from 17:26 to 19:30 UTC. Only the two analyses here
have new REANA IDs. The 64³ file in the same archive matches the
registered SHA-256
`ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8`.

The original source is `24caf269595b6f3179abb62ca6d797c65812ba8a`,
`crates/galaxy-sim/examples/cosmic-box.rs`. Both source-free runs
use `gas-collapsing`, a periodic box of 50 comoving Mpc/h, Ωm = 0.308,
Ωb = 0.0482, γ = 5/3, and the same z = 63 start from 128³ particles
with grouping factors 4 and 2. They have 32³ and 64³ gas cells plus
equal numbers of dark particles. For TreePM, mesh sides are 64 and
128 and comoving softenings are 62.5 and 31.25 kpc/h, respectively.
The opening angle is 0.3. Positions are comoving Mpc/h, masses
10¹⁰ solar masses/h, and velocities a times peculiar km/s. The gas
stores a²-scaled energy. The physical transfer uses h = 0.678.
The six binary64 header words do not specify motion or h.

## Archive identity and common phases

`om26-c2x24caf2695a54727df36-check.1` ran `inspect_c2.py`.
The unmodified output and job receipt are `check.jsonl` and
`check-receipt.json`. Both analysis jobs request one CPU, one
thread and 2 GiB and use a 600-second command limit. Their receipts
include all file digests and the pinned image and command hashes.

The recovered 32³ file records a = 0.2, step 237 and zero repeats.
Every cell has positive heat, mass and volume, with no metal or cold
mass. The total volume matches the box exactly in the compensated
sum and the baryon share differs relatively by 2.89 × 10⁻¹⁵.
All ten decoded fields agree to the published precision of
`benchmarks/cosmology/gas-box/motion/rows/collapsing-32-history.tsv`
at `0cf6c0220`. Five distinguish it from the simultaneous Flow
control, including thermal energy, energy debt, kinetic energy,
integrated gravitational release and maximum gas mass. There was no
earlier signed digest for this 32³ output in the project archive.

The initial gas and dark offset agrees with the prescribed half
spacing to 7.11 × 10⁻¹⁵ Mpc/h. After undoing each split, the
analysis uses a matter-era displacement estimate for indexing only.
Each of 32,768 coarse initial positions corresponds to exactly eight
fine sites. Direct mass-weighted reduction of the original positions
and velocities, with periodic displacements, reproduces the coarse
state to 6.67 × 10⁻¹⁵ Mpc/h and 3.11 × 10⁻¹⁵ km/s. Maximum relative
mass mismatch is 1.12 × 10⁻¹⁵. This establishes common initial phases.
Neither row identity nor host membership is conserved across these
two resolutions.

## Nearest periodic position at a = 0.2

REANA workflow `om26-c2x24caf2695n54737ca3e-nearest.1` ran
`nearest.py`. The unmodified output and job receipt are
`nearest.json` and `nearest-receipt.json`.

The 64³ reference `formation-history/host/dense/evidence/z4.json`
matches the output digest of `om26-c3h30ed2fafeddense4-test.1`.
The actual dark row 126830 in the 64³ binary at step 446 has
coordinates [12.024532257079787, 25.628674415833363,
12.445069517098585] exactly as recorded. Comparing all 203
recorded dark members again selects that row by minimum 40th
neighbour distance, 0.11600450839497096 comoving Mpc/h.

Across all 32,768 dark particles in the 32³ output at step 237,
zero-based row **13041** is nearest, 0.10272962217052933 comoving
Mpc/h away, at [11.971404702600022, 25.579782347880837,
12.37199144981691]. Row 15884 is second at 0.12667753300314794.
The minimum-image and exhaustive 27-image calculations agree on
both rows and within 1.07 × 10⁻¹⁴ Mpc/h in sorted distances.
This identifies a comparable location only. It establishes no
common particle identity, halo association or host equivalence.

## Replay

The scripts consume only the input files named by their receipts.
For the first job `initial32.bin` and `initial64.bin` refer to
the a = 1/64 files `a-0.0156.bin` of the same two resolutions.
For the second, `parent32.bin` and `parent64.bin` refer to
`a-0.2000.bin`. The two history files and both z4 records come
from the repository revisions given in the receipts. Use only a
remote worker with the recorded image and limits. Concatenate
the raw inputs in numerical chunk order, verify their SHA-256
digests and launch each recorded argument vector separately.
Use [the history reader](inspect_c2.py) and [the location check](nearest.py) with the [first](check-receipt.json) and [second](nearest-receipt.json) receipts.
