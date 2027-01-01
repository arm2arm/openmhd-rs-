# Reproducing the observer

The archived summary can be checked with `python3 -B review.py` from
this folder. It compares all 25 non-timing tokens of the printed row
against the original before reporting anything about the measured
segment. It then verifies sequence coverage, the expansion clock,
field identities, peak vector projections and ordered neighbourhood
lists. The raw accepted substeps did not exist in the old archive.

The following records the single authorized measurement. Repeating it
would require separate approval. Use the same serial toolchain and
[archive layout](../../REPLAY.md). Export the complete Rust sources
from 2b2b74b8087cd685b87c49c2ffe336d149a3d725 to an empty traj-source,
set F to this folder in the evidence tree and work from the private
data directory. The working directory contains the earlier local32
and particles.csv. The build used the clean locked default release
profile, Rust 1.101.0, single-task Slurm jobs, OMP_NUM_THREADS,
MKL_NUM_THREADS and OPENBLAS_NUM_THREADS all 1, and RAYON_NUM_THREADS
equal to the requested CPU count. Do not copy previous output into
the new output directory.

```sh
export CARGO_TARGET_DIR="$PWD/traj-target"
python3.12 "$F/stage.py" traj-source
cd traj-source
rustfmt --edition 2024 crates/galaxy-sim/src/magnetic/carried/observer.rs
timeout 335s cargo build --offline --locked --release -p galaxy-sim --example cosmic-box
cd ..
sha256sum traj-target/release/examples/cosmic-box > traj-bin.sha
```

[stage.py](stage.py) adds the [observer](observer.rs) as a child of
carried.rs. Its insertion checks require unique source anchors and
reversible additions. The driver resumes normally and is bounded to
outer steps 131–140 at the physical boundary 1/6. It exits at 140
after printing the row. The original termination, pressure watch and
retry mechanism within an outer step stay in place.

```sh
cmp "$F/observer.rs" traj-source/crates/galaxy-sim/src/magnetic/carried/observer.rs
sha256sum -c traj-bin.sha
python3.12 "$F/stage.py" traj-source verify
timeout 110s traj-target/release/examples/cosmic-box gas-magnetic particles.csv 4 1 0.53 segment130 1e-14 --local-curl > segment130/substeps.txt
python3.12 "$F/review.py" segment130
```

## Substep record

The observer holds two potentials outside the solver. It sees only
shared borrows of live fields, geometry, kinematics and damping.
The initial fits are on the restart geometry. At accepted gas
substeps, after advance and growth, it reconstructs the Heun map from
the same old and new centres, velocities, velocity gradients and ds.
Both updates use that map and the same recorded seep. Both use a
near derivative fitted to their own potential. Only the value at
departure changes between the two interpolation arms. Each produces
two curl readouts. The production watch remains ahead of advance.
A rejected gas attempt never enters the observer. No passive force,
energy, heat, time selection, sorting or damping goes to the driver.

The same serial rows persist through this segment. The previous sort
was at 128 and the next would be 192. The observer checks exact old
centre order and near polynomial data against the live input, and
requires identical near potential, near field and zero fallback on
each accepted step. At zero displacement both interpolants must agree
on the same stored potential. The stationary control uses constant A
plus a unit mean on this periodic geometry with the identity map.
No separate evolution is needed.

* START records the maximum initial vector error in seeds against the
  archived cell field and the initial ordered geometry digest.
* STEP gives sequence, enclosing outer step, a after growth, ds, growth
  ratio in a, maximum departure offset divided by old volume width h,
  W and N counts of limited cells, fallback count, shared input digest
  and new geometry digest. Geometry hashes cover ordered sites, centres,
  volumes and the sorted two-ring indices within 4h. Shared input hashes
  cover old geometry hash, epoch, ds, growth ratio, each departure
  offset, displacement, map and seep rate, and new geometry hash. The
  stored hashes and summaries do not encode a full restart sequence.
* CHECK gives sequence, worst cellwise closure residual in seed units,
  outer step, NN peak row and cumulative fallback count.
* CELL gives sequence, zero-based row, density over box mean, NN
  magnetic to thermal pressure ratio at that row, departure/h, two
  limiter flags and the old and new stencil IDs (including the centre).
  These are the union of extrema of the recorded terms.
* TERM gives sequence, term, volume RMS, maximum magnitude, maximizing
  row, number above the roundoff floor, magnitude at the NN peak,
  signed projection onto its direction, and three vector components
  there. A zero maximum has a placeholder index of zero. Fields are
  divided by the current uniform seed in code units. Projection and
  interaction signs follow [the registration](RUN.md). Sequence zero
  is the starting state. END confirms the ten-step stop.
