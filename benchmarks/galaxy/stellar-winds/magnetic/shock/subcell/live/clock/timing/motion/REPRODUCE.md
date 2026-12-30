# Replay the moving-face quadrature comparison

The [protocol](PROTOCOL.md) was fixed at `60d0a2441`.
Test-only Rust source `dc524ac443a8e689de42fa12a40c3f49cf30a641`
produced a single binary with SHA-256
`f1ec486568bd54091859225181d742f1531be99f4f9e9437bdb16ee8971cefd9`.
From the repository root with Python 3 and Matplotlib for the figure,
read the [recorded outputs](rows/) without submitting any new jobs.

```sh
u=benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock/timing/motion
python3 -B "$u/motion.py" receipts
python3 -B "$u/moving.py" --csv results/motion-report
python3 -B "$u/figure.py" results/motion-report
```

[motion.py](motion.py) checks historical workflow names, script,
solver and progress digests, test identity and completion.
[moving.py](moving.py) recomputes the [stationary comparison](../REPRODUCE.md)
and requires identical records from START through ok after removing
only MOTION and MOVED. This includes the earlier stationary increments,
clock and both restart digests on each trajectory.

## Moving face calculation

Use quiet tiles 104729, 130363 and 155921 in the [gas fixture](../../../../../planar/PROTOCOL.md).
The periodic box has 96 × 8 × 8 cells with h = 6/96, offsets up to
0.02 h, γ = 5/3, initial pressure 0.6, unit incident density and
speed, and gravity 10⁻¹². The dimensionless simulation uses binary64,
Courant 0.30 and four nominal gas steps per outer interval. There
is no magnetic field or divergence diagnostic.

The [quadrature](../../../../../../../../../../crates/galaxy-sim/src/gas/planar/exchange/subcell/motion.rs)
uses the two generator IDs to pair faces between both endpoint
meshes. Require equal generator velocities at both ends of a
step d and check every closing position after periodic wrapping.
The [opening fit](../../../../METHOD.md) supplies the axis n,
contact velocity v★, opening half width a and shock speed s.
In coordinates relative to the left site moving at velocity v,
the signed distances for a point r on the face are

    z±(r,t) = offset + n·r + t n·(v − v★) ∓ (a + s t).

Select a supported face if either wave has both signs or a zero
over the union of its endpoint vertices. For each wave let u and
w be the signed minima at the two ends of the step. If u w < 0,
add the fraction u/(u − w). Do this also for the centroid values
and the maxima. Sort the distinct fractions together with 0 and 1.
These are predicted crossing times. Changes of polygon topology
can move the extrema and change the true times.

At each Gauss node follow the linear generator paths and
[rebuild the polygon](../../../../../../../../../../crates/galaxy-sim/src/gas/planar/exchange/subcell/motion/polygon.rs)
in its instantaneous bisector plane. Include nearest periodic
images initially closer than half the narrowest box width L.
Every omitted image stays at least L/2 − D away, where D is the
maximum relative generator displacement during the step. Clip
a square of half width (L/2 − D)/2 by the included bisectors.
Require every surviving vertex to lie strictly within that radius
of the left site. A disappearing face contributes zero at an
absent sample. This construction requires periodic motion without
shear.

For each clipped piece evaluate its centroid velocity and the ALE
flux using the local gas state on both sides. Let F be the summed
outward flux through all pieces. Let F★ use the inferred uniform
postshock state on those same pieces and put C = F − F★. For any
quantity X, T(X) denotes its endpoint trapezoid mean. Q(X) uses
two Gauss points on the whole step or two per predicted interval,
weighted by each interval's fraction of the step.

    δQ_left = −d [Q(C) − T(C)]
    δQ_right = −δQ_left

Scatter both signs even if one cell lies outside the sample.
Keep the native donor sweep. For the work diagnostic let A, p and
w be the area, pressure and outward normal velocity of each piece.

    W = Σ A p w
    Wc = Σ A (p − p★) w
    work = d [T(W) + Q(Wc) − T(Wc)]

