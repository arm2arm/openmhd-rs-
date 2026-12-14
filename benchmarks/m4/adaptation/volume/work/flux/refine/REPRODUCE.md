# Reproducing the two-grid wave comparison

Use the [registered cases](PLAN.md) and check the [sampled source](SAMPLING.md)
before interpreting the small motion term. A single simulation advances
both species through 2H and then restarts the second half from H. The
force mesh is stationary in the laboratory frame.

## First series and independent controls

Keep the first and second series separate. Both sets of traces and
the later particle comparison are included. The initial series retains
the original twelve rejected schedules.

## Replaying the evidence

At the repository root, the first four Python commands use Python's standard
library. The full numerical checks used Python 3.10.20 and NumPy 1.26.4.
Matplotlib is needed only for the figure.

```sh
d=benchmarks/m4/adaptation/volume/work/flux/refine
python3 -B "$d/first.py"
python3 -B "$d/archive.py"
python3 -B "$d/test_forces.py" -v
python3 -B "$d/test_slurm.py" -v
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B "$d/test_mesh.py" -v
python3 -B "$d/test_controls.py" -v
python3 -B "$d/test_sampling.py" -v
python3 -B "$d/first.py" --replay
python3 -B "$d/archive.py" --replay
python3 -B "$d/test_refinement.py" -v
python3 -B "$d/plot_refinement.py" refinement.png
```

[The first series](CLOCKS.md) used the release
`d3698ac43ee9398d698c67f56ac51c9bebfad82d` and case names without
`-sub2`. The first check expects 24 passes and 12 failures. It
rejects an altered restart or tick count. With `--replay` it
also repeats the 24 measurements and requires the original clock
error on each of the 12 rejected traces. No 8³ gas case at H/2
belongs to that series.

The second archive check reads the ordered members without writing out the tar
contents. It verifies source and data hashes, one common initial particle
sample, the relative error of the initial particle potential, both
initial motion rates and the CSV reduction. It checks which cases
earned the finer step. The numerical replay also reads the ASCII
records to reconstruct the two kicks, drift, conservative transfers,
magnetic pressure and energy terms. The 3-D Fourier arrays are indexed
z, y, x. Components of vectors are ordered x, y, z. Use the same
axis convention in the zero derivative at the Nyquist frequency.
[The force test](FORCES.md) predicts the signed accelerations from the
two lattices at the initial instant. The last test reconstructs each REANA input record, including the
predecessor report, and verifies its hash. It also tests rejection
of incorrect face counts, ticks and a damaged continuation.

## Running new trajectories

Build the example from the pinned Rust revision
`a24a57ec4ea116a5ae59a3ec57b35ed31fcd1ca8`. Use the later
analysis scripts in this directory. Keep source and build records
separate. Run the independent controls above before submitting
evolutions.

```sh
cargo build --locked --release -p cosmology --example adaptive-gravity
cargo test --locked --release -p cosmology --lib --example adaptive-gravity --no-fail-fast
cargo clippy --locked --release -p cosmology --example adaptive-gravity -- -D warnings
```

The second-series driver accepts `smooth MOTION-FORCE-GRID-sub2 LEVEL 4`. Choose
`fixed` or `drift`, `spectral`, `constant` or `linear`, and
`g4p8`, `g4p16`, `g8p8` or `g8p16`. For example,
`drift-linear-g8p16-sub2` uses eight gas cells and sixteen force
nodes per axis. The first level uses H and the second uses H/2.

For REANA, [run_case.py](run_case.py) takes the binary, a JSON
configuration and a new output directory. Set `case`, `level`,
`source` (the full revision), `binary` (SHA-256 of the executable)
and `previous` (null at level 1, the verified level 1 report for
the same case at level 2). Use one job for each of the 24 first
levels. Release each level 2 only after checking its own outputs.
The two gas windows per step are prescribed in [the clock amendment](CLOCKS.md).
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

## Recovery on Slurm

Three 512-particle REANA jobs stopped without a trajectory. The
original executable and staged inputs were retained. On 14 December
2026 the following jobs used four physical CPUs, 8 GiB and one BLAS
thread per case. The cluster runtime used a private Python container.
The two execution records include the image and NumPy wheel hashes.

| Stopped case | Matching control on other force grid | Control job | H | H/2 |
| --- | --- | ---: | ---: | ---: |
| `drift-constant-g8p16-sub2` | `drift-constant-g8p8-sub2` | 2686 | 2687 | 2688 |
| `drift-spectral-g8p8-sub2` | `drift-spectral-g8p16-sub2` | 2689 | 2690 | 2691 |
| `fixed-constant-g4p16-sub2` | `fixed-constant-g4p8-sub2` | 2692 | 2693 | 2694 |

Each control reproduced the native output and report hashes from
REANA. The six recovered runs complete the 42 original trajectories
in the [grid archive](../../../../../../../tests/reference/m4_face_work/a24a57ec4e/checks.json).
The four dependent [particle controls](../../../../../../../tests/reference/m4_face_work/71de638e05/checks.json)
used jobs 2695–2698. The original comparison rejected two additional
cross-build digests at H. The recorded physical prefixes were identical.
The [revised comparison](particles/COMPARISON.md) required a second
same-build trajectory at H and two identical same-build trajectories
at H/2. All restart checks remained active.

Jobs 2699–2704 assembled the two archives. Jobs 2705 and 2706 each
replayed 48 trajectories and 144 intervals. Neither had an entropy
decrease beyond the registered tolerance. The 24 common 512-particle
controls appear in both datasets. Count each physical trajectory once
when pooling results across releases.

```sh
d=benchmarks/m4/adaptation/volume/work/flux/refine
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B "$d/archive.py" --replay
python3 -B "$d/particles/catalogue.py" --replay
python3 -B "$d/particles/test_sample.py" -v
python3 -B "$d/particles/test_repeat.py" -v
python3 -B "$d/particles/test_catalogue.py" -v
```

Omit `--replay` for standard-library integrity checks. The archived
traces, receipts and comparison tables use the same hashes as the
numerical replay. Two follow-up REANA workflows passed 17 grid tests
and 15 particle tests. They included the original schedule rejections,
checks of altered traces and the earlier 44-trajectory inventory.
