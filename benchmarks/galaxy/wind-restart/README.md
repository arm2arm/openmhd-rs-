# Wind accounting across an MPI restart

On 26 December 2026 the one-rank and two-rank uninterrupted runs and
the two-to-three-rank restart produced **identical final bytes** on
REANA. The [registered checks](PROTOCOL.md) used the nonmagnetic galaxy
solver at `4d300313b949b54fffd1179b6463be5f12beebd7`. The [record](evidence.json)
includes the workflow names, executable and output hashes, test selectors
and measured balances.

## What crossed the restart

The two-rank run wrote a 246,632-byte `galaxy07` file after step 3.
It contained one young star, 2,196 paired launches and 2.34829 × 10⁴⁶ J
of unspent energy. All 2,197 gas cells had positive reserves. The input
to the three-rank run had the same SHA-256, and reserializing the restored
state gave the same bytes. Another 2,195 events followed. All shared steps
had identical state digests and diagnostic rows. No stellar source was
refused. The common step-6 file had SHA-256
`43c55f89273c342ca33db3949edcb645a6bbb66b8c93c3b0da3b275cf48c7712`.

| Cumulative wind budget | Step 3 (J) | Step 6 (J) |
|---|---:|---:|
| Earned from expected locked mass | 5.69658212 × 10⁴⁷ | 1.17431400 × 10⁴⁸ |
| Spent on gas pairs | 5.46175343 × 10⁴⁷ | 1.09210189 × 10⁴⁸ |
| Carried by gas cells | 2.34828690 × 10⁴⁶ | 8.22121141 × 10⁴⁶ |

| Balance over all six steps | Maximum absolute relative residual |
|---|---:|
| Earned versus expected stellar funding | 9.09 × 10⁻¹⁴ |
| Carried plus spent versus earned | 2.19 × 10⁻¹⁴ |
| Spent versus cost of launched mass | 1.17 × 10⁻¹⁴ |
| Total energy after source corrections, relative to opening energy | 3.40 × 10⁻¹⁴ |
| Same residual relative to spending when positive, for scale | 8.72 × 10⁻¹¹ |
| Gas and stellar mass | 4.52 × 10⁻¹⁴ |
| Metals after subtracting production | 2.64 × 10⁻¹⁴ |

The registered diagnostic limit was 10⁻¹⁰. Cooling and stellar exchange
changed the energy by −9.35495 × 10⁴⁹ J through step 6. The floor added
zero. Only the energy actually spent on impulses enters the gas energy.
The [paired impulse test](../../../crates/galaxy-sim/tests/wind.rs) also
checked kinetic work, thermal energy and momentum directly. The box has
walls that can exchange momentum with the gas.

This short, weak-gravity control deliberately uses a wind fraction of 0.1
and a loading of 10⁴ to exercise repeated kicks. Its 4,391 events count
some gas more than once. It measures neither escape nor a calibrated
galactic outflow. It does not establish convergence or validate a merger
or a magnetic calculation.

## Execution and replay

One four-CPU, 8 GiB REANA build used Rust 1.101.0, locked vendored
dependencies, the release profile with LTO disabled and 16 codegen units,
and [MPICH 4.3.2](../../../reana/m3/mpi_runtime.py) on Linux x86-64.
Both workspace formatting checks succeeded. Each MPI case ran using the
same executable with one Rayon thread per rank. Each workflow requested
one CPU per rank and 2 GiB. The CPU cgroup reported no quota, so these
measurements make no scaling claim.

All ten [galaxy wind tests](../../../crates/galaxy-sim/tests/wind.rs)
and the shared option test in both `galaxy` and `galaxy-steps` passed in
separate single-threaded workflows. One start request for `wind0` failed
before execution. Starting that same uploaded workflow succeeded. The
record lists ten additional, previously run REANA kernel checks on the
same `galaxy-ism` sources. Their receipts and outputs were verified
separately. The one-cell test reported a signed residual of
−5.73 × 10⁻¹³ of its supernova energy, including its initial reserve.

Use the [driver](../../../apps/openmhd-mpi/examples/galaxy-wind-check.rs)
and [protocol](PROTOCOL.md) to repeat the experiment on REANA. For each
saved [row](rows/), the first fields are `ROW`, step, checkpoint SHA-256
and cumulative events. Next come launched kg, earned J, pending J, spent J,
expected locked kg, drawn kg, total J, thermal exchange J, floor J, total
mass and corrected metals in 10¹⁰ solar masses, momentum magnitude in
10¹⁰ solar masses km/s and refused sources.

From the repository root, recompute the balances and check the recorded
row hashes without running the solver.

```sh
bench=benchmarks/galaxy/wind-restart
python3 "$bench/check.py" --evidence "$bench/evidence.json"
```

For the full file check, download `outputs/state.bin` and `outputs/log.txt`
from each of the four MPI workflows into `CASE/outputs/` under one
directory, with `CASE` equal to `full1`, `full2`, `prefix2` or `resume3`.
Pass that directory as `--raw` in the same command. The reduction also
compares final bytes, verifies file seals, checks rank IDs in the logs
and reads the gas reservoirs and stellar records independently. Its
extra check of energy from stored gas and stellar records omits the
negligible potential in this specific weak-gravity box. The reported
total-energy residual uses the solver's full energy including gravity.
