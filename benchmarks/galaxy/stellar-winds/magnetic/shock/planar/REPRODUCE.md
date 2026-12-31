# Replay the moving-cell budgets

The [protocol](PROTOCOL.md) was fixed at `e774dd4d2`. Test-only Rust
source `92dadd889ce8a01b29217e46131abe8c1b97d3b9` produced one executable
with SHA-256 `42c86cc331d97127224bcbaf3e52f1435dac84fa3a5f1a4df1cf18d0bee6735b`.
The [driver](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs)
sets up the six original gas runs and three interventions per run.
See the [case definitions](PROTOCOL.md#cases-and-comparisons) for units,
EOS, boundaries, seeds and offsets. All 6,144 sites move with the gas
and centroid steering. Each periodic tile has 8³ sites, repeated along x.

From the repository root, using Python 3 and Matplotlib 3.9.4 for plots,
read the existing [packets](rows/) without submitting jobs.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/planar
python3 -B "$d/plan.py" receipts
python3 -B "$d/diagnose.py" --csv results/planar-report
python3 -B "$d/plot.py" results/planar-report
```

[plan.py](plan.py) checks identities, scripts, checksums and completion
independently of numerical outcomes. [snapshots.py](snapshots.py)
checks the jump, pairing, geometry, conserved quantities, ledger
and agreement with the [earlier gas runs](../entropy/rows/profiles/).
[diagnose.py](diagnose.py) computes means and applies the fixed screens.

* `cases.csv` has one row per workflow with its last outer time, steps,
  mixed starting cells, unmodified mirrored interface pressure if
  available, and residuals. `screens.csv` gives the 18 tile decisions.
* `trajectory.csv` contains all accepted gas endpoints, including those
  after the two-spacing sample in the final outer step. Time `t` is
  the endpoint. `travel` is s t/h. `band` denotes the nominal initial
  absolute distance of each column pair in spacings. `snapshots.csv`
  groups the 512 labels per run at input, first step and first endpoint
  at or beyond two spacings. Density and pressure biases are fractional.
* `cells.csv` gives raw integrated measured and reference states and
  signed errors per h³. `x` is the centroid relative to x = 3. The
  `left`, `down` and `right` columns are volumes. `budgets.csv` gives
  the cumulative signed and absolute means of each contribution per h³.
  Grouped x momentum uses the incident sign. Only signed means add.

## Integrals and power balance

The [geometry code](../../../../../../crates/galaxy-sim/src/voronoi/planar.rs)
reconstructs the native Voronoi polygons and clips them at both fronts.
It integrates area and first moments over each patch by triangulation.
Independent y and z divergence identities give each volume, since
closing caps perpendicular to x have zero contribution. For left,
downstream and right volumes a, d and b the exact integrals are

    m = a + ρᵣ d + b
    P = (a − b, 0, 0)
    E = 1.4 (a + b) + pᵣ d / (γ − 1)

The downstream density and pressure here are the gas jump values.
Each cell uses T = |P|²/(2m), U = E − T and p = (γ − 1) U/V.
Unresolved kinetic energy in a mixed cell is thus part of its inferred
thermal energy. The analytic solution neglects the tiny gravity term.

For each [accepted step](../../../../../../crates/galaxy-sim/src/gas/planar.rs),
the [face calculation](../../../../../../crates/galaxy-sim/src/gas/planar/budget.rs)
integrates Euler flux minus the local normal face velocity times the
conserved state over each patch, using its area and first moment. Fluxes
on shared faces have opposite signs for the two cells. The aligned
initial interface uses the shock state at t = 0⁺. The exact velocity
identity below allocates kinetic and thermal energy changes to each term,
using separate numerical and reference endpoint velocities.

    ΔT = ½ (v₀ + v₁) · ΔP − ½ (v₀ · v₁) Δm
    ΔU = ΔE − ΔT

In the compressed profiles `AT` contains time, centroid, volume, three
subvolumes and five conserved integrals. `TERM` 0 and 1 subtract the
old and new reference half-step contributions from the corresponding
measured values. Term 2 is the additional donor transfer correcting
swept volume. Term 3 adds the two reference contributions and subtracts
the exact difference in endpoint integrals. Term 4 covers changes
between accepted gas steps. Entries are cumulative raw integrals of
mass, three momentum components, E, T and U. `SWEEP` gives cumulative
old, new and corrected volume increments. Divide by h³ once.

## Verification

All six controls and 24 profiles finished with status zero. There
were 914 accepted gas steps, 12,288 label histories and no retries.
The six unmodified input and outer restart hashes exactly matched
the archive. At two spacings the archived times, positions, volumes,
masses and densities matched, with pressure within 2.23 × 10⁻¹⁵.
The independent observer control reproduced the unobserved restart.

Area partition, first moment, independent volume and volume partition
residuals were at most 6.67 × 10⁻¹⁶, 4.67 × 10⁻¹⁶, 2.03 × 10⁻¹⁴ and
1.60 × 10⁻¹⁴ in h² or h³ units as appropriate. All seven conserved and
energy balances closed within 1.92 × 10⁻¹⁴ against 10⁻¹⁰.

**Swept volume has a separate nonzero residual.** The largest
cumulative difference from actual cell volume change was
5.44 × 10⁻⁹ h³, including intermediate steps. This was a reporting
quantity in the protocol, distinct from polygon partition. The
[gas correction](../../../../../../crates/galaxy-sim/src/gas.rs)
uses a finite iterative tolerance of max(10⁻⁶ times the largest
residual at entry, 10⁻¹⁴). No tolerance changed.

Final relative mass and total energy drift (including the owed tracer)
were at most 8.66 × 10⁻¹⁵ and 3.67 × 10⁻¹⁴. Momentum changed by at
most 1.71 × 10⁻¹⁵ in initial mass times speed units. Outer endpoint
density and pressure stayed above 0.255 and 0.096. There is no field
for a divergence diagnostic. Repeated CSV and PNG reductions were
byte identical. The prior entropy summary was unchanged. The older
[undamped replay](../integration/README.md) retains six of eighteen
N ≥ 192 comparisons outside ±0.00005. Formatting, strict galaxy-sim
Clippy and workspace Clippy passed with all features and targets.
The full workspace test suite was not run.

## Rebuild and resubmit

Use the [Rust build recipe](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured revision up to creation of `results/shock-solver`.
Use this checkout's reporting scripts and stage with

```sh
python3 -B "$d/plan.py" controls results/shock-solver results/planar-controls
python3 -B "$d/plan.py" profiles results/shock-solver results/planar-profiles
```

Run each control directory as an independent REANA workflow with a
fresh name and caching off. Check all six before launching the 24
profiles concurrently, one workflow each. Save `progress` and `receipt`
separately from these [archived rows](rows/). The original control
prefix was `om26-msp-c92dadd88-` and profile prefix `om26-msp-92dadd88-`.
Append the row filename stem and `.1`. Each declared four CPUs and
4 GiB, four Rayon workers and one thread each for BLAS, OpenMP and
the Rust harness. Receipts reported `nproc=1`, CPU limit `max 100000`
and 4294967296 bytes. No CPU reservation is inferred.

Five upload attempts stalled before launch. Two had complete inputs,
two lacked one file each and one binary part stopped at 65536 bytes.
All ten inputs in these workflows were compared to local bytes after
repair and the same unstarted names used. Regenerating all 90 staged
files from the measured executable reproduced every byte.
