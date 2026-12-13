# Restoring the fixed 64³ runs

Each [joint 3D run](SCALE64.md) writes `middle.chk` at half the requested
step count and `end.chk` at the final step. Rank zero writes atomically
after a whole synchronized update. The two species share one native
checkpoint. On [restore](../../../crates/cosmology/examples/coupled/restart.rs)
the reader checks the digest and executable identity, gas fields and
reconstruction, case, grid, force settings, gas fraction, EOS, number
of steps, epoch, particle IDs, masses, positions and momenta. Checkpoint
and CSV serve different purposes. A CSV cannot restore the solver.

Use exactly the executable that wrote the checkpoint and the same case
arguments. Start in an empty output directory to keep the original
`end.chk` safe. For example, with absolute paths in SOLVER and INPUT,
resume the 8-step ε = 1/64 trajectory at step 4 on the original Linux
runtime with this command.

```sh
"$SOLVER" --threads 8 mode 64 128 8 0 --softening 0.015625 resume "$INPUT/middle.chk" > resumed.csv
```

For ε = 1/32 use 0.03125 and the original total of 8 or 16 steps.
An end checkpoint already has the requested final epoch. The protocol
rejects changing the step count to advance farther. Rebuilding the
executable can change its digest. See [sealed states](CHECKPOINTS.md).
The [MPI sheet check](slurm/SHEET.md) covers changing the rank count
within a compatible MPI build on a smaller case.

## Registered large-grid comparison

After the original three controls pass, retrieve their six native files.
Check both digests, including each footer, and require the producing
executable's exact hash in the header. Use the same binary from
`7e65652123`, the same arguments and eight single-threaded CPU slots
for one Rayon team of eight on REANA. Allocate 24 GiB per case with
a 4,800 s timeout and one independent workflow per midpoint.

Require the original midpoint, final envelope and entire reference CSV
to match their published SHA-256 values. Compare the restored state row
with the original midpoint excluding only per-step counters, which reset
on opening a new trace. Require unchanged headers, exactly half the
requested steps left, identical subsequent rows and a byte-identical
final checkpoint including its checksum. Failure to load or any difference
fails this restart check. Retain the output from each attempt.
