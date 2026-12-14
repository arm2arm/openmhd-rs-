# Owner evaluation of the synchronized moving curl

The four closing ticks in the 16³ mixed-clock wave rebuild the complete
geometric derivative on every rank with `--potential`. Compare that control
with `--potential --sync-rows` on source `a3dd25d1e5aa10ef30cfc43bb2246318f9cd45fd`.
The candidate is opt-in. The topological quadratic moving curl applies
its selected rows to the common potential on the owning ranks. In the
existing keyed rate packet, send the physical target less the geometric
term. Subtract the curl of the raw rate afterward as in the dense solve.
Never gather derivative matrices. Keep the complete physical field, fits,
closure, projection and native checkpoint on each rank. The independent
dense diagnostic can reconstruct the derivative from the validated
support and motion. Metric, cubic and Fourier fallbacks retain full maps.

## Required controls

1. Build the locked MPI package and run its tests, Clippy and the affected
   libraries. Run the independent workspace suite before the large wave.
2. On four ranks reject inconsistent modes, a damaged checksum and a stale
   generation with a correct checksum on just one recipient. Require
   rollback to the synchronized parent, recovery from the saved pending
   state and a bitwise serial checkpoint on retry.
3. Check a switching 8³ wave and a 64-cell irregular moving cloud on four
   ranks against forced serial, plus a two-rank pending image restored
   on four. Stop each dependent branch on failure.
4. Use the same two-node allocations, CPU bindings and one, two, four or
   eight workers per rank on the switching 16³ wave. Keep 16 total cores.
   Run three pairs per layout alternating which mode goes first, with two
   comparisons concurrent. Report the full timing range, median slowest-rank
   advance time and maximum rank sum of closing-tick geometry time. No
   timing outcome changes the default.

All comparisons retain the [potential halo checks](../potential/PLAN.md).
Require equal serial tick records and checkpoint digests, byte-identical
endpoint files, physical diagnostics, independent wave divergence traces,
unchanged cuts, fit counts, closure counts, halo payload and rank bindings.
On every closing tick require exactly one derivative row per committed cell
in the candidate and a full set on each control rank. Check the added
104 bytes per remote closing row in the counted payload. This includes
a 64-byte envelope and a length-prefixed 32-byte generation digest. MPI
collective metadata, agreement calls and network headers are outside
this counter. Report entry counts separately from face evaluations because
a boundary face can contribute to two different rank cuts.

These comparisons cover fixed incidence during a mixed window. They cannot
qualify topology changes, convergence, global memory scaling or a production
cosmology run.

## Reproduction

Use solver `a3dd25d1e5aa10ef30cfc43bb2246318f9cd45fd` and the scripts in
this directory. Use the same [locked build and cluster setup](../potential/PLAN.md#reproduction)
as for the prediction halos, including `driver`, `faults`, `revision`,
`toolchain`, `ohpc.sh`, `affinity.py`, `inputs.sha256` and
`binary.sha256`. Use a fresh shared directory. Copy the following
scripts there by basename, with `scale` pointing to the parent
directory of this study.

```sh
cp "$scale"/run.py "$scale"/fits/fit_run.py "$scale"/linear/linear_run.py .
cp "$scale"/potential/{potential_run,verify,review_slurm}.py .
cp "$scale"/synchronized/{sync_run.py,submit_sync.py,sync.sh} .
sha256sum run.py fit_run.py linear_run.py potential_run.py verify.py review_slurm.py \
  sync_run.py submit_sync.py sync.sh > sync.sha256
python3 -B submit_sync.py NODE1 NODE2 --afterok BUILD_JOB --suite WORKSPACE_JOB
```

Replace the node and job names with local values. The prerequisite
jobs must pass the native release build, tests and Clippy, and the
pinned workspace tests. The 16³ pairs run at most two layouts at
a time. Immediately compare traces and files against serial. After
all jobs complete, run `python3 -B "$scale/synchronized/review_sync.py" "$work"`
from a fresh output directory with `work` pointing to the shared run.
This step checks the original files again. The repository replay
runs without Slurm and uses the anonymized rank logs and digests.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/synchronized/test_sync.py -v
python3 -B benchmarks/m4/moving-bins/owners/scaling/synchronized/review_sync.py
```
