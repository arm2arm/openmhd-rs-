# Volume-integrated gravity on changing 3D cells

[Method and tests](PLAN.md) · [Overlap diagnostic](OVERLAP.md) ·
[Changing contact](CONTACT.md) · [Execution records](../../../../tests/reference/m4_volume_cic/0971eb5da1/index.json)

The [adaptive remap comparison](remap/README.md) follows two
assignments under actual forces. Constraining the gas mass at PM
nodes suppressed the jump during an edit. A displacement control
exposed sensitivity to motion relative to the stored correction.
The [motion experiment](transport/README.md) updates the correction
at both gravity kicks. Its signed boosts separate the effect of this
update from that of the matter's position on the gravity grid.
The [translating grid](grid/README.md) applies that same displacement
to the gravity grid throughout each trajectory. It passes the prescribed
boost test. The separate work audit finds different dominant errors on
the adaptive and changing-contact tests. The [face transfer and particle
work comparison](work/README.md) traces the gas imbalance through both
gravity kicks. It also measures how a particle-only change in force
would affect total momentum.

The optional Rust [volume assignment](../../../../crates/cosmology/src/mesh/volume.rs)
integrates cloud-in-cell (CIC) weights over the actual periodic
polyhedra. Both gas and live particles deposit on the same gravity
grid. The transpose gather gives each gas cell a volume-averaged
acceleration. A change of geometry invalidates the old weights.
The particle-only solver, centroid control and retained sites are
unchanged. This option currently requires a nonexpanding, periodic
3D PM comparison with no tree correction.

## What passed

On source `0971eb5da1`, seven runs on Slurm and seven on REANA each
advanced four synchronized gravity intervals of 2⁻²⁰ in a periodic
unit box. The adaptive runs began with 64 gas cells and 64 live
particles. Two insertions and two removals took place at common
clock boundaries. The mixed 8³ run committed 1,220 exchanges across
gas timestep levels. The uninterrupted and restarted runs produced
identical logs and checkpoint hashes on each platform. Integrated
values differed by at most 4.45 × 10⁻¹⁶ between equal and mixed clocks.

The [independent replay](review.py) reads oriented faces, reconstructs
each volume and centroid from tetrahedra and recomputes the forces,
potentials and both species' work. It checks all solver records
including the comparison with gravity kicks disabled. The largest
cross-platform difference was 2.34 × 10⁻¹⁵ or smaller after matching
sparse rows by node. Each binary has its own checkpoint hashes.
The maximum relative uniform-gas deposition residual was 1.07 × 10⁻¹⁴.
The minimum gas pressure exceeded 0.9978 without a pressure floor.

### Force sampling

For each saved geometry a separate integration samples each tetrahedron
at four equal-weight points. Each of two successive refinements divides
each tetrahedron into eight equal volumes. The table gives RMS vector
acceleration differences from the volume integral, with equal weights
for owners within each species and for the nine snapshots of each
mixed run. Units are code length per squared code time. Each column
uses the same force grid as the volume integral. The centroid row uses
a single gas mass point per cell. Increasing the PM resolution at fixed
gas resolution makes a single point a particularly poor representation
of a nearly uniform gas.

| Gas sampling | 4³ gas | 4³ DM | 8³ gas | 8³ DM | 16³ gas | 16³ DM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Centroid | 0.02420 | 0.01171 | 1.457 | 0.1262 | 3.895 | 0.9504 |
| 4 per tetrahedron | 0.003930 | 0.0007649 | 0.04362 | 0.005930 | 0.1717 | 0.04844 |
| 32 per tetrahedron | 0.0007496 | 0.0004030 | 0.004364 | 0.001083 | 0.01897 | 0.004844 |
| 256 per tetrahedron | 0.00009634 | 0.00003858 | 0.0005155 | 0.0001389 | 0.002001 | 0.0004854 |

