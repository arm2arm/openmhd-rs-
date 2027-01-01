# Kelvin–Helmholtz growth and the 2027 flow

The [main movie](#movies) uses **moving Voronoi cells with split and merge**.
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
  flow. The clean tests in A and C isolate the seeded mode.

At 320 × 180 on the Mac we compared three trials with 11 outputs each.
The smoothing is underresolved there. These trials were for composition.

| Inside/outside density | Speed on each side | End time | Visual observation |
|---:|---:|---:|---|
| 2 | 0.4 | 0.8 | Distinct curled tips and separated bright cores, selected |
| 3 | 0.65 | 0.6 | Stronger compression and higher density peaks |
| 1.6 | 0.6 | 0.7 | Outlines harder to follow as wave contrast increases |

### Resolution comparison

| Grid | Cells | Steps | Δmass / M₀ | ΔPx / M₀ | ΔPy / M₀ | Δenergy / E₀ |
|---:|---:|---:|---:|---:|---:|---:|
| 1920 × 1080 | 2,073,600 | 6,803 | 2.84e-15 | 5.66e-15 | 2.35e-17 | 9.49e-15 |
| 3840 × 2160 | 8,294,400 | 13,445 | 5.88e-15 | 1.05e-14 | 2.61e-17 | 9.36e-15 |

See [trial and production extrema and budgets](digits.csv) for maximum
absolute changes over 541 production samples. The mean absolute
difference in density between the two runs grew from 2.15e-9 initially
to 0.00752 at t = 0.4 and 0.03556 at t = 0.8. The corresponding final
RMS difference was 0.11332. We averaged fine densities over 2 × 2
blocks for [this comparison](comparison.csv). The late structure
depends on resolution. No physical viscosity fixes a dissipation scale.

On 48 cores the 512² clean test used about 51 ns per cell update.
At the observed coarse-trial rate of 1,035 steps for 180 rows, a
7680 × 4320 run would require about 24,840 steps, or 11.7 hours before
any safety allowance. Our largest safe factor-two rung was 3840 × 2160.
Its measured 5,593 s would project to 12.4 hours at eight times the work.

## Moving gas · results for the digits

Both [moving runs](MOVING.md) reached t = 0.8 with all 541 samples
inside the registered conservation, volume, positivity and planarity
limits. The adaptive run began at 129,600 cells and finished at its
maximum of 139,317, with [26,444 splits and 16,727 merges](cell_edits.csv).
Vertical site displacement stayed zero. The maximum absolute vertical
gas velocity across both runs was 1.50e-14 or less.

| Run | Steps | Δmass / M₀ | ΔPx / M₀ | ΔPy / M₀ | ΔPz / M₀ | Δenergy / E₀ |
|---|---:|---:|---:|---:|---:|---:|
| Constant count | 5,881 | 4.66e-13 | 2.21e-14 | 3.40e-16 | 3.54e-18 | 4.02e-14 |
| Adaptive | 5,922 | 4.65e-13 | 2.23e-14 | 3.63e-16 | 4.55e-18 | 3.79e-14 |

The [maximum absolute drifts](moving_digits.csv) are normalized as in A.
The [mean absolute density difference](mesh_comparison.csv) between the
two moving runs rose from zero to 0.03757. At the endpoint the adaptive
and constant-count runs differ from the fine fixed grid by 0.07831
and 0.07930 respectively. This small difference between the two errors
does not establish an accuracy advantage. The clean moving growth
failure and the visible variation of small eddies with resolution
limit interpretation of the movie.

## Movies

| Moving Voronoi with split and merge | Fixed-grid reference |
|---|---|
| [![Moving Voronoi density at t = 0.249](../../docs/images/kelvin_helmholtz_20270101/2027-voronoi.png)](../../docs/images/kelvin_helmholtz_20270101/2027-voronoi.mp4?raw=true) | [![Fixed-grid density at t = 0.311](../../docs/images/kelvin_helmholtz_20270101/2027.png)](../../docs/images/kelvin_helmholtz_20270101/2027.mp4?raw=true) |
| [Movie (MP4)](../../docs/images/kelvin_helmholtz_20270101/2027-voronoi.mp4?raw=true) · [Poster (PNG)](../../docs/images/kelvin_helmholtz_20270101/2027-voronoi.png) | [Movie (MP4)](../../docs/images/kelvin_helmholtz_20270101/2027.mp4?raw=true) · [Poster (PNG)](../../docs/images/kelvin_helmholtz_20270101/2027.png) |

Each movie uses 541 real outputs from t = 0 to 0.8. The initial state
stays on screen for 30 frames, followed by one frame per remaining
output. There is **no time interpolation**.
[render.py](render.py) uses the perceptually uniform Inferno palette
with a fixed linear density range of 0.8–2.4, saturating outside it
for display only. The reference uses the same block averages as above.
The main movie zooms to 8× and outlines the true cells around the
lower spiral of the second 2. The posters use outputs 168 (moving)
and 210 (fixed). Both movies are silent, 570 frames, 19 seconds,
H.264 yuv420p at 1920 × 1080 and 30 frames per second. The published
Voronoi movie was encoded directly from the saved cells at x264 CRF 18
to keep it under 50 MB. The fixed-grid movie uses CRF 15.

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

## Compute and verification

Slurm elapsed seconds below include idle startup and failed attempts.
Counting one entire node per running job, including concurrent jobs
sharing a node, gives **17,406 seconds or 4.835 node-hours**.
CPU allocations sum to 161.26 core-hours. The longest job was 1 h 33 m
16 s. Cancelled pending submissions used no compute.

| Experiment | CPUs per job | Elapsed seconds in the same order |
|---|---|---|
| A · 128, boost, 256, 512 | 6, 6, 20, 48 | 10, 11, 20, 69 |
| B · 1080, 2160 | 48, 48 | 729, 5596 |
| C · unconstrained failures | 6, 12, 30 | 56, 56, 104 |
| C · planar constraint | 6, 12, 30 | 48, 322, 2041 |
| Adaptive timing sample | 48 | 139 |
| Adaptive, constant count | 24, 24 | 4330, 3875 |

The Mac handled builds, small trials, the [D pilot](CLOCKS.md),
reductions and rendering. At 24 workers the matched adaptive opening
took 22% less time than at 48. All 26 cell snapshots matched byte for
byte. See [the timings](MOVING.md#matched-timing-before-the-two-runs-shared-a-node).

Formatting and strict Clippy passed for the three benchmark packages.
The three fixed driver tests and the targeted split/merge test passed.
These checks do not cover the whole repository. FFprobe 8.1.2 verified
both movies with one video stream each. We inspected decoded frames 0,
285 and 569 of each and frame 352 of the moving movie, plus the posters.
Run `shasum -a 256 -c media.sha256` here to check the four
[published files](../../docs/images/kelvin_helmholtz_20270101/) against
their [hashes](media.sha256). Rendering again writes to `results/`.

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
