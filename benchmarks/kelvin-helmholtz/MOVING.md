# Moving Voronoi checks and replay

## C · Clean shear

**The moving ladder fails** the [registered test](MOVING_PROTOCOL.md).
The [galaxy vortex](../galaxy/merger-3d/README.md) passed with order
2.49 on the finest pair, which motivated this experiment. That benchmark
uses four layers, a smooth rotating equilibrium and a different observable.

We ran the repository's [galaxy-sim Gas](../../crates/galaxy-sim/src/gas.rs)
with Motion::Flow, ideal γ = 5/3 gas, binary64 in dimensionless units,
tracers initially zero, no magnetism or external sources. Gas uses
limited least-squares gradients, a moving-face HLLC solver and flux
evaluations on the old and new volume meshes. Each global step uses
0.3 times the solver Courant estimate, clipped at outputs.

### Unconstrained single layer · failed and stopped

A regular single layer of sites started at mid-height in the periodic
1 × 1 × (1/N) box. The first out-of-plane failures occurred at t = 0.16,
0.12 and 0.08 in increasing resolution order. All three also violated
conservation. We stopped our own three jobs at the recorded endpoints
and retained the failures as c64, c128 and c256 in [slabs.csv](slabs.csv).

The [geometry builder](../../crates/galaxy-sim/src/voronoi.rs) initializes a
periodic cell with a cuboid ending at the bisectors to its own images.
Uncut sides keep the WALL sentinel. In a single layer, these cap faces
can survive. The [flux path](../../crates/galaxy-sim/src/gas.rs) treats
them as reflecting, unlike the pressure exchanges on interior faces.
The one-layer embedding becomes unsafe when generators drift out of
alignment. The records show growth of vertical velocity and loss of
conservation together. They do not isolate the first floating-point
cause or establish a failure of a multilayer box. No core fix was made.

### In-plane site constraint · two resolutions pass

