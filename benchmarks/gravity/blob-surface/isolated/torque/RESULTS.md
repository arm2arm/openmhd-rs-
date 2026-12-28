# Magnetic tension reduces the gain in core spin

28 December 2026 · [Issue 492](https://github.com/arm2arm/openmhd-rs-/issues/492) · [Protocol](PROTOCOL.md)

The central cube gained specific angular momentum with and without
the magnetic field. At 16³ and 64 steps the gain fell from **9.7293%
to 9.4908%** when the guide field was present. Of the 0.23853
percentage point reduction, 0.19284 points came from magnetic tension.
The polar faces alone supplied 0.19082 points of that tension change,
even though **no mass flowed out through those faces** in any magnetic
run. Magnetic stress transfers angular momentum without requiring a wind.

## Sensitivity to time and space

The entries use positive rotation. Reversing rotation changed each
normalized contribution by less than 5 × 10⁻¹⁶. The cube spans
[3/8,5/8)³ in the fixed unit box, with 8 or 64 cells. The spin change
is 100(j₁/j₀ − 1) for j = Lz/M. Differences and components are in
percentage points, guide minus zero.

<!-- replay: python3 ../projected/tables.py torque -->

| Grid | Steps to t = 1/8 | No field | Bz = 1/8 | Difference | Tension | Polar part of tension |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | 32 | +6.50316% | +6.02071% | −0.48245 | −0.36830 | −0.36682 |
| 8³ | 64 | +6.50171% | +6.01920% | −0.48251 | −0.36811 | −0.36662 |
| 16³ | 32 | +9.72914% | +9.49062% | −0.23852 | −0.19287 | −0.19085 |
| 16³ | 64 | +9.72932% | +9.49078% | −0.23853 | −0.19284 | −0.19082 |

Halving Δt changed the paired field effect by less than 0.00007
points on each mesh. Doubling the spatial resolution changed it by
0.244 points at 64 steps. Two grids leave its magnitude unresolved.
These measurements use isolated gravity including the ambient gas.
The sign change from −0.28% to +4.55% in the
[periodic gravity comparison](../../field/RESULTS.md) is a separate
result with different forces.

## Where the difference comes from

Each flux includes both Heun stages, the surface torque and the
offset from each face to its incident core centroids. Divide the
signed angular increment by M₁j₀ separately for each run, include
−ΔM/M₁, then subtract the zero-field partner. These are parts of the
actual discrete momentum flux. The HLL jump is one contribution to
numerical diffusion. Other components also depend on reconstruction
and the Riemann solution.

| Contribution at 64 steps | 8³ | 16³ |
| --- | ---: | ---: |
| Magnetic tension | −0.368107 | −0.192840 |
| Magnetic pressure | −0.099226 | −0.013728 |
| Gas pressure | +0.045987 | +0.006613 |
| Advection | −0.002270 | −0.042130 |
| HLL momentum jump | −0.092897 | −0.006847 |
| Both gravity kicks | +0.001455 | +0.000086 |
| Mass normalization | +0.032547 | +0.010311 |
| **Measured difference** | **−0.482510** | **−0.238534** |

At 16³ the guide case gained 20.95% in core mass, 32.42% in Lz and
34.34% in core magnetic energy. The initial slope of the sampled
Maxwell torque was −2.624 × 10⁻⁵ there, compared with the
[continuum initial derivative](../RESULTS.md) of −2.840 × 10⁻⁵.
This derivative uses the initial field evolution. The table integrates
the measured face stresses over the full history.

The minimum pressure across the 16 histories exceeded 0.0594.
Kinetic kicks still left a maximum absolute error of 0.009592 or
less in gas plus potential energy. Gravity is isolated but gas faces
are periodic. Neither escape nor high-contrast collapse is established.

## Release and replay

The two stalled workflows from 27 December still reported pending
or queued on 28 December. Their replacement jobs used byte-identical
execution scripts and the same release test executable.

| Test | Original group | Verified replacement on REANA |
| --- | --- | --- |
| Initial density frame | tq27t | `om26-tq28t-initial-frame-records-every-cell-and-its-density.1` |
| Torque observer preserves the kinetic step | tq27t | `om26-tq28t-torque-ledger-preserves-kinetic-step.1` |

The [32 Rust receipts](rust-controls/provenance.json) include 20
driver tests and six tests each for the face ledger and Riemann
flux. The reader controls cover 17 earlier cases and 18 on the strict
reader. All 67 passed before the [32-step histories](steps-32/provenance.json).
All eight sets of solver, surface and work digests matched their
[original kinetic records](../rows/provenance.json) exactly before
the [64-step histories](steps-64/provenance.json) started. The release
source recorded as `21c58125a4` has the same crates tree as
`18929ecb1` in the [rewritten history](../../../../RAW_OUTPUTS.md#commit-names).

Across 10,616,832 face-stage records the largest absolute momentum
rate reconstruction error was below 2.17 × 10⁻¹⁸. The largest error
in the summed angular increments was 2.11 × 10⁻¹⁹ or less, below
1.44 × 10⁻¹⁵ in units of |M₁j₀|. The largest absolute residual in the
specific spin decomposition was below 1.84 × 10⁻¹⁵.

From the repository root, restore the historical spin inputs once
if absent and replay the [first](through-32.json) and
[combined](through-64.json) reports.

```sh
python3 benchmarks/raw_outputs.py fetch benchmarks/gravity/blob-surface/spin
python3 -B benchmarks/gravity/blob-surface/isolated/torque/verify.py
```

For a full native replay, recover `solver.txt`, `record.faces`,
`work.txt` and `torque.txt` by workflow name in the two manifests.
Run the recorded `python3 -B torque.py` command with those four
files from this directory. The reduced rows include all four native
digests, both stage inventories and weights, the separate kicks,
angular budgets, pressure, entropy and magnetic diagnostics.
