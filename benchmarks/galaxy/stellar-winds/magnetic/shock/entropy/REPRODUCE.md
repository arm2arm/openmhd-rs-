# Replay the entropy comparison

The [protocol](PROTOCOL.md) was fixed at `cf5919ff1` before
running the [test driver](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/entropy.rs)
and [transport observer](../../../../../../crates/galaxy-sim/src/gas/shock_entropy.rs)
at `97c776459`. The [pressure bound](AVERAGES.md) is a post hoc
calculation on these measurements, specified at `44ff5f58f`. All
Rust changes are test-only. Executable SHA-256 was
`24dc113fde084c27689083bcfe9da7897f4236c79d69b6014f1aa983df843d62`.

## Read the archives

From the repository root use Python 3 and, for the last command,
Matplotlib (3.9.4 for the checked figures).

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/entropy
python3 -B "$d/matrix.py" receipts
python3 -B "$d/summarize.py" --csv results/entropy-report
python3 -B "$d/plot.py" results/entropy-report
```

[matrix.py](matrix.py) checks seven preflight and twelve profile
[packets](rows/) in the [previous format](../crossing/REPRODUCE.md).
It reconstructs the test name and script digest, verifies the
executable and progress checksums and checks the receipt status.
[readout.py](readout.py) verifies both shock-frame jumps, the
two observer controls and all recorded gas substeps. It also checks
the six matching magnetized histories against their
[previous measurements](../crossing/rows/profiles/). A recorded
guard stop cannot contribute an endpoint or a passing flag.

[summarize.py](summarize.py) applies the two flags and exports
six CSVs. L = ln(K/0.6) and all additive terms use natural logs.
Multiply fractional p and K errors by 100 for percentages.

* `outer.csv` contains time, outer steps, total mass and energy, gas
  minima and the magnetic diagnostics when applicable.
* `steps.csv` contains the two whole-box flux budgets normalized by
  total mass for each accepted gas step. `t` denotes the start time.
* `cells.csv` identifies the branch, offsets, tile, immutable ID
  and event. `band` is the nominal initial absolute distance of
  the column centre in spacings. `travel` and `x` are s t/h and
  signed centroid displacement from the midplane in spacings.
  `log_k` is L and `excess` is L − L*. The columns beginning with
  `native` and `donor` give cumulative A, G, J and m' G as defined
  in the [budget](PROTOCOL.md#specific-and-extensive-entropy-budgets).
  The last two divide the accumulated extensive quantities by each
  label's initial mass. The `total_heat` and `total_other` columns
  follow the same convention. Missing events remain explicit.
* `groups.csv` gives equal-label means in each pair and tile.
  `K_error` averages exp(L − L*) − 1 cell by cell. `K_mae` averages
  its magnitude. `within` counts centroids behind the analytic front.
* `flags.csv` reports both registered outcomes, the minimum tile
  mean excess and minimum gas residual minus L* across both tracer
  conventions and all three tiles for the nearest pair.
* `bounds.csv` gives the density inventory, count above the pressure
  bound and the minimum, mean and maximum of p/p_max − 1. Each row
  pools the three tiles for the nearest pair.

## Read a profile

Use `xz -dc` to read a compressed packet. `START` gives branch,
offsets, N, seed and downstream r, p*, s. `INPUT` and `SWITCH` give
time, outer steps, gas and field restart SHA-256, with a dash if
there is no field. `STATE` contains the outer statistics listed above.
For the magnetic runs `FIELD` precedes it with the two divergence
measures, peak local ratio of magnetic to gas pressure, failed fits
and cumulative linear substitutions. `CHECK` gives the previous
outer time, target 2 h / s, relative mass change, momentum drift per
initial mass at unit speed, relative energy change and retries.

`FLUX` records gas start time, dt, total final mass, total m L before
and after gas transport, then Σ J and Σ m' G for each reconstruction
in native and donor order. Each tracer carries L + 2. The offset
keeps it positive and drops out of all budgets. The ordinary
entropy switch stays off. After transport, the observer removes
the two disposable tracers and requires equality of all conserved
fields, sites, cell shapes and faces with the physical step. The
observer never modifies the original cells or slopes.

`HISTORY` gives the number of gas steps and IDs. `LABEL` contains
ID, initial mass and initial L. Each `AT` line records event, t, x,
m, V, p, H, other changes, cumulative mass-weighted heat and other
changes, followed by cumulative A, G, J and m' G for each tracer.
These raw extensive terms retain their mass units. In contrast
to the CSV, the raw x is in box units. `PRE` and `POST` bracket
the first substep entering |x| ≤ s t. `TWO` is the first accepted
gas endpoint with s t ≥ 2 h. The outer step can end later.

## Checks on the measured profiles

All 392 replayed substeps matched. All 6,144 label histories
were complete. Every magnetic run reproduced both archived restart
digests at input and the switch. On the first two column pairs at
all three events, maximum differences in L, H and the previous
transport measurement were 6.39 × 10⁻¹⁶, 1.78 × 10⁻¹⁵ and
1.17 × 10⁻¹⁴ or less. That older transport interval also included
the small gravity settlement. The largest tracer drift per total
mass was 8.85 × 10⁻¹⁷ or less. Extensive gas-step, extensive
per-label and specific per-label budget residuals were all below
5 × 10⁻¹⁶ in their respective normalizations.

At outer endpoints the final absolute mass, momentum and energy
drifts were below 8.66 × 10⁻¹⁵, 1.64 × 10⁻¹⁵ and 3.02 × 10⁻¹⁴
respectively. The limit was 10⁻¹⁰. Energy includes kinetic,
thermal, deferred and, where present, fitted magnetic energy.
Density and pressure remained above 0.261 and 0.096 in 93 whole-box
samples. There were no retries, failed fits or linear substitutions.
The peak sampled pressure ratio was 0.75574 or less. The two
divergence readings use Σ V V^(1/3) |div B| / Σ V |B|. The largest
values were 0.0019683 for the trace of the neighbour gradient and
0.0049275 for arithmetic face fields with the sum of outward normal
fluxes divided by cell volume.

## Rebuild and stage

At `97c776459` follow the [Linux musl build](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
through creation of `results/shock-solver`. The measured build used
Rust 1.101.0, LTO disabled and 16 release codegen units. A new build
may differ. Use one executable throughout and retain its actual hash.
Use the staging script from this checkout.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/entropy
python3 -B "$d/matrix.py" controls results/shock-solver results/entropy-controls
python3 -B "$d/matrix.py" profiles results/shock-solver results/entropy-profiles
```

Submit each directory to REANA in its own uncached workflow with a
fresh name. Run the seven controls concurrently and check the results
before submitting the twelve independent profiles concurrently.
Each requests 4 CPUs and 4 GiB, four Rayon workers and one thread
for each of the Rust harness, BLAS and OpenMP. Recorded `nproc` was
1 with CPU limit `max 100000` and 4294967296 bytes of memory.

The controls use `om26-mse-c97c77645-{tag}.1` for both jumps,
pressure balance, energy, production guard and two read-only replay
checks. Profiles use `om26-mse-97c77645-{field,gas}-{flow,quiet}-{seed}.1`.
All 57 staged files matched their recreated copies. The initial
submission for `gas-quiet-130363` failed before workflow creation.
After checking that it was absent, we submitted the same files
under the same name. The sole workflow was version 1. All 19
receipts record a single passing test.
