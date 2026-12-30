# Replay the crossing-time comparison

The [protocol](PROTOCOL.md) was fixed at `dc320fa33`. Test-only
source `9fb9918c43b8d74360f280876e101307cb462026` produced the measured
executable with SHA-256
`05d2af62a6b84298f3ee8c67860df88bbd183e54458111c9cd8d08b4434fa770`.
The [previous profiles](../rows/profiles/) retain the cell and
integration totals, but lack per-stage polygon vertices. Six
read-only replays recover those vertices without changing a gas step.

From the repository root with Python 3 and Matplotlib for the figure

```sh
q=benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock/timing
python3 -B "$q/timing.py" receipts
python3 -B "$q/crossing_time.py" --csv results/timing-report
python3 -B "$q/figure.py" results/timing-report
```

[timing.py](timing.py) verifies historical workflow names, scripts,
binary and output digests, test identity and completion for the
[REANA packets](rows/). [crossing_time.py](crossing_time.py)
recomputes the [clock comparison](../REPRODUCE.md). It strips only
CROSS and SHIFT from each replay before comparing the remaining
records from START through ok to the matching archived trajectory.
Both input and outer restart digests are part of that comparison.

## Local time integration

For each old and new mesh take the actual face polygon and its
[estimated planes](../../../METHOD.md). Hold the geometry stationary
over this integral only. Let the signed position of a vertex v
relative to the moving contact at the opening of the step be
z = offset + n·v in coordinates relative to the left site. The
contact speed projected along its axis n is w, the opening half
width is a and the inferred shock speed relative to the contact is s.
The new-mesh fit is transported back by the accepted step length d
to define its own opening offset and width.

The [quadrature](../../../../../../../../../crates/galaxy-sim/src/gas/planar/exchange/subcell/timing.rs)
solves z − w t = ±(a + s t) for every vertex and retains distinct
roots strictly inside the step. A zero denominator gives no isolated
root. Endpoints and internal roots bound intervals of fixed clipping
topology. Each cut edge moves affinely along a fixed polygon edge.
The area of a piece is at most quadratic in time on such an interval.
With a constant gas state in that piece, two-point Gauss quadrature
integrates its stationary Euler flux exactly up to roundoff under
the inferred planar model. The same quadrature applied once over
the whole step is the matched control.

At each geometry i let Fᵢ be an inward flux from both sides of the
same shared polygon. The stationary HLLC call on each piece uses
the same reconstructed gas on both sides. Let Mᵢ be its weighted
mean from a quadrature rule. The correction to the trapezoid is

    δQ = d/2 Σᵢ [Mᵢ − (Fᵢ(0) + Fᵢ(d))/2].

Unsupported faces give zero. Each row is added to one cell and
subtracted from its neighbour, including neighbours outside the
sample. The ordinary mesh velocity, interaction of geometry with
time, and donor correction are left unchanged. This measures a
candidate increment and does not apply it to the trajectory.

The unit-square controls use a one-unit pressure jump perpendicular
to the polygon. For a face crossing at t = 0.1 the mean shocked area
is 0.9. For the oblique cut its area is (t − 0.1)²/2 after entry,
giving a mean of 0.9³/6. Both opening and closing descriptions
must recover these integrals and the corresponding momentum
increments. The whole-step control misses both. The Area and Margin
checks each require identical restart bytes after a paired outer
step with and without the extra measurement on quiet seed 11.

## Measurements and exports

* CROSS gives the step, old/new index, incident face count, supported
  face count, faces with at least one internal crossing, total distinct
  internal times summed over faces, and largest area, first moment,
  weight or flux reversal residual. The geometry units are h² and h³.
  `stages.csv` includes the actual stage times. `cases.csv` reports
  maxima and checks on the complete replay.
* SHIFT gives the label and cumulative increments through the first
  two-spacing sample, first whole step then split. Each set contains
  mass, three momenta, total, kinetic and thermal energy in raw
  integral units. The last two use the [linear reference velocity
  identity](../../../../planar/REPRODUCE.md#integrals-and-power-balance)
  at each step. Divide by h³ once.
* `terms.csv` compares the increments to the [time contribution A
  and total integration remainder A+B+C](../PROTOCOL.md#separate-exact-reference-contributions)
  for the central labels. Add each change to the original residual,
  divide mass by the exact cell mass and thermal energy by the
  exact thermal energy at the measured endpoint. Then compute signed
  and absolute means. Only the diagnostic `exact_time` subtracts
  the known A. No analytic shock data enter the quadrature.
* `cells.csv` records each cumulative change in h³ units and a
  separate endpoint sensitivity. Add the first five raw increments
  to the archived cell integrals and **recompute** the resolved
  kinetic energy, thermal energy and log entropy. These use the
  projected momenta and mass. `endpoints.csv` gives the means on
  the central 128 and other 384 labels. `screens.csv` compares each
  projection to its own unmodified tracked endpoint. Invalid states
  leave the corresponding means blank and cannot pass.
* `contrasts.csv` compares the MAEs for unchanged to whole,
  unchanged to split and whole to split. Negative reductions are
  increases. Zero denominators and invalid projections leave
  reductions blank.

## Prepare independent REANA jobs

Follow the [Rust build recipe](../../../../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.
Use the current scripts to stage the cases in new directories.

```sh
python3 -B "$q/timing.py" controls results/shock-solver results/timing-controls
python3 -B "$q/timing.py" profiles results/shock-solver results/timing-profiles
```

Submit all 19 controls concurrently in separate REANA workflows
with fresh names and caching disabled. Check all control receipts
before submitting the six independent replays concurrently. Download
`progress` and `receipt` for each case. Keep fresh results separate.
Historical names begin with `om26-msu-c9fb9918c-` for controls or
`om26-msu-9fb9918c-` for profiles, followed by the case tag and `.1`.
All jobs declare four CPUs and 4 GiB, four Rayon workers and one
thread for each of the Rust harness, BLAS and OpenMP.

Ten controls had incomplete uploads. Missing or partial inputs were
restored and both submitted files per affected workflow downloaded
and verified before starting the same IDs. Restaging the measured
binary reproduced all 75 inputs byte for byte.
All 25 receipts reported nproc 1, CPU limit `max 100000` and
4294967296 bytes.
