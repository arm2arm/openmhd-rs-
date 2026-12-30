# Restarting distributed sources on a different MPI layout

Registered on 30 December 2026 after `410071c1d`. Check one portable file
at a synchronized boundary, with independent REANA jobs at each stage.
Use one executable built with the distributed checkpoint API for all
jobs. No MPI process or in-memory simulation state survives between jobs.

## Cases and execution

* Keep the [active sink fixture](../active-k08-clocks/PROTOCOL.md) for
  `mixed`. Use the 50 Mpc/h periodic cube, 16³ gas cells and 16³ dark
  particles, thermal G3, one selected K08 seed and three mixed dark clock
  steps from a = 0.01 to 0.0101, 0.010101 and 0.010102. Both writes record
  the **next** interval's η = 2.5 × 10⁻⁹ and maximum bin 8.
* Use the [ordinary thermal G3 fixture](../stellar-mpi/PROTOCOL.md) for
  `thermal`. It has a 1 Mpc/h periodic cube, the same counts, no sink and
  three ordinary steps of Δa = 10⁻⁷. The checkpoint records no dark clock.
* For each fixture run four ranks uninterrupted through all three intervals.
  Also run one interval per workflow. For mixed use four, three and two
  MPI ranks respectively. For thermal use one, four and one. Use the
  divided solver even at size one. Start each subsequent job by restoring
  the previous file. Record the restored state before advancing again.
* At the first mixed boundary run separate three-rank reader controls with
  a changed draw key, a wrong next clock on all ranks, a wrong next clock
  on one rank and a single flipped bit three quarters through the file.
  Every rank must reject each bad input and then restore the unaltered
  checkpoint under its original settings in the same MPI invocation.
* With the same executable repeat the previous four-rank `--active-mixed`,
  thermal `divided` and `--live-k08` controls using their original modes.
  Do not overwrite any prior results.
* Submit all ready cases concurrently, each in its own REANA workflow.
  Request 8 GiB per workflow, one CPU per MPI rank, one Rayon thread and
  one numerical library thread per rank. Download each completed writer's
  actual checkpoint, verify its byte length and SHA-256, then stage those
  exact bytes in every dependent workflow. Record input hashes again at
  the reader. No regenerating checkpoints in reader workflows.

## Checks fixed before execution

* Verify the process count and distinct PIDs. Check every completion
  marker before removing it, including markers inside long JSON lines.
* Compare to uninterrupted evolution after every write, read and advance.
  Require the same step, scale factor, start epoch, retry count, stellar
  count and dark bin populations and kick counts. Require exact global
  ID-tagged fingerprints for all gas sites, cell contents and expected
  mass, dark and stellar records, birth metadata and current forces.
  Check the restored mesh volumes. Require the same hole position,
  momentum per unit mass, mass, metals, activation epoch and acceleration.
  The old controls must repeat their archived physical records exactly.
* Check last and cumulative G3 transfers, expected SFR, energy, canonical
  momentum, gas and star inventories, K08 sample, last and cumulative
  transfers against the reference at relative tolerance 10⁻¹¹. Use the
  [original binding normalization](../stellar-mpi/PROTOCOL.md) for
  differences of two potentials. Require the exact zeros elsewhere.
  Check cumulative transfers against the sum of accepted steps, a
  gas-funded seed at a = 0.0101 and positive accretion and heat on both
  subsequent steps with heat = 0.005 × accreted mass × c².
* Check each momentum component and total baryon mass against the initial
  values. Check metals including the accumulated smooth yield. Use 10⁻¹¹
  relative. Require existing stars and the active hole to follow their
  opening kick and drift after restoration. Require new births on each step.

These measurements concern short, manufactured, zero-field runs. They
exclude restart inside an unfinished block interval, process loss, file
system failure, wind credits, cosmological accuracy and scaling.
