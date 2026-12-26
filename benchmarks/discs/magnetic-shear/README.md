# Magnetic shearing boundaries

26 December 2026 · [Registration](PROTOCOL.md) · [Radial crossing supplement](CROSSING.md) · [Rust implementation](../../../crates/mhd-vector-pot/src/shearing.rs)

**The horizontal shear boundary passes the registered smooth ideal-MHD
tests on a regular moving Voronoi lattice.** Gas and a nonuniform magnetic
field cross the radial boundary together. A uniform radial field winds up
the azimuthal field, and the change in magnetic energy matches the work
at the boundary. The 3D test allows variation in all three physical coordinates.

This is an opt-in local box with periodic y and z. It shares the gas
Riemann solver with the main code and uses its own mesh motion and
potential update. The existing gas and dust disc runs still have no
magnetic field. These tests do not qualify irregular meshes, shocks,
self-gravity, stratification, dust, explicit diffusion or a wind.

## What moves through the boundary

The [radial map and flux transformations of Gressel & Ziegler](https://arxiv.org/pdf/astro-ph/0701903)
(Eqs. 20–24, 27–28) give the physical reference. Take x outwards,
y along the orbit, S = qΩ and U = (0, −Sx, W), where W is a constant
vertical boost. In the box one radial period to the right, the same
site has y shifted by −S Lx t and y velocity shifted by w = −S Lx.
For mass, momentum and energy, the two affected components transform as

    m_y' = m_y + w ρ
    E'   = E + w m_y + w² ρ / 2.

This also applies to the corresponding components of an oriented moving-face
flux. The [mesh](../../../crates/mhd-vector-pot/src/shearing/mesh.rs)
advects the generators with U. Each row keeps its labels and encounters
new neighbours as it slides. At a stage time t, let a = Δx, b = Δy,
k = ceil(S t a / b) and d = k b − S t a. The two positive radial
contacts have offsets (a, d) and (a, d − b) in physical coordinates.
Their projected lengths along y are b − d and d. At alignment the
zero-area contact disappears. This geometry assumes a ≥ b. The cells
are centrally symmetric prisms of fixed volume. The radial image uses
the same row shifts as the interior. No field is periodically reset.

The solver reconstructs density, pressure, B and velocities relative
to U at each face. It solves one HLLD problem with HLL fallback in
the face frame. The flux is transformed to the rotating coordinates and
applied with opposite signs at the two cells. The receiver across +x
gets the inverse radial boost. The difference is recorded as boundary
exchange. With fluid momentum m, the two momentum sources and the tidal
power per volume in the rotating frame are

    f_x = 2 Ω (m_y − ρ U_y),   f_y = −2 Ω m_x,   power = −2 Ω U_y m_x.

The separate orbit and boundary accounts use the same three-stage
Runge–Kutta weights as the cells. A rejected stage leaves the state,
mesh time and both accounts unchanged.

## Magnetic convention and diagnostics

Gressel & Ziegler use constrained transport. OpenMHD-RS uses a periodic
residual vector potential in a [shearing-advective gauge](https://arxiv.org/pdf/1006.3549).
The origin follows the analytic shear with x centred on the box. A,
the cleaning scalar φ and the velocity relative to U agree at paired
images. The face electromotive terms are evaluated in this moving
frame and weighted by the ratio of face-pyramid volume to cell volume.

    B = (Bx₀, By₀ − S t Bx₀, Bz₀) + curl_h A
    (∂t + U · ∇) A = (v − U) × B + S A_y e_x + ∇φ

The separate mean absorbs the winding due to U. The term in A_y
accounts for the shear of the coordinate frame. The [cleaning law](../../../crates/mhd-vector-pot/src/gauge.rs)
uses the local sound speed and equivalent cell radius. The stencil
uses centred differences along y and z. For x it differences adjacent
columns after linear interpolation to the same physical y. The
centred divergence uses those same derivatives. They commute on this
lattice, so a small trace alone gives little evidence of accuracy.
The second diagnostic sums the arithmetic mean B on each face dotted
into the outward area vector and divides by cell volume. Both use the
maximum absolute value over cells divided by N in the unit box.

## Measurements

For each wave the entries are mean absolute errors divided by the input
amplitude at t = 1. The planar grids are 16², 32² and 64². The 3D grids
are 8³, 16³ and 32³. The limits are decreasing error, order at least 1.7
and a fine-grid error of at most 0.02 in the plane or 0.05 in 3D.
The first five controls share the budget and divergence checks below.
The [sixth](CROSSING.md) is a separate pressure-balanced field crossing
the radial edge. All cases check positivity at every stage. Only endpoint
values enter the tables. In the winding case the expected seam work in
code units is −0.029296875.

<!-- replay: python3 check.py rows -->
| Wave | Coarse | Middle | Fine | Order | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| Entropy density | 0.0082564 | 0.0013239 | 0.00025377 | 2.512 | pass |
| Alfvén Bz | 0.033521 | 0.0072449 | 0.0015003 | 2.241 | pass |
| Alfvén vz | 0.018356 | 0.0031649 | 0.00056957 | 2.505 | pass |
| 3D Bx | 0.060165 | 0.016028 | 0.0040696 | 1.943 | pass |
| 3D By | 0.15097 | 0.045281 | 0.012686 | 1.786 | pass |
| Radial crossing Bz | 0.045885 | 0.01202 | 0.0031649 | 1.929 | pass |

| Check | Measured | Required | Verdict |
| --- | ---: | --- | --- |
| Minimum endpoint density | 0.90003 | > 0 | pass |
| Minimum endpoint pressure | 0.099961 | > 0 | pass |
| Maximum absolute mass residual | 1.7764e-14 | ≤ 1e-10 | pass |
| Maximum absolute px residual | 8.5348e-15 | ≤ 1e-10 | pass |
| Maximum absolute py residual | 5.2319e-15 | ≤ 1e-10 | pass |
| Maximum absolute pz residual | 5.2554e-19 | ≤ 1e-10 | pass |
| Maximum absolute energy residual | 1.1657e-14 | ≤ 1e-10 | pass |
| Mean field error | 3.0045e-15 | ≤ 1e-11 | pass |
| Maximum endpoint centred divergence / N | 2.7756e-17 | ≤ 1e-11 | pass |
| Steady shear and uniform field | 1.5266e-16 | ≤ 1e-11 | pass |
| Seam work error | 1.3184e-16 | ≤ 1e-11 | pass |
| Finest epicycle velocity error | 9.9562e-12 | ≤ 1e-06 | pass |
| Crossing budget residual | 1.0519e-14 | ≤ 1e-10 | pass |
| Crossing mean field error | 4.9453e-17 | ≤ 1e-11 | pass |
| Crossing centred divergence / N | 0 | ≤ 1e-11 | pass |
| 3D face divergence / (N ε) | 0.12943, 0.020798, 0.002774 | decreasing, last < 0.05 | pass |
| Layouts and restart | identical | same bytes | pass |

The crossing test's face diagnostic was zero on all three grids. Its
field points vertically and has no z dependence. The nonzero face error
in the 3D test is important. Its normalized value on the coarsest grid
is about 13%. The two divergence measures answer different questions.

## Reproduce the checks

The [initial protocol](https://github.com/arm2arm/openmhd-rs-/commit/3e39e1a2925c157dcfee68996adef3b24dab1a76)
preceded the [solver](https://github.com/arm2arm/openmhd-rs-/commit/24b29e51fcfb68d33ab63f64ffae2880d3acbe5e).
After the initial local controls, the [extra crossing protocol](https://github.com/arm2arm/openmhd-rs-/commit/d8f9562f)
preceded its [test](https://github.com/arm2arm/openmhd-rs-/commit/4e083c34bc405c322c658feda572212b69bfc6df).
The solver stayed fixed. All reported measurements used Linux x86-64,
Rust 1.101.0, binary64 and the optimized test profile below. The MPI
application used Open MPI 4.1.1. Each of the 15 [runs](rows/cases.txt)
used one rank with two Rayon workers. [Timing](rows/timing.txt) is elapsed
time and maximum resident set size reported by GNU time on the launcher.
The [three extra runs](rows/crossing.txt) used one serial worker. The
seven integration tests together took 44.43 seconds on the same node.
There was a separate geometry test. All 18 cases also met the limits
on the ARM Mac. Last-place numerical differences across platforms are
expected. The file hashes apply only within a single build.

The [serial driver](../../../crates/mhd-vector-pot/examples/magnetic-shear.rs)
writes one END record with the case, size, steps, two errors in protocol
order (zero padding for entropy), minimum density and pressure, the five
signed budget residuals, mean field error, both normalized divergences,
boundary work and a digest of the inner checkpoint. CROSS records give N,
field error, maximum absolute budget and mean errors and both normalized
divergences. To regenerate the tables from the committed rows, run these
commands in this directory.

```sh
python3 -B check.py rows
python3 -B test_check.py
```

To evolve the problems again, run these commands at the repository root.
The last argument of the short form is the number of Rayon workers.
The tests also exercise reverse images, pure gauge offsets, vertical
translation, cleaning, zero shear, rejection and damaged restarts.

```sh
export CARGO_PROFILE_TEST_OPT_LEVEL=1 CARGO_PROFILE_TEST_DEBUG=0
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo test --locked -p mhd-vector-pot --lib shearing::
cargo test --locked -p mhd-vector-pot --test shearing -- --nocapture
cargo build --locked --profile test -p mhd-vector-pot --example magnetic-shear
for problem in winding epicycle entropy alfven three
do
    sizes="16 32 64"
    if test "$problem" = three; then sizes="8 16 32"; fi
    for n in $sizes
    do
        target/debug/examples/magnetic-shear "$problem" "$n" 1
    done
done
```

The [MPI driver](../../../apps/openmhd-mpi/examples/magnetic-shear-mpi.rs)
divides the face solves and keeps the accepted state on each rank. It
does not measure distributed-memory scaling. Give each rank enough cores
for its workers and the MPI progress thread. With the same environment
as above and a local MPI installation, the following commands reproduce
the layout and restart comparison in a fresh directory. The long form
adds the absolute stopping step, input and output checkpoint paths.
The uninterrupted paths take 96 steps. The interrupted path changes
layout after step 63, immediately before the alignment at step 64.

```sh
cargo build --locked --profile test --manifest-path apps/openmhd-mpi/Cargo.toml --example magnetic-shear-mpi
exe="$PWD/apps/openmhd-mpi/target/debug/examples/magnetic-shear-mpi"
cd "$(mktemp -d)"
mpiexec -n 1 "$exe" alfven 8 1 96 - single.bin
mpiexec -n 2 "$exe" alfven 8 2 96 - double.bin
mpiexec -n 1 "$exe" alfven 8 1 63 - interrupted.bin
mpiexec -n 2 "$exe" alfven 8 2 96 interrupted.bin resumed.bin
cmp single.bin double.bin
cmp single.bin resumed.bin
sha256sum single.bin double.bin resumed.bin
```

All three final files compared equal byte for byte. Their [SHA-256
digests](rows/checkpoints.sha256) include the outer record and executable
fingerprint. The MPI executable had SHA-256
`85c58c9c082c123dd56af4d46f04ce99bea9d6265f2f218d580df035733ae6d8`.
A rebuild requires a fresh initial run. The [MPI workflow](../../../.github/workflows/mpi.yml)
repeats the live comparison with MPICH. The development review included
a separate AI check of the map, rotating-frame equations, geometry,
local wave measurements and restart evidence. The reviewer requested
separate gauge and boost controls. Both now run individually and together.