We committed [the repeat protocol](MOVING_PROTOCOL.md) in `040b25aed`
before running it. The caller sets only the vertical component of each
public Prepared generator velocity to zero. The solver still evolves
all three momentum components. We do not project or reset the gas.
The lateral directions wrap, with the same single-layer cap limitation
above. This is a planar extrusion using a 3D solver. Every saved site
remained at mid-height, and the maximum |vz| was 1.08e-14 or less.
We measured the [published M](https://arxiv.org/pdf/1111.1764) at cell
centroids with volume weights. The reference growth is 2.9890201.

| Moving cells | Growth | Error | Limit | Curve error | M(1.5) | Verdict |
|---:|---:|---:|---:|---:|---:|---|
| 64² | 2.356710 | 21.15% | 15% | 43.90% | 0.077545 | Fail |
| 128² | 2.812887 | 5.89% | 8% | 12.54% | 0.130386 | Pass |
| 256² | 2.953162 | 1.20% | 4% | 2.00% | 0.146292 | Pass |

The integrated curve error decreases and the finest result is below
5%. The coarse slope misses its limit. Across all three complete runs
the largest mass, momentum component and energy drifts were 5.62e-14,
3.68e-14 and 5.48e-14 in the [Part A normalization](PROTOCOL.md).
No energy was added. See [the complete mode measurements](slab_modes.csv).
The digit movie is illustrative under this scoped result.

## C · Digit experiment

The constant-count and adaptive runs start from the same **480 × 270**
columns of gas in 16/9 × 1 × 1/256. This depth is close to the initial
in-plane spacing and exactly representable. The digit fraction comes
from 8 × 8 averages of the same Gaussian-smoothed raster as the fine
fixed run. A flat edge spans about 2.4 initial cells from 10% to 90%.
Every output uses the same physical time i/675 as B.

[The driver](moving/digits.rs) calls the unchanged
[Gas::adapted](../../crates/galaxy-sim/src/gas/adapt.rs) at every tenth
output after zero. The marking rule is specific to this experiment.
For each cell take the largest absolute log density ratio or in-plane
velocity difference norm across any interior face, in code units.

* Above 0.12, propose splitting if volume exceeds 0.85 initial volumes.
  Require the centroid to round to the midplane and Gas::halves to
  return an exactly horizontal offset. A fixed list of name arguments
  provides equatorial candidates for its spherical direction sampler.
  Other directions can win its width test, in which case we try the
  next name or skip the split. No perturbation is added to the gas.
* Below 0.045, propose merging if volume is below 0.7 initial volumes.
  Submit light cells first by volume, then split candidates in decreasing
  jump order. The solver selects disjoint neighbourhoods. Its normal
  volume-based transfers distribute mass, momentum and energy with no
  gravitational work. Every new site's height is checked.
* The first candidate list of 32 identifiers yielded zero splits on
  regular cubes in the small unit test. The additional eight admitted
  horizontal winners there. The split and merge test then passed.
  No physical acceptance threshold changed.

The [renderer](paint.rs) evaluates the nearest generator in the
periodic plane, using the saved radius of the farthest 3D vertex to
bound the search. All sites have identical z, so these planar regions
are the actual midplane Voronoi cells, up to clipping roundoff. Cell
density is constant within each region. During the zoom, transitions
between owners outline the cells. Each output pixel averages four
spatial colour samples. Camera motion changes the view only. For the
[comparison](mesh_comparison.csv), one sample at each HD pixel centre
is used for each moving mesh, against the 2 × 2 block means from B.
The values are mean absolute density differences in code units. They
include the differing sampling conventions and are not an error order.

## Reproduce

Run from the [benchmark directory](README.md) with its toolchain and
generated masks. The [build script](moving/build.rs) exposes the original
galaxy-sim modules at the benchmark crate root using symlinks in Cargo's
output directory. This gives crate-private access to Gas::adapted
without editing or copying the solver. Use a Unix filesystem. The first
unconstrained build is `112f18c2c`, the constrained ladder is `c93ae74b6`
and the digit solver is `d8670e590`. To replay the first failures, use the
initial build and stop at the first saved planarity breach.

```sh
python3 mask.py 270 results/mask270
cd moving
cargo fmt --check
cargo clippy --release --locked --all-targets --all-features -- -D warnings
cargo test --release --locked digits::tests
cargo build --release --locked --target x86_64-unknown-linux-musl \
    --config 'target.x86_64-unknown-linux-musl.linker="rust-lld"'
```

Stage the executable as `slab` with `slab.sh` and `mask270` in a fresh
Slurm directory. The mask SHA-256 is
`eedf53b225e35ecc7fd95b997ac6711b08a0edee043185f93238269e0d42e3ee`.
The digit executable SHA-256 is
`1f1bebc57b00b37448d9bb71bad98560b77c38657e2e72dc3cfb2744687da609`.

```sh
squeue
sbatch -N1 -n1 -c6  -t 00:45:00 slab.sh p64 64
sbatch -N1 -n1 -c12 -t 01:30:00 slab.sh p128 128
sbatch -N1 -n1 -c30 -t 04:00:00 slab.sh p256 256
# After the ladder, on disjoint sets of 24 cores, adaptive first
sbatch -N1 -n1 -c24 -t 08:00:00 slab.sh adapt 270 ../mask270 adapt
sbatch -N1 -n1 -c24 -t 05:00:00 slab.sh constant 270 ../mask270 constant
```

Retain each history.csv under results in the corresponding c64,
c128, c256, p64, p128, p256, adapt or constant directory. Also retain
all cellsNNNN.bin files. Each row is four little-endian binary64
values (generator x and y, density, reach). The constant-count run
stores only the five comparison times. Retrieve the Part A and B files
as in the [fixed-grid instructions](README.md), then run locally.

```sh
rustc --edition 2024 -O paint.rs -o results/paint
python3 slab_results.py results/reference.txt --digits
python3 render.py --mesh
ffprobe -v error -show_streams -show_format results/2027-voronoi.mp4
```

## Matched timing before the two runs shared a node

A 48-core adaptive pilot and the final 24-core run used the same executable
and input. The first 26 binary snapshots matched byte for byte, and all
18 non-timing columns matched at every output through step 189.
The opening period includes 2,231 splits and 516 merges. The timer
difference from output 0 to output 25 includes snapshot writes.

| Rayon workers | Seconds | Seconds per step | Cell updates/s | Average busy cores |
|---:|---:|---:|---:|---:|
| 48 | 132.7235 | 0.7022 | 185,857 | 35.5 |
| 24 | 104.0599 | 0.5506 | 237,052 | 17.5 |

The count is 24,667,626 cell updates, summing the number of cells before
each step. For utilization we divided Slurm step CPU seconds by job
elapsed seconds at early readings (4,938/139 and 2,327/133).
Both batch logs confirmed that the CPUs per task equalled the Rayon
worker count. The 24-core opening was about 22% faster in elapsed
time. We ended the full-node timing sample and ran the two production
cases side by side with 24 cores apiece. This measures one opening
interval and does not identify a cause of the scaling loss.
