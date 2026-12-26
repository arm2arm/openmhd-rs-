# Reproducing the isolated wind measurement

[Protocol](PROTOCOL.md) · [Measured time series](rows/) · [Job records](rows/workflows.json)

## Replay the reduction

From the repository root, use Python 3.9 or later for the numerical
summaries. The figure also requires Matplotlib (3.9.4 for this run).

```sh
d=benchmarks/galaxy/wind-isolated
python3 -B "$d/reduce.py"
python3 -B "$d/plot.py"
```

The reduction checks the uploaded analysis and execution scripts, time
series hashes, shared executable, initial matter bytes and final checkpoint
digests. It compares history, feedback and binary checkpoint quantities,
including the three separate masses for smooth star formation, random star
particles and gas launches. History rates and corrected total energy are
rounded by the solver before writing. Fluxes are integrated in solar masses
and divided by 200 million years for their means.

Each case directory contains the following files.

* `history.tsv` records steps, cells, 5 Myr rates, source refusals, merge and
  split counts, conservation diagnostics and structural measures. The
  seconds field is local to each 5 Myr invocation.
* `feedback.tsv` records instantaneous net SFR in solar masses per year,
  expected and drawn stellar masses, threshold density, wind parameters,
  launch counts and event mass, credits, spending and reserve in joules.
* `flow.jsonl` has a measurement for each full restart file. Masses are
  solar masses, fluxes are solar masses per year and radii are kpc.
  The wind subrecord stores launch mass in kg and energy in J.
  The six coordinates of the frame are stellar position in kpc and
  velocity in km/s. The reported maximum speed ratio is zero for a
  shell with no outward gas.
* `run.json` records the execution environment and file hashes. The
  runtime reported 16 visible CPUs, 8 GiB of memory and no CPU quota.
  Each case requested eight CPUs. No scaling measurement was made.

For an additional reduction with NumPy, download the **original binary
checkpoints** from the two listed REANA workflows. Preserve the paths
`wind/outputs/state-NNN.bin` and `control/outputs/state-NNN.bin` beneath
one directory, for NNN equal to 000, 050, 100, 150 and 200. The last file
is also available as `outputs/restart.bin`. Run
`python3 -B "$d/audit.py" DIRECTORY`. This independently reconstructs the
stellar frame, spherical potential, shell occupancy and selected fluxes.
At each nonzero sample with outward cells, it compares the spherical
escape speed at the largest speed ratio with a direct Newtonian sum
over every other mass, omitting self gravity and softening. Empty
dictionaries indicate an initial sample or no outward cells in either
shell. This extra comparison was added after the runs began.

## Repeat the REANA runs

Use the [previously tested build](../wind-restart/evidence.json) of the
unchanged MPI galaxy solver. The [job records](rows/workflows.json) give
the workflow name, executable path, SHA-256 and source revision.
Verify the downloaded release executable against that digest and compress
it as `galaxy-mpi.xz` using XZ. The executable is the unstripped example
from the MPI build directory. The prior build used Rust 1.101.0, locked
dependencies, LTO disabled and 16 release codegen units on Linux x86-64.
The execution script checks this specific artifact before running.

Each case gets its own fresh REANA workspace with the executable archive,
[run.py](run.py), [measure.py](measure.py) and the project's pinned
[mpi_runtime.py](../../../reana/m3/mpi_runtime.py). Use the same image
digest as the build. Submit the two cases concurrently with the resources
in the protocol. Use `python3 -B run.py wind` and `python3 -B run.py control`
respectively. Retrieve the two output directories and verify the hashes
in their run receipts. The [analytical control](test_measure.py) runs
separately as `python3 -B test_measure.py` with the same measurement
script, one CPU and 1 GiB. It checks a mixed set of known inward, bound
and unbound cells under a common velocity boost.
