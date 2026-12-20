# Two interlaced particle lattices with live gravity kicks

20 December 2026 UTC · [M4 and issue #15](https://github.com/arm2arm/openmhd-rs-/issues/15)

## Experiment

The [particle placement sweep](SAMPLING.md) found smaller worst sampled
force errors on two grids, with exceptions at individual placements.
Check the diagonal pair in an actual time integration. At each gravity
sample keep the transported gas weights and replace each particle row
with the mean of the two compensated cloud-in-cell (CIC) rows. Shift the
second grid by d = (h/2, h/2, h/2) for mesh spacing h. Use this same
choice at every kick, energy check and diagnostic. The control uses
one compensated grid in the same Fourier band. Both choices are opt-in.

For the forward FFT store the gas mass plus half the particle mass on
the real grid and half the particle mass on the shifted imaginary grid.
If F is its transform and H(k) is the conjugate of F(−k), the two real
input transforms are A = (F + H)/2 and B = (F − H)/(2i). The physical
source is A + exp(−i k·d) B for angular wave vector k. Apply the same
compensation as [the one-grid method](BAND.md). For each inverse FFT,
multiply the field by 1 + i exp(i k·d) to obtain the original and shifted
target values as its two components. Gas gathers only the real part.
Particles gather the mean. Retain the gas self energy. Remove all four
particle self products using the real kernel at equal offsets and the
imaginary kernel at lag plus d for the two transpose cross terms.

## Checks specified before measuring

Keep the quarter-box periodic fixture (64 initial gas cells, 64 live
particles, unit cube, G = 1, binary64, γ = 5/3, fixed scale factor),
its mass thresholds, capped Lloyd motion, two gas levels and either
three gravity levels or uniform fine gravity. Use the existing limiter,
time caps, geometric checks, reciprocal impulse and mechanical work
limits. Report the independent cell least-squares, face-mean and
limited-face divergence estimates. The band omits short forces.

1. Check direct signed Fourier sums on odd and even grids, reciprocal
   face work, masked impulses and rejection of a law change during a
   held block. Check both example and workspace builds.
2. On 8³ PM grids compare one and two lattices for K = 1 and K = 3.
   Check the first block against a separate NumPy calculation with
   explicit particle rows. Require acceleration, energy, diagonal and
   mass derivatives to agree within 1e−10 in code units. Check both gas
   assignments at each sampled close. Do not mix the bands.
3. After the opening checks, test repeated edits, deterministic worker
   replay and restart with a change of rank count. Require matching
   physical output and checkpoint bytes for the same configuration.
   Reject a change of particle rule or cutoff. Report energy jumps
   separately from kinetic work and the changing binding energy.
4. Compare the cost of the same force solve at matched positions and
   mode count. Count both additional interpolation and FFT work.
   Preserve any slowdown.

The tests cover a short nonexpanding interval. Neither an exact restart
nor the force identity qualifies a collapse, a long-time energy budget
or a distributed Poisson solve.

## Measurements on 20 December 2026

On nnewl2 the two-grid rule reduced the gas and particle acceleration
errors and the binding-energy error at all 16 closes in each matched
comparison. At K = 1 with mixed clocks, the peak dark matter error
fell from 0.10493 to 0.04953. At K = 3 it fell from 1.6925 to 0.3392.
Each rule drives its own trajectory, so the two solutions need not have
the same positions. Each reference uses its own measured positions.
The [fixed-state study](SAMPLING.md) isolates the effect of placement.

Each row covers 16 blocks of width 2⁻²⁰ in code units. The suffix is K
in the integer band 0 < max |kᵢ| ≤ K (26 or 342 modes). Compare rows
within a band and clock. The reference integrates uniform-density gas
over each actual Voronoi volume and uses the particle positions
directly. Gas and dark matter columns give the largest unweighted
vector RMS acceleration errors at the closes. Binding gives the largest
absolute error after removing the particle self energy. The last column
sums the mechanical plus binding energy changes **between** mesh edits.
It measures time evolution, including gravity work. The results use
transported gas weights. The plain volume rows in the source data are diagnostic controls.

| Particle rule | Gravity | Peak gas | Peak dark matter | Peak binding | Energy change during evolution |
| --- | --- | ---: | ---: | ---: | ---: |
| pair1 | mixed | 0.0649678 | 0.0495341 | 0.0089989 | -5.34140e-09 |
| single1 | mixed | 0.105292 | 0.104928 | 0.0427788 | -1.13610e-08 |
| pair3 | mixed | 0.164309 | 0.339211 | 0.0788381 | -8.32764e-08 |
| single3 | mixed | 0.528216 | 1.69249 | 0.520236 | -1.16793e-07 |
| pair1 | fine | 0.0649678 | 0.0495341 | 0.0089989 | -5.34140e-09 |
| single1 | fine | 0.105292 | 0.104928 | 0.0427788 | -1.13610e-08 |
| pair3 | fine | 0.164309 | 0.339211 | 0.0788381 | -8.32764e-08 |
| single3 | fine | 0.528216 | 1.69249 | 0.520236 | -1.16793e-07 |

| Workers | K | Single, µs | Pair, µs | Paired time ratio |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 70.05 | 78.57 | 1.121 |
| 1 | 3 | 70.13 | 86.04 | 1.228 |
| 4 | 1 | 111.54 | 119.85 | 1.075 |
| 4 | 3 | 112.94 | 126.08 | 1.117 |

The mixed and all-fine rows agree at the displayed precision. Their
block histories differ. The largest absolute difference in the summed
evolution energy between clock choices was 6.66e−16 to three significant
figures. The small interval gives little leverage on clock accuracy.

Each trajectory performed three merges and eleven splits. Two blocks
required no edit. The gas count fell from 64 to 61 and rose to 72. The change in
mechanical plus binding energy during any one edit was at most 9.87e−14.
The mechanical work residual was below 2.66e−15, the geometric conservation
defect below 4.29e−15 and the lowest pressure above 0.9975. For the 128
closes the independent [NumPy replay](replay_interlaced.py) agreed with
the discrete calculation to within 4.34e−14 on both assignments.
Agreement with the discrete rule does not imply accuracy relative to
the continuous mass distribution.

The three magnetic divergence estimates still failed the 1e−10 limit.
Their peaks were 0.01433 for cell least squares, 0.02185 for the
face mean and 0.02124 for limited faces. This short run ends at
2⁻¹⁶. Keep the sustained self-gravity and convergence checks open.

### Timing and layout

The second table times a fresh force solve at the same first mixed
close with 63 gas cells and 64 particles on the 8³ PM grid. We timed 256 solves
per rule after warmup in each of 20 paired trials, alternating which
rule ran first. The times are separate medians in microseconds
per call. The ratio is the median of paired ratios. The measurements
include interpolation and the transforms. They exclude refitting, gas
evolution, MPI traffic and queue time. Four workers took longer than
one on this small problem. There is no cluster scaling estimate here.

The original allocation repeats in [the force comparison](PLAN.md)
and [the band tests](BAND.md) entered the serial driver even when
four CPUs were requested. The new driver checks the Rayon team inside
the pool. On the old one-block 4³, 8³ and 16³ cases and 16-block 8³
case, one and four workers reproduced every trace and checkpoint byte
within the new build. The decoded physical records match the earlier
archives after checking each executable separately.

For mixed pair1 the one- and four-worker runs and the two-node run
(two ranks with two workers per rank) produced the same block diagnostics
and final checkpoint. The MPI ledger covers 64 gas windows and 212
transfers of pending updates. The two ranks committed 2,916 and 2,652
due gas updates, respectively. A restart from the two-rank first block
onto four workers in one process reproduced the last 15 blocks exactly.
Changing the particle rule, cutoff or gravity clock at restart failed.
Ownership is distributed for gas updates. The mesh edits and PM work
still use replicated state.

### Independent checkpoint arithmetic

The initial Voronoi quadrature in the original Python 3.10.20 audit
and the Python 3.12.16 archive reader agreed on mass and energy.
The largest difference between their three initial momentum components
was 3.47e−18. Job 7077 recomputed both initial states. That discrepancy
changed the last bits of the reported joint conservation residual for
13 of the 16 opening and final checkpoints. The first archive review
therefore failed an exact comparison. The [reader](interlaced_results.py)
now checks the unchanged 1e−10 conservation limit against both the
locally integrated initial state and the original initial totals.
It recomputes the original residual from the native state and requires
exact agreement with the saved report. The initial quadrature is
independent of the byte comparisons between native restarts.

### Reproduction

The [archive](../../../../tests/reference/m4_adaptation/169c7f6bf7/interlaced.zip)
contains 29 run identities, native checkpoints, diagnostic traces, 8
opening and 128 full-run comparisons, and both timing series. The
[checker](test_interlaced_archive.py) pins the archive, verifies the
native states and owner ledger, and regenerates the two tables.
Use Python 3.12 from the repository root.

```sh
d=benchmarks/m4/adaptation/force_reference
python3 -B "$d/test_interlaced_archive.py" -v
python3 -B "$d/test_interlaced_archive.py" --tables
```

For a fresh opening comparison use the locked example at
`169c7f6bf7a3b422f15f94d18ba5de40e92ebd0e` with Rust 1.85.1,
MPI and NumPy. Keep one executable throughout each restart comparison.
The following commands assume the default Cargo target directory,
Linux and an allocation with four CPUs.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
cargo build --release --locked --manifest-path apps/openmhd-mpi/Cargo.toml --example adaptive-mpi
exe=apps/openmhd-mpi/target/release/examples/adaptive-mpi
d=benchmarks/m4/adaptation/force_reference
out=$(mktemp -d)
"$exe" rayon-4 new owner-density-probe-live8-pair1-mixed-one "$out/result" > "$out/trace"
sha=$(sha256sum "$exe" | cut -d' ' -f1)
python3 -B "$d/replay_interlaced.py" "$out" pair1 mixed one 0 "$sha"
for n in 1 4; do
  "$exe" "rayon-$n" "$out/result" owner-density-timing "$out/time-$n.txt"
done
```

Use a new directory per run. Substitute `single1`, `single3` or `pair3`
in both the solver and replay arguments. Replace `mixed` with `fine`
for the all-fine gravity schedule. Reserve timing for the pair1 mixed
first close. After the opening checks, replace `one` with `end` and
replay indices 0 through 15. Omit `probe-` for the
[MPI path](../LIVE.md#protocol). To resume, replace
`new` with the first checkpoint path and request `end`.

To recompute a stored comparison with NumPy, run this snippet from
the directory containing this file.

```python
from replay_interlaced import evaluate
from test_interlaced_archive import EXE, PIN, SOURCE, open_records

files = open_records(SOURCE, PIN)
print(evaluate(files["full-0.txt"], files["full-0.restart"],
               "pair1", "mixed", "end", 15, EXE)["results"])
```
