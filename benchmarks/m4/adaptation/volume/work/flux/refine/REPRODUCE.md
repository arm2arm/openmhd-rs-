# Reproducing the two-grid wave comparison

Use the [registered cases](PLAN.md) and check the [sampled source](SAMPLING.md)
before interpreting the small motion term. A single simulation advances
both species through 2H and then restarts the second half from H. The
force mesh is stationary in the laboratory frame.

## Replaying the evidence

At the repository root, the first two commands use Python's standard
library. The full numerical checks use Python 3.11 and NumPy 1.26.4.
Matplotlib is needed only for the figure.

```sh
d=benchmarks/m4/adaptation/volume/work/flux/refine
python3 -B "$d/archive.py"
python3 -B "$d/test_slurm.py" -v
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B "$d/test_mesh.py" -v
python3 -B "$d/test_controls.py" -v
python3 -B "$d/test_sampling.py" -v
python3 -B "$d/archive.py" --replay
python3 -B "$d/plot_refinement.py" refinement.png
```

The archive check reads the ordered members without writing out the tar
contents. It verifies source and data hashes, one common initial particle
sample, the relative error of the initial particle potential, both
initial motion rates and the CSV reduction. It checks which cases
earned the finer step. The numerical replay also reads the ASCII
records to reconstruct the two kicks, drift, conservative transfers,
magnetic pressure and energy terms. The 3-D Fourier arrays are indexed
z, y, x. Components of vectors are ordered x, y, z. Use the same
axis convention in the zero derivative at the Nyquist frequency.

## Running new trajectories

Build the example from the pinned Rust revision
`d3698ac43ee9398d698c67f56ac51c9bebfad82d`. Use the later
analysis scripts in this directory. Keep source and build records
separate. Run the independent controls above before submitting
evolutions.

```sh
cargo build --locked --release -p cosmology --example adaptive-gravity
cargo test --locked --release -p cosmology --lib --example adaptive-gravity --no-fail-fast
cargo clippy --locked --release -p cosmology --example adaptive-gravity -- -D warnings
```

The driver accepts `smooth MOTION-FORCE-GRID LEVEL 4`. Choose
`fixed` or `drift`, `spectral`, `constant` or `linear`, and
`g4p8`, `g4p16`, `g8p8` or `g8p16`. For example,
`drift-linear-g8p16` uses eight gas cells and sixteen force
nodes per axis. The first level uses H and the second uses H/2.

For REANA, [run_case.py](run_case.py) takes the binary, a JSON
configuration and a new output directory. Set `case`, `level`,
`source` (the full revision), `binary` (SHA-256 of the executable)
and `previous` (null at level 1, the verified level 1 report for
the same case at level 2). Use one job for each of the 24 first
levels. Release each level 2 only after checking its own outputs.
Each job writes a losslessly compressed trace, the numerical report,
stderr and a receipt linking the trace, configuration and executable.

The [Slurm launcher](slurm.py) provides an alternative on a shared
filesystem. Supply a build manifest with the verified `source`,
`binary_sha256` and `passed` fields from the successful build,
the path of a new output directory and two allocated node names.

```sh
python3 -B "$d/slurm.py" submit "$driver" "$manifest" "$output" "$first_node" "$second_node"
```

This submits 12 first levels per node, four physical CPUs per job
and one independent after-success dependency per finer case.
The second job reads its predecessor's report, binary identity,
raw trace and receipt before advancing. Scheduler tests use a
recording stub and leave the cluster queue untouched.