The unchanged estimate uses d T(W). The 16 and 32 panel midpoint
references use those same moving faces and the known planar gas
pressure on each side of the analytical shocks. The reference
data never enter Q. The two resolutions test sensitivity to the
reference sampling. Neither is an exact integral.

## Coverage and checks

Through the first accepted endpoint at s t/h ≥ 2 for each run,
1,011,923 opening and 1,011,526 closing faces touched the 512
labels over 230 steps. Of 1,003,899 matched pairs, 953,077 had
local support and 111,552 met the crossing condition. Exclusions
were 8,024 opening-only, 7,627 closing-only, 50,822 unsupported
and 841,525 supported but away from the inferred fronts. All
received zero change. There were 79,161 distinct predicted
interior times summed over selected faces. At 391 quadrature
samples the face was absent. These are sample counts. The
calculation does not enumerate intermediate topology events.

Across all 235 steps, geometry, patch partition, flux reversal
and global transfer residuals were below 3.06 × 10⁻¹⁴ in the
[existing units](../../../../../planar/REPRODUCE.md#integrals-and-power-balance)
against 10⁻¹⁰. The separate cumulative swept-volume residual
remained below 4.61 × 10⁻⁹ h³. Repeated CSV and PNG reductions
were byte identical. The older [archive replay](../../../../../integration/README.md)
was unchanged with six failed comparisons. Formatting, strict
galaxy-sim Clippy and workspace Clippy passed. Both Clippy runs
included all features and targets. The full workspace test suite
was not run.

* MOTION records the step, opening, closing, paired, supported
  and selected counts, roots, absences and largest checked residual.
  For each reference it stores the sum of absolute reference work
  and the three summed absolute errors, then the absolute difference
  between references summed over faces. Work units are per 512 h³.
  `steps.csv` includes the five later steps marked unused.
  `cases.csv` retains full history maxima. `work.csv` sums through
  the two-spacing sample and `work_changes.csv` checks the ordering.
* MOVED records the label and two cumulative changes in mass, three
  momenta, total, kinetic and thermal energy, whole then split.
  Divide by h³ once. `terms.csv` compares the change plus the full
  [reference remainder](../../PROTOCOL.md#separate-exact-reference-contributions)
  to exact final mass and thermal energy. The kinetic change uses
  both reference endpoint velocities at each step.
* `cells.csv`, `endpoints.csv` and `screens.csv` use the separate
  [endpoint projection](../REPRODUCE.md#measurements-and-exports)
  from the first five increments. `contrasts.csv` retains changes
  in mean absolute errors, with negative reductions for increases.
  `stationary.csv` compares each rule with its earlier frozen result.
  Invalid projections fail the screen and leave the means blank.

## Prepare independent REANA jobs

Follow the [Rust build recipe](../../../../../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.
With the scripts from this checkout stage the jobs in fresh directories.

```sh
python3 -B "$u/motion.py" controls results/shock-solver results/motion-controls
python3 -B "$u/motion.py" profiles results/shock-solver results/motion-profiles
```

Submit all six controls concurrently with fresh names and caching
disabled. Check the shared frame and oblique cut, the translating
square crossing at 2/3 with mean pressure work per unit area and
time 0.2 (0.6 + 1/3), and a moving 343-site mesh rebuilt independently
at step fractions 0, 0.23, 0.71 and 1. Both paired observer controls
must preserve restart bytes and all prior tracked measurements.
Only after all six pass submit the six short replays concurrently.
Each case uses a separate workflow with four CPUs, 4 GiB, four
Rayon workers and one thread each for BLAS, OpenMP and Rust tests.

Historical names start with `om26-msv-cdc524ac4-` for controls
and `om26-msv-dc524ac4-` for profiles followed by the tag and `.1`.
All receipts report nproc 1, CPU limit `max 100000` and 4294967296
bytes. Restaging the measured binary reproduced all 36 inputs
byte for byte. Download `progress` and `receipt` for fresh jobs
and keep them separate from the archived packets.
