# Kelvin–Helmholtz growth and the 2027 flow

The main movie uses **moving Voronoi cells with split and merge**.
The high-resolution reference uses fixed square cells. The digits are
the initial gas, with a single imposed sine and a complex density field.

* [A and B](#a--smooth-double-shear) use the fixed grid. The clean shear
  **passes** the [protocol](PROTOCOL.md) frozen in `01249be7b`.
* [C · Moving Voronoi](MOVING.md) **fails** the [moving protocol](MOVING_PROTOCOL.md).
  The unconstrained thin slab lost planarity. Constraining generator
  velocities to the plane kept the gas planar, but the 64² growth
  missed its limit. The finer two resolutions passed.
* [D · Individual timesteps](CLOCKS.md) reports a short clock comparison
  and a cost stop. Both movies use synchronized variable timesteps.

## A · Smooth double shear

[McNally, Lyra & Passy (2012), §§2–3](https://arxiv.org/pdf/1111.1764)
specify two exponential transitions in a periodic unit square, width
parameter 0.025, and a single transverse perturbation 0.01 sin(4πx).
We measured their weighted transverse velocity amplitude M at 76 times
through t = 1.5. We fit ln M over t = 0.50–1.00, exactly 26 samples.
The slope is a finite-window measure for this compressible initial value
problem. The [authors' numerical reference](https://www.colinmcnally.ca/khcomp/index.html)
gives **2.9890201** per unit time and M(1.5) = 0.14794632 ± 0.00000012
(GCI on the endpoint).

| Cells | Slope | Relative slope error | Limit | M(1.5) | Relative curve error |
|---:|---:|---:|---:|---:|---:|
| 128² | 2.9483254 | 1.3615% | 15% | 0.14343309 | 3.26465% |
| 256² | 2.9856776 | 0.1118% | 8% | 0.14740802 | 0.33738% |
| 512² | 2.9891687 | 0.00497% | 4% | 0.14789026 | 0.02730% |

The curve error decreases twice and finishes below 5%. Its adjacent
log₂ ratios are 3.27 and 3.63. These describe this integrated diagnostic
only. Even at 512² the endpoint discrepancy exceeds the published GCI.
A uniform +0.5 x boost at 128² gives slope 2.9481142, with a maximum
absolute change of 2.62 × 10⁻⁵ in M. This comparison uses the modulus,
so translation of the sine changes no reference phase.

| Cells | Mass drift / M₀ | x momentum drift / M₀ | y momentum drift / M₀ | Energy drift / E₀ |
|---:|---:|---:|---:|---:|
| 128² | 1.04e-15 | 2.96e-16 | 1.35e-18 | 1.02e-15 |
| 256² | 1.18e-15 | 3.70e-16 | 1.53e-18 | 1.02e-15 |
| 512² | 1.63e-15 | 4.26e-16 | 1.36e-18 | 1.59e-15 |

All maxima are over the saved samples. The common limit is 1e-10.
The minimum sampled density and pressure across the unboosted runs
were 0.98831 and 2.19890. Initial M errors stayed below 2.5e-15.
See [growth and budgets](growth.csv) and [time series](modes.csv),
where ky denotes the spatial maximum of ρv²/2.

## B · Gas shaped like 2027

[mask.py](mask.py) rasterizes the DejaVu Sans Bold outlines into a binary
mask in a periodic 16/9 × 1 domain. It applies a periodic Gaussian of
σ = 0.0035 box heights and area averages to the grid. Both production
masks use the same 3840 × 2160 raster. A straight edge spans about 9.7
and 19.4 cells from 10% to 90%, respectively. With smoothed fraction f,

- ρ = 1 + f and p = 2.5 throughout at initialization.
- u = 0.4(2f − 1) and v = 0.032 sin(2π · 12 x / (16/9)).
- There is one imposed transverse Fourier mode and no random noise.
  The digit contours add many wavelengths of their own. Streams meet
  or separate across inclined and vertical edges, launching compression
  and rarefaction waves. The curls in the movie are part of this mixed
  flow. Only A tests the growth of an isolated seeded mode.

At 320 × 180 on the Mac we compared three trials with 11 outputs each.
The smoothing is underresolved there. These trials were for composition.

| Inside/outside density | Speed on each side | End time | Visual observation |
|---:|---:|---:|---|
| 2 | 0.4 | 0.8 | Distinct curled tips and separated bright cores, selected |
| 3 | 0.65 | 0.6 | Stronger compression and higher density peaks |
| 1.6 | 0.6 | 0.7 | Outlines harder to follow as wave contrast increases |

## Solver and execution

A and B use ideal gas γ = 5/3, dimensionless units, unit depth,
periodicity on both axes, binary64 evolution, zero magnetic field,
zero out-of-plane velocity, no gravity and no explicit diffusion.
[main.rs](main.rs) calls the repository's [mhd-core](../../crates/mhd-core/src/lib.rs)
IdealGas state conversions and HLLD Riemann solver directly. It aborts
on an HLL fallback or inadmissible state. Magnetic energy, centred
cell divergence and arithmetic shared-face divergence are identically
zero because B is fixed at zero. There is no gauge solve.

The [planar reference](../../crates/mhd-planar/src/lib.rs) uses one
mesh velocity for all faces. It cannot follow oppositely streaming gas
with deforming cells. We chose fixed square cells for
A and B to obtain a high-resolution reference. C uses the separate
galaxy solver to follow this flow and test cell adaptation.
The benchmark supplies its own regular-grid traversal, primitive MC
reconstruction and Heun loop around the existing face solver. Every
periodic face is solved once per stage and used with opposite signs.
All cells share a timestep at the [registered CFL](PROTOCOL.md).
No core code or default changed.

The exact run source is `33b509dc2`, compiled on the Mac with Rust
1.101.0, release fat LTO, one codegen unit. The Linux executable SHA-256
is `d1a71f7b9c9eed0a71ac68a46db7fe85792f41a2dedfcde0a8b4b19834c88784`.
After launch we added tests and addressed a Clippy warning in mask
decoding by reading fixed four-byte chunks directly. Use the run source
for binary provenance. All cases use one process with Rayon.

## Replay A and B

From this directory use Rust 1.101.0, Python 3 (measured with NumPy 2.0.2,
Matplotlib 3.9.4 and Pillow 11.3.0) and FFmpeg with libx264. The benchmark
is a self-contained Cargo workspace with a path dependency on mhd-core.
Use fresh working directories. Large outputs are ignored by git.

```sh
cargo fmt --check
cargo clippy --locked --all-targets --all-features -- -D warnings
cargo test --locked --workspace
cargo build --locked --release
cargo build --locked --release --target x86_64-unknown-linux-musl \
    --config 'target.x86_64-unknown-linux-musl.linker="rust-lld"'
mkdir -p results
for n in 180 1080 2160; do python3 mask.py "$n" "results/mask$n"; done
trial() {
    mkdir "results/trial$1" &&
    (cd "results/trial$1" && RAYON_NUM_THREADS=6 ../../target/release/kh2027 \
        digits 180 ../mask180 "$@" 10 > history.csv)
}
trial 2 0.4 0.8
trial 3 0.65 0.6
trial 1.6 0.6 0.7
```

Stage `target/x86_64-unknown-linux-musl/release/kh2027`, `run.sh`,
`results/mask1080` and `results/mask2160` together in an empty Slurm
directory. Check the queue first. Each job uses one node and one thread
per allocated CPU, with the partition's default memory per CPU.

```sh
squeue
sbatch -N1 -n1 -c6  -t 00:20:00 run.sh a128 layer 128 0
sbatch -N1 -n1 -c6  -t 00:20:00 run.sh boost layer 128 0.5
sbatch -N1 -n1 -c20 -t 00:30:00 run.sh a256 layer 256 0
sbatch -N1 -n1 -c48 -t 01:00:00 run.sh a512 layer 512 0
sbatch -N1 -n1 -c48 -t 03:00:00 run.sh b1080 digits 1080 ../mask1080 2 0.4 0.8 540
sbatch -N1 -n1 -c48 -t 10:00:00 run.sh b2160 digits 2160 ../mask2160 2 0.4 0.8 540
```

Copy each run's history.csv to its matching subdirectory under
`results/`, plus every b2160 density file and b1080 indices 0, 135,
270, 405 and 540. The files are little-endian binary32 in row-major
order starting at the lower left. Only the diagnostic outputs are
rounded. The gas states stay binary64.

```sh
curl -fsSL https://www.colinmcnally.ca/khcomp/khmode_rev0.txt -o results/reference.txt
python3 analyse.py results/reference.txt --digits
python3 render.py
ffprobe -v error -show_streams -show_format results/2027.mp4
```
