# Repeating the hot gas measurements

Run builds and calculations on REANA. Use one job per independent
case. The [original plan](PROTOCOL.md), [MPI comparison](PARTITION.md)
and [loss reconstruction](ROUNDING.md) give the sequence and limits.
The solution is in `apps/openmhd-mpi/examples/hot-fuel-mpi.rs`. All
tables are generated from the checked-in rates. No private table or
external data service is required.

## Executables

Use Rust 1.101.0 and MPICH 5.0.3. In `apps/openmhd-mpi` use the
locked dependencies for formatting, Clippy on all targets and features,
workspace tests, then `cargo build --release --locked --offline --example hot-fuel-mpi`.
Verify MPI linkage. The original measurements used the source recorded
in [the serial receipts](evidence/serial/receipts.json). Use that
revision for the original pair and a separate temporary copy for the
loss reconstruction. For the latter apply
`python3 -B rounding.py instrument /path/to/copy` before compilation.
The current example uses divided ownership for one rank as well.

Use a separate compressed executable and build record per build.
The [case runner](case.py) checks the source, command statuses,
MPICH wheel and compressed and uncompressed binary digests. The build
record must include `mpi` set to true, a finished status, the source
`revision`, `commands` with integer exit status, `solver.gz` and
`solver.raw` as nested SHA-256 fields, and the wheel pairs under
`wheels`. Hash new artifacts and record new workflow names when
rebuilding. Timings and log digests can vary.

## Jobs

1. Stage `case.py`, `reana/m3/mpi_runtime.py` as `mpi_runtime.py`,
   `solver.gz`, `build.json` and `plan.json`. Use the plan from
   each saved case with the corresponding input hashes and revision.
   Serialize JSON with sorted keys, indentation of two spaces and
   one trailing newline. Run `timeout 900 python3 -Bu case.py SHA`,
   replacing SHA with the SHA-256 digest of the plan file.
2. For the reconstruction also stage `rounding.py` and the original
   reports as `ref-1.json` and `ref-3.json`, include their hashes in
   the plan and use `rounding.py` in place of `case.py` in the command.
   Compare the two resulting ordered digests and predictions.
3. For each job collect `result.json` and `log`. Match the output
   digest printed by the worker, the plan, executable, log digest
   and complete rank coverage. Keep the two original serial-comparison
   jobs separate from the divided comparison.

## Reading the numbers

Each report stores its measurements in `values`. Mass is in units
of 10¹⁰ solar masses/h. Energy uses that mass unit times (km/s)².
Scaled energies also carry a². The fixed aperture host only sets
eligibility for the K08 experiment.

| Row | Fields in order |
|---|---|
| IDENTITY | Table digest bytes, all zero for direct rates |
| UNITS | kg per mass unit, seconds per active source interval |
| FIRST, GAS, FINAL | Gas mass, carbon mass, scaled energy including deferred work at opening, after expansion and after both sink transfers respectively |
| LIMITS | Minimum and maximum proper density in kg/m³, minimum and maximum temperature in K |
| CHANNELS | Elapsed seconds, integrated cooling, heating, net scaled thermal transfer |
| SAMPLE | Host mass, kernel radius in physical kpc/h, density in kg/m³, sound speed in m/s, Bondi and Eddington rates in kg/s |
| TRANSFER | Seed mass, accreted mass, heat, swallowed energy, scaled net transfer |
| SINK | Final mass, stored carbon mass, scaled kinetic energy |

## Repeating the divided comparison from the saved cases

Stage [cases.json](evidence/cases.json), [receipts.json](evidence/receipts.json),
[the three-rank reference](evidence/serial/carbon-16-4-3.json) as
`reference.json`, [case.py](case.py) and [reduce.py](reduce.py) in a
fresh directory. Run `timeout 900 python3 -Bu reduce.py` on REANA with
one CPU, 2 GiB and one thread per library. Compare the output digest
with [the reduction receipt](evidence/reduction.json). Ratios in
[the summary](evidence/summary.json) are numerator divided by denominator
minus one. Each table key names the numerator first.
