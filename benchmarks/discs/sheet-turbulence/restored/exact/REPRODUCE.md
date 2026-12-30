# Reproduce the sheet recovery

All new numerical work runs on REANA. Each independent case gets its own
workflow, with caching disabled and the [registered resources](PLAN.md).
The environment image digest and all input checksums are in the receipts.
Use the archive only for read-only access to the named files. The tables,
binaries and library are not interchanged across campaigns.

## Inputs

* The original Linux x86-64 sheet-turbulence example is from
  533b933fe97da84dc4b4fc7a51ac446f76754a5b. Use the actual executable in
  the original run archive, with the five native states and full tables
  under runs/CASE. Check [the file list](archive.sha256). The source
  fingerprint and executable hash are embedded in each checkpoint.
  Compiling another copy does not make it interchangeable.
* The restored kernel in the crossed controls only is the build from the
  [previous campaign](../PLAN.md). The reference and restored builds
  both apply the unconditional cleaning bound. Only the original build
  continues the original histories.
* Use the reference installation's glibc 2.28 libm.so.6, SHA-256
  eaf47111e848a75348fff6a2232a1fbac70e262fb342beedcea4b914822ad937.
  The same bytes were present in the archived Linux link sysroot.
  A link sysroot alone does not set the runtime. The Python launcher
  restricts LD_LIBRARY_PATH to the per-workflow directory in the child
  and checks the actual ldd resolution. Include only that shared library
  there. Invoke the solver directly to preserve the restart fingerprint.
* Use the frozen five.py reader. From the repository root, copy it
  alongside the scripts in this directory.

```sh
git show 4c17caf55:benchmarks/discs/matched-width/guard/five.py > five.py
shasum -a 256 five.py
```

The expected hash is
96ff342b78badc086c30b183ba43d3c507b7183237708f0611ee5d4c4a297d18.
Use its BASE header for the reference executable and FAST for the
accelerated one. The original table has no magnetic columns.
The native reader checks the actual field variables in the checkpoint.

## Runtime controls

Stage the executable as solver with execute permission, plus libm.so.6
and the Python files, in an otherwise fresh workflow directory.
For each build, G in 2 and 5/3, MODE in image and pinned, and WHEN in
first and row, run a separate workflow with the following command.

```sh
python3 -B probe.py "$G" "$MODE" "$WHEN" > progress
```

Save the output, run/history.tsv and run/restart.bin. After checking the
whole-file digest, the slice from byte −64−72×512² up to −64 is nine
little-endian binary64 values per cell. Compare these and the final 32
driver bytes separately. The executable fingerprints are necessarily
different. Use [the receipts](controls.json) to check the driver,
cell-state hashes and open budgets. [The independent downloads](cells.json)
also count differing words per field for the original executable.

The follow-up controls use only the original executable. For each G and
MODE run each of these in a fresh workflow. A zero wall budget has the
native program stop after a successful step. No state is edited.

```sh
timeout 900 python3 -B faces.py "$MODE" "$G" > progress
timeout 900 python3 -B finish.py "$MODE" "$G" > progress
```

The first probe covers 32 steps with held step lengths. The second runs
through the first quarterly output. Check their common steps and compare
the final cell and driver hashes to the uninterrupted row control.
Compare cells, driver, cooling and both radial areas at each step between
the two math libraries. The areas are independent evaluations of the
source formula at the reconstructed Runge–Kutta times, using the same
versioned math symbols. They are not measurements of the solver's internal
face array.

## Continuations

Prepare a temporary directory per case by processing existing files.

```sh
python3 -B evidence.py prepare "$ARCHIVE/runs" "$CASE" "$WORK"
```

This checks the original files and writes saved, rows and parent in WORK.
Preserve the unsliced table locally. At every stage send only the necessary
inputs, including solver, libm.so.6, archive.sha256, probe.py, native.py
and five.py. Pin their hashes, set RAYON_NUM_THREADS=16, OMP_NUM_THREADS=1,
OPENBLAS_NUM_THREADS=1 and MKL_NUM_THREADS=1. Save stdout as progress,
the launch receipt, start.json and the complete run directory. Each line
below is a separate workflow, after the corresponding checks pass.

```sh
python3 -B native.py restore "$CASE" > progress
python3 -B native.py tail "$CASE" > progress
python3 -B native.py check "$CASE" > progress
python3 -B native.py full "$CASE" > progress
```

1. Supply the three prepared files and verify the zero-step restore.
   The before and after checkpoint, driver and history must be identical.
2. After all five succeed, provide the same files plus restore stdout as
   test. The native executable gets no rows after the checkpoint. Download
   the tail workflow outputs, validate receipts and re-read the files.
   For each case run the following local reduction with OUT containing
   progress and run/. Require all five to succeed before continuing.

```sh
python3 -B evidence.py audit "$ARCHIVE/runs" "$CASE" "$OUT"
```

3. Use the accepted tail workflow's stdout as parent, run/history.tsv as
   rows and run/restart.bin as saved. Check their hashes against the
   receipts and perform another zero-step check.
4. After all five new states verify, start all five full cases in parallel
   using the same inputs as the preceding check plus that check's stdout
   as test. Only a verified native STOPPED below 600 qualifies for
   another check/full pair. Retain every prior map and table. Each
   segment has its own wall-clock column. The local controller limits
   each case to seven full segments, stops on a failed check and does
   not treat service interruptions as native stops.
