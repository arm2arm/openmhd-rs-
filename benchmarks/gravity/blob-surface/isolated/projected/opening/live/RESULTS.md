# The live boundary correction balances energy but still changes the force

30 December 2026 UTC · [Issue 492](../../../../../ISSUE_492.md) · [Registration](PROTOCOL.md)

**All four 8³ rotating clouds completed 32 live steps.** The
seam correction had enough capacity on each of the 128 steps.
The largest departure from the initial gas plus gravitational energy
was 9.57 × 10⁻¹⁴. Entropy increased on every full step. In the magnetic
cloud the correction changed 23.01% of the summed gravitational
impulse magnitude. The experiment leaves a substantial change in
the force even though the modified kicks act only across the seam.

## Matched trajectories

All runs use the [same initial data](../../../PROTOCOL.md),
binary64, fixed cubic Voronoi cells, periodic gas and direct isolated
gravity in the unit cube. The adiabatic gas has γ = 5/3 and initial
pressure 0.1. G and μ₀ are one, ε = 1/16, Δt = 1/256 and the common
endpoint is t = 1/8. The guide is Bz = 1/8. All initial gas and
magnetic hashes agree across rules for a given field and spin.

Compare the [original kinetic kicks](../../../torque/RESULTS.md),
the [global closing multiplier](../../RESULTS.md) and this pilot.
The table reports changes from the initial state of the central
cube [3/8,5/8)³, with j = Lz/M. Values shown are for positive spin.
The largest absolute spin-reflection residual in the new runs was
4.45 × 10⁻¹⁶ or less. The impulse column divides the summed magnitudes
of the kick changes by the summed magnitudes of both direct half
kicks, measured on the states of each trajectory.

| Field | Rule | Impulse change | Core mass | Core j | Core magnetic energy |
| --- | --- | ---: | ---: | ---: | ---: |
| Guide | Kinetic | 0% | +18.288% | +6.021% | +31.526% |
| Guide | Global | 25.09% | +13.416% | +4.011% | +22.800% |
| Guide | Seam | 23.01% | +18.377% | +5.881% | +32.579% |
| Zero | Kinetic | 0% | +18.333% | +6.503% | — |
| Zero | Global | 25.04% | +13.456% | +4.502% | — |
| Zero | Seam | 22.99% | +18.428% | +6.365% | — |

The seam rule moves the magnetic core mass and specific spin closer
to the original kinetic control than the global multiplier does.
That reference has a final joint energy defect of +0.00959122, so
proximity to it cannot establish physical accuracy. Adding the guide
reduces the measured gain in specific spin by 0.484 percentage points
in the live pilot. The corresponding kinetic difference is 0.482
points. There is no independent converged cloud solution.

### Mass transport and field

Each accepted state supplies the next opening kick. The table gives
the total inward and outward mass crossing the core faces and Σ|F|
over all accepted seam mass transfers. The latter uses the absolute
net transfer per face per step. Core inward and outward columns also
resolve reversals between Heun stages. No outward polar core flux was
measured. Material crossing the periodic boundary stays in the box.
The peak divides maximum cell density by the simultaneous box mean.

| Field | Core inward | Core outward | Seam Σ\|F\| | Peak | Minimum pressure |
| --- | ---: | ---: | ---: | ---: | ---: |
| Guide | 0.00701942 | 6.75628e−5 | 6.76525e−5 | 2.68521 | 0.078949 |
| Zero | 0.00703887 | 6.75815e−5 | 6.50967e−5 | 2.68638 | 0.078943 |

The guide endpoint RMS of ∇·B was 3.622 × 10⁻⁴ for the trace
of the cell linear least-squares field fit, 3.622 × 10⁻⁴ for the
finite-volume flux sum with arithmetic shared-face fields and
2.245 × 10⁻³ with limited shared-face fields. The limiter uses
neighbour extrema of all components to set one coefficient per
cell. The limited value
exceeds the matched global multiplier result of 1.855 × 10⁻³.
Both zero-field runs gave zero for all three endpoint diagnostics.
The field itself was checked at every predictor and endpoint in
the zero-field integrator.

## Why the control can stop

