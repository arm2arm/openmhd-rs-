# Stationary momentum in the MPI box history

The box records the largest absolute component of total momentum divided
by the sum of individual momentum norms. When all momenta vanish both
terms are zero. The [writer](../../../../crates/galaxy-sim/examples/cosmic-box.rs)
now reports a drift of zero in this case. It retains the original ratio
for positive finite norms and rejects nonfinite inputs, a negative norm,
or nonzero total momentum with zero norm. The force, source and checkpoint
calculations are unchanged.

Older histories may contain `NaN` from the previous zero divided by zero.
An old box row cannot establish why that value appeared. The reader still
rejects it before append. Restore a verified finite history or regenerate
the run in a fresh directory from its original inputs. Do not silently
substitute zero for a nonfinite field.

## Six REANA workflows passed on 30 December 2026

Both direct checks passed. The MPI driver read all 2,097,152 input
particles and saved at a = 0.01562501 on one rank. The
[two-rank continuation](evidence/resume2.xz) reached 0.01562502 with
both complete steps and all history prefixes intact. Neither step formed
stars. The maximum relative baryon discrepancy was 5.70 × 10⁻¹⁴ or less.
Two other jobs changed the initial drift to `NaN` or `inf`. Both solver
invocations exited 1 with a nonfinite history diagnostic and preserved
every filename and SHA-256 digest. The [receipts](evidence/receipts.json)
record the commands, build hashes, resources and observed outcomes.

## What the measurement means

The one-rank [first output](evidence/seed1.xz) started with zero kinetic
energy and a drift of `0.000e0`. After the first interval the stored
kinetic energy was 4.00 × 10⁻³⁴ in box units. The drift ratio was 0.0244
because it divides by the sum of those tiny residual momentum norms.
There is no threshold to hide a nonzero norm. This short uniform
catalogue checks file continuity at rest. It does not establish momentum convergence.

## Replay

The [protocol](PROTOCOL.md) at `f1eb46f8e` precedes the driver and [two
direct tests](../../../../crates/galaxy-sim/tests/cosmic_history.rs)
at `df74be321`. To read the saved histories, verify all receipt and input
hashes and independently decode the two synchronized outputs, run

```sh
python3.12 -B benchmarks/cosmology/resume-audit/stationary/verify.py
```

For a new campaign, use the [same Linux build](../README.md#replay) and
compile the `galaxy-sim` integration test `cosmic_history` in release
mode. Run one exact test per REANA job using the
[recorded arguments](evidence/receipts.json). For the MPI jobs stage the
driver as `solver`, the MPICH runtime as `mpi.tar`, [stationary.py](stationary.py)
and [case.py](../../particle-blocks/driver/case.py). Run each case as

```sh
timeout 420 python3 -B stationary.py "$key"
```

Launch `seed1` with the direct tests. Its generated 128³ catalogue has
uniform masses, regular periodic sites and zero peculiar velocities.
Group 8³ neighbouring particles into one, giving 16³ gas cells and
16³ dark particles. For `resume2`, `nan2` and `inf2` pass the original
`seed1` output archive `next.xz` as `previous.xz`. Each reader stages
its own files. The two negative cases change only the initial drift column.
