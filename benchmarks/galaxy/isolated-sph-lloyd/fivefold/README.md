# Adaptive timesteps in a 32,000-element rotating disk

[Side-by-side film, 1080p](media/isolated-disk-1080p.mp4) · [4K film](https://arm2arm.github.io/openmhd-rs/movies/disc-sph-lloyd-32k-4k.mp4) · [Blog post](https://arm2arm.github.io/blog/openmhd-rs-adaptive-disc-2026-12-28.html) · [Local timesteps and gas profiles](media/diagnostics.png) · [Run record](provenance.json)

[![Matched SPH particles and Lloyd-regularized Voronoi cells at 144 Myr](media/disk-096.jpg)](media/isolated-disk-1080p.mp4)

The [earlier comparison](../README.md) stopped at 144 Myr. Here each
calculation uses **32,000 elements** and covers **288 Myr**. Both start
from the same twisted grid of 160 × 200 staggered sites, with the same
velocities, masses and specific internal energies. The field of view is
28 kpc wide. The common density scale runs from 0.1 to 54 solar masses/pc².
SPH dots mark the particles. Lines on the right trace the actual Voronoi
faces recorded during the Lloyd run. Each of the 193 synchronized
frames advances by 1.5 Myr. The film plays at 12 fps without interpolation.

The initial gas mass is 3 billion solar masses. As in the original run,
the two arms are seeded and shear under differential rotation in a fixed
halo. The adiabatic gas has γ = 5/3 in a reflecting 36 kpc square.
The [original halo, density law, SPH forces and finite-volume fluxes](../README.md#physical-and-numerical-choices)
are unchanged. SPH uses a fixed 2D cubic spline with h = 0.301869 kpc
and support 2h. The mesh occupies one layer, 1 kpc deep, with a predictive
Lloyd correction capped at 0.20 of the local sound speed. There is no
self-gravity, star formation, cooling, feedback or magnetic field.
These runs compare two gas methods in an idealized disk.

## How to read the timestep bars

Each colored length is the fraction of all particles or cells on that
local timestep. Percentages use counts across the full box, including
the atmosphere. The first frame shows the opening assignments. Each
subsequent frame shows the last completed 0.375 Myr window. The
[driver](../../../../crates/galaxy-sim/examples/isolated_disk/clocks.rs)
chooses new levels at each synchronization using local signal speeds,
halo acceleration and the existing 2:1 neighbour rule. See the
[protocol](PROTOCOL.md) for the numerical choices and predictors.

Both calculations used local steps of 375, 187.5 and 93.75 kyr.
In six windows, one or two Lloyd cells needed a fourth level of 46.875 kyr.
These windows ended at 221.25 Myr and at five successive synchronizations
from 284.25 to 285.75 Myr. The frame at 285 Myr captures one of them.
Diamonds on the plot mark these short steps. The included clock tables
record every window, even between movie frames.

Only particles and cells due for an update restart from their integrated
state. The codes evaluate particle pairs and moving faces at the finest
tick so the two sides exchange conserved quantities at the same time.
A reduction in local updates therefore does not imply the same reduction
in computing time.

## What changed over 288 Myr

| Measurement | SPH | Lloyd |
| --- | ---: | ---: |
| Turns of the original 6 kpc ring | 1.3527 | 1.3535 |
| Final mean rotation in that annulus, km/s | 172.40 | 172.56 |
| Final half-mass radius, kpc | 5.4383 | 5.4281 |
| Largest absolute relative mass drift | 0 | 2.8e-14 |
| Change in angular momentum | -0.00115% | -0.00084% |
| Change in kinetic + thermal + halo energy | +0.00012% | -0.00609% |
| Minimum pressure, solar masses/Myr² | 9.725 | 7.570 |
| Windows with several active levels | 768 | 768 |
| Changes of level, including repeat changes | 73,077 | 149,752 |
| Local state updates | 57,891,416 | 48,374,454 |
| Fewer state updates than on the finest clock alone | 41.1% | 51.2% |

The annular distance between the methods was **1.01% at 144 Myr**
and **1.49% at 288 Myr**. At the end the largest difference in
enclosed gas fraction was 0.90%. The final Lloyd RMS
generator offset was 0.0114 times the square root of the local area.
All SPH particles retained their starting masses. The Lloyd mesh
exchanged gas through moving faces. Half the sum of absolute changes
in cell masses by ID was 7.53% of the initial gas mass.

The ring starts at radii from 5.5 to 6.5 kpc. Turns are unwrapped angles
weighted by starting mass. Generator IDs follow the mesh and can exchange
gas across faces. The final speed uses the material currently in the ring.
The annular distance is half the sum of absolute differences in the
fractions of total mass in 1 kpc rings across the entire box. For the
mesh, these profiles and the angular momentum use volume centroids.
The mass and energy summaries use the double-precision solver records.
Halo forces and the reflecting boundaries can exert forces on the box.

![Local clock assignments for the 768 windows and density profiles at equal physical time](media/diagnostics.png)

[Statistics](data/measurements.json) · [Profiles in solar masses/pc²](data/profiles.csv) · [SPH frame data](data/sph-frames.csv) · [Lloyd frame data](data/lloyd-frames.csv) · [SPH clocks](data/sph-clocks.csv) · [Lloyd clocks](data/lloyd-clocks.csv)

## Controls and verification

All six individual Rust tests passed on REANA. They cover the common
disk and planar geometry, rectangular sampling, pressure-pair work and
boost, predictive Lloyd motion, single-level reproduction of both
integrators and mixed clocks. The two 6,400-element fixed-step replays
matched the earlier 1.5 Myr snapshot streams byte for byte.

At 32,000 elements, the [3 Myr controls](data/controls.json) compared
adaptive integration with 16 fixed steps per 1.5 Myr frame. The
initial-mass-weighted RMS displacement from the fixed-step counterpart
was 0.00780 pc for SPH and 0.00837 pc for Lloyd. These short checks do
not bound the 288 Myr errors or establish a convergence order.
Both full histories reproduce the adaptive controls through 3 Myr byte
for byte. The [audit](audit.py) checks all times and level counts, positive
mass, density and pressure, the mass and angular momentum of each
saved frame against its solver row and the exported edges against the
nearest two generators. The [snapshot format](../README.md#replay-the-movie-without-evolving-the-gas)
preserves time as f64 and graphics data as f32.

The [receipts and solver logs](records/) and [manifest](provenance.json)
identify the immutable build, commands and all 14 REANA jobs. Each case
ran separately, concurrently within its phase. The mesh requested eight
CPUs. The container reported nproc = 1 and cpu.max = max 100000. No
parallel speedup was measured. Testing was scoped to the disk example.

## Render and reproduce

Use Python 3.10+ with NumPy, SciPy, Pillow, Arial or DejaVu Sans and
FFmpeg with libx264. Matplotlib is needed only for the profile figure.
The local results directory includes both films, the 4K stills and
losslessly compressed copies of both primary histories. The Git record
keeps the smaller film, a poster, the data summaries, logs and hashes.
From the repository root, given the two compressed histories, run

```sh
d=benchmarks/galaxy/isolated-sph-lloyd/fivefold
p=results/galaxy-32k-288myr/snapshots
python3 -B "$d/render.py" "$p/sph.xz" "$p/lloyd.xz" "$d/data" results/disk-replay --movie
python3 -B "$d/diagnostics.py" "$d/data" results/disk-replay/diagnostics.png
```

For a fresh campaign use a Linux x86_64 checkout containing commit
`45cbe0565b307529210dd4f9b846d7332cd33332`, Rust 1.101.0, the locked
Cargo dependencies cached for offline use and a configured REANA client.
The launcher builds the example and test executable, then submits the
independent tests, replays and controls before the two full runs. It
runs the reductions locally and executes all simulations and tests
on REANA. Pass `--prepare-only` to write the workflow inputs without
submitting. Use a fresh output directory for each campaign.

```sh
d=benchmarks/galaxy/isolated-sph-lloyd/fivefold
r=results/galaxy-32k-repeat
python3 -B "$d/rerun.py" "$r"
python3 -B "$d/render.py" "$r/45cbe056fullsph/adaptive/out/snapshots" \
  "$r/45cbe056fulllloyd/adaptive/out/snapshots" "$r/full" "$r/media" --movie
```