The [one-step study](../RESULTS.md) found enough capacity after
halving the opposing normal part of the opening kick across every
seam pair. Here the driver keeps that choice and updates the gas
and gravity each time. It leaves the common normal impulse and
all other directions unchanged for that pair. Corrections at a
corner act along independent axes. Each pair correction conserves
linear and angular momentum. Only the sum of gravitational work
over all cells is constrained.

The [live solver](../../../../../../../crates/cosmology/examples/gas_blob/isolated/live.rs)
stops if the required kinetic saving or the capacity in excess of
it is at most 10⁻¹⁰. It also checks the registered energy, entropy,
positivity and momentum guards. The [independent reader](check.py)
reconstructs the raw pre-correction momenta using the initial momenta,
opening impulses, accepted transfers and new direct accelerations.
It uses bisection and direct kinetic subtraction to check the solver's
analytic root. The first step also matches the frozen parent result
for each history.

* The smallest capacity margin was 3.863 × 10⁻⁶. The common factor
  applied to the individual maximizing reductions ranged from
  0.3359 to 0.5053. The largest direct kinetic witness error was
  below 1.77 × 10⁻¹⁹ and the largest signed work error was below
  4.12 × 10⁻¹⁸.
* The largest single-step joint energy defect was below 8.12 × 10⁻¹⁴.
  Maximum relative mass and momentum errors were below 2.09 × 10⁻¹⁶
  and 1.10 × 10⁻¹⁷. The largest cell residual was below 4.57 × 10⁻¹⁶.
* The smallest full-step increase in Σ m log(p/ρ^γ)/(γ−1) was
  1.263 × 10⁻⁵. Total changes were +0.0130011 with the guide and
  +0.0127458 without it. The absolute accumulated kick heat and
  kick entropy changes stayed below 1.91 × 10⁻¹⁸ and 2.14 × 10⁻¹⁷.

The [earlier failures](../../../../../ISSUE_492.md) stand.
This opt-in experiment covers one grid and one timestep. It does
not establish convergence or qualify collapse. Production defaults
are unchanged.

## Replay and provenance

The [30 Rust](rust.json) and [five reader](reader.json) methods
passed in separate REANA workflows. The 30 include the normally
ignored gas-kick regression. For one Rust and one reader workflow,
interrupted input uploads resumed under the original workflow IDs.
The [four history workflows](runs.json) ran concurrently once
their prerequisites passed. A [separate REANA replay](paired.json)
checked the committed packet at `8f5358e49` and reproduced the
[paired summary](paired.json.gz) byte for byte.

From this directory, check the pinned receipts, [four raw audit
outputs](rows/), reference hashes, first steps, reflected pairs
and full thermodynamic histories with

```sh
report=$(mktemp)
python3 -B summarize.py > "$report"
gzip -dc paired.json.gz | cmp - "$report"
```

The compact replay uses only committed files. Before the live runs,
the [frozen gate](../replay.py) and [projected and torque
comparison](../../report.py) at 32 steps were replayed. That older
comparison also requires four gitignored `spin/*.faces.gz` streams.
These were restored into a separate scratch copy from the original
cloud worktree and verified by its [spin reader](../../../../SPIN.md).
The [spin receipts](../../../../spin/provenance.json) identify the
original streams.

Build the gas example and test executable at `b22605920` using
the [same locked release settings](../RESULTS.md#reproduce-the-measurement).
The exact opt-in solver call is `./solver --live-seam SEED SPIN`.
The [native reader](check.py) at `8ff7e4aed` runs this command and
audits its output. Stage the example as `solver` and the Python files
listed in each job's `inputs` in a fresh directory, using the paths in
[summarize.py](summarize.py). Run the exact controls and then the
four entries in `runs.json`, with one thread each for Rayon, Rust,
OpenMP, MKL and OpenBLAS. For example, the guide and positive spin
job uses

```sh
timeout 900 python3 -B check.py guide plus > progress
```

Each history retains `record.faces`, `work.txt`, `solver.txt` and
`live.log` on REANA. The compressed records under `rows/` preserve
the complete `progress` streams. To reproduce the separate paired
replay's input from the repository root, use

```sh
git archive --format=tar 8f5358e49 -- benchmarks/gravity/blob-surface > evidence.tar
```
