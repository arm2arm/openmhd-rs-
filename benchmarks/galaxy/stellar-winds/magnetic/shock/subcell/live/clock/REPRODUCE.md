# Replay the quiet-mesh clock comparison

The [protocol](PROTOCOL.md) was fixed at `a0058f3fd`. Test-only
source `b395dbf0b9494e13c8506ed2fc911bd9eefbf863` produced the measured
executable with SHA-256
`8add4053941f41a018abb1d417ba081c59c58dd607a82372120afddd7ba246a2`.

From the repository root with Python 3 and Matplotlib for the figure

```sh
z=benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock
python3 -B "$z/ladder.py" receipts
python3 -B "$z/partition.py" --csv results/clock-report
python3 -B "$z/figure.py" results/clock-report
```

[ladder.py](ladder.py) checks historical identities and digests for
the [REANA packets](rows/). [partition.py](partition.py) repeats
the [previous screens](../REPRODUCE.md) and verifies all common
input hashes. At the original clock it removes only the three extra
record types below and requires identical records from START through
ok for each original [native](../../../planar/rows/profiles/) and
[tracked](../rows/profiles/) run. This comparison includes all
accepted steps and the final outer restart. At each finer clock
native provides the paired control on the same initial conditions.

## Clock and reference

The [test driver](../../../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs)
first records the common input. The [clock](../../../../../../../../crates/galaxy-sim/src/system.rs)
caps an outer step by the product of the nominal gas step count,
the Courant setting and the gas pace. The product of the first
two remains 1.2. The actual gas pace changes with the evolved state.
Within each outer step the solver repeatedly divides the remaining
time into equal increments with up to 10% tolerance on the target
step. The factors 1, 2 and 4 therefore refer to **requested**
refinement. The independent preflight on quiet seed 11 took 8,
13 and 24 gas steps over one outer interval of 0.04570939, with
identical observed and unobserved restarts at each setting.

The [extra reference calculation](../../../../../../../../crates/galaxy-sim/src/gas/planar/budget/clock.rs)
evaluates the off-diagonal cuts only after the step. The [existing
integrals](../../../planar/REPRODUCE.md#integrals-and-power-balance)
give the two diagonal states. Apply the linear kinetic-energy
increment using the same two diagonal reference velocities to all
three [integration terms](PROTOCOL.md#separate-exact-reference-contributions).
The resulting sums reproduce the recorded integration contribution
separately for mass, all three Cartesian momentum components,
total energy, kinetic energy and thermal energy.

* LEVEL records the refinement factor, actual Courant setting and
  nominal gas step count after the shared input digest.
* CUTS records the zero-based gas step, largest off-diagonal geometry
  residual and largest difference between the split and unsplit
  reference increment in h³ units on that step. Geometry residuals
  use h² for areas and h³ for first moments and volumes.
* QUAD records a central label at the first two-spacing endpoint
  followed by three sets of seven cumulative integrals in the
  above order. The three sets are frozen, interaction and moving.
  They are raw integrals, before division by h³.

## Tables

`cases.csv` includes actual step counts, minimum density and pressure
over outer endpoints and maximum residuals. The prefix `sample_`
refers to the first gas endpoint reaching two spacings. Step size
means and maxima run through that point. Full gas counts include
all steps through the final outer endpoint. `trajectory.csv` gives
the endpoint times and accepted increments, plus central statistics.
`endpoints.csv` gives the four label groups at two spacings and
`screens.csv` gives each comparison to its matched native run.
`changes.csv` gives consecutive differences in central mean absolute
errors. Positive values indicate deterioration.

`cells.csv` contains QUAD by label and component in h³ units and
fractional density and pressure contributions. `errors.csv` repeats
the [previous signed and absolute budgets](../REPRODUCE.md#exports)
and adds the three central integration terms. Divide by each cell's
exact **endpoint** mass or thermal energy before forming averages.
Only signed means of the three contributions sum to the integration
term. It is already part of the final error.

## Prepare independent REANA jobs

Use the [Rust build recipe](../../../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.
Use the current scripts to stage the cases in new directories.

```sh
python3 -B "$z/ladder.py" controls results/shock-solver results/clock-controls
python3 -B "$z/ladder.py" profiles results/shock-solver results/clock-profiles
```

Submit all fifteen controls concurrently in separate REANA workflows
with fresh names and caching disabled. Check all control receipts
before submitting the 27 independent profiles concurrently. Download
`progress` and `receipt` for each case. Keep fresh results separate.
Historical names begin with `om26-msk-cb395dbf0-` for controls or
`om26-msk-b395dbf0-` for profiles, followed by the case tag and `.1`.
All jobs declare four CPUs and 4 GiB, four Rayon workers and one
thread for each of the Rust harness, BLAS and OpenMP. Restaging the
measured binary reproduced all 126 submitted files byte for byte.

Three controls and nine profiles had incomplete uploads. Two of
those profile upload clients stalled at 196608 bytes for over three
minutes. Their local upload processes were stopped only after
confirming that both REANA workflows were still in the created
state. All twelve affected workflows used their original IDs. Both
inputs were downloaded and verified after repair before execution.
All 42 receipts reported nproc 1, CPU limit `max 100000` and
4294967296 bytes. No CPU reservation is inferred from those values.
