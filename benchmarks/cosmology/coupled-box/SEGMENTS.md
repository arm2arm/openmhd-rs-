# Short allocations and rolling checkpoints

The serial and MPI coupled drivers share two optional arguments after
the force options and before `resume FILE`. Neither option changes
the physical clock or the checkpoint format. Keep the executable and
the original total number of steps. A build containing this change
cannot open the earlier [64³ files](RESTART64.md).

* `--checkpoint-steps K` atomically replaces `restart.chk` at positive
  multiples of K strictly before the endpoint. K must be positive.
* `--stop-at-step J` ends this invocation after accepted step J
  on the original timeline. J must advance the current state and
  cannot exceed the requested total. An early stop writes `restart.chk`
  even between scheduled writes. A stop at the endpoint writes
  `end.chk` as usual.
* With or without these options, reaching the original halfway point
  writes `middle.chk`. Only finishing the original timeline produces
  `end.chk`. A resumed CSV starts with the restored state and resets
  per-interval counters on that row. Keep subsequent rows when joining
  traces. The driver never changes a timestep to fit the allocation.

For example, set SOLVER to the absolute path of the new serial
coupled-box executable in the original runtime. Keep each allocation
in a separate output directory. Set FIRST to the absolute path of the
first directory before starting the second command.

```sh
"$SOLVER" --threads 4 mode 4 32 8 0 --checkpoint-steps 2 --stop-at-step 3 > part1.csv
"$SOLVER" --threads 4 mode 4 32 8 0 --checkpoint-steps 3 resume "$FIRST/restart.chk" > part2.csv
```

The first invocation leaves step 3 in `restart.chk`. The second
leaves step 6 in its own `restart.chk`, step 4 in `middle.chk`
and step 8 in `end.chk`. Keep both the solver and the chosen file.
This is accepted-step output. There is no wall-clock scheduler,
signal handler or restart in the middle of a kick.

## Verification

Require the two [Rust tests](../../../crates/cosmology/examples/coupled/restart.rs)
in both the serial and standalone MPI packages. Exercise the opt-in
face work on the small smooth mode and change cadence upon restoring.
Require identical traces after the restored row and byte-for-byte
agreement of the midpoint and endpoint. Reject duplicate switches,
zero intervals and stops outside the remaining timeline.
