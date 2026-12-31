# Replay the one-sided shock-front comparisons

The [protocol](PROTOCOL.md) was fixed at `339ba39a3`. All source
changes are confined to tests. The measured executable came from
`2fb3bbe5f597fd6bc2d487afc91098bcaf690927` with SHA-256
`600e05668074b070c9dbaa55b9f1eb2b29904fa4a89f967960b97175925284fb`.
See the [driver](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs),
[boundary exchange](../../../../../../crates/galaxy-sim/src/gas/planar/exchange.rs)
and [substitutions](../../../../../../crates/galaxy-sim/src/gas/planar/exchange/front.rs).

From the repository root read the [archived packets](rows/) with
Python 3 and, for plots, Matplotlib 3.9.4.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/front
python3 -B "$d/front.py" receipts
python3 -B "$d/sides.py" --csv results/front-report
python3 -B "$d/timing.py" results/front-report
python3 -B "$d/plot.py" results/front-report
```

[front.py](front.py) reconstructs the script digests and verifies the
workflow names, executable and output checksums and status separately
from the numerical flags. [sides.py](sides.py) compares each non-front
record from `START` through the final `ok` byte for byte with the
[previous exchange](../exchange/rows/profiles/). This includes both
restart hashes, geometry, all step and boundary rows and the final gas
checks. It replays the [previous balances](../exchange/REPRODUCE.md)
and verifies count, target, signed and absolute sums by face class
against both neighbour bins at each old and new stage.

## Face calculation

Use the [same physical states, mesh, timesteps and jump](../planar/PROTOCOL.md).
The exact reference integrates the analytic solution on each of the
[true clipped polygons](../planar/REPRODUCE.md#integrals-and-power-balance).
The inner side belongs to the two central columns and the outer side
to any other column. Each shared face enters once with sign toward
the inner side, independent of which neighbour owns the face.

The two limited HLLC input states are held at their live face values
on every patch. For a selected side substitute either the full local
analytic primitive state or a single field. The normal velocity test
changes the velocity by n times the projection of the exact minus
sampled velocity on n. The tangential components, density and pressure
are unchanged. Reversing the stored normal has no effect on this
substitution. The one-side control checks these identities on an oblique
normal and verifies the opposite state is unchanged.

Every sensitivity calculation retains the **single native face
velocity**. For a cut face it is possible for both substituted states
to be exact and for the total mass transfer still to differ from the
reference. Face rotation changes the normal speed across the face.
The independent control gives both sides each exact patch state and
uses the face velocity evaluated at that patch's area centroid. This
integrates the piecewise constant gas and affine normal velocity.
It must reproduce the instantaneous reference. Reintegrating both
unchanged native inputs in their original frame must reproduce the
direct HLLC mass flux. Both checks use 10⁻¹⁰ in h² units.

## Records

Use `xz -dc` to read a profile. Extra `FRONT` rows give the zero-based
step, end (old 0 or new 1), stratum (upstream 0, cut 1, downstream 2),
count, weight, reference transfer and maximum flux check residual.
Next come ten signed sums and ten sums of per-face absolute errors.
They follow the order live, inner, outer, both, inner density, inner
normal velocity, inner pressure, outer density, outer normal velocity
and outer pressure. Sum over patches before taking a face's magnitude.

The final six entries are the weighted sums of signed native state
errors in the last six fields above. Positive normal velocity points
into the inner group. Each weight is patch area times half the timestep
divided by 128 h³. Divide each signed state sum by the total weight for
the mean error in incident units. Transfers use the same normalization
as the [exchange rows](../exchange/REPRODUCE.md#records-and-checks).

* `cases.csv` preserves endpoint checks and worst residuals.
* `stages.csv` preserves every step, end and stratum, including empty
  rows. `start` and `stop` are shock travel s t/h for the whole step.
* `windows.csv` includes each nonempty stratum and all faces pooled.
  `share` is the stratum's share of the sum of absolute live face errors.
  `_mean` denotes signed area-time weighted primitive discrepancies.
* `screens.csv` gives relative reductions for each alternative by
  tile and stratum. A blank ratio has a zero baseline. The both-side
  control cannot pass. A method needs flags on all six tiles to
  satisfy a stratum's comparison.
* `timing.csv` gives the [descriptive timing check](TIMING.md).
  The `native`, `inner_p` and `inner` columns there are **transfers**,
  formed by adding the signed error to the target. Step numbering
  starts at zero.

## Observed checks

All five controls and six profiles finished successfully with
`nproc=1`, CPU limit `max 100000` and 4294967296 bytes. No CPU
reservation is inferred. The observer preserved the exact restart
and all 129 accepted step records and archived exchanges matched.
Maximum live and resolved patch flux residuals were within
8.89 × 10⁻¹⁶ in h² units. Face counts matched exactly. Recombining
classes reproduced signed and absolute errors and the reference
within 2.43 × 10⁻¹⁷.

Keeping a single velocity for a cut face with both states exact gives
total absolute errors of 0.00330 and 0.00021 in the main window. The
control resolving the local frame removes that residual to rounding.
The live group mass ledger closes to 1.32 × 10⁻¹⁶. The separate
swept-volume discrepancy still reaches 5.44 × 10⁻⁹ h³. Endpoint
mass and energy (including the owed tracer) drift by at most
5.33 × 10⁻¹⁵ and 2.05 × 10⁻¹⁴. Momentum changes by at most
1.16 × 10⁻¹⁵ in initial mass times speed units. Gas density and
pressure remain above 0.329 and 0.143 at outer endpoints, with
zero retries. Magnetic divergence is inapplicable.

Repeated reductions gave byte-identical CSVs and figures. The
previous exchange report and historical integration replay reproduced
exactly, including the six of eighteen archived undamped N ≥ 192
differences outside ±0.00005. Formatting, strict galaxy-sim Clippy
and all-target, all-feature workspace Clippy passed. The full
workspace test suite was not run.

## Rebuild and resubmit

Use the [Rust build recipe](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured revision up to creation of `results/shock-solver`.
Prepare all workflows with the same executable and this checkout's scripts.

```sh
python3 -B "$d/front.py" controls results/shock-solver results/front-controls
python3 -B "$d/front.py" profiles results/shock-solver results/front-profiles
```

Submit each directory to REANA in its own workflow with a fresh name
and caching disabled. Submit the five controls concurrently and check
the receipts and results before submitting all six profiles together.
Save `progress` and `receipt` separately. Historical names use
`om26-msf-c2fb3bbe5-` for controls and `om26-msf-2fb3bbe5-` for profiles,
then the row filename stem and `.1`. Each workflow declared four CPUs,
4 GiB, four Rayon workers and a single thread each for BLAS, OpenMP
and Rust tests. All 33 generated files matched the submitted bytes.
