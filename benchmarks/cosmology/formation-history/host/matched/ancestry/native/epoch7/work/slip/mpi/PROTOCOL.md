# Does the paired work calculation survive an MPI partition?

Registered 1 January 2027 after the [single-process replay](../README.md).
Keep both input snapshots, the production solver and acceptance limits
unchanged. Use the original periodic z = 1.5 checkpoints with 32³ or
64³ gas cells, the same count of dark particles and the original
gas-collapsing settings. Use f64, γ = 5/3, a box 50 comoving Mpc/h
across, masses in 10¹⁰ solar masses/h, and scaled velocities a v
with v in km/s. Use the shared cosmological clock.

For each resolution perform one coupled comparison of one, three
and eight actual MPICH processes on a single node. Each reads only
its slice of the checkpoint when divided. Use a fresh directory
per layout and one Rayon worker per process. Run the two comparisons
in separate concurrent REANA workflows with eight CPUs each, 16 GiB
at 32³ and 24 GiB at 64³, and a 1,800 second limit. Use a separate
four-CPU, 16 GiB build on REANA. Verify the input digest, build,
runtime, executable and process counts.

Use the actual production shared step to a limit of a = 0.5. Require
the same stopping scale factor as the earlier one-step replay, zero
retries, one gas substep and unchanged cell count. Replay that gas
substep from the opening pull and gas, with the original and the
accepted donor density. Require identical post-transport states and
sites. Apply the default work and final gravitational kick and check
the result against every owned production cell.

Compare the ordered binary records across layouts including every
global index, opening pull, both lag vectors, both work values,
sites and final conserved states. Require identical bytes with no
missing or duplicate index, finite values, positive gas mass and
thermal energy, and a nonzero change in the work. Compare the six
ordered sums and the step factors to the previous single-process
measurements. Require exact agreement. Preserve each failure.
This checks distribution on one step only. It cannot establish
multi-node performance, correctness of independent magnetic clocks
or long-term physical accuracy.