Every mixed snapshot improved at both sampling refinements for each
species. This establishes convergence of an independent integration
toward the cell-volume calculation at the specified grid spacings.
The physical convergence of self-gravitating collapse remains open.

The largest volume-weighted RMS of the independent cell least-squares,
face-mean and limited-face divergence operators on the mixed 8³ run
was 0.003828, 0.005515 and 0.005711 respectively, in field per length.
Magnetic evolution and the periodic mean-field checks use the unchanged
MHD method.

### Storage and energy

For each cell the solver bounds the Cartesian product of all candidate
node indices in its unwrapped chart before allocating weights. The
budget is one million such entries summed over the mesh. The largest
16³ snapshot used a bound of 20,250 and retained at most 16,853
node-weight pairs. On a 64-bit target the latter use about 263 KiB
of pair payload. This excludes geometry, vector capacities, polygon
work, the particles and FFT storage. The cap applies to this example.
Large boxes need an independently measured budget.

The energy below is the sum of gas total energy, particle kinetic
energy and deposited potential energy minus the individual dark
matter assignment diagonals. The gas retains its continuous self
binding. The earlier point comparison subtracted the individual
gas carrier terms as well. Numbers based on those definitions
cannot be compared directly.

| Force grid | Peak absolute edit jump | Sum of four edit jumps | Change during evolution alone |
| --- | ---: | ---: | ---: |
| 4³ | 4.8140 × 10⁻⁵ | +1.6773 × 10⁻⁴ | −3.9490 × 10⁻⁸ |
| 8³ | 2.7477 × 10⁻⁵ | +4.8130 × 10⁻⁵ | −5.7681 × 10⁻⁸ |
| 16³ | 5.9687 × 10⁻⁵ | +2.7450 × 10⁻⁵ | −5.6731 × 10⁻⁸ |

The 8³ run without edits had zero jump and a drift of −5.9028 × 10⁻⁸.
The 8³ run with gravity disabled had the same peak edit jump to the
shown precision. At each edit the hydro remap mixes different densities
into one uniform value per receiving cell. The [overlap replay](overlap.py)
predicts the potential change from this redistribution alone to within
5.96 × 10⁻¹⁵. Holding each donor density over its original piece
instead gave a maximum instantaneous energy change of 2.23 × 10⁻¹⁶
and a maximum particle acceleration change of 1.78 × 10⁻¹⁵.
This last calculation is a diagnostic on individual snapshots.
Following the mixed pieces through the next motion and bounding the
number of pieces remain open. No energy correction was applied.

## Reproduction

Use Python 3 and NumPy from the repository root. The [archive](../../../../tests/reference/m4_volume_cic/0971eb5da1/traces.xz)
stores the native ASCII trace followed by its measured report, each
length delimited. The restart digest for each platform references its
identical direct bytes. The verifier checks the case list, input hashes,
reports, restart equality and both platforms. REANA workflow
`e97c728c-745e-4b1c-8a36-a6f8b23d0bc5` replayed this archive.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B benchmarks/m4/adaptation/volume/verify_archive.py --workers 4
cargo test --locked --release -p cosmology --lib
cargo test --locked --release -p cosmology --example adaptive-gravity
cargo build --locked --release -p cosmology --example adaptive-gravity
target/release/examples/adaptive-gravity mixed 8 volume 4 | gzip > mixed-8.gz
python3 -B benchmarks/m4/adaptation/volume/review.py mixed-8.gz mixed 8
```

The [launcher](run.py) enumerates the seven cases. Replace both mode
and side for the remaining cases. Each run needs four Rayon workers,
one BLAS thread and 5 GiB. Each independent replay needs one CPU and
4 GiB. The index records source and binary identities, workflow IDs,
timings and hashes. The launcher specifies the case arguments.
The first workspace build ran out of memory while linking examples
at 42 GiB. The retry used 96 GiB and ten parallel build jobs, with
debug assertions and overflow checks enabled. It passed 881 tests
and ignored ten. The release library and example checks passed all
23 tests on both platforms.
