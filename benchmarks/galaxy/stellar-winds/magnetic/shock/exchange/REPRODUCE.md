# Replay the central mass transfers

The [protocol](PROTOCOL.md) was fixed at `6e294e6ad`. The measured
[test driver](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs)
and [mass comparison](../../../../../../crates/galaxy-sim/src/gas/planar/exchange.rs)
are at `a36a0284a6402889359c47992dd694f5f5ffdc81`. All source changes
are test-only. Executable SHA-256 was
`d90bdb38bf7a64de7a3abc5d0115177a98c378745b61e6c499d14a757728f9b7`.

From the repository root read the [archived packets](rows/) with
Python 3 and, for the last command, Matplotlib 3.9.4.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/exchange
python3 -B "$d/exchange.py" receipts
python3 -B "$d/mass.py" --csv results/exchange-report
python3 -B "$d/plot.py" results/exchange-report
```

[exchange.py](exchange.py) verifies the workflow names, script and
input hashes, output checksums and test completion independently of
the fixed screens. [mass.py](mass.py) checks the shock jump and
observer, then compares each initial restart and every accepted
`STEP` record with the [prior original runs](../planar/rows/profiles/).
It checks the boundary sums against the independent cell changes.

## Reference and alternatives

Retain the [gas states, geometry, units and clocks](../planar/PROTOCOL.md).
The nearest group comprises the labels in the original columns
47 and 48 counting from zero. The adjacent group has columns 46 and
49. Faces between two nearest labels cancel. For each boundary face
we determine the sign into this group, using the same area, orientation,
face velocity and old or predicted stage state for all solver comparisons.

The live solver is [HLLC](../../../../../../crates/galaxy-sim/src/gas.rs).
We reproduce its limited gradient extrapolation and fallback to the
centre if a face state would be unphysical. `native` records its actual
flux. `riemann` takes the same two reconstructed states and uses the
[ideal-gas Riemann solution](../../../../../../crates/galaxy-sim/src/gas/planar/exchange/riemann.rs)
in the face frame. This solver uses the normal velocities and γ = 5/3.
It brackets the non-vacuum contact pressure and bisects 64 times. The
contact velocity mismatch must be at most 10⁻¹². It samples either the
incoming state, a shocked or expanded star state, or the interior of a
rarefaction fan at zero normal speed. Controls test a boosted two-shock
solution, a contact from either side, the fan interior and exterior,
the expanded star state and reversal of the oriented face.

`center` drops the spatial extrapolation from HLLC, retaining the
time predictor at the new mesh. `both` does this with the exact normal
solve. `ideal` instead supplies the exact planar **cell averages** to
that solve. Even in this last case, a uniform state on each side need
not equal the exact solution on a face cut by the shock. All five
methods subtract the same [integrated instantaneous flux](../planar/REPRODUCE.md#integrals-and-power-balance)
on the true face polygons. No alternative changes an evolution.

## Records and checks

Use `xz -dc` to read a profile. Header, input and restart conventions
match the [moving-cell study](../planar/REPRODUCE.md). Each `BOUNDARY`
record has the zero-based gas step, end (old 0 or new 1), neighbour
bin (adjacent 0 or farther 1), face count, signed reference transfer,
donor correction and three sets of five entries in the order above.
The sets are signed face errors, sums of their magnitudes and most
negative individual contributions, capped at zero. All transfers
include the dt/2 factor and divide by 128 h³ with incident density 1.

`MASS` gives step, observed change, exact moving-cell change, integral
remainder, observed change minus the direct shared-face sum including
the donor transfer, and largest native flux replay error in h² units.
The integration remainder is the sampled reference transfer minus the
exact endpoint change. The signed balance is

    measured − reference = native + slip + integration.

The receipt and numerical checks require status zero, no retry,
positive states and the [registered residual limits](PROTOCOL.md).
The earlier swept-volume residual remains a separate reporting item.

* `cases.csv` contains the largest residuals and gas minima by run.
* `stages.csv` preserves each boundary row. `steps.csv` combines all
  four rows per step and adds shock travel at both ends, gas density
  bias and mean absolute log entropy error.
* `windows.csv` uses the starting travel s t/h for each whole step.
  The intervals are [0, 0.30), [0.30, 0.65) and [0.65, 1). The last
  outer step can contain later samples too. Those remain in `steps.csv`.
* `screens.csv` records relative reduction of the magnitude of the
  signed face error and relative change of the absolute sum. `ideal`
  is explicitly ineligible for adoption.
* `turn.csv` splits the primary interval at the native minimum for
  [descriptive analysis](TURN.md). The same endpoint applies to every
  alternative. Signed and absolute totals must recombine to 10⁻¹⁰.

## Observed verification

All ten receipts reported `nproc=1`, CPU limit `max 100000` and
4294967296 bytes of memory. No CPU reservation is inferred. A delayed
status request led to an independent retrieval of the same six profile
receipts and outputs. No cases were resubmitted.

The observer preserved the exact restart. The largest direct mass
change discrepancy was 8.77 × 10⁻¹⁷, the reference integration
identity closed within 1.12 × 10⁻¹⁶ and the combined exchange within
1.32 × 10⁻¹⁶. The separate cumulative swept volume residual reached
5.44 × 10⁻⁹ h³. Area, first moment and volume checks stayed within
2.03 × 10⁻¹⁴. Endpoint relative mass and energy changes were at most
5.33 × 10⁻¹⁵ and 2.05 × 10⁻¹⁴ with the owed tracer included. Momentum
changed by at most 1.16 × 10⁻¹⁵ in initial mass times speed units.
Density and pressure at the outer endpoints exceeded 0.329 and 0.143,
with zero retries. Magnetic divergence is inapplicable.

Repeated reductions gave byte-identical CSVs and figures. The previous
planar and historical integration reports reproduced exactly, including
the six of eighteen archived undamped N ≥ 192 differences outside
±0.00005. Formatting, strict galaxy-sim Clippy and all-target,
all-feature workspace Clippy passed. The full workspace test suite
was not run.

## Rebuild and resubmit

Follow the [Rust build recipe](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured revision up to creation of `results/shock-solver`.
Stage the same binary for every case with this checkout's scripts.

```sh
python3 -B "$d/exchange.py" controls results/shock-solver results/exchange-controls
python3 -B "$d/exchange.py" profiles results/shock-solver results/exchange-profiles
```

Each directory is one independent REANA workflow. Run all four
controls concurrently with fresh names and caching disabled, check
the receipts and results, then submit all six profiles concurrently.
Keep `progress` and `receipt` separate from this archive. Historical
names use `om26-msx-ca36a0284-` for controls and `om26-msx-a36a0284-`
for profiles, followed by the filename stem and `.1`. Each workflow
declared four CPUs, 4 GiB, four Rayon workers and one thread each for
Rust tests, BLAS and OpenMP. Regeneration of all 30 submitted files
with the measured executable reproduced every byte.
