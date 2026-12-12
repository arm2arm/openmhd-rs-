# TreePM force and clock comparisons

The static tests use the [force, potential and coverage protocol](../../../docs/C1_TREEPM.md).
Only after the release checks and the three force catalogs pass,
run six independent trajectories on the same initial conditions.
The [driver](steps.py) pins the integer generator, species masses,
epochs, clock caps and force selection. These are engineering tests
with cold, synthetic clouds. A matched power-spectrum comparison and
a uniform growing mode remain separate.

The periodic cube has L = G = H0 = 1, Ωm = 0.3, ΩΛ = 0.7,
a 32³ compensated TSC PM grid and ε = 0.0015. Start with a = 0.5,
512 equal masses in eight clouds near the periodic seams and 64
equal masses in the rest of the box. Total mass is 3 Ωm / (8 π).
Take synchronized snapshots at a = 0.5019 and 0.5038. Evolve from
rest. Use the same binary and two Rayon workers for all six workflows.

| Case | Short force | Δ ln a ceiling | Schedule |
| --- | --- | ---: | --- |
| reference | exact buckets | 0.000125 | global |
| buckets | exact buckets | 0.002 | block |
| opened | fully open octree | 0.002 | block |
| quad | mutual quadrupole, θ = 0.3 | 0.002 | block |
| half | mutual quadrupole, θ = 0.3 | 0.001 | block |
| tight | mutual quadrupole, θ = 0.15 | 0.002 | block |

Set η = 0.005 and maximum bin 8. Require all 576 IDs and masses,
finite state, net canonical momentum below 10⁻¹⁰ relative to the sum
of individual momentum magnitudes, and a byte-identical synchronized
restart for each method. Require at least two occupied levels on every
coarse step of the main quadrupole trajectory. The fully open tree
must reproduce the bucket bin inventories and match its endpoint
to 10⁻¹⁰ in minimum-image RMS position in box units and relative L2
canonical momentum. Report changes versus the fine shared clock
and between the approximations. The small test provides no production
error tolerance for a 64³ cosmological box.

The read-only command `python3 benchmarks/cosmology/treepm/review.py
WORKFLOW_ROOT ARCHIVE_DIR` reduces the force runs. Add `--steps` to
audit the trajectories, check restart hashes and retain endpoints.
It needs Python with NumPy and the downloaded REANA workflow directories.
