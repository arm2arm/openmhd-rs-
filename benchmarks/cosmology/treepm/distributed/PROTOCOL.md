# Rank-owned TreePM: protocol

Registered on 2026-12-21, before the first run of the new code.

## What was missing

`treepm-mpi` shares the tree *work* along the Peano–Hilbert curve, but every
rank stores all particles, builds the whole octree and takes part in a global
sum of four numbers per particle. `cosmology-box-mpi` owns its particles, but
has PM forces only. Neither can carry a large box.

## Method

1. A 63-bit Peano–Hilbert key orders the particles. Ties use the persistent ID.
2. A shared octree is refined by summed counts until a leaf ("cell") has at
   most `C(N)` particles. `C` depends on the global number only. Each cell is
   a contiguous key range.
3. Contiguous runs of cells go to ranks by the midpoint of cumulative measured
   interaction cost. Particles migrate directly to their owner.
4. The owner builds the octree below its cells. Ranks share only the moments
   of cells. Particles are imported only for cells within the short cutoff.
5. Every owned cell walks the tree as a target, with the opening rule and the
   pair law of the serial mutual walk. A pair on two ranks is evaluated once
   by each, so no force is sent back.
6. The PM force uses the FFT slabs. Time integration is the serial scheme:
   synchronized or block KDK with the faster member's pair clock.

No rank stores the full particle list. The cell directory (about N/C entries)
is still replicated on every rank and will limit very large runs.

## Acceptance checks

Reference: serial `tree_short`, `mesh_forces` and `ComovingSystem`.

- A. Uniform, clustered, seam-crossing and coincident particles: identical
  exact, accepted and covered pair counts. Largest force difference below
  1e-10 of the largest force. Same for θ = 0 and for each block clock.
- B. Positions, momenta and forces have identical bits on 1, 2, 3, 5 and 8
  ranks, including empty ranks, and for 1 and 4 workers.
- C. Block and synchronized steps agree with the serial trajectory to 1e-10
  of the box and of the largest momentum. Net momentum change per step stays
  below 1e-10 of the summed momentum change.
- D. Real MPI at 64³ and 128³ on the existing initial conditions: bits equal
  across rank counts; memory, imported fraction, cost imbalance (largest over
  mean) and time per phase are reported for each layout.
- E. A 256³ step is started only after A–D pass.

Speed has no pass mark. All timings are reported, including slower ones.
Owner approval is needed before any run of a day or longer.
