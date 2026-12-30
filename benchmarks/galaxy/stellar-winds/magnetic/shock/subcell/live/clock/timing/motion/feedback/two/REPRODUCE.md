# Replay the quiet two-spacing decision

The [protocol](PROTOCOL.md) was fixed at `28d067fe0`.
Revision `a907b942f822a0d931bad53dbeb44e80614e865a` extended only
the [test driver](../../../../../../../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs).
The previous binary hardcodes seed 104729 and one outer interval.
The gas solver and test-only correction source are identical to the
[live preflight](../REPRODUCE.md). The measured executable SHA-256
is `69aee854da950dc6e709b6fa9f07459c2ebf48aa3b2ab9863c21d590321e54ff`.

From the repository root with Python 3 and Matplotlib for the figure,
read the [recorded outputs](rows/profiles/) without submitting jobs.

```sh
g=benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock/timing/motion/feedback/two
python3 -B "$g/spacing.py" preflight
python3 -B "$g/spacing.py" receipts
python3 -B "$g/compare.py" --csv results/two-report
python3 -B "$g/figure.py" results/two-report
```

[spacing.py](spacing.py) checks historical workflow IDs, commands,
solver and progress digests, test identity and completion. The
preflight replays all seven prior controls, both one-interval
probes and all eight paired entropy decisions from their archived
outputs. [compare.py](compare.py) verifies the new runs, pairs the
nine previous [native and tracked cases](../../../../../README.md)
and reconstructs the earlier projected changes on their recorded
trajectories. The previous gas inputs, first cell geometry and
first endpoint clocks must agree with the new cases. For 104729
we also compare every first-interval gas and tracking record, first
snapshot and budget, and the outer restart and site hashes exactly.

## Conditions and measurements

The periodic gas-only box is 6 × 8h × 8h, h = 6/96, with quiet
offsets up to 0.02 h. Use binary64 and dimensionless density
and speed 1, incoming pressure 0.6, γ = 5/3 and gravity 10⁻¹².
The moving cells use the existing adaptive gas clock with Courant
number 0.30 and four nominal steps per outer interval. There is
no magnetic field or divergence diagnostic.

The [same shared row](../README.md#how-the-change-enters-the-solver)
carries the split quadrature contrast into both adjacent cells
with opposite signs. The inferred jump comes from the initial
incoming streams. Only measurement and termination use the known
shock. We record the gas state on the first step reaching s t/h ≥ 2
and stop at the enclosing outer endpoint. Time and geometry can
differ across treatments even on the same initial restart.

All six new runs stayed positive, with density above 0.2626 and
pressure above 0.09757. No retry, tracer flux or floor addition
occurred. Across all gas steps and outer endpoints the relative
mass and energy changes were below 7.67 × 10⁻¹⁵ and 3.25 × 10⁻¹⁴.
The norm of the momentum change divided by initial mass times unit
speed was below 3.65 × 10⁻¹⁵. The moving polygon, flux reversal and
row insertion residuals stayed below 3.06 × 10⁻¹⁴ and the gas ledgers
below 1.19 × 10⁻¹⁴ against 10⁻¹⁰. The separate cumulative swept-volume
residual reached 1.16 × 10⁻⁹ h³ including intermediate steps.

## Exports

* `cases.csv` includes the first qualifying gas time, counts, outer
  time, hashes, minima and residuals. `steps.csv` marks the steps
  used through that sample. `outer.csv` retains each new OUTER
  restart and DRIFT conservation check including owed energy.
* `coverage.csv` combines SAFE and FEED per gas step. Of 732,697
  supported opening faces, 728,227 had a closing partner. The
  90,870 selected faces had 81,790 predicted interior crossing
  times. Faces were absent at 157 quadrature samples. These totals
  include the final outer step past sampling.
* `cells.csv` and `endpoints.csv` give the signed and absolute
  statistics against [exact conservative averages](../../../../../../../planar/REPRODUCE.md#integrals-and-power-balance).
  `budgets.csv` retains the signed contributions per column pair.
  Only signed contributions add. `screens.csv` contains all twelve
  entropy decisions. `contrasts.csv` lists the 72 changes against
  actual controls and 36 against fixed-history projections.
  `geometry.csv` records live minus projected endpoint time,
  axial centroid displacement in h and volume change in h³.
* `tracks.csv` records stage support and reversed-flux checks.
  `faces.csv` preserves signed mass and summed absolute mass,
  momentum and energy differences on upstream, cut and downstream
  boundary faces. `windows.csv` groups them by opening s t/h in
  [0, 0.30), [0.30, 0.55), [0.55, 0.65) and [0.30, 0.65).
  `window_changes.csv` retains the absolute signed mass sum and
  the three sums of absolute errors for each zone and pooled faces.
  Of 96 comparisons per quantity, 76, 74, 66 and 74 increased,
  respectively. Counts include roundoff and overlapping windows.
  These instantaneous comparisons are descriptive on different
  trajectories with integrated corrections in their endpoint rows.

## Prepare independent jobs

Follow the [Rust build recipe](../../../../../../../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.
Require the preflight command above to pass before staging.

```sh
python3 -B "$g/spacing.py" profiles results/shock-solver results/two-profiles
```

Submit all six directories concurrently as separate REANA workflows
with fresh names and caching disabled. Keep new `progress` and
`receipt` files separate. Historical workflow names start with
`om26-ms2-a907b942-` followed by the case tag and `.1`. Every job
requested four CPUs and 4 GiB, four Rayon workers and one thread
each for BLAS, OpenMP and Rust tests. Receipts reported nproc 1,
CPU limit `max 100000` and 4294967296 bytes. Restaging the binary
reproduced all 18 inputs. Repeated CSV and PNG reductions matched
byte for byte. The earlier [undamped archive](../../../../../../../integration/README.md)
retained six failures. Formatting, strict galaxy-sim Clippy and
workspace Clippy passed with all features and targets. The full
workspace test suite was not run.
