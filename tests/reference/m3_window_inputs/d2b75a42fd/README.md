# Retaining only the necessary opening inputs during mixed timesteps

Solver `d2b75a42fda2212d26b8c1c60a55fcd11b1e7376` follows
[the rollback build](../../m3_owner_rollback/16ea460189/README.md)
`16ea46018948f102df66d5bda4253db3af472d41`. Once the hierarchy and moving metric
own their inputs, the mixed trial can release its copy of the old
state, closure, and face and cell rates. The opening epoch and
velocities are still needed to check the path. On synchronization
the solver constructs the accepted state from the new geometry and
the updated cells. The stationary hierarchy borrows its inputs.
The equal-bin integrator is unchanged.

## Independent comparison

The [receipts](reana.json.gz) cover the same 17 cases as the previous
build. Each build reproduced its own reference, including the two-rank
pending image resumed on four ranks, rejection with migration on three
and eight ranks, and the 16³ switching wave with both MPI layouts.
The eight compressed native files are two versions of four distinct
outputs, named for their uncompressed SHA-256 values.

| Checkpoint | Bytes compared per pair |
| --- | ---: |
| 4³ synchronized | 11,214 |
| 4³ pending | 180,598 |
| 8³ synchronized | 86,481 |
| 16³ synchronized | 688,594 |

The read-only comparator validates both SHA-256 seals and checks each
executable fingerprint against its own receipt. It compares all bytes
except the two 32-byte build identifiers and the two 32-byte seals
that depend on them. Neither the files nor the solver's restart policy
are changed. Tick digests are checked against the matching build.
Every physical value, per-rank work count and application receive
counter agrees. Wall times and process high-water marks can vary.
An initial replay mistakenly compared the three WINDOW durations.
The corrected test checks the first nine fields, validates the three
timings separately and rejects a modified work counter.

Run the archive tests with Python 3.12 from the repository root.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_window_inputs.py -v
```

All 12 [two-node runs](slurm.json.gz) matched their respective
serial baselines. Median peak memory fell by 1.04% on four ranks
and 0.91% on eight. Wall time rose by 0.88% and 1.37% respectively.
See the [paired measurements](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_INPUTS.md).
The synchronized state and geometry remain replicated.
